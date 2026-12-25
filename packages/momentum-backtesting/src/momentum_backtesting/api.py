"""Private Momentum API consumed by the shared dashboard."""

import contextlib
import html
import inspect
import json
import logging
import math
import os
import secrets
import threading
import urllib.parse
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import duckdb
import pandas as pd
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field, model_validator

from . import (
    all_fridays,
    analysis,
    angelone,
    db_read,
    fyers,
    kite,
    levers,
    metrics,
    rebalance,
    reference_benchmarks,
    runs_store,
    saved_identity,
    search,
    stock_actions,
    this_week,
    tranches,
)
from . import groups as groups_mod
from .categories import broad
from .categories import circuit_exposure as circuit_exposure_mod
from .categories import exit_reasons as exit_reasons_mod
from .categories import liquidity as liquidity_mod
from .categories import momentum_scores as momentum_scores_mod
from .categories.compose import (
    ATOMIC_INSTRUMENTS,
    DEFAULT_ATOMIC_COPIES,
    MAX_ATOMIC_COPIES,
    AllCategoriesResult,
    all_category_names,
    atomic_copy_names,
    build_all_categories_price_table,
)
from .categories.compose import (
    DEFAULT_EXIT_RANK as CATEGORY_DEFAULT_EXIT_RANK,
)
from .categories.compose import (
    DEFAULT_TOP_N as CATEGORY_DEFAULT_TOP_N,
)
from .config import DATA_DIR, load_repo_env
from .db_read import open_catalog, read_catalog
from .engine import (
    BENCHMARK,
    CASH,
    IDLE,
    Config,
    Result,
    ranked_universe,
    run_backtest,
)
from .fetch import load_universe
from .forward_journal import week_string as journal_week_string
from .notify import IST, Notification
from .run_parts import RunParts, SectionReleased
from .stocks import ui_data
from .stocks.ui_data import (
    NIFTY50_EQUAL_WEIGHT_TRI,
    NIFTY50_TRI,
    NIFTY200_MOMENTUM30_TRI,
    StockDataset,
)
from .tax import TaxRules
from .trade_prices import build_trade_prices

#: Package's own committed curated/ dir (mirrors cli.py's `_categories_curated_dir`) -- the
#: manual category/symbol tag overlay (category_extras.csv) ships with the package, not data/.
CATEGORIES_CURATED_DIR = Path(__file__).parent / "categories" / "curated"
#: The stock layer's committed curated/ dir: company identity, membership, manual actions.
STOCKS_CURATED_DIR = Path(__file__).parent / "stocks" / "curated"

#: "Custom Index" dataset: label (AllCategoriesResult.labels' values) -> (rank-eligibility
#: tag, UI group name). "debt" (Cash/Gilt) is "defensive": only rankable when
#: config.defensive="ranked" (see _custom_index_meta's default and ATOMIC_INSTRUMENTS's own
#: docstring for why - mirrors stock mode's gold/silver/debt feature exactly). Everything else
#: (categories, Gold/Silver) is always-rankable "core". Shared by _custom_index_meta (sidebar
#: groups) and _custom_index_backtest (includes/groups for the real run) so the two can't drift.
_CATEGORY_LABEL_INFO = {
    "official": ("core", "Official (NSE)"),
    "custom": ("core", "Custom"),
    "commodity": ("core", "Commodity"),
    "debt": ("defensive", "Debt"),
    "international": ("core", "International"),
}

_LOCAL_OAUTH_STATES: dict[str, datetime] = {}
_LOCAL_OAUTH_LOCK = threading.Lock()
# BL-142: Kite logins started here and not yet back (state -> expiry), like the Fyers ones.
_KITE_LOGIN_STATES: dict[str, datetime] = {}


class _Data:
    """Weekly closes, reloaded when `mbt fetch` rewrites the file."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._mtime = None
        self.prices: pd.DataFrame | None = None
        self.rank_cache: OrderedDict = OrderedDict()
        self.fill_tables: dict = {}
        self._stock_mtime = None
        self.stock: StockDataset | None = None
        self.stock_rank_cache: OrderedDict = OrderedDict()
        # "Custom Index" tab: AllCategoriesResult is expensive to build (~60 real per-category
        # backtests, roughly a minute the first time - see categories/compose.py), so it's cached
        # per exact (inner_top_n, inner_exit_rank, lookbacks, cost_pct, start, end) combination,
        # invalidated wholesale when any of the three files it's built from changes on disk.
        self._categories_mtimes: tuple | None = None
        self.custom_index_cache: OrderedDict = OrderedDict()
        self.custom_index_rank_cache: OrderedDict = OrderedDict()
        # "Broad Momentum" tab: Step 2 (compute_universe_ranking) is the expensive part (~20s -
        # a 755-name price frame + a 1500+-column rank table, see categories/broad.py's own
        # docstring) and is INDEPENDENT of category_mode/top_n/exit_rank/coverage_floor/etc, so
        # it's cached separately from the full broad-backtest result, keyed only on what Step 2
        # itself takes as input.
        self._broad_mtimes: tuple | None = None
        self.broad_ranking_cache: OrderedDict = OrderedDict()
        # grouped_momentum_ranks (TODO 3.9.23) isn't free - two compute_ranks passes over the
        # ~755-name universe, ~30s cold. Keyed on the ranking object's identity (it's itself
        # cache-held above) plus tilt/screen, so a repeat request with the same settings is fast.
        self.broad_tilt_cache: OrderedDict = OrderedDict()
        # "Momentum Scores" page (TODO.md 3.9.16): the 755-name price frame + point-in-time
        # membership gate (categories/momentum_scores.py's shared Step 1 with Broad Momentum's
        # Step 2, `broad.load_stock_universe_frame`) - ~7s cold, same two watch paths as
        # `_broad_mtimes` above, but no lookbacks/score/pool params to key on (this page has no
        # user-configurable knobs at all), so a single cached value is enough - not an
        # OrderedDict keyed cache the way broad_ranking_cache needs to be.
        self._momentum_universe_mtimes: tuple | None = None
        self.momentum_universe_cache: broad.StockUniverseFrame | None = None
        self._references_mtimes: tuple | None = None
        self.references_cache: pd.DataFrame | None = None
        # BL-005: whole backtest results, keyed on the request and `input_version()`, so an
        # identical re-run (another tab, the same settings after a look elsewhere) is instant.
        self.result_cache: OrderedDict = OrderedDict()

    RESULT_CACHE_SIZE = 8
    #: Of those, how many keep sections they have not built yet (see `store_result`).
    LIVE_RESULTS = 4

    def reset(self) -> None:
        """Drop EVERYTHING this process has cached - rankings, trade-price tables, the loaded
        datasets, the reference benchmarks - and forget every file/database timestamp, so the next
        request reloads from the catalog or files and recomputes from scratch. This is what the
        dashboard's "re-run from scratch" icon asks for (`fresh: true`). A normal run keeps the
        caches: they are keyed on the settings, so they are correct as well as fast."""
        with self._lock:
            self._mtime = None
            self.prices = None
            self.rank_cache.clear()
            self.fill_tables.clear()
            self._stock_mtime = None
            self.stock = None
            self.stock_rank_cache.clear()
            self._categories_mtimes = None
            self.custom_index_cache.clear()
            self.custom_index_rank_cache.clear()
            self._broad_mtimes = None
            self.broad_ranking_cache.clear()
            self.broad_tilt_cache.clear()
            self._momentum_universe_mtimes = None
            self.momentum_universe_cache = None
            self._references_mtimes = None
            self.references_cache = None
            forgotten = list(self.result_cache.values())
            self.result_cache.clear()
        for old in forgotten:  # outside the lock: releasing may wait for a build in progress
            old.release()

    def cached_result(self, key: tuple) -> RunParts | None:
        """The result of an identical earlier request on the same inputs."""
        with self._lock:
            hit = self.result_cache.get(key)
            if hit is not None:
                self.result_cache.move_to_end(key)
            return hit

    def store_result(self, key: tuple, parts: RunParts) -> None:
        """Keep the run. Only the newest `LIVE_RESULTS` keep their unbuilt sections: those hold
        the run's frames and, for Broad, its whole ranking, which `broad_ranking_cache` otherwise
        caps at 4. An older run that still has sections it can no longer build is no use as a
        cache hit, so it is dropped; one whose sections are all built is only data and stays."""
        with self._lock:
            self.result_cache[key] = parts
            self.result_cache.move_to_end(key)
            dropped = []
            while len(self.result_cache) > self.RESULT_CACHE_SIZE:
                dropped.append(self.result_cache.popitem(last=False)[1])
            older = list(self.result_cache.values())[: -self.LIVE_RESULTS]
        # Outside the lock: releasing waits for a section that is being built right now.
        for old in [*dropped, *older]:
            old.release()
        with self._lock:
            for stale in [k for k, p in self.result_cache.items() if not p.complete]:
                del self.result_cache[stale]

    def get(self) -> pd.DataFrame:
        """Prefers the shared local database (`packages/trading-data`, populated by `mbt
        local migrate`) over weekly_closes.csv once it has data — see db_read.py's module
        docstring. Falls back to the CSV on a fresh checkout, or a test fixture that only
        wrote the file, so this stays correct either way. Cache key is whichever source
        was actually used last time, so a write to EITHER invalidates it."""
        path = DATA_DIR / "weekly_closes.csv"
        db_version = db_read.data_version()
        csv_mtime = path.stat().st_mtime if path.exists() else None
        if db_version is None and csv_mtime is None:
            raise HTTPException(409, "No data yet - run `mbt login` then `mbt fetch`.")
        with self._lock:
            mtime = (db_version, csv_mtime)
            if mtime != self._mtime:
                from_db = (
                    db_read.weekly_closes_from_db_or_none() if db_version is not None else None
                )
                if from_db is None and csv_mtime is None:
                    # A catalog exists but holds no weekly prices (anything that opens it for
                    # writing creates it - e.g. the dashboard's first saved-runs call) and there
                    # is no CSV either: say what to run, instead of a FileNotFoundError -> 500.
                    raise HTTPException(
                        409,
                        "No data yet - run `mbt local migrate` (or `mbt login` then `mbt fetch`).",
                    )
                self.prices = (
                    from_db
                    if from_db is not None
                    else pd.read_csv(path, index_col=0, parse_dates=True)
                )
                self._mtime = mtime
                self.rank_cache.clear()
                self.fill_tables.clear()
            return self.prices

    def get_stock(self) -> StockDataset:
        """The Nifty 50 stock-momentum dataset. `ui_data.load_stock_dataset` itself prefers
        the shared database over data/stocks/*.csv (see db_read.py); this method's job is
        only the reload-when-stale cache gate, so it must check BOTH sources — same mtime-
        check pattern as `get()`, watched on nifty50_weekly_tr.csv since that's the file
        every other stocks/ series is reindexed onto."""
        base = DATA_DIR / "stocks"
        path = base / "nifty50_weekly_tr.csv"
        db_version = db_read.data_version()
        csv_mtime = path.stat().st_mtime if path.exists() else None
        if db_version is None and csv_mtime is None:
            raise HTTPException(409, "No stock data yet - run `mbt stocks fetch`.")
        with self._lock:
            mtime = (db_version, csv_mtime)
            if mtime != self._stock_mtime:
                try:
                    self.stock = ui_data.load_stock_dataset(base)
                except ui_data.StockDataUnavailable as error:
                    raise HTTPException(409, str(error)) from None
                self._stock_mtime = mtime
                self.stock_rank_cache.clear()
            return self.stock

    def fills(self, track: str, execution: str):
        """Trade-price table for this track/execution (None = index at Friday close), built
        once per data refresh - it reads a few dozen daily CSVs."""
        prices = self.get()
        key = (track, execution)
        with self._lock:
            if key not in self.fill_tables:
                try:
                    self.fill_tables[key] = build_trade_prices(
                        prices, track, execution, data_dir=DATA_DIR
                    )
                except ValueError as error:
                    raise HTTPException(409, str(error)) from None
            return self.fill_tables[key]

    def references(self) -> pd.DataFrame:
        """Nifty 50 TRI / Nifty200 Momentum 30 TRI comparison lines (reference_benchmarks),
        reloaded when either source changes. Empty, never an error, when neither has them."""
        path = DATA_DIR / "stocks" / "benchmarks_weekly.csv"
        mtimes = (db_read.data_version(), path.stat().st_mtime if path.exists() else None)
        with self._lock:
            if mtimes != self._references_mtimes or self.references_cache is None:
                self.references_cache = reference_benchmarks.load_references(DATA_DIR)
                self._references_mtimes = mtimes
            return self.references_cache

    def get_broad_tilt_ranks(
        self,
        ranking: broad.UniverseRanking,
        lookbacks: tuple[int, ...],
        tilt: float,
        screen_top_pct: float,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        with self._lock:
            cached = levers.tilt_cache_get(
                self.broad_tilt_cache, ranking.prices, lookbacks, tilt, screen_top_pct
            )
        if cached is not None:
            return cached
        ranks = levers.grouped_momentum_ranks(
            ranking.prices,
            Config(lookbacks=tuple(lookbacks)),
            tilt=tilt,
            screen_top_pct=screen_top_pct,
            cross_section=ranking.cross_section(),
        )
        with self._lock:
            levers.tilt_cache_put(
                self.broad_tilt_cache,
                ranking.prices,
                lookbacks,
                tilt,
                screen_top_pct,
                ranks,
                limit=8,
            )
        return ranks

    def trim_cache(self, limit: int = 24) -> None:
        for cache in (self.rank_cache, self.stock_rank_cache, self.custom_index_rank_cache):
            while len(cache) > limit:
                cache.popitem(last=False)

    def get_categories_universe(
        self,
        *,
        inner_top_n: int,
        inner_exit_rank: int,
        lookbacks: tuple[int, ...],
        cost_pct: float,
        start: str,
        end: str | None,
        commodity_copies: int,
        debt_copies: int,
    ) -> AllCategoriesResult:
        """AllCategoriesResult for this exact parameter combination. Building one is a real
        backtest per category (~60 of them - roughly a minute the first time, verified live
        2026-09-29), so it's cached; a request that only changes an OUTER-ranking parameter
        (top_n, exit_rank, universe selection, portfolio rule, benchmark, ...) reuses this
        unchanged. `commodity_copies`/`debt_copies` ARE part of the cache key (unlike outer
        top_n) because they change the table's own column set (see
        `build_all_categories_price_table`'s own docstring on `MAX_ATOMIC_COPIES` for why outer
        top_n deliberately isn't part of it, and why these two ARE). Whole cache is dropped (not
        just the touched key) if category_membership.csv, category_extras.csv, or daily.parquet
        have changed on disk since it was built - the same mtime-driven invalidation
        `.get()`/`.get_stock()` already use for their own files.

        `outer_prices = self.get()` is read before acquiring `self._lock` (never while holding
        it) - `.get()` takes the same lock internally, and `threading.Lock` isn't reentrant.
        """
        outer_prices = self.get()
        watch_paths = [
            DATA_DIR / "categories" / "category_membership.csv",
            DATA_DIR / "stocks" / "daily.parquet",
            CATEGORIES_CURATED_DIR / "category_extras.csv",
        ]
        mtimes = tuple(p.stat().st_mtime if p.exists() else None for p in watch_paths)
        mtimes += (db_read.data_version(),)
        key = (
            inner_top_n,
            inner_exit_rank,
            tuple(lookbacks),
            cost_pct,
            start,
            end or "",
            commodity_copies,
            debt_copies,
        )
        with self._lock:
            if mtimes != self._categories_mtimes:
                self.custom_index_cache.clear()
                self._categories_mtimes = mtimes
            cached = self.custom_index_cache.get(key)
        if cached is not None:
            return cached

        result = build_all_categories_price_table(
            top_n=inner_top_n,
            exit_rank=inner_exit_rank,
            start=start,
            end=end,
            lookbacks=lookbacks,
            commodity_copies=commodity_copies,
            debt_copies=debt_copies,
            cost_pct=cost_pct,
            outer_prices=outer_prices,
            data_dir=DATA_DIR / "categories",
            curated_dir=CATEGORIES_CURATED_DIR,
            stocks_data_dir=DATA_DIR / "stocks",
        )
        with self._lock:
            self.custom_index_cache[key] = result
            while len(self.custom_index_cache) > 4:
                self.custom_index_cache.popitem(last=False)
        return result

    def get_broad_ranking(
        self,
        *,
        lookbacks: tuple[int, ...],
        weights: tuple[float, ...] | None,
        score: str,
        voladj_skip_recent_month: bool,
        pool_top_n: int,
        pool_exit_rank: int,
        liquidity: liquidity_mod.LiquidityConfig | None = None,
        voladj_lookbacks: bool = False,
        voladj_skip: Literal["long", "all", "none"] = "long",
        universe_kind: Literal[
            "total_market", "all_liquid", "turnover_rank", "fno"
        ] = "total_market",
        series_breaks: Literal["legacy", "verified"] = "verified",
    ) -> broad.UniverseRanking:
        """Step 2 (categories/broad.py) for this exact parameter combination - cached the same
        way get_categories_universe caches AllCategoriesResult (the expensive part is independent
        of category_mode/coverage_floor/category_top_n/etc, which only affect Steps 3-4, applied
        fresh on every request on top of this cached ranking). `weights` is part of the key (like
        `lookbacks`/`score`) since it's a Step-1 ranksum input (TODO.md 3.9.15) - not independent
        of this cached ranking the way the Step-3/4-only params are."""
        outer_prices = self.get()
        watch_paths = [
            DATA_DIR / "categories" / broad.TOTAL_MARKET_MEMBERSHIP_FILENAME,
            DATA_DIR / "stocks" / "daily.parquet",
        ]
        mtimes = tuple(p.stat().st_mtime if p.exists() else None for p in watch_paths)
        mtimes += (db_read.data_version(),)
        key = (
            tuple(lookbacks),
            tuple(weights) if weights else None,
            score,
            voladj_skip_recent_month,
            pool_top_n,
            pool_exit_rank,
            liquidity,
            universe_kind,
            series_breaks,
            voladj_lookbacks,
            voladj_skip,
        )
        with self._lock:
            if mtimes != self._broad_mtimes:
                self.broad_ranking_cache.clear()
                self._broad_mtimes = mtimes
            cached = self.broad_ranking_cache.get(key)
        if cached is not None:
            return cached

        ranking = broad.compute_universe_ranking(
            outer_prices=outer_prices,
            stocks_data_dir=DATA_DIR / "stocks",
            categories_data_dir=DATA_DIR / "categories",
            lookbacks=lookbacks,
            weights=weights,
            score=score,  # type: ignore[arg-type]
            voladj_skip_recent_month=voladj_skip_recent_month,
            voladj_lookbacks=voladj_lookbacks,
            voladj_skip=voladj_skip,
            pool_top_n=pool_top_n,
            pool_exit_rank=pool_exit_rank,
            liquidity=liquidity,
            universe_kind=universe_kind,
            series_breaks=series_breaks,
        )
        with self._lock:
            self.broad_ranking_cache[key] = ranking
            while len(self.broad_ranking_cache) > 4:
                self.broad_ranking_cache.popitem(last=False)
        return ranking

    def get_momentum_universe(self) -> broad.StockUniverseFrame:
        """`momentum_universe_cache`, rebuilt when either watch path changes - see that field's
        own comment in __init__. Computed OUTSIDE the lock (same reasoning as
        get_broad_ranking's own ranking build above): it's a ~7s rebuild on a cold cache/changed
        data, and holding the lock across it would stall every other request, including ones for
        a completely unrelated dataset.

        Bug fix (TODO.md 3.11.16): unlike its two siblings (`get_categories_universe`,
        `get_broad_ranking`), this watch list was missing `db_read.catalog_mtime()` — a write
        that only touches the shared catalog/lake (e.g. `stocks/fyers_topup.py`'s Total Market
        top-up, which never touches `daily.parquet` or the membership CSV) left this cache
        silently serving pre-top-up data in a long-running `mbt serve` process until either
        watched file's mtime happened to change or the process restarted. The Momentum Scores
        page showing a stale "as of" date after a successful top-up was this, not a data
        problem."""
        watch_paths = [
            DATA_DIR / "categories" / broad.TOTAL_MARKET_MEMBERSHIP_FILENAME,
            DATA_DIR / "stocks" / "daily.parquet",
        ]
        mtimes = tuple(p.stat().st_mtime if p.exists() else None for p in watch_paths)
        mtimes += (db_read.data_version(),)
        with self._lock:
            fresh = mtimes == self._momentum_universe_mtimes
            if fresh and self.momentum_universe_cache is not None:
                return self.momentum_universe_cache

        universe = broad.load_stock_universe_frame(
            stocks_data_dir=DATA_DIR / "stocks",
            categories_data_dir=DATA_DIR / "categories",
        )
        with self._lock:
            self.momentum_universe_cache = universe
            self._momentum_universe_mtimes = mtimes
        return universe


DATA = _Data()

#: Folders whose files a backtest reads (top level only), besides the shared database.
_INPUT_FOLDERS = ("", "daily", "daily_etf", "categories", "stocks")


#: Files under data/ that are written by the tools, never read by a backtest: logs, the Fyers token
#: cache (`.fyers_token.json`, rewritten every morning) and other dotfiles, and the live-rules
#: check's last report and the alerts' open/resolved cache. Counting them moved the data version
#: with no market data changing, which emptied caches and made a moved result look like a data
#: revision (BL-052).
_STATE_FILES = frozenset({"live_rules_last.json", "alerts_state.json"})


def _not_an_input(name: str) -> bool:
    return name.endswith(".log") or name.startswith(".") or name in _STATE_FILES


def input_version() -> tuple:
    """Everything a backtest result depends on apart from its request: the shared database's
    `data_version()` and the size and mtime of every input file under data/ and the curated
    folders. Wider than any one dataset needs (an ETF fetch also invalidates a cached Broad
    result), which costs only a re-run; it must never be narrower."""
    folders = [DATA_DIR / name for name in _INPUT_FOLDERS]
    folders += [CATEGORIES_CURATED_DIR, STOCKS_CURATED_DIR]
    files = []
    for folder in folders:
        if not folder.is_dir():
            continue
        for entry in os.scandir(folder):
            if entry.is_file() and not _not_an_input(entry.name):
                stat = entry.stat()
                files.append((entry.path, stat.st_size, stat.st_mtime_ns))
    return (db_read.data_version(), tuple(sorted(files)))


_IGNORED_FIELDS = {
    dataset: sorted(fields | saved_identity.RUN_ONLY_FIELDS)
    for dataset, fields in saved_identity.IGNORED_FIELDS.items()
}


def _alert_if_not_reproducible(record: dict) -> None:
    """BL-052: a favourite whose result moved with the same settings, code and data is a bug;
    say so on Telegram (untagged, like a live-rules breach: it cannot be switched off). A Check is
    shown on the dashboard only (owner, 2026-10-08)."""
    change = record.get("change")
    strategy = record.get("strategy_ref") or {}
    if not change or change.get("label") != "not_reproducible" or not strategy.get("favourite"):
        return
    from . import notify

    before, after = change.get("kpis_before") or {}, change.get("kpis_after") or {}

    def pct(value: object) -> str:
        return f"{value * 100:.2f}%" if isinstance(value, int | float) else "?"

    notify.send(
        Notification(
            source="Momentum saved runs",
            severity="error",
            title=f"Result not reproducible: {strategy.get('name')}",
            body=(
                "Same settings, same code and same data gave a different result. "
                f"CAGR {pct(before.get('cagr'))} -> {pct(after.get('cagr'))}; first different "
                f"week {change.get('first_difference') or '?'}. Open Saved runs to review it."
            ),
        )
    )


def request_key(req: BaseModel) -> str:
    """The request as canonical JSON: field order never matters, `fresh` is not a setting."""
    return json.dumps(req.model_dump(mode="json", exclude={"fresh"}), sort_keys=True)


#: The parts of a finished backtest fetched on their own (run_parts.RunParts).
def wants_follow(changes: dict) -> bool:
    """A request that makes a strategy a favourite: a status other than none, `favorite` on, or
    the headline."""
    status = changes.get("status")
    return (
        status in runs_store.STATUSES
        or (status is None and bool(changes.get("favorite")))
        or bool(changes.get("active"))
    )


def _follow_status(changes: dict) -> str:
    status = changes.get("status")
    if status in runs_store.STATUSES:
        return status
    return "paper" if changes.get("active") else "watching"


BacktestSection = Literal[
    "trades", "instruments", "timeline", "latest", "circuit_exposure", "friday_spread"
]


class BacktestRequest(BaseModel):
    dataset: Literal["etf", "stock", "custom_index", "broad"] = "etf"
    #: Not a strategy setting: true makes the server drop all its caches and reload the data
    #: before running (the dashboard's "re-run from scratch"). Never part of a saved config.
    fresh: bool = False
    universe: list[str] = Field(min_length=1)
    start: str = "2017-01-01"
    end: str | None = None
    top_n: int = Field(5, ge=1, le=20)
    exit_rank: int = Field(10, ge=1, le=40)
    lookbacks: list[int] = Field([1, 4, 13, 26, 52], min_length=1)
    weights: list[float] | None = None
    defensive: Literal["off", "ranked", "filter"] = "off"
    filter_lookback: int = Field(13, ge=1, le=104)
    cost_pct: float = Field(0.10, ge=0, le=5)
    signal_delay: int = Field(0, ge=0, le=4)
    tax: bool = False
    slab_rate: float = Field(0.30, ge=0, le=0.5)
    benchmark: str = BENCHMARK
    portfolio: Literal["buffer", "slots"] = "buffer"
    entry: Literal["wait", "make_room"] = "wait"
    max_position: float | None = Field(0.35, gt=0, le=1)  # None = no cap
    cap_band: float = Field(0.05, ge=0, le=0.5)
    # Broad Momentum only (category mode ON for max_category). max_category caps everything held
    # through ONE category (its stocks together); max_stock_price skips stocks whose share price
    # is above it (rupees; None/0 = off). Both ignored by the other three datasets.
    max_category: float | None = Field(None, gt=0, le=1)
    max_stock_price: float | None = Field(None, ge=0)
    # Buffer rule only (engine.py Config.momentum_sizing): shrinks new/top-up buys after a
    # recent losing streak, ramps back to full size as it recovers. Opt-in try-it toggle, not a
    # new default (see TODO.md 3.9.8) - harmless (never read) for portfolio="slots".
    momentum_sizing: bool = False
    # momentum_sizing only - see engine.py Config.momentum_sizing_window/_floor's own docstrings.
    momentum_sizing_window: int = Field(10, ge=1, le=52)
    momentum_sizing_floor: float = Field(0.0, ge=0, le=1)
    track: Literal["index", "etf"] = "index"
    execution: Literal["fri_close", "mon_open", "mon_close", "mon_10am"] = "fri_close"
    # Stock-momentum additions (engine.py Config fields; harmless defaults for ETF requests).
    score: Literal["ranksum", "voladj", "blend"] = "ranksum"
    voladj_skip_recent_month: bool = True
    # dataset="broad" only (BL-086, searched in BL-176): `voladj` follows `lookbacks` and
    # `weights` (one volatility-adjusted component per lookback) instead of NSE's fixed 26/52
    # weeks; `voladj_skip` names which of them skip the latest 4 weeks. Off = unchanged.
    voladj_lookbacks: bool = False
    voladj_skip: Literal["long", "all", "none"] = "long"
    rebalance: Literal["weekly", "monthly"] = "weekly"
    # rebalance="weekly" only: trade every K weeks, on calendar phase `rebalance_offset`
    # (engine.Config.rebalance_every). 1 = every week.
    rebalance_every: int = Field(1, ge=1, le=13)
    rebalance_offset: int = Field(0, ge=0, le=12)
    # Buffer rule only. With rebalance_every > 1, sell a dropped-rank holding every week instead
    # of waiting for the next cadence week; new buys and cap trims still wait (engine.Config's
    # own field of the same name). Harmless no-op when rebalance_every == 1.
    sell_every_week: bool = False
    # rebalance="weekly" with rebalance_every > 1 only (BL-087, "All Fridays"): run every calendar
    # phase (offsets 0..K-1, capital / K each) and report them as one account, equal capital
    # restored each April (tranches.blend_reset); adds the `friday_spread` section.
    # `rebalance_offset` is then unused. Off by default; a no-op for a weekly cadence.
    split_fridays: bool = False
    # dataset="etf" only (TODO 3.9.23, owner follow-up): rank on the usual short lookbacks
    # (1/4/13w) blended with a separate "most beaten-down over 26/52w" preference
    # (levers.grouped_momentum_ranks), instead of the config's own ranking method. 0 (default)
    # leaves ranking untouched. A fresh 52-week low is never bought (levers.fresh_52w_low_mask),
    # same falling-knife guard as the reversal sleeve.
    reversal_tilt: float = Field(0.0, ge=0, le=2)
    # grouped_momentum_ranks only: 0 (default) ranks every eligible name; > 0 first keeps only
    # the top share by short-term momentum (e.g. 0.3 = top 30%), the tilt then orders within it.
    reversal_screen_pct: float = Field(0.0, ge=0, lt=1)
    # dataset="broad" only (TODO 3.9.23 owner follow-up): same idea, applied WITHIN whatever
    # category/pool selection the funnel already made - re-orders those stocks by the tilted
    # score instead of plain momentum; it never changes which categories or pool stocks qualify.
    broad_reversal_tilt: float = Field(0.0, ge=0, le=2)
    broad_reversal_screen_pct: float = Field(0.0, ge=0, lt=1)
    # dataset="etf" only (TODO 3.9.23): never freshly BUY the most volatile fraction of the
    # ranked instruments (26-week weekly volatility, levers.high_vol_mask); holdings are
    # untouched. 0 = off. Measured to help ETF mode and to hurt stocks, so ETF only.
    exclude_high_vol: float = Field(0.0, ge=0, lt=1)
    # dataset="broad" only (TODO 3.9.23): simulate every week. Defaults True (TODO 3.11.17) —
    # False skips weeks with fewer than category_top_n x picks ranked stocks (~190 of 508 since
    # 2017), which overstates Broad's CAGR and Sharpe; it also silently hid fresh data from a
    # catalog-only update (e.g. the Fyers Total Market top-up) behind what looked like a stale
    # backtest, since the thin trailing weeks right after an ingest gap are exactly the ones it
    # drops. A saved favourite/run that set this explicitly is unaffected either way.
    broad_every_week: bool = True
    cost_model: Literal["flat", "itemised"] = "flat"
    capital: float = Field(1_000_000.0, gt=0)
    slippage_bps: float = Field(5.0, ge=0)
    # dataset="custom_index" only: the INNER (per-category stock-picking) rotation's own
    # top_n/exit_rank - a separate axis from top_n/exit_rank above, which for this dataset is the
    # OUTER (category-vs-category) rotation. Defaults mirror categories/compose.py's own
    # DEFAULT_TOP_N/DEFAULT_EXIT_RANK. Harmlessly ignored for dataset="etf"/"stock".
    inner_top_n: int = Field(CATEGORY_DEFAULT_TOP_N, ge=1, le=10)
    inner_exit_rank: int = Field(CATEGORY_DEFAULT_EXIT_RANK, ge=1, le=40)
    # dataset="custom_index" only: how many duplicate ranked slots Gold/Silver ("commodity")
    # and Cash/Gilt ("debt") may each occupy at once - see categories/compose.py's
    # atomic_copy_names. Default 1 = ordinary single-instrument behaviour (requested after
    # trying the mechanism with the prior fixed default of MAX_ATOMIC_COPIES); raise either to
    # let that asset class win more than one slot when its own momentum is strong. Harmlessly
    # ignored for dataset="etf"/"stock".
    commodity_copies: int = Field(1, ge=1, le=MAX_ATOMIC_COPIES)
    debt_copies: int = Field(1, ge=1, le=MAX_ATOMIC_COPIES)
    # dataset="broad" only (TODO.md 3.9.13) - top_n/exit_rank above are IGNORED for this
    # dataset; the effective engine top_n/exit_rank are always derived (see
    # categories/broad.py's build_effective_stock_ranks/build_off_mode_ranks).
    #
    # "Category mode" toggle, on the same tab (added mid-implementation per explicit user
    # request - see the plan's Step 5 section): "on" runs the full category-funnel (Steps 3-4,
    # the default); "off" skips it and ranks individual stocks directly off Step 2's own
    # pool-restricted rank, with its own independent top_n/exit_rank ("SL",
    # broad_off_top_n/broad_off_exit_rank below) - never conflated with the ON-mode category
    # top_n/exit_rank fields.
    broad_category_mode: Literal["on", "off"] = "on"
    # "extended" also tags stocks outside the 755-name Total Market (BSE-derived sectors), so the
    # all-liquid universe's category layer can hold them; "curated" is the original 755-name file.
    broad_category_tags: Literal["curated", "extended"] = "curated"
    # Category mode only (BL-116 Phase 2, searched in BL-176): a buy week's money is shared 2 : 1
    # (or this weight : 1) between picks from the first-placed held category and the rest.
    broad_top_sector_weight: float = Field(1.0, ge=1.0, le=3.0)
    # How big one-day falls are treated when building price series. "verified" (the default
    # everywhere since 2026-10-05, BL-010) keeps one continuous series unless a corporate action
    # that cannot be back-adjusted (demerger, rights, scheme, dividend) explains the fall.
    # "legacy" starts a new series at every unexplained fall >= 15%, which retires and freezes a
    # held position; it is kept only to reproduce results saved before the switch, and a run
    # saved without this field now re-runs on "verified".
    broad_series_breaks: Literal["legacy", "verified"] = "verified"
    # Step 2: the quarterly-refreshed qualifying-pool hysteresis (shared by both modes).
    broad_pool_top_n: int = Field(broad.DEFAULT_POOL_TOP_N, ge=10, le=500)
    broad_pool_exit_rank: int = Field(broad.DEFAULT_POOL_EXIT_RANK, ge=10, le=700)
    # Step 3 (ON mode only): coverage floor + category-level hysteresis + picks per category.
    broad_coverage_floor: float = Field(broad.DEFAULT_COVERAGE_FLOOR, ge=0, le=1)
    broad_category_top_n: int = Field(broad.DEFAULT_CATEGORY_TOP_N, ge=1, le=20)
    broad_category_exit_rank: int = Field(broad.DEFAULT_CATEGORY_EXIT_RANK, ge=1, le=40)
    broad_picks_per_category: int = Field(broad.DEFAULT_PICKS_PER_CATEGORY, ge=1, le=5)
    # OFF mode only: the direct individual-stock top_n/exit_rank ("SL").
    broad_off_top_n: int = Field(10, ge=1, le=50)
    broad_off_exit_rank: int = Field(20, ge=1, le=100)
    # Optional point-in-time tradability gate on the pool (categories/liquidity.py, TODO 3.9.24).
    # Off = exactly the original Total Market pool.
    # "total_market" = the ~750-name Nifty Total Market pool (default, unchanged); "all_liquid" =
    # every NSE equity, narrowed week by week by the tradability gate (which is then mandatory);
    # "turnover_rank" = the top 750 by turnover as known each January (point in time, BL-010 F1;
    # what the Phase 3-6 searches ran on) - gated like all_liquid, because the search always gates.
    broad_universe: Literal["total_market", "all_liquid", "turnover_rank", "fno"] = "total_market"
    broad_liquidity_filter: bool = False
    # Fill as a live account would around circuit locks: no buying a stock locked at the upper
    # circuit, no selling one locked at the lower circuit. Off = fills ignore locks (the original
    # behaviour); the results card always shows the CAGR both ways.
    broad_respect_circuits: bool = False
    broad_liq_min_turnover_cr: float = Field(1.0, gt=0, le=1000)
    broad_liq_floor_ratio: float = Field(0.25, ge=0, le=1)
    broad_liq_min_price: float = Field(20.0, ge=0, le=100_000)
    broad_liq_circuit: bool = True
    broad_liq_circuit_run: int = Field(3, ge=2, le=20)
    # None = no cap on LC/UC (band-edge) days among the last 60 sessions.
    broad_liq_max_circuit_days: int | None = Field(None, ge=0, le=60)


class SavedRunBody(BaseModel):
    """What the frontend already builds client-side after a backtest (previously kept
    only in `localStorage`) - see `runs_store.save_run`."""

    dataset: Literal["etf", "stock", "custom_index", "broad"]
    name: str = Field(min_length=1, max_length=64)
    config: dict
    kpis: dict
    dates: list[str]
    strategy: list[float | None]
    overlay: bool = False
    #: The run's data and code fingerprints, as the backtest result carried them (`versions`,
    #: BL-052). Missing (an older dashboard): measured when the run is saved.
    versions: dict | None = None


class SavedStrategyUpdate(BaseModel):
    """A change to a saved strategy (BL-052): applied to its anchor run."""

    name: str | None = Field(None, min_length=1, max_length=64)
    notes: str | None = Field(None, max_length=500)
    overlay: bool | None = None
    status: Literal["none", "watching", "paper", "invested"] | None = None
    active: bool | None = None


class ResultChangeReview(BaseModel):
    reviewed_by: str = Field("owner", min_length=1, max_length=64)


class SavedRunUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=64)
    overlay: bool | None = None
    favorite: bool | None = None
    active: bool | None = None
    # BL-051: Watching / Paper / Invested, or "none" to stop following it.
    status: Literal["none", "watching", "paper", "invested"] | None = None


class FollowAllFridaysBody(BaseModel):
    """BL-087: follow a strategy run "All Fridays" as one group of sleeves."""

    status: Literal["watching", "paper", "invested"] = "watching"
    active: bool = False
    name: str | None = Field(None, min_length=1, max_length=64)


class OrderSettingsBody(BaseModel):
    """BL-051 Phase 3: Your orders' settings (any left out are kept)."""

    min_trade_rs: float | None = Field(None, ge=0, le=10_000_000)
    extra_cash_rs: float | None = Field(None, ge=0, le=1_000_000_000)
    holdings_source: Literal["paper", "fyers", "kite"] | None = None
    paper_capital_rs: float | None = Field(None, ge=1_000, le=1_000_000_000)
    lot_size_rs: float | None = Field(None, ge=1_000, le=1_000_000_000)


class OrderPreviewBody(BaseModel):
    """Your orders' "Preview for…": the favourite (a saved-run or group id) to plan for."""

    favourite: str = Field(min_length=1, max_length=64, pattern=r"^[0-9A-Za-z_-]+$")


class PastedHoldingsBody(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


class HoldingRuleBody(BaseModel):
    symbol: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9&._-]+$")
    treatment: Literal["exclude", "cash"] | None = None


class SavedRunGroupBody(BaseModel):
    """BL-051: saved runs of one dataset made one favourite (`runs_store.create_group`)."""

    name: str = Field(min_length=1, max_length=64)
    members: list[str] = Field(min_length=2, max_length=12)


class WeeklyRunBody(BaseModel):
    run: Literal["preview", "final"]
    send: bool = True
    # CLI/internal use only (the dashboard's manual trigger never sets this): restrict
    # Telegram sending to a rerun that only matters when the active favourite is one of
    # these datasets. See _execute_weekly_run's "in_scope" comment.
    only_if_active_dataset: list[str] | None = None


class StockActionReviewBody(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    ex_date: date
    decision: Literal["split", "bonus", "crash"]
    factor: float | None = Field(None, gt=1, le=100)
    source_url: str | None = Field(None, max_length=1000)
    note: str | None = Field(None, max_length=1000)


class RebalanceRequest(BacktestRequest):
    """Actual portfolio weights are percentages, e.g. 12.5 means 12.5%."""

    holdings_pct: dict[str, float] = Field(default_factory=dict)
    portfolio_value: float = Field(gt=0)
    # Operational/live start, distinct from BacktestRequest.start (the research window).
    # When supplied it anchors the every-K-weeks cadence phase used by this preview.
    strategy_start_date: date | None = None
    auth_source: Literal["auto", "dashboard"] = "auto"
    # BL-087: preview a favourite group (one sleeve per Friday, or the ensemble) as one account.
    # `dataset` is still needed; the group's sleeves bring their own settings, so the rest of the
    # strategy's fields are ignored (a placeholder `universe` is filled in).
    group: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _group_needs_no_universe(cls, data: Any) -> Any:
        if isinstance(data, dict) and data.get("group") and not data.get("universe"):
            return {**data, "universe": ["_"]}
        return data


def _stock_classification(stock: StockDataset) -> dict[str, tuple[str, str]]:
    """company_id -> (include, group): 'core'/'Current member' if it's a Nifty 50 constituent as
    of the latest membership week, else 'optional'/'Former member' - reuses the ETF universe's
    core/optional include semantics (ranked_universe treats anything but 'defensive' as
    rankable) so the existing "top N must fit the ranked count" check works unmodified. Shared
    by /api/meta and /api/backtest so the two endpoints can never disagree on who counts as a
    current member."""
    last_week = stock.membership.index[-1]
    classification: dict[str, tuple[str, str]] = {}
    for company_id in stock.companies:
        is_member = (
            bool(stock.membership.at[last_week, company_id])
            if company_id in stock.membership.columns
            else False
        )
        classification[company_id] = (
            ("core", "Current member") if is_member else ("optional", "Former member")
        )
    return classification


def _config_kwargs(req: BacktestRequest) -> dict:
    """Config fields shared by the ETF and stock-momentum backtest paths. track/execution are
    deliberately left out here - the ETF path adds them on top, the stock path never does, so
    Config.needs_trade_prices always stays False for a stock backtest and trade_prices is never
    required (stock mode has no ETF-vs-index track/fill-time concept)."""
    return dict(
        lookbacks=tuple(req.lookbacks),
        weights=tuple(req.weights) if req.weights else None,
        top_n=req.top_n,
        exit_rank=req.exit_rank,
        cost_pct=req.cost_pct,
        defensive=req.defensive,
        filter_lookback=req.filter_lookback,
        start=req.start,
        end=req.end or None,
        signal_delay=req.signal_delay,
        tax=TaxRules(slab_rate=req.slab_rate) if req.tax else None,
        universe=tuple(req.universe),
        benchmark=req.benchmark,
        portfolio=req.portfolio,
        entry=req.entry,
        max_position=req.max_position,
        cap_band=req.cap_band,
        momentum_sizing=req.momentum_sizing,
        momentum_sizing_window=req.momentum_sizing_window,
        momentum_sizing_floor=req.momentum_sizing_floor,
        score=req.score,
        voladj_skip_recent_month=req.voladj_skip_recent_month,
        rebalance=req.rebalance,
        rebalance_every=req.rebalance_every,
        rebalance_offset=req.rebalance_offset,
        sell_every_week=req.sell_every_week,
        cost_model=req.cost_model,
        capital=req.capital,
        slippage_bps=req.slippage_bps,
    )


def _etf_meta() -> dict:
    prices = DATA.get()
    instruments = []
    for inst in load_universe():
        series = prices[inst.name].dropna() if inst.name in prices else pd.Series(dtype=float)
        instruments.append(
            {
                "name": inst.name,
                "group": inst.group,
                "include": inst.include,
                "trade_etf": inst.trade_etf,
                "tax_class": inst.tax_class,
                "note": inst.note,
                "first_week": series.index[0].strftime("%Y-%m-%d") if len(series) else None,
                "has_data": bool(len(series)),
            }
        )
    turnover = {}
    from .config import UNIVERSE_CSV

    for row in pd.read_csv(UNIVERSE_CSV).itertuples():
        turnover[row.index] = row.etf_turnover_cr_day
    for inst in instruments:
        value = turnover.get(inst["name"])
        inst["etf_turnover_cr_day"] = None if pd.isna(value) else float(value)
    defaults = Config()
    return {
        "instruments": instruments,
        "first_week": prices.index[0].strftime("%Y-%m-%d"),
        "last_week": prices.index[-1].strftime("%Y-%m-%d"),
        "cash": CASH,
        "defaults": {
            "top_n": defaults.top_n,
            "exit_rank": defaults.exit_rank,
            "lookbacks": list(defaults.lookbacks),
            "defensive": defaults.defensive,
            "filter_lookback": defaults.filter_lookback,
            "cost_pct": defaults.cost_pct,
            "signal_delay": defaults.signal_delay,
            "start": defaults.start,
            "benchmark": defaults.benchmark,
            "portfolio": defaults.portfolio,
            "entry": defaults.entry,
            "max_position": defaults.max_position,
            "cap_band": defaults.cap_band,
            # The UI opens on what you'd actually trade; the engine default stays "index".
            "track": "etf",
            "execution": defaults.execution,
            "score": defaults.score,
            "voladj_skip_recent_month": defaults.voladj_skip_recent_month,
            "rebalance": defaults.rebalance,
            "rebalance_every": defaults.rebalance_every,
            "rebalance_offset": defaults.rebalance_offset,
            "sell_every_week": defaults.sell_every_week,
            "broad_reversal_tilt": 0.0,
            "broad_reversal_screen_pct": 0.0,
            "reversal_tilt": 0.0,
            "reversal_screen_pct": 0.0,
            "exclude_high_vol": 0.0,
            "cost_model": defaults.cost_model,
            "capital": defaults.capital,
            "slippage_bps": defaults.slippage_bps,
        },
    }


def _stock_meta() -> dict:
    stock = DATA.get_stock()
    classification = _stock_classification(stock)
    instruments = []
    for company_id, name in stock.companies.items():
        include, group = classification[company_id]
        instruments.append(
            {
                "name": company_id,
                "display_name": name,
                "group": group,
                "include": include,
                "trade_etf": "",
                "tax_class": "equity",
                "note": "",
                "first_week": None,
                "has_data": True,
                "etf_turnover_cr_day": None,
            }
        )
    # Gold/Silver/Cash (liquid fund)/Gilt 8-13 yr (see ui_data.StockDataset.extra_instruments) -
    # these use their own real name as `name` directly (no company_id-style code), so there is no
    # separate display_name to translate from; the frontend already falls back to `name` when
    # `display_name` is falsy; the dashboard displays `name` in that case.
    for extra_name, extra in stock.extra_instruments.items():
        instruments.append(
            {
                "name": extra_name,
                "display_name": None,
                "group": extra["group"],
                "include": extra["tag"],
                "trade_etf": "",
                "tax_class": stock.tax_classes.get(extra_name, ""),
                "note": "",
                "first_week": None,
                "has_data": True,
                "etf_turnover_cr_day": None,
            }
        )
    instruments.sort(key=lambda i: i["display_name"] or i["name"])
    # Stock-momentum defaults: a bigger, itemised-cost portfolio over a longer history than the
    # ETF defaults - see the task brief this endpoint was built against for the exact values.
    defaults = Config(
        top_n=10,
        exit_rank=20,
        start="2012-01-01",
        cost_model="itemised",
        capital=1_000_000.0,
        slippage_bps=5.0,
        score="ranksum",
        rebalance="weekly",
        benchmark=NIFTY50_TRI,
        # "ranked": Gold/Silver/Cash/Gilt compete in the same rank table as the 95 stocks out of
        # the box, rather than requiring the user to discover the "Debt in ranking" toggle (the
        # ETF dataset's own default stays "off" - see _etf_meta, unchanged).
        defensive="ranked",
        filter_lookback=13,
        signal_delay=0,
        portfolio="buffer",
        entry="wait",
        max_position=0.35,
        cap_band=0.05,
    )
    return {
        "instruments": instruments,
        "first_week": stock.prices.index[0].strftime("%Y-%m-%d"),
        "last_week": stock.last_week.strftime("%Y-%m-%d"),
        "cash": CASH,
        # TRI/benchmark columns aren't companies, so they never appear in `instruments` - the
        # frontend's benchmark <select> needs this explicit list for stock mode.
        "benchmarks": [NIFTY50_TRI, NIFTY200_MOMENTUM30_TRI, NIFTY50_EQUAL_WEIGHT_TRI],
        "defaults": {
            "top_n": defaults.top_n,
            "exit_rank": defaults.exit_rank,
            "lookbacks": list(defaults.lookbacks),
            "defensive": defaults.defensive,
            "filter_lookback": defaults.filter_lookback,
            "cost_pct": defaults.cost_pct,
            "signal_delay": defaults.signal_delay,
            "start": defaults.start,
            "benchmark": defaults.benchmark,
            "portfolio": defaults.portfolio,
            "entry": defaults.entry,
            "max_position": defaults.max_position,
            "cap_band": defaults.cap_band,
            # Reported for response-shape parity with the ETF defaults, but unused: stock
            # backtests never pass track/execution to Config (see _config_kwargs).
            "track": "index",
            "execution": defaults.execution,
            "score": defaults.score,
            "voladj_skip_recent_month": defaults.voladj_skip_recent_month,
            "rebalance": defaults.rebalance,
            "rebalance_every": defaults.rebalance_every,
            "rebalance_offset": defaults.rebalance_offset,
            "sell_every_week": defaults.sell_every_week,
            "broad_reversal_tilt": 0.0,
            "broad_reversal_screen_pct": 0.0,
            "cost_model": defaults.cost_model,
            "capital": defaults.capital,
            "slippage_bps": defaults.slippage_bps,
        },
    }


#: What a dataset's backtest builds: (everything needed at once, {section: builder}). See
#: run_parts.RunParts, and `_full` for the one dict the synchronous callers want.
Parts = tuple[dict, dict[str, Callable[[], object]]]


#: Tells a background job which step it has reached ("loading", "ranking", "simulating",
#: "analysing"), so the dashboard can show more than a clock. The synchronous callers pass nothing.
Report = Callable[[str], None]

#: The steps a job goes through, in order. Every name a builder reports is one of these, and each
#: job carries the list so the dashboard does not hard-code the order or the count.
JOB_STAGES = ("loading", "ranking", "simulating", "analysing")


def _no_report(stage: str) -> None:
    return None


def _takes_report(work: Callable[..., object]) -> bool:
    """True when `work` declares a required positional parameter, which is where the job runner
    puts its reporter. A callable with no parameters, only optional ones, or no readable signature
    (some builtins) is called with nothing."""
    try:
        parameters = inspect.signature(work).parameters.values()
    except (TypeError, ValueError):
        return False
    positional = (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    return any(p.default is inspect.Parameter.empty and p.kind in positional for p in parameters)


def _full(core: dict, lazy: dict[str, Callable[[], object]]) -> dict:
    return {**core, **{name: build() for name, build in lazy.items()}}


def split_every(req: BacktestRequest) -> int:
    """How many calendar phases a request runs: K for an "All Fridays" request, else 1."""
    if req.split_fridays and req.rebalance == "weekly" and req.rebalance_every > 1:
        return req.rebalance_every
    return 1


def _run_phases(
    req: BacktestRequest, config: Config, run_one: Callable[[Config], Result]
) -> tuple[Result, list[Result] | None]:
    """`run_one(config)`, or for an "All Fridays" request every phase's run (`capital / K` each)
    blended into one account, plus the phases (None for a single run)."""
    every = split_every(req)
    if every == 1:
        return run_one(config), None
    phases = [run_one(c) for c in tranches.tranche_configs(config, every)]
    return tranches.blend_reset(phases), phases


def _with_spread(
    lazy: dict[str, Callable[[], object]], result: Result, phases: list[Result] | None
) -> dict[str, Callable[[], object]]:
    """Adds the "Friday luck" section (each phase against the blend) to a split run, and swaps its
    `latest` for a note: the blend sums every sleeve's holdings under the first sleeve's config,
    so `analysis.latest_signal` would judge each name against the wrong portfolio."""
    if phases is None:
        return lazy
    return {
        **lazy,
        "latest": lambda: analysis._clean(analysis.split_signal(result)),
        "friday_spread": lambda: analysis._clean(tranches.friday_spread(phases, result)),
    }


def _etf_backtest(req: BacktestRequest) -> dict:
    return _full(*_etf_parts(req))


def _etf_parts(req: BacktestRequest, report: Report = _no_report) -> Parts:
    report("loading")
    prices = DATA.get()
    universe = {inst.name: inst for inst in load_universe()}
    includes = {name: inst.include for name, inst in universe.items()}
    if req.weights is not None and len(req.weights) != len(req.lookbacks):
        raise HTTPException(422, "Give one weight per lookback.")
    if req.benchmark not in prices:
        raise HTTPException(422, f"No price history for benchmark {req.benchmark!r}.")
    try:
        config = Config(**_config_kwargs(req), track=req.track, execution=req.execution)
        ranked = [n for n in req.universe if includes.get(n) != "defensive"]
        if config.defensive == "ranked":
            ranked = list(req.universe)
        if len(ranked) < config.top_n:
            raise ValueError(
                f"Only {len(ranked)} instruments selected for ranking - need at least "
                f"top N ({config.top_n})."
            )
        classes = {name: inst.tax_class for name, inst in universe.items()}
        fills = DATA.fills(req.track, req.execution)
        names = ranked_universe(includes, config)
        masks = []
        if req.exclude_high_vol > 0:
            masks.append(levers.high_vol_mask(prices[names], quantile=1 - req.exclude_high_vol))
        external_ranks = None
        if req.reversal_tilt > 0:
            external_ranks = levers.grouped_momentum_ranks(
                prices[names],
                config,
                tilt=req.reversal_tilt,
                screen_top_pct=req.reversal_screen_pct,
            )
            masks.append(levers.fresh_52w_low_mask(prices[names]))
        no_buy = None
        if masks:
            no_buy = masks[0]
            for extra in masks[1:]:
                no_buy = no_buy.reindex_like(extra).fillna(False) | extra
        report("simulating")
        result, phases = _run_phases(
            req,
            config,
            lambda c: run_backtest(
                prices,
                includes,
                c,
                classes,
                DATA.rank_cache,
                fills.prices if fills is not None else None,
                no_buy=no_buy,
                external_ranks=external_ranks,
            ),
        )
        DATA.trim_cache()
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    groups = {name: inst.group for name, inst in universe.items()}
    report("analysing")
    core, lazy = analysis.payload_parts(
        result,
        prices,
        config,
        groups,
        fills.proxy if fills is not None else None,
        fills.warnings if fills is not None else None,
        references=DATA.references(),
        no_buy=no_buy,
    )
    return core, _with_spread(lazy, result, phases)


def _stock_backtest(req: BacktestRequest) -> dict:
    return _full(*_stock_parts(req))


def _refuse_monday_fill(req: BacktestRequest, dataset: str) -> None:
    """Stock and Custom Index have no Monday fill yet (BL-036 Phase 2b); Broad and the ETF
    dataset do. Refuse the option rather than run a Friday-close backtest under its name."""
    if req.execution != "fri_close":
        raise HTTPException(
            422,
            f"Monday fills are not available for {dataset} yet; choose Friday close.",
        )


def _stock_parts(req: BacktestRequest, report: Report = _no_report) -> Parts:
    report("loading")
    _refuse_monday_fill(req, "Stock")
    stock = DATA.get_stock()
    classification = _stock_classification(stock)
    includes = {cid: include for cid, (include, _group) in classification.items()}
    # Gold/Silver/Cash (liquid fund)/Gilt 8-13 yr join the same `includes` mapping the 95
    # company_ids use - engine.ranked_universe doesn't care whether a name is a company_id or a
    # real instrument name, so no engine change is needed for them to be selected into
    # req.universe and ranked/traded like any other entry. `stock.tax_classes` already carries
    # their gold_silver/debt classes (see ui_data.load_stock_dataset), so nothing extra is needed
    # for tax - it's passed straight through to run_backtest below.
    includes.update({name: extra["tag"] for name, extra in stock.extra_instruments.items()})
    if req.weights is not None and len(req.weights) != len(req.lookbacks):
        raise HTTPException(422, "Give one weight per lookback.")
    if req.benchmark not in stock.prices:
        raise HTTPException(422, f"No price history for benchmark {req.benchmark!r}.")
    try:
        # No track/execution passed: stock backtests have no ETF-vs-index track concept, so
        # Config.needs_trade_prices stays False and trade_prices is never required - the
        # request's track/execution fields are simply ignored for dataset="stock".
        config = Config(**_config_kwargs(req))
        ranked = [n for n in req.universe if includes.get(n) != "defensive"]
        if config.defensive == "ranked":
            ranked = list(req.universe)
        if len(ranked) < config.top_n:
            raise ValueError(
                f"Only {len(ranked)} instruments selected for ranking - need at least "
                f"top N ({config.top_n})."
            )
        report("simulating")
        result, phases = _run_phases(
            req,
            config,
            lambda c: run_backtest(
                stock.prices,
                includes,
                c,
                stock.tax_classes,
                DATA.stock_rank_cache,
                None,
                membership=stock.membership,
            ),
        )
        DATA.trim_cache()
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    groups = dict.fromkeys(stock.companies, "Nifty 50")
    groups.update({name: extra["group"] for name, extra in stock.extra_instruments.items()})
    report("analysing")
    core, lazy = analysis.payload_parts(
        result,
        stock.prices,
        config,
        groups,
        membership=stock.membership,
        references=DATA.references(),
    )
    core["companies"] = stock.companies
    return core, _with_spread(lazy, result, phases)


def _custom_index_meta() -> dict:
    """ "Custom Index" tab: one "instrument" per category (16 official NSE Sector/Thematic
    indices + the category_extras.csv custom ones, 62 total as of 2026-09-29), each of which is
    itself an inner top-K-stock rotation - see categories/compose.py's module docstring - plus
    the `ATOMIC_INSTRUMENTS` (Gold/Silver/Cash/Gilt/Nasdaq 100/Hang Seng, no inner rotation,
    Gold/Silver/Cash/Gilt each backed by `MAX_ATOMIC_COPIES` duplicate ranked columns so it can
    win more than one slot; International has no multi-slot mechanism). No
    per-category first_week/etf_turnover_cr_day the way ETFs have (a category has no single
    listing date or turnover figure of its own); `has_data` is left true here (cheap: just the
    category name list) - an individual category that can't actually resolve is instead caught,
    per-category, when the real backtest runs (AllCategoriesResult.skipped, surfaced in the
    payload) rather than pre-checked here at meta time, which would mean running ~60 backtests
    just to answer "what categories exist" (see get_categories_universe's own cost note).
    """
    if not (
        db_read.has_category_data()
        or (DATA_DIR / "categories" / "category_membership.csv").exists()
    ):
        raise HTTPException(409, "No category data yet - run `mbt categories fetch` first.")
    prices = DATA.get()
    instruments = [
        {
            "name": name,
            "group": _CATEGORY_LABEL_INFO.get(label, ("core", "Custom"))[1],
            "include": _CATEGORY_LABEL_INFO.get(label, ("core", "Custom"))[0],
            "trade_etf": "",
            "tax_class": "equity"
            if label in ("official", "custom")
            else "gold_silver"
            if label == "commodity"
            else "international"
            if label == "international"
            else "debt",
            "note": ""
            if label in ("official", "custom")
            else "no multi-slot mechanism for this instrument"
            if label == "international"
            else "can be configured (see Inner rotation panel) to occupy more than one ranked "
            f"slot at once when its own momentum is strong - up to {MAX_ATOMIC_COPIES}, "
            "1 (ordinary, single-instrument) by default",
            "first_week": None,
            "has_data": True,
            "etf_turnover_cr_day": None,
        }
        for name, label in [*all_category_names(CATEGORIES_CURATED_DIR), *ATOMIC_INSTRUMENTS]
    ]
    defaults = Config()
    return {
        "instruments": instruments,
        "first_week": prices.index[0].strftime("%Y-%m-%d"),
        "last_week": prices.index[-1].strftime("%Y-%m-%d"),
        "cash": CASH,
        # Categories are not sensible benchmarks for each other - unlike ETF mode (whose
        # benchmark list is just its own tradeable instruments), this mirrors stock mode's
        # explicit list, kept to the one obvious choice (Nifty 50) - a conservative default the
        # brief didn't ask to expand on.
        "benchmarks": [BENCHMARK],
        "defaults": {
            # top_n=8/exit_rank=16, not the ETF/stock-mode 5/10 (BacktestRequest's own top_n/
            # exit_rank Field defaults, unchanged - those still govern the other two datasets).
            # TODO.md 3.9.8 (2026-09): holding more of the ~68-name category universe at once
            # meaningfully cut max drawdown AND raised CAGR in real backtests - a genuine
            # win-win, not a tradeoff. Full 2017-2026 window: max drawdown -34.4% -> -30.8%,
            # CAGR 19.8% -> 24.6%. Last-5-years window: max drawdown -25.8% -> -19.3%, CAGR
            # 16.9% -> 32.4%. Checked this wasn't a window-selection artefact (a higher top_n
            # needs >= top_n categories with a valid rank before it can start, which pushes the
            # backtest's own start date later) by re-running both top_n values over the
            # identical, later common start date too - the improvement holds either way.
            # exit_rank kept at exactly 2x top_n, matching the prior 10/5 ratio (not the inner
            # rotation's own 4x DEFAULT_EXIT_RANK/DEFAULT_TOP_N ratio, a separate axis - see
            # inner_top_n/inner_exit_rank below).
            "top_n": 8,
            "exit_rank": 16,
            "lookbacks": list(defaults.lookbacks),
            # "ranked": Cash/Gilt (tagged "defensive", see _CATEGORY_LABEL_INFO) compete in the
            # same ranked table as the categories/Gold/Silver out of the box - same reasoning as
            # stock mode's own default change: "off" would leave them present but never actually
            # competing, defeating the point of adding them.
            "defensive": "ranked",
            "filter_lookback": defaults.filter_lookback,
            "cost_pct": defaults.cost_pct,
            "signal_delay": defaults.signal_delay,
            "start": defaults.start,
            "benchmark": BENCHMARK,
            "portfolio": defaults.portfolio,
            "entry": defaults.entry,
            "max_position": defaults.max_position,
            "cap_band": defaults.cap_band,
            # Opt-in try-it toggle (TODO.md 3.9.8 follow-up) - default False, NOT a new default
            # the way top_n/exit_rank above were: it needs real before/after numbers from the
            # user before defaulting on. See engine.py's Config.momentum_sizing.
            "momentum_sizing": defaults.momentum_sizing,
            "momentum_sizing_window": defaults.momentum_sizing_window,
            "momentum_sizing_floor": defaults.momentum_sizing_floor,
            "track": "index",
            "execution": defaults.execution,
            "score": "ranksum",
            "voladj_skip_recent_month": defaults.voladj_skip_recent_month,
            "rebalance": defaults.rebalance,
            "rebalance_every": defaults.rebalance_every,
            "rebalance_offset": defaults.rebalance_offset,
            "sell_every_week": defaults.sell_every_week,
            "broad_reversal_tilt": 0.0,
            "broad_reversal_screen_pct": 0.0,
            "cost_model": "flat",
            "capital": defaults.capital,
            "slippage_bps": defaults.slippage_bps,
            # Custom-Index-only, read by the dashboard's inner-rotation controls.
            "inner_top_n": CATEGORY_DEFAULT_TOP_N,
            "inner_exit_rank": CATEGORY_DEFAULT_EXIT_RANK,
            # Custom-Index-only: how many ranked slots Gold/Silver and Cash/Gilt may each
            # occupy at once - 1 = ordinary single-instrument behaviour (see
            # compose.DEFAULT_ATOMIC_COPIES), configurable up to MAX_ATOMIC_COPIES.
            "commodity_copies": DEFAULT_ATOMIC_COPIES,
            "debt_copies": DEFAULT_ATOMIC_COPIES,
            "max_atomic_copies": MAX_ATOMIC_COPIES,
        },
    }


#: Inner trade-row fields surfaced to the UI, out of everything `engine._Sim.record` can put on
#: a `Result.trades` row (see engine.py's `record`/`exit_details`). Deliberately excludes
#: `value`/`entry_value`/`tax`: those are fractions of the INNER backtest's own 1.0-normalised
#: portfolio (top_n=inner_top_n stocks, e.g. 2), not of the outer ₹1L-invested portfolio the
#: rest of this payload's rupee figures (`analysis.CAPITAL`) are scaled to - showing them
#: multiplied by CAPITAL the way `analysis.payload()`'s own `trades`/`open_positions` do would
#: silently misrepresent them as real rupee amounts as if the whole outer portfolio were parked
#: in just this one category. `rank`/`price_return`/`position_return` are ratios/ordinals, so
#: they stay meaningful at any scale and are kept.
_INNER_TRADE_FIELDS = (
    "week",
    "action",
    "asset",
    "rank",
    "reason",
    "entry_week",
    "weeks_held",
    "price_return",
    "position_return",
)


def _inner_holdings_now(inner: Result) -> list[dict]:
    """What `inner`'s own rotation currently holds, as an `analysis._holdings_on`-shaped
    `[{"asset", "share"}, ...]` list - built from `Result.open_positions` (the engine's own
    authoritative "still open when the backtest ends" table), deliberately NOT
    `analysis._holdings_on(inner, inner.equity.index[-1])` the way the outer chart's Rotations
    hover reads current holdings: `Result.weights` is keyed to the week a trade was decided,
    but the loop that builds it (`engine._run_slots`/`_run_buffer`) only ever writes
    `weights[nxt]`'s *value* into `equity[nxt]`, never a `weights[nxt]` entry of its own for the
    very last processed week - so `weights.index[-1]` is always one week SHORT of
    `equity.index[-1]`. `_holdings_on` on the true last week silently finds nothing and returns
    `[]` for every category, every run - confirmed live against this task's own test fixture
    during verification (`weights` tail stopped at 2019-05-31, `equity`/`open_positions`'s own
    "as of" week was 2019-06-07). `open_positions` has no such off-by-one - it is written once,
    directly from the engine's final position state - so it is used here instead.
    """
    if not len(inner.open_positions):
        return []
    total = inner.open_positions["value"].sum() + inner.idle_value
    if not total:
        return []
    return [{"asset": r.asset, "share": r.value / total} for r in inner.open_positions.itertuples()]


def _inner_category_detail(universe_result: AllCategoriesResult, result: Result) -> dict[str, dict]:
    """Per-category inner (within-category stock) detail, keyed by category name - the data
    behind "which stocks did this category actually buy/sell/hold", threaded through from each
    category's own `InnerBacktestResult.result` (already computed in full by
    `build_all_categories_price_table`/`run_inner_category_backtest` - see categories/
    compose.py's module docstring; nothing here runs a new backtest).

    Bounded to categories that were ever a candidate OUTER-level trade: `result.trades["asset"]`
    union `result.open_positions["asset"]`. This is deliberately used instead of parsing
    `result.holdings` (whose column shape differs by portfolio rule - `slots` has one "slot N"
    column per slot, `buffer` has a single comma-joined "holdings" string column, see engine.py's
    two `_run_*` functions) - every category that is EVER held first has to be bought, which is
    always a trade row regardless of portfolio rule, so trades/open_positions is already a
    superset of anything holdings could add, without this function needing to know about both
    holdings shapes. Categories never selected into `req.universe`, or selected but never
    ranked into an actual trade, are excluded - avoids dumping full inner trade histories for
    ~66 categories when most of them were never held in a given run (see the task brief).

    Each entry: `trades` (that category's own raw inner trade rows - BUY/SELL/ADD/..., the same
    shape `rotations()` already builds the outer chart's hover detail from, not narrowed to
    closed positions the way the OUTER `payload()["trades"]` key is, since a user wants to see
    what was bought as well as what was fully sold) and `holdings_now` (see
    `_inner_holdings_now`).
    """
    names: set[str] = set()
    if len(result.trades):
        names |= set(result.trades["asset"].unique())
    if len(result.open_positions):
        names |= set(result.open_positions["asset"].unique())
    names &= set(universe_result.inner_results)
    if not names:
        return {}

    detail: dict[str, dict] = {}
    for name in sorted(names):
        inner = universe_result.inner_results[name].result
        trades = inner.trades.copy()
        for col in _INNER_TRADE_FIELDS:
            if col not in trades.columns:
                trades[col] = None
        rows = trades[list(_INNER_TRADE_FIELDS)].to_dict("records") if len(trades) else []
        detail[name] = analysis._clean({"trades": rows, "holdings_now": _inner_holdings_now(inner)})
    return detail


def _custom_index_backtest(req: BacktestRequest) -> dict:
    return _full(*_custom_index_parts(req))


def _custom_index_parts(req: BacktestRequest, report: Report = _no_report) -> Parts:
    report("loading")
    _refuse_monday_fill(req, "Custom Index")
    if not (
        db_read.has_category_data()
        or (DATA_DIR / "categories" / "category_membership.csv").exists()
    ):
        raise HTTPException(409, "No category data yet - run `mbt categories fetch` first.")
    if req.weights is not None and len(req.weights) != len(req.lookbacks):
        raise HTTPException(422, "Give one weight per lookback.")
    try:
        report("ranking")  # the ~60 per-category backtests behind a cold run
        universe_result = DATA.get_categories_universe(
            inner_top_n=req.inner_top_n,
            inner_exit_rank=req.inner_exit_rank,
            lookbacks=tuple(req.lookbacks),
            cost_pct=req.cost_pct,
            start=req.start,
            end=req.end or None,
            commodity_copies=req.commodity_copies,
            debt_copies=req.debt_copies,
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from None

    prices = universe_result.prices
    if req.benchmark not in prices:
        raise HTTPException(422, f"No price history for benchmark {req.benchmark!r}.")
    includes = {
        name: _CATEGORY_LABEL_INFO.get(label, ("core", "Custom"))[0]
        for name, label in universe_result.labels.items()
    }
    # req.universe (from the sidebar checkboxes) names each atomic instrument ONCE ("Gold"),
    # never its duplicate copy columns (the sidebar shows one checkbox, not up to ten - see
    # _custom_index_meta) - expand each selected base name to exactly as many copies as this
    # REQUEST asked for (req.commodity_copies/debt_copies - the table itself was already built
    # with that many, see get_categories_universe's cache key) so they're actually eligible to
    # rank, matching what selecting "Gold" is supposed to mean. A category name (not in
    # ATOMIC_INSTRUMENTS) passes through unchanged.
    # .get(..., DEFAULT_ATOMIC_COPIES) -- not every atomic label has a configurable copy count
    # (e.g. "international" has no multi-slot mechanism, see ATOMIC_INSTRUMENTS's docstring);
    # indexing with [] here would KeyError the moment a user selects Nasdaq 100/Hang Seng.
    _copies_by_label = {"commodity": req.commodity_copies, "debt": req.debt_copies}
    _atomic_labels = dict(ATOMIC_INSTRUMENTS)
    universe = [
        copy_name
        for name in req.universe
        for copy_name in (
            atomic_copy_names(
                name, _copies_by_label.get(_atomic_labels[name], DEFAULT_ATOMIC_COPIES)
            )
            if name in _atomic_labels
            else [name]
        )
    ]
    try:
        # No track/execution passed, like the stock path: a category has no ETF-vs-index track
        # concept of its own - each column already IS the traded thing (the inner rotation's own
        # equity curve) - so Config.needs_trade_prices stays False.
        config = Config(**{**_config_kwargs(req), "universe": tuple(universe)})
        ranked = [n for n in universe if includes.get(n) != "defensive"]
        if config.defensive == "ranked":
            ranked = list(universe)
        if len(ranked) < config.top_n:
            raise ValueError(
                f"Only {len(ranked)} categories selected for ranking - need at least "
                f"top N ({config.top_n})."
            )
        report("simulating")
        result, phases = _run_phases(
            req,
            config,
            lambda c: run_backtest(prices, includes, c, rank_cache=DATA.custom_index_rank_cache),
        )
        DATA.trim_cache()
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    groups = {
        name: _CATEGORY_LABEL_INFO.get(label, ("core", "Custom"))[1]
        for name, label in universe_result.labels.items()
    }
    report("analysing")
    core, lazy = analysis.payload_parts(
        result, prices, config, groups, references=DATA.references()
    )
    if universe_result.skipped:
        # Surfaced for transparency (e.g. so the UI/report can note "N categories excluded this
        # run and why") - never fatal on its own, matching every other module in categories/'s
        # degrade-gracefully philosophy.
        core["skipped_categories"] = sorted(universe_result.skipped)
    inner_detail = _inner_category_detail(universe_result, result)
    if inner_detail:
        core["inner_categories"] = inner_detail
    return core, _with_spread(lazy, result, phases)


def _membership_quality() -> dict:
    """Report years using the current constituent list in place of historical membership.
    Prefers the shared local database over the file, same pattern as everywhere else here."""
    from_db = db_read.constant_current_total_market_years_from_db_or_none()
    if from_db is not None:
        return {"constant_current_years": from_db}
    path = DATA_DIR / "categories" / broad.TOTAL_MARKET_MEMBERSHIP_FILENAME
    try:
        membership = pd.read_csv(path, usecols=["year", "source_tier"])
    except (OSError, ValueError):
        return {"constant_current_years": []}
    years = membership.loc[membership["source_tier"] == "constant_current", "year"]
    return {"constant_current_years": sorted(int(year) for year in years.unique())}


def _broad_meta() -> dict:
    """ "Broad Momentum" tab (TODO.md 3.9.13): no per-instrument sidebar picker the way the other
    three datasets have (there are 755 stocks + 113 categories + 4 atomics -- which of them are
    even eligible changes every quarter, so a fixed checkbox list doesn't make sense the way it
    does for a static universe.csv/companies.csv list) -- `instruments` is deliberately empty;
    the dashboard skips the per-instrument picker for this dataset.
    """
    if not (
        db_read.has_total_market_data()
        or (DATA_DIR / "categories" / broad.TOTAL_MARKET_MEMBERSHIP_FILENAME).exists()
    ):
        raise HTTPException(409, "No Total Market data yet - run `mbt categories fetch-universe`.")
    prices = DATA.get()
    defaults = Config()
    return {
        "instruments": [],
        "first_week": prices.index[0].strftime("%Y-%m-%d"),
        "last_week": prices.index[-1].strftime("%Y-%m-%d"),
        "cash": CASH,
        "benchmarks": [BENCHMARK],
        "membership_quality": _membership_quality(),
        "defaults": {
            "start": "2017-01-01",
            "benchmark": BENCHMARK,
            "lookbacks": list(defaults.lookbacks),
            "cost_pct": defaults.cost_pct,
            "portfolio": defaults.portfolio,
            "entry": defaults.entry,
            # Broad holds up to 16 stocks across up to 8 categories, so the ETF-tuned 35% cap
            # almost never binds. These bind on a concentrated week without holding cash back on
            # a normal one (4 fresh categories x 30% and 8 fresh stocks x 15% both exceed 100%).
            "max_position": broad.DEFAULT_MAX_POSITION,
            "max_category": broad.DEFAULT_MAX_CATEGORY,
            "max_stock_price": broad.DEFAULT_MAX_STOCK_PRICE,
            "cap_band": defaults.cap_band,
            "rebalance": defaults.rebalance,
            "rebalance_every": defaults.rebalance_every,
            "rebalance_offset": defaults.rebalance_offset,
            "sell_every_week": defaults.sell_every_week,
            "broad_reversal_tilt": 0.0,
            "broad_reversal_screen_pct": 0.0,
            "score": defaults.score,
            "voladj_skip_recent_month": defaults.voladj_skip_recent_month,
            # top_n/exit_rank/defensive/filter_lookback: NOT used for this dataset.
            # See run_broad_backtest's own
            # docstring for why `defensive`/`filter_lookback` genuinely don't apply here: CASH
            # never enters this dataset's external rank table). Included only so
            # the dashboard's generic field reads still receive defined defaults.
            # signal_delay/momentum_sizing*/cost_model/capital/slippage_bps ARE now used (TODO.md
            # 3.9.15 - see _broad_backtest/run_broad_backtest) and their controls are shown.
            "top_n": defaults.top_n,
            "exit_rank": defaults.exit_rank,
            "defensive": defaults.defensive,
            "filter_lookback": defaults.filter_lookback,
            "signal_delay": defaults.signal_delay,
            "momentum_sizing": defaults.momentum_sizing,
            "momentum_sizing_window": defaults.momentum_sizing_window,
            "momentum_sizing_floor": defaults.momentum_sizing_floor,
            "cost_model": defaults.cost_model,
            "capital": defaults.capital,
            "slippage_bps": defaults.slippage_bps,
            "broad_category_mode": "on",
            "broad_pool_top_n": broad.DEFAULT_POOL_TOP_N,
            "broad_pool_exit_rank": broad.DEFAULT_POOL_EXIT_RANK,
            "broad_coverage_floor": broad.DEFAULT_COVERAGE_FLOOR,
            "broad_category_top_n": broad.DEFAULT_CATEGORY_TOP_N,
            "broad_category_exit_rank": broad.DEFAULT_CATEGORY_EXIT_RANK,
            "broad_picks_per_category": broad.DEFAULT_PICKS_PER_CATEGORY,
            "broad_off_top_n": 10,
            "broad_off_exit_rank": 20,
            "broad_every_week": True,
            # A new Broad run uses each year's own 750 most-traded stocks (owner decision
            # 2026-10-10, BL-029 Phase 2 / BL-036 Phase 1): the survivor-only list inflates the
            # CAGR (BL-010 F1). The gate below is forced on for this universe. The request model
            # keeps "total_market", so a saved run (which carries its own value) re-runs unchanged.
            "broad_universe": "turnover_rank",
            # A new Broad run starts realistic (owner decision 2026-10-05, BL-010 §3.13.2): only
            # stocks that trade enough, and no fills on a circuit-locked day. Together they cut
            # the default run from 53% to 40% CAGR. The request model keeps False, so a saved
            # run (which carries its own values) re-runs unchanged.
            "broad_liquidity_filter": True,
            "broad_respect_circuits": True,
            "broad_liq_min_turnover_cr": 1.0,
            "broad_liq_floor_ratio": 0.25,
            "broad_liq_min_price": 20.0,
            "broad_liq_circuit": True,
            "broad_liq_circuit_run": 3,
            "broad_liq_max_circuit_days": None,
        },
    }


def _liquidity_preview_payload(
    cfg: liquidity_mod.LiquidityConfig, universe: str = "total_market"
) -> dict:
    try:
        cfg.validate()
        if universe == "all_liquid":
            members = liquidity_mod.market_members_by_year()
        elif universe == "turnover_rank":
            members = liquidity_mod.turnover_rank_members_by_year()
        else:
            members = broad.total_market_members_by_year(DATA_DIR / "categories")
    except (ValueError, broad.TotalMarketDataNotFoundError) as error:
        raise HTTPException(422, str(error)) from None
    # The run gates its newest weeks with the list for the last bar's calendar year. `max(members)`
    # is wrong for `turnover_rank` from late September, when the next year's part-year list exists.
    year = liquidity_mod.member_year_in_force(members, liquidity_mod.latest_bar_year())
    symbols = sorted(members[year])
    return liquidity_mod.preview(cfg, symbols)


_SCORES_MEMO = momentum_scores_mod.UniverseMemo()


def _momentum_scores_payload() -> dict:
    """ "Momentum Scores" page (TODO.md 3.9.16) - a live/current-state snapshot, not a backtest
    dataset, so it doesn't go through `/api/meta` + `/api/backtest` the way the four config+run
    tabs do; it's its own single GET. Reuses the same Total Market membership file Broad Momentum
    needs, so the same "not fetched yet" guard applies."""
    if not (
        db_read.has_total_market_data()
        or (DATA_DIR / "categories" / broad.TOTAL_MARKET_MEMBERSHIP_FILENAME).exists()
    ):
        raise HTTPException(409, "No Total Market data yet - run `mbt categories fetch-universe`.")
    try:
        universe = DATA.get_momentum_universe()
    except ValueError as error:
        raise HTTPException(422, str(error)) from None

    groups_file = CATEGORIES_CURATED_DIR / broad.STOCK_GROUPS_FILENAME
    key = groups_file.stat().st_mtime if groups_file.exists() else None

    def build() -> tuple:
        group_info = momentum_scores_mod.load_stock_group_info(CATEGORIES_CURATED_DIR)
        group_members = broad.load_stock_groups(CATEGORIES_CURATED_DIR)
        stock_snapshot = momentum_scores_mod.compute_stock_momentum_scores(universe, group_info)
        return (
            stock_snapshot,
            momentum_scores_mod.compute_sector_momentum_scores(stock_snapshot, group_members),
            momentum_scores_mod.compute_rotation(universe, group_members),
        )

    # Everything but the quality note is a function of the price frame and the group file, and
    # changes once a day: kept for the frame it came from, so a refresh or a second tab is cheap.
    stock_snapshot, sector_snapshot, rotation = _SCORES_MEMO.get(universe, key, build)
    return momentum_scores_mod.to_payload(
        stock_snapshot,
        sector_snapshot,
        missing_symbols=universe.missing_symbols,
        membership_quality=_membership_quality(),
        rotation=rotation,
    )


#: Live scores (BL-051 Phase 3): Fridays, during market hours (IST).
LIVE_SCORES_OPEN, LIVE_SCORES_CLOSE = time(9, 15), time(15, 30)
_LIVE_SCORES_CACHE: dict[tuple, dict] = {}
_LIVE_SCORES_LOCK = threading.Lock()
LIVE_SCORES_TTL_MINUTES = 5
# A live price outside this band of the last close is not used: the stored prices are adjusted only
# for confirmed corporate actions, so a 1:1 bonus or 1:2 split effective this week shows as ~0.5x
# (a +2% day on top makes 0.51). Real weekly moves of index stocks stay well inside it.
LIVE_SCORES_PRICE_BAND = (0.6, 1 / 0.6)


def live_scores_universe(
    universe: broad.StockUniverseFrame, quotes: dict[str, float], week: pd.Timestamp
) -> tuple[broad.StockUniverseFrame, dict]:
    """The scores' price frame with a provisional row for `week` (this Friday) from live prices
    (`quotes`: base symbol -> last traded price). In memory only, never stored: the 19:30 closes
    replace it by recomputation. Membership and the liquidity gate keep the last stored week's,
    since a day's turnover is not complete until the close. A price outside `LIVE_SCORES_PRICE_BAND`
    of the last close (an unadjusted split or bonus, a bad tick) keeps the last close and is
    reported, not used."""
    frame = universe.frame.copy()
    last = frame.index[-1]
    row = frame.loc[last].copy()
    raw = universe.raw_frame.copy() if universe.raw_frame is not None else None
    raw_row = raw.loc[last].copy() if raw is not None else None
    used, missing, suspect = 0, [], []
    for column, base in universe.column_to_base_symbol.items():
        if column in universe.stale_columns or pd.isna(row.get(column)):
            continue
        price = quotes.get(base)
        if price is None or not math.isfinite(price) or price <= 0:
            missing.append(base)
            continue
        if not LIVE_SCORES_PRICE_BAND[0] <= price / float(row[column]) <= LIVE_SCORES_PRICE_BAND[1]:
            suspect.append(base)
            continue
        row[column] = price
        if raw_row is not None:
            raw_row[column] = price
        used += 1

    def with_row(table: pd.DataFrame | None, value: pd.Series | None) -> pd.DataFrame | None:
        if table is None:
            return None
        table = table.copy()
        table.loc[week] = value if value is not None else table.loc[last]
        return table.sort_index()

    live = replace(
        universe,
        frame=with_row(frame, row),
        raw_frame=with_row(raw, raw_row) if raw is not None else None,
        weeks=sorted({*universe.weeks, week}),
        stock_membership=with_row(universe.stock_membership, None),
        liquidity_gate=with_row(universe.liquidity_gate, None),
    )
    return live, {"used": used, "missing": sorted(missing), "suspect": sorted(suspect)}


def _momentum_scores_live_payload(now: datetime | None = None) -> dict:
    """GET /api/momentum-scores/live (BL-051 Phase 3): every score and rank on live Fyers prices,
    Fridays in market hours. Provisional; cached for a few minutes."""
    from .weekly import week_ending_on_or_before

    now = (now or datetime.now(IST)).astimezone(IST)
    if now.weekday() != 4 or not LIVE_SCORES_OPEN <= now.time() <= LIVE_SCORES_CLOSE:
        raise HTTPException(409, "Live scores are available on Fridays from 09:15 to 15:30 IST.")
    week = pd.Timestamp(week_ending_on_or_before(now.date()))
    try:
        universe = DATA.get_momentum_universe()
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    last = pd.Timestamp(universe.frame.index[-1]).normalize()
    # `last == week` is normal here: a sync during the week stores the partial week under this
    # Friday's date, and `live_scores_universe` overwrites that row. Friday's real closes only
    # arrive after the live window ends.
    if last < week - pd.Timedelta(days=7):
        raise HTTPException(
            409, f"The stored prices end {last:%d %b}; refresh the stock data first."
        )
    slot = (week, now.hour, now.minute // LIVE_SCORES_TTL_MINUTES)
    with _LIVE_SCORES_LOCK:
        if slot in _LIVE_SCORES_CACHE:
            return _LIVE_SCORES_CACHE[slot]
    bases = sorted(set(universe.column_to_base_symbol.values()))
    try:
        quoted = fyers.quotes([f"NSE:{base}-EQ" for base in bases], fyers.resolve_credentials())
    except fyers.FyersCredentialsError as error:
        raise HTTPException(409, f"No valid Fyers login: {error}") from error
    except (RuntimeError, OSError) as error:
        raise HTTPException(502, f"Fyers quotes failed: {error}") from error
    quotes = {fyers.nse_symbol(symbol): price for symbol, price in quoted.items()}
    live, info = live_scores_universe(universe, quotes, week)
    group_info = momentum_scores_mod.load_stock_group_info(CATEGORIES_CURATED_DIR)
    group_members = broad.load_stock_groups(CATEGORIES_CURATED_DIR)
    stock_snapshot = momentum_scores_mod.compute_stock_momentum_scores(live, group_info)
    payload = momentum_scores_mod.to_payload(
        stock_snapshot,
        momentum_scores_mod.compute_sector_momentum_scores(stock_snapshot, group_members),
        missing_symbols=universe.missing_symbols,
        membership_quality=_membership_quality(),
        rotation=momentum_scores_mod.compute_rotation(live, group_members),
    )
    payload["live"] = {
        "provisional": True,
        "as_of": now.isoformat(timespec="seconds"),
        "week": journal_week_string(week),
        "priced": info["used"],
        "missing": info["missing"],
        "suspect": info["suspect"],
    }
    with _LIVE_SCORES_LOCK:
        _LIVE_SCORES_CACHE.clear()
        _LIVE_SCORES_CACHE[slot] = payload
    return payload


def _momentum_stock_payload(symbol: str) -> dict:
    """The stock drawer's own data (BL-049): price with its 40-week average, score history and
    rank history for one stock. Fetched when the drawer opens, so the page's own payload stays
    small."""
    try:
        universe = DATA.get_momentum_universe()
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    detail = momentum_scores_mod.stock_detail(universe, symbol)
    if detail is None:
        raise HTTPException(404, f"{symbol} is not scored this week.")
    return detail


def _momentum_stock_circuits_payload(symbol: str) -> dict:
    """The circuit locks one stock sat through in the last 52 weeks (BL-049 Phase 3). Its own
    endpoint, fetched after the drawer's history: it reads the daily bars, which the page's own
    payload and the history never touch."""
    try:
        universe = DATA.get_momentum_universe()
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    if momentum_scores_mod.live_column(universe, symbol) is None:
        raise HTTPException(404, f"{symbol} is not scored this week.")
    try:
        return circuit_exposure_mod.stock_circuit_locks(symbol, universe.frame.index[-1])
    except FileNotFoundError:
        raise HTTPException(503, "The research database has no daily stock bars yet.") from None


def _run_broad(
    req: BacktestRequest,
    ranking: broad.UniverseRanking,
    outer_prices: pd.DataFrame,
    *,
    top_sector_weight: float | None = None,
    tax: TaxRules | None = None,
    extension_exit: float | None = None,
    extension_action: Literal["sell", "trim"] = "sell",
) -> broad.BroadBacktestResult:
    """`top_sector_weight` (None = the request's `broad_top_sector_weight`), `tax` and the BL-233
    extension exit are for research scripts (BL-116, after-tax runs, BL-233); the API's own Broad
    requests leave them unset."""
    if top_sector_weight is None:
        top_sector_weight = req.broad_top_sector_weight
    if top_sector_weight != 1.0 and req.broad_category_mode != "on":
        # Here, not in `_broad_parts`: the weekly signal, orders and previews call this directly.
        raise HTTPException(422, "A top-sector weight needs the category layer on.")
    weights = tuple(req.weights) if req.weights else None
    stock_tilt_ranks = None
    if req.broad_reversal_tilt > 0:
        stock_tilt_ranks = DATA.get_broad_tilt_ranks(
            ranking, tuple(req.lookbacks), req.broad_reversal_tilt, req.broad_reversal_screen_pct
        )
    uc_locked = lc_locked = None
    if req.broad_respect_circuits:
        # An order fills on the first session after the signal Friday under a Monday-open run.
        uc_locked, lc_locked = circuit_exposure_mod.lock_masks(
            ranking.column_to_base_symbol,
            ranking.prices.index,
            session="first" if req.execution in ("mon_open", "mon_close") else "last",
        )
    return broad.run_broad_backtest(
        outer_prices=outer_prices,
        stocks_data_dir=DATA_DIR / "stocks",
        categories_data_dir=DATA_DIR / "categories",
        curated_dir=CATEGORIES_CURATED_DIR,
        category_mode=req.broad_category_mode,
        category_tags=req.broad_category_tags,
        start=req.start,
        end=req.end or None,
        lookbacks=tuple(req.lookbacks),
        weights=weights,
        score=req.score,
        voladj_skip_recent_month=req.voladj_skip_recent_month,
        voladj_lookbacks=req.voladj_lookbacks,
        voladj_skip=req.voladj_skip,
        pool_top_n=req.broad_pool_top_n,
        pool_exit_rank=req.broad_pool_exit_rank,
        coverage_floor=req.broad_coverage_floor,
        category_top_n=req.broad_category_top_n,
        category_exit_rank=req.broad_category_exit_rank,
        picks_per_category=req.broad_picks_per_category,
        off_top_n=req.broad_off_top_n,
        off_exit_rank=req.broad_off_exit_rank,
        cost_pct=req.cost_pct,
        signal_delay=req.signal_delay,
        execution=req.execution,
        portfolio=req.portfolio,
        rebalance=req.rebalance,
        rebalance_every=req.rebalance_every,
        rebalance_offset=req.rebalance_offset,
        sell_every_week=req.sell_every_week,
        benchmark=req.benchmark,
        max_position=req.max_position,
        max_category=req.max_category if req.broad_category_mode == "on" else None,
        max_stock_price=req.max_stock_price or None,
        cap_band=req.cap_band,
        entry=req.entry,
        momentum_sizing=req.momentum_sizing,
        momentum_sizing_window=req.momentum_sizing_window,
        momentum_sizing_floor=req.momentum_sizing_floor,
        cost_model=req.cost_model,
        capital=req.capital,
        slippage_bps=req.slippage_bps,
        ranking=ranking,
        min_ranked=1 if req.broad_every_week else 0,
        stock_tilt=req.broad_reversal_tilt,
        stock_tilt_screen_pct=req.broad_reversal_screen_pct,
        stock_tilt_ranks=stock_tilt_ranks,
        uc_locked=uc_locked,
        lc_locked=lc_locked,
        top_sector_weight=top_sector_weight,
        tax=tax,
        extension_exit=extension_exit,
        extension_action=extension_action,
    )


def _equity_summary(result: Result) -> dict:
    """The four figures two "same run, one setting changed" comparisons report."""
    equity = result.equity
    return {
        "cagr": float(metrics.cagr(equity)),
        "max_drawdown": float(metrics.max_drawdown(equity)[0]),
        "total_return": float(equity.iloc[-1] - 1),
        "trades": int(len(result.trades)),
    }


def _circuit_realism(
    req: BacktestRequest,
    ranking: broad.UniverseRanking,
    outcome: broad.BroadBacktestResult,
    outer_prices: pd.DataFrame,
) -> dict:
    """The same run with circuit locks ignored and with them respected, so the cost of locks is
    visible whichever way this run was set. Costs one extra engine pass (ranking is cached).
    `outer_prices` is what the run itself used: this can be asked for after the run, when newer
    data may have been loaded."""

    other = _run_broad(
        req.model_copy(update={"broad_respect_circuits": not req.broad_respect_circuits}),
        ranking,
        outer_prices,
    )
    this_run, alternative = _equity_summary(outcome.result), _equity_summary(other.result)
    ignoring, respecting = (
        (alternative, this_run)
        if req.broad_respect_circuits
        else (
            this_run,
            alternative,
        )
    )
    return {
        "this_run_respects_locks": req.broad_respect_circuits,
        "ignoring_locks": ignoring,
        "respecting_locks": respecting,
        "cagr_impact": respecting["cagr"] - ignoring["cagr"],
    }


def _extended_tags_companion(
    req: BacktestRequest,
    ranking: broad.UniverseRanking,
    outcome: broad.BroadBacktestResult,
    outer_prices: pd.DataFrame,
    *,
    split: tuple[Result, list[BacktestRequest]] | None = None,
) -> dict:
    """The same run with `broad_category_tags="extended"` (BL-036 Phase 1): the curated tags name
    only today's 755 index members, so a stock that later left the index can be ranked but never
    picked through a category. The extended tags (BSE's current classification, which covers many
    more NSE stocks) reduce that, but `stock_groups_wide.csv` leaves NSE-only and delisted names
    untagged, so most later-failed companies still cannot be bought and the figure still
    flatters. The gap is the closest figure to an expected return this engine can give. The tags
    do not touch the ranking, so the run's own `ranking` is reused: one extra engine pass. Never
    raises; a failure is reported in the payload instead.

    `split` is an All Fridays run's (blended result, sleeve requests): both figures are then the
    whole account's, every sleeve re-run with the extended tags and blended as the run itself is
    (`tranches.blend_reset`), one extra engine pass per sleeve."""
    if req.broad_category_mode != "on":
        return {"status": "not_applicable", "reason": "no category layer"}

    try:
        this_run = _equity_summary(split[0] if split else outcome.result)
        if req.broad_category_tags == "extended":
            return {
                "status": "this_run",
                "tags": "extended",
                "cagr": this_run["cagr"],
                "max_drawdown": this_run["max_drawdown"],
            }
        sleeves = split[1] if split else [req]
        others = [
            _run_broad(
                r.model_copy(update={"broad_category_tags": "extended"}), ranking, outer_prices
            ).result
            for r in sleeves
        ]
        extended = _equity_summary(tranches.blend_reset(others) if split else others[0])
        return {
            "status": "computed",
            "tags": "extended",
            **extended,
            "cagr_impact": extended["cagr"] - this_run["cagr"],
        }
    except Exception:  # noqa: BLE001 - a companion figure must never fail the run
        # The exception text can carry a filesystem path and is shown in a hover, so the payload
        # gets a fixed sentence and the detail goes to the server log.
        logging.getLogger(__name__).exception("extended-tags companion failed")
        return {
            "status": "failed",
            "reason": "The extended tags could not be applied to this run (see the server log).",
        }


def _fill_companion(
    req: BacktestRequest,
    ranking: broad.UniverseRanking,
    outcome: broad.BroadBacktestResult,
    outer_prices: pd.DataFrame,
    *,
    split: tuple[Result, list[BacktestRequest]] | None = None,
) -> dict:
    """The same run filled the other way (BL-036 Phase 2, BL-010 E13): at the open of the first
    session after the signal Friday if this run fills at Friday's close, and the reverse. The
    cost of trading on Monday, beside every result. Needs signal delay 0 (the ranking is made on
    Friday, the order fills at the next open); with a delay there is no Monday fill to compare.
    The ranking does not depend on the fill, so the run's own `ranking` is reused: one extra
    engine pass per sleeve. Never raises; a failure is reported in the payload instead."""
    if req.execution not in ("fri_close", "mon_open"):
        return {
            "status": "not_applicable",
            "reason": "the Friday-close and Monday-open comparison is shown for those two fills",
        }
    if req.signal_delay != 0:
        return {
            "status": "not_applicable",
            "reason": "Monday-open fills need signal delay 0, so there is nothing to compare",
        }
    other_execution = "fri_close" if req.execution == "mon_open" else "mon_open"
    try:
        this_run = _equity_summary(split[0] if split else outcome.result)
        sleeves = split[1] if split else [req]
        others = [
            _run_broad(
                r.model_copy(update={"execution": other_execution}), ranking, outer_prices
            ).result
            for r in sleeves
        ]
        other = _equity_summary(tranches.blend_reset(others) if split else others[0])
        monday, friday = (this_run, other) if req.execution == "mon_open" else (other, this_run)
        return {
            "status": "computed",
            "this_execution": req.execution,
            "other_execution": other_execution,
            "friday_close": friday,
            "monday_open": monday,
            "cagr_change": monday["cagr"] - friday["cagr"],
            "max_drawdown_change": monday["max_drawdown"] - friday["max_drawdown"],
        }
    except Exception:  # noqa: BLE001 - a companion figure must never fail the run
        logging.getLogger(__name__).exception("fill companion failed")
        return {
            "status": "failed",
            "reason": "The other fill could not be run for this strategy (see the server log).",
        }


#: Universes that are only meaningful behind the tradability gate: the whole market (the gate is
#: what narrows it) and the point-in-time turnover rank (every search that used it gated).
GATED_BROAD_UNIVERSES = ("all_liquid", "turnover_rank")
#: Universes the live rebalance preview does not quote. The whole market is ~1,800 stocks; the
#: turnover rank is the top 750, the same size as the Total Market pool, so it is quoted. The F&O
#: universe (BL-226) is research only: it reads NSE's F&O list from the lake, which no live path
#: keeps current.
LIVE_REFUSED_BROAD_UNIVERSES = ("all_liquid", "fno")
_LIVE_REFUSED_WHY = {
    "all_liquid": "The whole-market universe is not quoted live (about 1,800 stocks)",
    "fno": "The F&O universe is research only (BL-226) and is not quoted live",
}

#: Exceptions a live preview reports instead of raising: a missing token, a Fyers error, a
#: network failure (urllib's URLError and timeouts are OSError), stale history or a missing quote.
LIVE_PREVIEW_ERRORS = (fyers.FyersCredentialsError, RuntimeError, ValueError, KeyError, OSError)


def _exchange_holiday(day: date) -> bool:
    """Whether NSE is closed on `day` (the catalog's `ref_holidays`). Unknown = open: a missing
    or locked catalog must not switch live prices off."""
    try:
        with read_catalog() as con:
            row = con.execute("SELECT count(*) FROM ref_holidays WHERE date = ?", [day]).fetchone()
        return bool(row and row[0])
    except Exception:  # noqa: BLE001 - a lookup failure means "assume open"
        return False


def _market_open(now: datetime) -> bool:
    """NSE's cash session is open at `now` (IST): a weekday, 09:15-15:30, not a holiday. Off
    hours, Fyers "live" quotes are the previous session's last prices."""
    now = now.astimezone(IST)
    return (
        now.weekday() < 5
        and time(9, 15) <= now.time() <= time(15, 30)
        and not _exchange_holiday(now.date())
    )


def _liquidity_config(req: BacktestRequest) -> liquidity_mod.LiquidityConfig | None:
    """The request's liquidity gate, or None when it's off (the original, ungated pool)."""
    if not (req.broad_liquidity_filter or req.broad_universe in GATED_BROAD_UNIVERSES):
        return None
    return liquidity_mod.LiquidityConfig(
        min_turnover_cr=req.broad_liq_min_turnover_cr,
        floor_ratio=req.broad_liq_floor_ratio,
        min_price=req.broad_liq_min_price,
        circuit=req.broad_liq_circuit,
        circuit_run=req.broad_liq_circuit_run,
        max_circuit_days=req.broad_liq_max_circuit_days,
    )


def _broad_ranking(req: BacktestRequest) -> broad.UniverseRanking:
    """Step 2 for this request's ranking-side settings (cached by `DATA.get_broad_ranking`)."""
    return DATA.get_broad_ranking(
        lookbacks=tuple(req.lookbacks),
        weights=tuple(req.weights) if req.weights else None,
        score=req.score,
        voladj_skip_recent_month=req.voladj_skip_recent_month,
        voladj_lookbacks=req.voladj_lookbacks,
        voladj_skip=req.voladj_skip,
        pool_top_n=req.broad_pool_top_n,
        pool_exit_rank=req.broad_pool_exit_rank,
        liquidity=_liquidity_config(req),
        universe_kind=req.broad_universe,
        series_breaks=req.broad_series_breaks,
    )


def _broad_backtest(req: BacktestRequest) -> dict:
    return _full(*_broad_parts(req))


def _broad_parts(
    req: BacktestRequest, report: Report = _no_report, *, companion: bool = True
) -> Parts:
    report("loading")
    on = req.broad_category_mode == "on"
    if on and req.broad_category_top_n > req.broad_category_exit_rank:
        raise HTTPException(422, "Category top N can't be greater than the category exit rank.")
    if not on and req.broad_off_top_n > req.broad_off_exit_rank:
        raise HTTPException(422, "Top N can't be greater than the exit rank.")
    if req.broad_pool_top_n > req.broad_pool_exit_rank:
        raise HTTPException(422, "Pool top N can't be greater than the pool exit rank.")
    if req.weights is not None and len(req.weights) != len(req.lookbacks):
        raise HTTPException(422, "Give one weight per lookback.")
    if not (
        db_read.has_total_market_data()
        or (DATA_DIR / "categories" / broad.TOTAL_MARKET_MEMBERSHIP_FILENAME).exists()
    ):
        raise HTTPException(409, "No Total Market data yet - run `mbt categories fetch-universe`.")

    try:
        report("ranking")  # ~20 s the first time for a set of ranking settings, then cached
        ranking = _broad_ranking(req)
        outer_prices = DATA.get()
        report("simulating")
        # One run per calendar phase for an "All Fridays" request; the ranking is shared.
        every = split_every(req)
        phase_reqs = (
            [
                req.model_copy(update={"rebalance_offset": offset, "capital": req.capital / every})
                for offset in range(every)
            ]
            if every > 1
            else [req]
        )
        outcomes = [_run_broad(r, ranking, outer_prices) for r in phase_reqs]
        DATA.trim_cache()
    except (ValueError, broad.TotalMarketDataNotFoundError) as error:
        raise HTTPException(422, str(error)) from None

    outcome = outcomes[0]
    phases = [o.result for o in outcomes] if every > 1 else None
    result = tranches.blend_reset(phases) if phases else outcome.result
    prices = outcome.ranking.prices
    prices = prices.assign(**{CASH: DATA.get().reindex(prices.index)[CASH]})
    groups = dict.fromkeys(prices.columns, "Stock")
    for name in broad.ATOMIC_NAMES:
        groups[name] = "Atomic"
    # In `core`, not a lazy section: the headline shows it without a second fetch. The weekly job
    # skips it (it stores no such figure, and runs every Broad favourite).
    companion_figure = (
        _extended_tags_companion(
            req,
            ranking,
            outcome,
            outer_prices,
            split=(result, phase_reqs) if phases else None,
        )
        if companion
        else {"status": "skipped", "reason": "weekly run"}
    )
    fill_figure = (
        _fill_companion(
            req,
            ranking,
            outcome,
            outer_prices,
            split=(result, phase_reqs) if phases else None,
        )
        if companion
        else {"status": "skipped", "reason": "weekly run"}
    )
    report("analysing")
    core, lazy = analysis.payload_parts(
        result,
        prices,
        result.config,
        groups,
        share_prices=True,
        references=DATA.references(),
    )
    # Always present (empty list for category_mode="off", where there is no category layer at
    # all) - a consistent response shape the frontend can rely on regardless of mode.
    group_members = (
        broad.load_stock_groups(
            CATEGORIES_CURATED_DIR, extended=req.broad_category_tags == "extended", dated=True
        )
        if on
        else {}
    )
    launches = broad.load_group_launches(CATEGORIES_CURATED_DIR) if on else {}
    core["held_categories"] = _merge_held_categories(
        [
            broad.current_holdings_detail(
                o,
                group_members,
                category_top_n=req.broad_category_top_n,
                picks_per_category=req.broad_picks_per_category,
            )
            for o in outcomes
        ],
        [r.rebalance_offset for r in phase_reqs] if phases else None,
    )
    core["missing_symbols"] = outcome.ranking.missing_symbols
    core["companion"] = companion_figure
    core["fill_companion"] = fill_figure
    base_trades = lazy["trades"]

    def trades() -> object:
        rows = base_trades()
        # Fill blank exit ranks and say WHY a holding was sold when it simply stopped being
        # ranked (liquidity gate, left the pool, lost its category). Display-only; never fails
        # the run.
        # A split run's rows are explained against the phase that made them (`friday`).
        for offset, phase in enumerate(outcomes):
            own = [r for r in rows if r.get("friday", offset) == offset] if phases else rows
            with contextlib.suppress(Exception):
                exit_reasons_mod.explain_exits(
                    own,
                    ranking=phase.ranking,
                    held_by_week=phase.held_by_week,
                    group_members=group_members,
                    signal_delay=req.signal_delay,
                    pool_exit_rank=req.broad_pool_exit_rank,
                    picks_per_category=req.broad_picks_per_category,
                    liquidity_cfg=_liquidity_config(req),
                    launches=launches,
                )
        return rows

    def circuit_exposure() -> object:
        # Display-only "worst LC/UC you'd have walked into" card; never allowed to fail the run.
        # Built when the card is opened, so it reads the daily bars (and the lock masks the
        # opposite-setting run needs) from the database as they are THEN: only the weekly prices
        # are held from the run. A Friday ingest in between can therefore move it slightly.
        try:
            exposure = circuit_exposure_mod.circuit_exposure(
                result, outcome.ranking.column_to_base_symbol
            )
        except Exception:  # noqa: BLE001
            return None
        if exposure is not None:
            # The comparison is optional: if its second run fails, keep the rest of the card.
            with contextlib.suppress(Exception):
                exposure["realism"] = _circuit_realism(req, ranking, outcome, outer_prices)
        return exposure

    if phases:
        # The circuit card walks one portfolio's holding periods and re-runs it with locks the
        # other way; a split run has K portfolios, so it has no such card. Nor is the engine asked
        # to decide its last week: `_with_spread` makes `latest` the split note
        # (`analysis.split_signal`), since the blend is no one portfolio the engine could trade.
        return core, _with_spread({**lazy, "trades": trades}, result, phases)

    def latest() -> object:
        # The engine's own decision for the run's last week, as the weekly signal uses: the
        # advisory `analysis.latest_signal` knows neither the price ceiling nor the circuit locks
        # Broad passes the engine, so it recommended buys the engine would refuse. One more engine
        # pass (the ranking is the run's own), made when the panel is opened.
        run = _broad_decide(req, ranking, outer_prices, result.ranks.index[-1])
        return _mark_price_skips(_broad_engine_signal(req, run), req, *run)

    return core, {
        **lazy,
        "trades": trades,
        "latest": latest,
        "circuit_exposure": circuit_exposure,
    }


def _merge_held_categories(details: list[list[dict]], offsets: list[int] | None) -> list[dict]:
    """Broad's held-categories panel for one run, or for a split run every phase's panel merged:
    one entry per category at its best position, "fresh" if any phase selected it freshly, and
    `fridays`, the phases holding it."""
    if offsets is None:
        return details[0]
    merged: dict[str, dict] = {}
    for offset, detail in zip(offsets, details, strict=True):
        for entry in detail:
            seen = merged.get(entry["category"])
            if seen is None:
                merged[entry["category"]] = {**entry, "fridays": [offset]}
                continue
            seen["fridays"].append(offset)
            if entry["position"] < seen["position"]:
                seen.update(position=entry["position"], picks=entry["picks"])
            if entry["status"] == "fresh":
                seen["status"] = "fresh"
    return sorted(merged.values(), key=lambda e: e["position"])


def sleeve_summary(dataset: str, config: dict) -> dict:
    """One sleeve of an all-Fridays favourite (BL-087), run for its saved-run record: what the
    dashboard's save would send (`kpis`, `dates`, `strategy`) plus the run's data and code
    versions. Raises `HTTPException` as the backtest does for a config it refuses."""
    body = {**config, "dataset": dataset}
    if not body.get("universe"):
        body["universe"] = ["_"]  # required by the model, never read for this dataset
    try:
        req = BacktestRequest.model_validate(body)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    builders = {
        "stock": _stock_parts,
        "broad": _broad_parts,
        "custom_index": _custom_index_parts,
    }
    core, _lazy = builders.get(dataset, _etf_parts)(req)
    kpis = core["kpis"]

    def number(key: str) -> float | None:
        value = kpis.get(key)
        return float(value) if isinstance(value, int | float) else None

    return {
        "kpis": {
            key: number(key)
            for key in (
                "cagr",
                "excess_cagr",
                "max_drawdown",
                "sharpe",
                "turnover_per_year",
                "avg_holdings",
            )
        },
        "dates": core["series"]["dates"],
        "strategy": core["series"]["strategy"],
        "versions": saved_identity.versions_from_input(
            input_version(), saved_identity.code_commit()
        ),
    }


#: The result panel's action for a stock the price ceiling kept out (`_mark_price_skips`).
PRICE_SKIP = "SKIP (above max price)"


def _mark_price_skips(
    signal: dict,
    req: BacktestRequest,
    outcome: broad.BroadBacktestResult,
    week: pd.Timestamp,
) -> dict:
    """Label the stocks the engine would have bought on `week` but for `max_stock_price`: in
    its top N, not held, priced above the ceiling, on a week the cadence buys. The engine skips
    them silently and the next-best name takes the slot, so without this a top-ranked stock just
    shows no action. Result panel only: the weekly signal, Telegram and the journal keep the
    engine's trades alone. As in the engine, the price is the one of the week the ranks come
    from (`signal_delay` weeks back), the raw traded close, and atomics are exempt."""
    if not req.max_stock_price:
        return signal
    on, _ = analysis.rebalance_weeks(week, req.rebalance, req.rebalance_every, req.rebalance_offset)
    ranking = outcome.ranking
    weeks = ranking.prices.index
    position = weeks.get_loc(week) - req.signal_delay
    if not on or position < 0:
        return signal
    raw = ranking.raw_prices if ranking.raw_prices is not None else ranking.prices
    priced = raw.loc[weeks[position]]
    over = broad.price_ceiling_mask(raw.loc[[weeks[position]]], req.max_stock_price)
    assert over is not None  # max_stock_price is set
    blocked = over.iloc[0]
    top_n = outcome.result.config.top_n
    for row in signal["rows"]:
        rank, name = row["rank"], row["asset"]
        if (
            not row["action"]
            and not row["held"]
            and rank is not None
            and rank <= top_n
            and bool(blocked.get(name, False))
        ):
            row["action"] = PRICE_SKIP
            row["reason"] = (
                f"₹{priced[name]:,.0f} a share is above Max price to buy "
                f"₹{req.max_stock_price:,.0f}; the next-best stock takes its slot."
            )
    return signal


def _outer_with_sentinel(
    week: pd.Timestamp, sentinel: pd.Timestamp, outer: pd.DataFrame | None = None
) -> pd.DataFrame:
    """The outer-market prices (CASH and the atomic assets) with `week` present and a flat
    `sentinel` week after it, to match a ranking from `rebalance.persisted_broad_ranking`.
    `outer` is the frame to start from (a finished run's own); by default, the stored data."""
    outer = (DATA.get() if outer is None else outer).copy()
    if week not in outer.index:
        available = outer.loc[outer.index <= week]
        if available.empty:
            raise ValueError("No persisted outer-market data for the preview week.")
        outer.loc[week] = available.iloc[-1]
    outer.loc[sentinel] = outer.loc[week]
    # Sorted: with a past `week` the frame has later rows, and a missing sentinel Friday is
    # appended after them.
    return outer.sort_index()


def _decision_request(req: BacktestRequest) -> BacktestRequest:
    """A live decision is made on Friday's data: which names to buy and sell does not depend on the
    fill price, and the flat sentinel week the decision runs add has no Monday to fill on (the
    engine would drop it, moving the decision a week back). So a Monday-open request decides as
    its Friday-close twin (BL-036 Phase 2)."""
    return (
        req if req.execution == "fri_close" else req.model_copy(update={"execution": "fri_close"})
    )


def _broad_sentinel_run(
    req: BacktestRequest, *, ahead: bool = False
) -> tuple[broad.BroadBacktestResult, pd.Timestamp]:
    """Run Broad on the stored data PLUS one flat sentinel week after the newest stored week, so
    the engine - which never trades its newest week - decides the newest real one with every
    rule it has: rebalance cadence and phase, sell_every_week, signal delay, the price ceiling,
    the 52-week-low guard, circuit locks. Returns the outcome and that decision week.

    `ahead` (BL-051, the order-day orders): decide the week AFTER the newest stored one, on a flat
    copy of the newest week's prices. With a signal delay of 1 its ranks are the stored week's
    real ones, so which names are bought and sold is exact before that Friday's data exists;
    what reads that week's own prices (cap trims, the price ceiling, circuit locks, the 52-week
    low) sees the stand-in. Meaningless with no delay: the caller must check."""
    ranking = _broad_ranking(req)
    if ahead:
        ranking = rebalance.persisted_broad_ranking(ranking)
    return _broad_decide(req, ranking, DATA.get(), ranking.prices.index[-1])


def _broad_decide(
    req: BacktestRequest,
    ranking: broad.UniverseRanking,
    outer_prices: pd.DataFrame,
    week: pd.Timestamp,
) -> tuple[broad.BroadBacktestResult, pd.Timestamp]:
    """Run Broad through `week` plus a flat sentinel week after it, so the engine decides `week`
    with every rule it has (see `_broad_sentinel_run`). Weeks after `week` are dropped first."""
    sentinel = week + pd.Timedelta(days=7)
    outcome = _run_broad(
        _decision_request(req).model_copy(update={"end": sentinel.strftime("%Y-%m-%d")}),
        rebalance.persisted_broad_ranking(ranking, through=week),
        _outer_with_sentinel(week, sentinel, outer_prices),
    )
    return outcome, week


def _broad_live_ranking(
    req: BacktestRequest, quotes: dict[str, float], today: date
) -> tuple[broad.UniverseRanking, dict[str, float], dict[str, str], pd.Timestamp]:
    """The stored ranking with this week's row replaced (or added) from live quotes, in memory
    only (`rebalance.live_broad_ranking`), plus the week it decides. Raises ValueError when the
    stored history is stale or a quote is missing; the caller falls back or reports it."""
    if req.broad_universe in LIVE_REFUSED_BROAD_UNIVERSES:
        raise ValueError(
            f"{_LIVE_REFUSED_WHY[req.broad_universe]}; it previews from the latest stored close."
        )
    ranking = _broad_ranking(req)
    config = Config(
        lookbacks=tuple(req.lookbacks),
        weights=tuple(req.weights) if req.weights else None,
        score=req.score,
        voladj_skip_recent_month=req.voladj_skip_recent_month,
        voladj_lookbacks=req.voladj_lookbacks,
        voladj_skip=req.voladj_skip,
    )
    live, ltp, symbols = rebalance.live_broad_ranking(
        ranking,
        quotes,
        today,
        config,
        pool_top_n=req.broad_pool_top_n,
        pool_exit_rank=req.broad_pool_exit_rank,
        liquidity=_liquidity_config(req),
        universe_kind=req.broad_universe,
        series_breaks=req.broad_series_breaks,
        data_dir=DATA_DIR,
    )
    return live, ltp, symbols, rebalance.signal_week(today)


def _broad_live_sentinel_run(
    req: BacktestRequest, quotes: dict[str, float], today: date
) -> tuple[broad.BroadBacktestResult, pd.Timestamp]:
    """`_broad_sentinel_run` on live prices: this week's row comes from `quotes` and is never
    stored. The engine decides this week with every rule it has, as on stored data."""
    ranking, _ltp, _symbols, week = _broad_live_ranking(req, quotes, today)
    sentinel = week + pd.Timedelta(days=7)
    outcome = _run_broad(
        _decision_request(req).model_copy(update={"end": sentinel.strftime("%Y-%m-%d")}),
        ranking,
        _outer_with_sentinel(week, sentinel),
    )
    return outcome, week


def _model_holdings_or_idle(result: Result, week: pd.Timestamp) -> dict[str, float]:
    """`rebalance.model_holdings`, except that a week the engine holds nothing (it writes no
    weights row for one) is all idle cash rather than an error."""
    if week in result.weights.index:
        return rebalance.model_holdings(result, week)
    return {IDLE: 1.0}


def _broad_engine_signal(
    req: BacktestRequest,
    run: tuple[broad.BroadBacktestResult, pd.Timestamp] | None = None,
    *,
    ahead: bool = False,
    with_slices: bool = False,
) -> dict:
    """This week's Broad signal as the engine itself would trade it (BL-010 Phase 6): same shape
    as `analysis.latest_signal` (`week`, `rows`, `explain`), plus `target_weights`, the model's
    portfolio after the week's trades. `analysis.latest_signal` is an advisory panel that does
    not know the cadence, `sell_every_week`, the price ceiling or the circuit locks, so on a
    4-weekly strategy it recommended trades the engine would not make on 3 weeks in 4.
    `run` is a sentinel run already made (the live preview's); by default, the stored data's
    (`ahead` as `_broad_sentinel_run`)."""
    outcome, week = run or _broad_sentinel_run(req, ahead=ahead)
    result = outcome.result
    ranking = outcome.ranking
    trades = result.trades
    acted = trades[trades["week"] == week] if len(trades) else trades
    actions: dict[str, tuple[str, str]] = {}
    for trade in acted.itertuples():
        if trade.asset not in (CASH, IDLE):
            actions[trade.asset] = (str(trade.action), str(trade.reason))

    # The engine records no weights row for a week it holds nothing, so "before" is the previous
    # week's row only if there is one.
    earlier = result.equity.index[result.equity.index < week]
    previous = earlier[-1] if len(earlier) else None
    held_before = (
        {n for n, w in result.weights.loc[previous].items() if n != IDLE and w > 1e-9}
        if previous is not None and previous in result.weights.index
        else set()
    )
    ranks, scores = result.ranks.loc[week], result.scores.loc[week]
    history = ranking.prices.loc[:week]
    returns = {
        k: history.iloc[-1] / history.iloc[-1 - k] - 1 for k in req.lookbacks if len(history) > k
    }
    rows = []
    for name in dict.fromkeys([*result.ranked_names, *actions]):
        action, reason = actions.get(name, ("HOLD" if name in held_before else "", ""))
        rows.append(
            {
                "asset": name,
                "rank": ranks.get(name),
                "score": scores.get(name),
                "returns": {str(k): r.get(name) for k, r in returns.items()},
                "held": name in held_before,
                "action": action,
                "reason": reason,
            }
        )
    rows.sort(key=lambda r: (pd.isna(r["rank"]), r["rank"] if pd.notna(r["rank"]) else 0))

    explain = analysis.cadence_explain(
        week, req.rebalance, req.rebalance_every, req.rebalance_offset, req.sell_every_week
    )
    if explain is None and req.rebalance == "weekly" and req.rebalance_every > 1:
        explain = (
            f"Rebalance week (every {req.rebalance_every} weeks, "
            f"phase {req.rebalance_offset + 1} of {req.rebalance_every})."
        )
    elif explain is None:
        explain = "Rebalance week."
    if req.signal_delay:
        explain += f" With a {req.signal_delay}-week signal delay, the ranks shown are that old."
    equity = result.equity.loc[:week]
    extra: dict = {}
    if with_slices:  # BL-236: what a rebalancing lot copies (never stored or journalled)
        extra = _equal_split_recipe(req, result, acted, ranks, week)
    return analysis._clean(
        {
            **extra,
            "week": week,
            "rows": rows,
            "explain": explain,
            # BL-051: what a group needs to weight this sleeve (value since the April reset).
            "sleeve_value": groups_mod.sleeve_value(
                [d.strftime("%Y-%m-%d") for d in equity.index], list(equity.values)
            ),
            # The model portfolio going into the week (the previous week's holdings after its
            # trades), what a group's "before" and Your orders' paper portfolio start from.
            "weights": (
                {
                    name: round(float(weight), 4)
                    for name, weight in result.weights.loc[previous].items()
                    if weight > 1e-9
                }
                if previous is not None and previous in result.weights.index
                else {IDLE: 1.0}
            ),
            "target_weights": {
                name: round(weight, 4)
                for name, weight in _model_holdings_or_idle(result, week).items()
            },
        }
    )


def _equal_split_recipe(
    req: BacktestRequest, result: Result, acted: pd.DataFrame, ranks: pd.Series, week: pd.Timestamp
) -> dict:
    """The week's equal split as the engine made it (BL-236): `slices` = each name it BUYs or ADDs
    to -> the value it put in (the top category's pick at its extra weight is already in it), best
    rank first; `keep` = the names its book holds after the week plus any name ranked inside the
    exit rank (a held name the model never bought, like one bought by hand, stays only inside
    it)."""
    bought = acted[acted["action"].isin(["BUY", "ADD"])] if len(acted) else acted
    slices = {
        str(t.asset): float(t.value)
        for t in sorted(
            bought.itertuples(), key=lambda t: (pd.isna(t.rank), 0.0 if pd.isna(t.rank) else t.rank)
        )
        if float(t.value) > 0
    }
    book = {n for n in _model_holdings_or_idle(result, week) if n not in (IDLE, CASH)}
    # what the engine sold this week is gone, whatever rank the stock still has
    sold = (
        {str(t.asset) for t in acted.itertuples() if str(t.action) == "SELL"}
        if len(acted)
        else set()
    )
    inside = {str(n) for n, r in ranks.items() if pd.notna(r) and r <= req.broad_category_exit_rank}
    return {
        "slices": slices,
        "keep": sorted((book | inside) - sold),
        "max_position": req.max_position,
        "cap_band": req.cap_band,
    }


def rebalance_preview(req: RebalanceRequest, *, now: datetime | None = None) -> dict:
    """Always-available, read-only target versus user holdings.

    Market hours prefer a temporary Fyers LTP row. At every other time (and when
    live credentials or quotes are unavailable), the latest persisted strategy week
    and trade closes are used without pretending those prices are live.

    With `req.group` the target is a favourite group's: every sleeve's model target, weighted
    by the sleeve's value since the last April reset (`groups.combine`'s rule).
    """
    now = (now or datetime.now(IST)).astimezone(IST)
    if req.group:
        return _rebalance_group_preview(req, now)
    model = _rebalance_model(req, now)
    return _rebalance_response(req, now, model, model["target"])


def _rebalance_model(req: RebalanceRequest, now: datetime) -> dict:
    """One strategy's model target and the prices to trade it at: `target` (name -> fraction),
    `ltp`, `symbols`, `week`, `live`, `live_unavailable` (why market hours still used stored
    closes), `schedule`, `first_allocation`, `model_req` (the request the model ran with) and
    `sleeve_value` (its value since the last April reset)."""
    if req.dataset not in ("stock", "broad"):
        raise HTTPException(422, "Rebalance preview supports Stock and Broad Momentum.")
    if req.weights is not None and len(req.weights) != len(req.lookbacks):
        raise HTTPException(422, "Give one weight per lookback.")
    if any(value < 0 or value > 100 for value in req.holdings_pct.values()):
        raise HTTPException(422, "Holding weights must be percentages between 0 and 100.")
    if sum(req.holdings_pct.values()) > 100.0001:
        raise HTTPException(422, "Current holding percentages total more than 100%.")

    first_allocation = not any(
        name != IDLE and weight > 1e-6 for name, weight in req.holdings_pct.items()
    )

    def model_request(week: pd.Timestamp, settlement_week: pd.Timestamp):
        updates: dict[str, object] = {"end": settlement_week.strftime("%Y-%m-%d")}
        if first_allocation:
            # A first allocation has no history to inherit: replay only the signal week so the
            # target is the current top-N split equally, not weights drifted by past buys.
            # Trade immediately, whatever the cadence phase.
            updates.update(
                start=week.strftime("%Y-%m-%d"),
                rebalance="weekly",
                rebalance_every=1,
                rebalance_offset=0,
            )
        schedule = None
        if req.strategy_start_date is not None:
            schedule = rebalance.operational_rebalance_schedule(
                week.date(),
                strategy_start=req.strategy_start_date,
                rebalance_kind=req.rebalance,
                every=req.rebalance_every,
            )
            offset = schedule["effective_rebalance_offset"]
            if not first_allocation and req.rebalance == "weekly" and isinstance(offset, int):
                updates["rebalance_offset"] = offset
        return req.model_copy(update=updates), schedule

    live = _market_open(now)
    # Why a preview taken in market hours still used stored closes. Shown on the page, so a
    # fallback is never mistaken for live prices.
    live_unavailable: str | None = None
    creds = None
    if live:
        load_repo_env()
        try:
            # Fyers when its token is valid, else Angel One (BL-079 Phase 4).
            creds = angelone.resolve_prices(prefer_dashboard=req.auth_source == "dashboard")
        except fyers.FyersCredentialsError as error:
            live, live_unavailable = False, f"No usable Fyers token: {error}"

    try:
        if req.dataset == "stock":
            stock = DATA.get_stock()
            unknown = (
                set(req.holdings_pct) - set(stock.companies) - set(stock.extra_instruments) - {IDLE}
            )
            if unknown:
                raise ValueError(f"Unknown holding identifiers: {', '.join(sorted(unknown))}.")
            if live:
                try:
                    quotes = rebalance.quote_stock_universe(
                        stock, req.universe, req.holdings_pct, now.date(), creds
                    )
                    prices, membership, ltp, symbols = rebalance.live_stock_prices(
                        stock, req.universe, req.holdings_pct, quotes, now.date()
                    )
                    week = rebalance.signal_week(now.date())
                except LIVE_PREVIEW_ERRORS as error:
                    live, live_unavailable = False, str(error) or type(error).__name__
            if not live:
                week = stock.prices.index[-1]
                prices = stock.prices.copy()
                membership = stock.membership.copy()
                ltp, symbols = rebalance.persisted_stock_prices(
                    stock, req.universe, req.holdings_pct, week.date()
                )
            settlement_week = week + pd.Timedelta(days=7)
            prices.loc[settlement_week] = prices.loc[week]
            membership.loc[settlement_week] = membership.loc[week]
            model_req, schedule = model_request(week, settlement_week)
            config = Config(**_config_kwargs(model_req))
            outcome = rebalance.stock_target(stock, prices, membership, config)
            target = rebalance.model_holdings(outcome, week)
        else:
            if (
                req.broad_category_mode == "on"
                and req.broad_category_top_n > req.broad_category_exit_rank
            ):
                raise ValueError("Category top N can't exceed category exit rank.")
            ranking = _broad_ranking(req)
            symbol_map = rebalance.broad_quote_symbols(ranking)
            unknown = set(req.holdings_pct) - set(symbol_map) - {IDLE}
            if unknown:
                raise ValueError(f"Unknown or inactive holdings: {', '.join(sorted(unknown))}.")
            # The whole market is not quoted by design: the last close is its normal preview,
            # not a fallback, so it carries no warning.
            if req.broad_universe in LIVE_REFUSED_BROAD_UNIVERSES:
                live, live_unavailable = False, None
            if live:
                try:
                    quotes = fyers.quotes(sorted(set(symbol_map.values())), creds)
                    preview_ranking, ltp, symbols, week = _broad_live_ranking(
                        req, quotes, now.date()
                    )
                except LIVE_PREVIEW_ERRORS as error:
                    live, live_unavailable = False, str(error) or type(error).__name__
            if not live:
                week = ranking.prices.index[-1]
                preview_ranking = rebalance.persisted_broad_ranking(ranking)
                ltp, symbols = rebalance.persisted_broad_prices(ranking, week.date())
            settlement_week = week + pd.Timedelta(days=7)
            model_req, schedule = model_request(week, settlement_week)
            outer = _outer_with_sentinel(week, settlement_week)
            outcome = _run_broad(_decision_request(model_req), preview_ranking, outer).result
            target = rebalance.model_holdings(outcome, week)
    except (ValueError, KeyError, broad.TotalMarketDataNotFoundError) as error:
        raise HTTPException(422, str(error)) from None
    except FileNotFoundError as error:
        raise HTTPException(409, str(error)) from None
    return {
        "target": target,
        "ltp": ltp,
        "symbols": symbols,
        "week": week,
        "live": live,
        "live_unavailable": live_unavailable,
        # which source priced it (Fyers, or the Angel One backup when there is no Fyers token)
        "price_label": fyers.price_label(creds),
        "schedule": schedule,
        "first_allocation": first_allocation,
        "model_req": model_req,
        "sleeve_value": groups_mod.sleeve_value(
            [d.strftime("%Y-%m-%d") for d in outcome.equity.index], outcome.equity.tolist()
        ),
    }


def _rebalance_response(
    req: RebalanceRequest,
    now: datetime,
    model: dict,
    target: dict[str, float],
    *,
    extra: dict | None = None,
) -> dict:
    """The preview for `target` against the supplied holdings, at `model`'s prices."""
    week, live = model["week"], model["live"]
    first_allocation, schedule = model["first_allocation"], model["schedule"]
    current = dict(req.holdings_pct)
    current[IDLE] = current.get(IDLE, 0.0) + max(0.0, 100 - sum(current.values()))
    try:
        rows = rebalance.build_plan(
            current,
            target,
            model["ltp"],
            model["symbols"],
            req.portfolio_value,
            allow_missing_prices=not live,
        )
    except (ValueError, KeyError) as error:
        raise HTTPException(422, str(error)) from None
    price_mode = "live" if live else "last_close"
    start = this_week.paper_start()

    return {
        **(extra or {}),
        "paper_start": start,
        "first_week": start == week.strftime("%Y-%m-%d"),
        "dataset": req.dataset,
        "as_of": now.isoformat(timespec="seconds") if live else week.strftime("%Y-%m-%d"),
        "signal_week": week.strftime("%Y-%m-%d"),
        "price_mode": price_mode,
        "price_source": (
            f"{model.get('price_label') or 'Fyers'} last traded price"
            if live
            else "Latest database close"
        ),
        "live_unavailable": model.get("live_unavailable"),
        "portfolio_value": req.portfolio_value,
        "first_allocation": first_allocation,
        "rebalance_schedule": schedule,
        "current_pct": current,
        "target_pct": {name: round(weight * 100, 4) for name, weight in target.items()},
        "rows": rows,
        "note": (
            (
                "No invested holdings were supplied, so this is a first allocation. "
                if first_allocation
                else ""
            )
            + "Model target uses the strategy's simulated historical holdings. "
            "Your supplied weights determine the difference. "
            + (
                f"Live {model.get('price_label') or 'Fyers'} prices were used. "
                if live
                else "This is an as-of preview using persisted closes, not live prices. "
            )
            + "Quantities are indicative whole shares; "
            "fees, taxes and live order-book liquidity are not included. No orders were placed."
        ),
    }


def _rebalance_group_preview(req: RebalanceRequest, now: datetime) -> dict:
    """The Rebalance preview of a favourite group as one account (BL-087): every sleeve's model
    target, mixed by the sleeve's value since the last April reset, against the supplied holdings.
    Sleeves keep their own calendar (`rebalance_offset`), so no strategy start date is used: the
    phase a person would have trading it from a start date is what All Fridays removes."""
    try:
        with read_catalog() as con:
            found = next((g for g in runs_store.list_groups(con) if g["id"] == req.group), None)
    except (FileNotFoundError, duckdb.CatalogException):
        found = None
    if found is None:
        raise HTTPException(404, "favourite group not found")
    shared = {
        "holdings_pct": req.holdings_pct,
        "portfolio_value": req.portfolio_value,
        "auth_source": req.auth_source,
    }
    models = []
    for member in found["members"]:
        member_req = RebalanceRequest.model_validate(
            {"universe": ["_"], **member["config"], "dataset": req.dataset, **shared}
        )
        models.append((member, member_req, _rebalance_model(member_req, now)))
    if not models:
        raise HTTPException(422, "This group has no sleeves.")
    # The sleeves share a market: take prices and the signal week from the first, and every
    # price any sleeve needed.
    first = models[0][2]
    model = {
        **first,
        "live": all(m["live"] for _, _, m in models),
        "live_unavailable": next(
            (m.get("live_unavailable") for _, _, m in models if m.get("live_unavailable")), None
        ),
        "ltp": {k: v for _, _, m in models for k, v in m["ltp"].items()},
        "symbols": {k: v for _, _, m in models for k, v in m["symbols"].items()},
        "schedule": None,
    }
    values = [float(m["sleeve_value"] or 1.0) for _, _, m in models]
    target = groups_mod.mix_targets(
        [(value, m["target"]) for value, (_, _, m) in zip(values, models, strict=True)]
    )
    total = sum(values)
    sleeves = []
    start = this_week.paper_start()
    for value, (member, member_req, m) in zip(values, models, strict=True):
        info = _rebalance_info(m["model_req"], m["week"])
        week_label = m["week"].strftime("%Y-%m-%d")
        # From the paper start a sleeve is numbered from it (display only), as on This week. A
        # first allocation previews every sleeve as weekly, so its own saved cadence numbers it.
        name = (
            this_week.sleeve_label(
                member["name"], week_label, start, _rebalance_info(member_req, m["week"])
            )
            if start and week_label >= start
            else None
        )
        sleeves.append(
            {
                "id": member["id"],
                "name": name or member["name"],
                "value": round(value, 4),
                "share": round(value / total, 4),
                "target_pct": {n: round(w * 100, 4) for n, w in m["target"].items()},
                **info,
            }
        )
    if start:
        this_week.sort_sleeves(sleeves)
    return _rebalance_response(
        req,
        now,
        model,
        target,
        extra={"group": {"id": found["id"], "name": found["name"], "sleeves": sleeves}},
    )


def _no_active_signal_notification(
    run: str, outcomes: list[dict], active: dict | None
) -> Notification:
    """A4: the active favourite produced no signal — tell someone, instead of the old silent
    "Telegram was not sent" that only a human reading the log would ever catch."""
    if active is None:
        return Notification(
            "momentum-weekly",
            "warn",
            f"Momentum {run}: no active favourite selected",
            "No saved favourite is marked active, so there is nothing to send to Telegram. "
            "Mark one active in the dashboard's Saved strategies list.",
            type="momentum.problem",
        )
    reasons = "\n".join(
        f"• {outcome['name']}: {outcome['blocked']}" for outcome in outcomes if outcome["blocked"]
    )
    return Notification(
        "momentum-weekly",
        "warn",
        f"Momentum {run}: active favourite could not produce a signal",
        f"'{active['name']}' is the active favourite but is blocked this week.\n\n"
        + (reasons or "No reason was recorded.")
        + "\n\nNo trade signal was sent to Telegram.",
        type="momentum.problem",
    )


def _journal_entries(
    run: str,
    outcomes: list[dict],
    favorites_by_id: dict[str, dict],
    now: datetime,
    target_week: pd.Timestamp | None,
) -> tuple[list, list[str]]:
    """BL-024: one forward-journal entry per signal this run produced, plus the benchmark level
    on a final run. Returns (entries, notes). Everything is read here, before the journal's
    write connection opens: DuckDB refuses a read-only connection in the same process while a
    read-write one is open."""
    from . import forward_journal as journal

    notes: list[str] = []
    # A preview is the signal traded at Friday's close; one taken on any other day is a
    # dashboard what-if, not a record of what would have been traded.
    if run == "preview" and now.weekday() != 4:
        return [], [f"preview on a {now:%A}: not journalled (only Friday previews are)"]
    commit = journal.code_commit()
    closes = journal.file_fingerprint(DATA_DIR / "weekly_closes.csv")
    stock_prices: str | None = None
    broad_snapshot: tuple[dict | None] | None = None
    entries = []
    for outcome in outcomes:
        result = outcome["result"]
        # A group is journalled through its members, one entry each (BL-051). A live-price
        # Broad preview is not journalled (`_broad_live_previews`).
        if (
            result is None
            or result.signal is None
            or outcome.get("group")
            or outcome.get("journal") is False
        ):
            continue
        signal = result.signal
        favorite = favorites_by_id.get(outcome["id"])
        settings = favorite["config"] if favorite else signal.get("config", {})
        if outcome["dataset"] == "etf":
            fingerprint = f"weekly_closes:{closes}"
        elif outcome["dataset"] == "broad":
            # Broad ranks the lake's stocks, not the Nifty-50 weekly frame.
            broad_snapshot = broad_snapshot or (search.data_snapshot(),)
            universe = settings.get("broad_universe", "total_market")
            fingerprint = f"weekly_closes:{closes};" + journal.broad_fingerprint(
                broad_snapshot[0], universe
            )
        else:
            stock_prices = stock_prices or journal.frame_fingerprint(DATA.get_stock().prices)
            fingerprint = f"weekly_closes:{closes};stock_prices:{stock_prices}"
        entries.append(
            journal.Entry(
                week=journal.week_string(signal["week"]),
                run_kind=run,
                source="favourite",
                config_id=outcome["id"] or "default-live",
                config_name=outcome["name"],
                dataset=outcome["dataset"],
                settings=settings,
                holdings_before=signal.get("weights", {}),
                signal=journal.compact_signal(signal),
                data_fingerprint=fingerprint,
                code_commit=commit,
            )
        )
    if run == "final" and target_week is not None:
        # The benchmark is a level to measure returns from, not a portfolio: recorded only once
        # its data reaches this week (the 19:30 stock-ingest run, not the 16:45 one).
        level = reference_benchmarks.load_references().get(NIFTY200_MOMENTUM30_TRI)
        level = level.dropna().loc[:target_week] if level is not None else None
        if level is None or level.empty or level.index[-1] <= target_week - pd.Timedelta(days=7):
            notes.append(f"{NIFTY200_MOMENTUM30_TRI}: no level for this week yet")
        else:
            entries.append(
                journal.Entry(
                    week=journal.week_string(target_week),
                    run_kind=run,
                    source="benchmark",
                    config_id=NIFTY200_MOMENTUM30_TRI,
                    config_name=NIFTY200_MOMENTUM30_TRI,
                    dataset="benchmark",
                    settings={"benchmark": NIFTY200_MOMENTUM30_TRI},
                    holdings_before={NIFTY200_MOMENTUM30_TRI: 1.0},
                    signal={
                        "level": float(level.iloc[-1]),
                        "level_week": journal.week_string(level.index[-1]),
                    },
                    data_fingerprint=f"level:{float(level.iloc[-1])!r}",
                    code_commit=commit,
                )
            )
    return entries, notes


def _journal_weekly(
    run: str,
    outcomes: list[dict],
    favorites_by_id: dict[str, dict],
    now: datetime,
    target_week: pd.Timestamp | None,
) -> dict:
    """Record this run's signals in the forward journal. Never raises: a journal failure must not
    cost the week's signal, and it is reported (see `_journal_line`), never swallowed."""
    from . import forward_journal as journal

    try:
        entries, notes = _journal_entries(run, outcomes, favorites_by_id, now, target_week)
        recorded = []
        with open_catalog() as con:
            for entry in entries:
                if journal.record(con, entry) is not None:
                    recorded.append(entry.config_name)
            chain = journal.head(con)
    except Exception as error:  # reported to Telegram by the caller
        return {
            "recorded": [],
            "head": None,
            "notes": [],
            "error": f"{type(error).__name__}: {error}",
        }
    return {
        "recorded": recorded,
        "head": {"entries": chain[0], "hash": chain[1]} if chain else None,
        "notes": notes,
        "error": None,
    }


def _journal_entry_view(row: dict, start: str | None = None) -> dict:
    """One journal row for the dashboard: the stored text parsed, and the signal cut down to its
    actions (a Broad signal ranks hundreds of names; the page needs the ones it acts on). From the
    paper start `start` a sleeve is numbered from it, and on that Friday nothing is held going in
    and every name held after is a buy; the stored entry is not touched."""
    signal = json.loads(row["signal"])
    week = str(row["week"])[:10]
    view = {
        **{key: row[key] for key in row if key not in ("signal", "holdings_before", "settings")},
        "holdings_before": json.loads(row["holdings_before"]),
        "actions": [
            {
                "asset": r.get("asset"),
                "action": r.get("action"),
                "rank": r.get("rank"),
                # BL-136: why a gate did not buy the name, and the premium that decided.
                **{k: r[k] for k in ("reason", "premium", "premium_limit") if k in r},
            }
            for r in signal.get("rows", [])
            if r.get("action")
        ],
        "level": signal.get("level"),
        "first_week": False,
    }
    if start and week >= start and row.get("source") != "benchmark":
        label = this_week.sleeve_label(
            str(row["config_name"]), week, start, signal.get("rebalance")
        )
        if label:
            view["config_name"] = label
        if week == start:
            view["holdings_before"] = {}
            view["actions"] = this_week.first_week_actions(signal)
            view["first_week"] = True
    return view


def _journal_view(week: str | None) -> dict:
    """GET /api/journal: the weeks recorded, one week's entries, and that week's check."""
    from . import forward_journal as journal
    from .weekly import week_ending_on_or_before

    try:
        with open_catalog(read_only=True) as con:
            if not db_read._has_table(con, journal.TABLE):
                return {"available": False, "weeks": [], "week": None, "entries": [], "check": None}
            weeks = [
                {"week": w, "entries": n}
                for w, n in con.execute(
                    f"SELECT strftime(week, '%Y-%m-%d'), count(*) FROM {journal.TABLE} "
                    "GROUP BY 1 ORDER BY 1 DESC"
                ).fetchall()
            ]
            selected = journal.week_string(
                week
                or (
                    weeks[0]["week"]
                    if weeks
                    else week_ending_on_or_before(datetime.now(IST).date())
                )
            )
            favourites = runs_store.list_favorites(con)
            start = this_week.paper_start()
            entries = [_journal_entry_view(row, start) for row in journal.entries(con, selected)]
            check = journal.check(con, selected, favourites, (NIFTY200_MOMENTUM30_TRI,))
    except FileNotFoundError:
        return {"available": False, "weeks": [], "week": None, "entries": [], "check": None}
    # The check lists favourites by their saved names: show a sleeve under the number the entry
    # list gives it (numbered from the paper start).
    shown = {e["config_id"]: e["config_name"] for e in entries}
    for item in (check or {}).get("items", []):
        item["name"] = shown.get(item["config_id"], item["name"])
    return {
        "available": True,
        "weeks": weeks,
        "week": selected,
        "paper_start": start,
        "first_week": start == selected,
        "entries": entries,
        "check": check,
    }


def _with_since_start(cards: list[dict]) -> list[dict]:
    """Each card's `since_start` (return and worst fall of the favourite's lots put in as yours
    were, `since_start.py`), from the file the Friday rules job stores; None where there is none."""
    from . import since_start

    stored = since_start.load(this_week.state_dir())
    items = (stored or {}).get("items", {})
    for card in cards:
        card["since_start"] = items.get(card["id"])
    return cards


def _week_view(week: str | None) -> dict:
    """GET /api/week (BL-051): every favourite's signal for one week, from the journal, and the
    headline's message. Defaults to the latest Friday on or before today."""
    from . import forward_journal as journal
    from .weekly import week_ending_on_or_before

    target = journal.week_string(week_ending_on_or_before(datetime.now(IST).date()))
    selected = journal.week_string(week) if week else target
    previous = journal.week_string(pd.Timestamp(selected) - pd.Timedelta(weeks=1))
    start = this_week.paper_start()
    try:
        with read_catalog() as con:
            favourites = runs_store.list_favorites(con, include_groups=True)
            groups = runs_store.list_groups(con)
            if db_read._has_table(con, journal.TABLE):
                rows = journal.entries(con, selected)
                prior = journal.entries(con, previous)
                weeks = [
                    w
                    for (w,) in con.execute(
                        f"SELECT DISTINCT strftime(week, '%Y-%m-%d') FROM {journal.TABLE} "
                        "ORDER BY 1 DESC"
                    ).fetchall()
                ]
            else:
                rows, prior, weeks = [], [], []
    except (FileNotFoundError, duckdb.CatalogException):
        favourites, groups, rows, prior, weeks = [], [], [], [], []
    return {
        "week": selected,
        "target_week": target,
        "weeks": weeks,
        "paper_start": start,
        "first_week": start == selected,
        "favourites": _with_since_start(
            this_week.week_view(selected, rows, prior, favourites, groups, start_week=start)
        ),
        "message": this_week.message_for(this_week.load_messages(this_week.state_dir()), selected),
    }


def _run_live_rules_check() -> dict:
    """The live-money rules check as the Friday 21:30 job runs it, without sending, saved for
    the dashboard (BL-051)."""
    from . import live_rules
    from .weekly import week_ending_on_or_before

    report = live_rules.run_check(echo=lambda _m: None)
    severity, title, _ = live_rules.summary(report)
    # As `mbt live-rules check` does: numbers that stop short of this week are flagged stale.
    expected = str(week_ending_on_or_before(datetime.now(IST).date()))
    stale = expected if report.week is not None and report.week < expected else None
    if stale:
        severity, title = "error", "Live-rules check ran on stale data"
    live_rules.save_last(report, severity, title, this_week.state_dir(), stale=stale)
    return live_rules.load_last(this_week.state_dir()) or {}


# --- Your orders (BL-051 Phase 3) ---------------------------------------------------------------


def _premium_skips(week: pd.Timestamp, premiums: pd.DataFrame | None = None) -> dict[str, dict]:
    """The ETFs a NEW buy is refused for this week (BL-136 Phase 1b, owner 2026-11-06): each name
    whose latest premium to NAV, dated before `week`, is over its limit (5 % for Nasdaq 100 and
    Hang Seng, 2 % for the Indian ones; `live_config.toml`), with the premium, the limit and the
    day it is from. An entry gate only: a name already held is never sold or trimmed for it.
    `premiums` is `trade_prices.load_premiums()` unless a test passes one."""
    from . import weekly
    from .fetch import load_universe
    from .trade_prices import load_premiums

    settings = weekly.load_live_config()
    by_name = {i.name: i for i in load_universe()}
    latest = weekly.latest_premiums(load_premiums() if premiums is None else premiums, week)
    blocked = weekly.premium_blocked(latest, by_name, settings)
    return {
        name: {"premium": latest[name][0], "as_of": latest[name][1], "limit": limit}
        for name, limit in blocked.items()
    }


def _fresh_sleeve_target(req: BacktestRequest) -> dict[str, float]:
    """A sleeve's target for a lot that holds nothing yet (owner, 2026-11-05): what the model
    buys when it starts from cash this week, its current picks split equally, exactly as the
    Rebalance preview's first allocation does, never the weights a model running since `start`
    has drifted to (a name held for a year and down to 0.4 % is no buy for a fresh lot). Decided
    on the newest stored week; with a signal delay of 1 that is the week whose ranks fix the
    coming Friday's trades. The dict is ordered best rank first."""
    ranking = _broad_ranking(req)
    week = ranking.prices.index[-1]
    settlement = week + pd.Timedelta(days=7)
    fresh = req.model_copy(
        update={
            "start": week.strftime("%Y-%m-%d"),
            "end": settlement.strftime("%Y-%m-%d"),
            "rebalance": "weekly",
            "rebalance_every": 1,
            "rebalance_offset": 0,
        }
    )
    outcome = _run_broad(
        _decision_request(fresh),
        rebalance.persisted_broad_ranking(ranking),
        _outer_with_sentinel(week, settlement),
    ).result
    target = rebalance.model_holdings(outcome, week)
    # Best rank first: the order a new lot's leftover cash buys the names an equal split skipped.
    ranks = outcome.ranks.loc[week] if week in outcome.ranks.index else pd.Series(dtype=float)

    def rank_key(name: str) -> tuple[bool, float, str]:
        rank = ranks.get(name)
        return (pd.isna(rank), 0.0 if pd.isna(rank) else float(rank), name)

    return dict(sorted(target.items(), key=lambda kv: rank_key(kv[0])))


def _orders_signal(
    headline: dict, members: list[dict], target_week: pd.Timestamp
) -> tuple[dict | None, str, str | None, broad.UniverseRanking | None]:
    """The headline's combined signal for `target_week`, how it was decided, why not (when it
    could not be), and a ranking to price it with. "final": the stored data reaches the week;
    "exact": it ends the week before and every sleeve has a signal delay, so the decision is
    already fixed (`_broad_sentinel_run(ahead=True)`); otherwise none yet."""
    sleeves = members or [headline]
    signals, kinds, rankings = [], set(), []
    reqs: dict[str, BacktestRequest] = {}
    for sleeve in sleeves:
        config = sleeve["config"]
        if config.get("dataset") != "broad":
            return None, "unavailable", "Your orders cover Broad strategies for now.", None
        req = reqs[sleeve["id"]] = BacktestRequest.model_validate(config)
        if split_every(req) > 1:  # All Fridays: no one portfolio for the engine to decide
            return None, "unavailable", analysis.SPLIT_SIGNAL_NOTE, None
        ranking = _broad_ranking(req)
        if all(ranking is not seen for seen in rankings):
            rankings.append(ranking)
        if problem := _incomplete_data(ranking):
            return None, "unavailable", problem, None
        last = ranking.prices.index[-1].normalize()
        if last >= target_week.normalize():
            signal, kind = _broad_engine_signal(req, with_slices=True), "final"
        elif last == (target_week - pd.Timedelta(days=7)).normalize() and req.signal_delay >= 1:
            signal, kind = _broad_engine_signal(req, ahead=True, with_slices=True), "exact"
        elif req.signal_delay < 1:
            return (
                None,
                "unavailable",
                f"{sleeve['name']} decides on Friday's own close: its orders come after the "
                "19:30 data, or from the live estimate.",
                None,
            )
        else:
            return None, "unavailable", f"The stock data ends {last:%d %b}, too old.", None
        signal["rebalance"] = _rebalance_info(req, pd.Timestamp(signal["week"]))
        signals.append({"id": sleeve["id"], "name": sleeve["name"], "signal": signal})
        kinds.add(kind)
    week = journal_week_string(target_week)
    if members:
        combined = groups_mod.combine(headline, signals, week)
        # Each sleeve's own signal, for the per-lot orders (BL-142 Phase 3); never saved.
        combined["_sleeves"] = signals
        # Each sleeve's request, for a new lot's fresh target (`_fresh_sleeve_target`); never saved.
        combined["_sleeve_reqs"] = reqs
    else:
        only = signals[0]["signal"]
        combined = {
            "week": week,
            "label": headline["name"],
            "rows": only["rows"],
            "weights": only.get("weights", {}),
            "target_weights": only.get("target_weights", {}),
            "sleeves": [],
        }
    return combined, ("final" if kinds == {"final"} else "exact"), None, rankings


def _strategy_symbols(
    rankings: list[broad.UniverseRanking], as_of: date
) -> tuple[dict[str, float], dict[str, str]]:
    """Every name the strategy can hold, across its sleeves' rankings: its last stored price and
    its Fyers symbol ("NSE:SBIN-EQ"; an atomic asset's is its trade ETF). A name with no rank or
    no price this week stays in it (`_held_columns`): it may be held, and has to be sold. Retired
    series-break columns are not, so a held base symbol maps to the column the strategy trades
    now."""
    stored: dict[str, float] = {}
    symbols: dict[str, str] = {}
    for ranking in rankings:
        prices, names = rebalance.persisted_broad_prices(ranking, as_of)
        stored.update(prices)
        symbols.update(names)
    known = set(symbols.values())
    for ranking in rankings:
        for name, (symbol, price) in _held_columns(ranking).items():
            if symbol not in known:
                known.add(symbol)
                symbols[name] = symbol
                stored[name] = price
    return stored, symbols


def _held_columns(ranking: broad.UniverseRanking) -> dict[str, tuple[str, float]]:
    """Each stock's current column with its symbol and last known price, whatever its rank this
    week. The current one is the column with prices to the newest week, else the one whose prices
    stopped last (`stale_columns`: a series break's old column stops long before)."""
    raw = ranking.raw_prices if ranking.raw_prices is not None else ranking.prices
    newest = ranking.prices.index[-1]
    best: dict[str, tuple[pd.Timestamp, str]] = {}
    for name, base in ranking.column_to_base_symbol.items():
        until = pd.Timestamp(ranking.stale_columns.get(name, newest))
        if name in raw and (base not in best or until > best[base][0]):
            best[base] = (until, name)
    out = {}
    for base, (_until, name) in best.items():
        prices = raw[name].dropna()
        if len(prices):
            out[name] = (f"NSE:{base}-EQ", float(prices.iloc[-1]))
    return out


#: Orders are refused when the newest week ranks fewer than this share of the stocks it usually
#: does (the median of the 12 weeks before): the week's prices were not all fetched, and a stock
#: with no price reads as one to sell (128 were missing on 11 Dec 2026, 435 on 25 Dec).
MIN_RANKED_SHARE = 0.9


def _incomplete_data(ranking: broad.UniverseRanking) -> str | None:
    """Why the newest stored week is too incomplete to decide on, or None."""
    counts = ranking.global_ranks.notna().sum(axis=1)
    if len(counts) < 13:
        return None
    usual, now = float(counts.iloc[-13:-1].median()), int(counts.iloc[-1])
    if now >= MIN_RANKED_SHARE * usual:
        return None
    return (
        f"The stock data for the week of {counts.index[-1]:%d %b} is incomplete: {now} stocks "
        f"could be ranked, usually about {usual:.0f}. Run: mbt stocks sync"
    )


def _order_prices(
    stored: dict[str, float], symbols: dict[str, str], names: set[str]
) -> tuple[dict[str, float], str]:
    """Rupee prices for `names`: live quotes (Fyers, else Angel One) when a token works, else the
    last close."""
    prices = {name: stored[name] for name in names if name in stored}
    wanted = {name: symbols[name] for name in names if name in symbols}
    try:
        creds = angelone.resolve_prices()
        quoted = fyers.quotes(sorted(set(wanted.values())), creds)
    except (fyers.FyersCredentialsError, RuntimeError, OSError):
        return prices, "last close"
    live = {name: quoted[symbol] for name, symbol in wanted.items() if symbol in quoted}
    prices.update(live)
    return prices, (f"live {fyers.price_label(creds)} quotes" if live else "last close")


def _find_favourite(favourites: list[dict], text: str) -> tuple[dict | None, str | None]:
    """A favourite by id, exact name, or part of a name: (favourite, None), or (None, why not).
    Exact matches win; among partial ones a group beats its own sleeves (which share its name)
    but two different groups are ambiguous and are listed instead of guessing."""
    wanted = text.strip().lower()
    exact = [f for f in favourites if f["id"] == text or f["name"].lower() == wanted]
    matches = exact or [f for f in favourites if wanted in f["name"].lower()]
    groups_only = [f for f in matches if f.get("group")]
    pool = groups_only or matches
    if len(pool) == 1:
        return pool[0], None
    if not pool:
        return None, f"No favourite matches '{text}'."
    names = "; ".join(f["name"] for f in pool[:6])
    return (
        None,
        f"'{text}' matches {len(pool)} favourites ({names}). Give more of the name or its id.",
    )


def _compute_orders(
    trigger: str = "manual",
    *,
    start_fresh: bool = False,
    favourite: str | None = None,
    preview: bool = False,
    dry_run: bool = False,
    week: date | None = None,
) -> dict:
    """The headline's orders for this Friday against the owner's holdings (the paper portfolio
    until money goes in), saved to `momentum_orders`. The body of the order-day job and of the
    page's "Make orders now". `start_fresh` plans from nothing held (paper capital all in cash), so
    every target name is a buy: the first week of a new portfolio, not a change to last week's.
    `favourite` (an id or a name fragment) plans for that favourite instead of the headline.

    `preview` (Your orders' "Preview for…", never the order-day job) writes nothing: no orders row,
    no lot ledger event, no pending lot. It reads the catalog read-only, and it plans the
    favourite as ONE portfolio against the whole holdings snapshot, never lot by lot (the lots
    belong to the followed strategy; booking Kite's changes to them is the job's to do).

    `dry_run` (Friday's orders planned early, owner 2026-11-05) plans the headline exactly as the
    real run would, lot by lot included, and writes nothing to the catalog: no orders row, no lot
    event, no pending lot. The payload says `tentative` and `made_at`; `tentative_orders` keeps
    it in `momentum_planned_orders` for This week and the order-day message."""
    from . import holdings_store, orders
    from .weekly import week_ending_on_or_before

    who = holdings_store.owner()
    today = datetime.now(IST).date()
    # On a Friday this is that Friday; on any other day, the coming one (`week` names another).
    target_week = pd.Timestamp(week or week_ending_on_or_before(today + timedelta(days=6)))
    # The paper start Friday is the first week of the portfolio: nothing is held going into it.
    # An explicit ask for it needs the paper source; the automatic one never overrides real
    # holdings (a synced Fyers portfolio is what it is).
    explicit_fresh = start_fresh
    start_fresh = start_fresh or this_week.paper_start() == journal_week_string(target_week)
    try:
        with read_catalog() as con:
            favourites = runs_store.list_favorites(con, include_groups=True)
            groups = {g["id"]: g for g in runs_store.list_groups(con)}
            settings = holdings_store.settings(con, who)
            synced = holdings_store.latest_holdings(
                con, who, holdings_store.SNAPSHOT_SOURCES.get(settings["holdings_source"])
            )
            rules = holdings_store.rules(con, who)
            review = stock_actions.review_snapshot(con)
    except FileNotFoundError:  # no catalog yet: no favourites either
        favourites = []
    if favourite:
        headline, problem = _find_favourite(favourites, favourite)
        if problem:
            return {"week": journal_week_string(target_week), "error": problem}
    else:
        headline = next((f for f in favourites if f["active"]), None)
    if headline is None:
        return {"week": journal_week_string(target_week), "error": "No headline favourite."}
    if explicit_fresh and settings["holdings_source"] != "paper":
        return {
            "week": journal_week_string(target_week),
            "error": "--fresh plans from cash against the paper portfolio, but your holdings "
            f"source is '{settings['holdings_source']}'. Change it to 'paper' or drop --fresh.",
        }
    members = groups.get(headline["id"], {}).get("members", [])
    signal, kind, reason, rankings = _orders_signal(headline, members, target_week)
    payload: dict = {
        "week": journal_week_string(target_week),
        "headline": {"id": headline["id"], "name": headline["name"]},
        "kind": kind,
        "reason": reason,
        "settings": settings,
    }
    if signal is None or not rankings:
        return payload
    cash_names = {IDLE, CASH}
    target = {k: v for k, v in signal["target_weights"].items() if v > 0 and k not in cash_names}
    blocked = {item["symbol"] for item in review.get("items", [])}
    stored, symbols = _strategy_symbols(rankings, today)
    # A Fyers holding's base symbol -> the strategy's name for it (SBIN, NAVINFLUOR#2, Nasdaq 100).
    name_of = {fyers.nse_symbol(symbol): name for name, symbol in symbols.items()}
    base_of = {name: fyers.nse_symbol(symbol) for name, symbol in symbols.items()}
    if not preview and settings["holdings_source"] == "kite" and members and signal.get("_sleeves"):
        return _compute_lot_orders(
            payload,
            headline=headline,
            signal=signal,
            settings=settings,
            synced=synced,
            rules=rules,
            stored=stored,
            symbols=symbols,
            name_of=name_of,
            base_of=base_of,
            blocked=blocked,
            trigger=trigger,
            who=who,
            target_week=target_week,
            today=today,
            dry_run=dry_run,
        )
    if preview and settings["holdings_source"] == "paper":
        # The paper portfolio is the headline's model, which this favourite's own last-week
        # weights are not: a preview plans it from the paper capital in cash instead.
        start_fresh = True
    if settings["holdings_source"] == "paper":
        before = {
            k: v for k, v in signal.get("weights", {}).items() if v > 0 and k not in cash_names
        }
        prices, source = _order_prices(stored, symbols, set(before) | set(target))
        capital = float(settings["paper_capital_rs"])
        holdings = {
            name: math.floor(capital * weight / prices[name])
            for name, weight in before.items()
            if prices.get(name) and not start_fresh
        }
        cash = capital - sum(q * prices[n] for n, q in holdings.items())
        payload["holdings"] = {"source": "paper", "capital": capital}
        if start_fresh:
            payload["holdings"]["fresh"] = True
    else:
        rows = (synced or {}).get("rows", [])
        # Kite snapshots carry the account's free cash (BL-142: all of it is the strategy's).
        broker_cash = max(0.0, float((synced or {}).get("cash") or 0.0))
        cash = float(settings["extra_cash_rs"]) + broker_cash
        holdings: dict[str, float] = {}
        outside = []
        excluded = []
        for row in rows:
            treatment = holdings_store.treatment(row["symbol"], rules)
            if treatment == "exclude":
                excluded.append(row["symbol"])
                continue
            if treatment == "cash":
                cash += float(row["quantity"]) * float(row.get("avg_price") or 0)
                continue
            name = name_of.get(row["symbol"])
            if name is None:
                # Not something this strategy holds or could buy: never ordered sold.
                outside.append(row["symbol"])
                continue
            holdings[name] = holdings.get(name, 0.0) + float(row["quantity"])
        prices, source = _order_prices(stored, symbols, set(holdings) | set(target))
        payload["holdings"] = {
            "source": settings["holdings_source"],
            "synced_at": (synced or {}).get("synced_at"),
            "excluded": sorted(set(excluded) | {s for s, t in rules.items() if t == "exclude"}),
            "outside": sorted(outside),
            "broker_cash": (synced or {}).get("cash"),
        }
    blocked_names = {n for n in set(holdings) | set(target) if base_of.get(n, n) in blocked}
    skips = _premium_skips(target_week)
    gated = {n: skips[n] for n in target if n in skips and holdings.get(n, 0) <= 0}
    if gated:  # the premium gate: an ETF over its limit is no NEW buy; what is held is left alone
        target = {k: v for k, v in target.items() if k not in gated}
    payload["premium_skips"] = [{"name": n, **v} for n, v in sorted(gated.items())]
    plan = orders.plan(
        holdings,
        prices,
        target,
        cash=cash,
        min_trade_rs=float(settings["min_trade_rs"]),
        blocked=blocked_names,
    )
    payload.update(
        {
            "prices": source,
            "sleeves": signal.get("sleeves", []),
            "plan": plan.to_dict(),
        }
    )
    if settings["holdings_source"] == "kite":
        payload["kite_orders"] = _kite_orders(
            {
                r.symbol: r.quantity if r.action in ("BUY", "ADD") else -r.quantity
                for r in plan.rows
                if r.quantity
            },
            base_of,
            prices,
        )
    if preview:
        payload["preview"] = True
        return payload
    if dry_run:
        return _mark_tentative(payload)
    with open_catalog() as con:
        payload["created_at"] = holdings_store.save_orders(
            con,
            who,
            week=payload["week"],
            trigger=trigger,
            favourite_id=headline["id"],
            holdings_source=settings["holdings_source"],
            payload=payload,
        )
    return payload


#: A basket order's limit sits this far from the price it was planned at: a buy up to 0.5 % above,
#: a sell down to 0.5 % below, so it fills like a market order in a normal market and refuses a
#: jump. Kite's basket page takes no market protection (Kite Publisher's forum), so market orders
#: are not used.
KITE_LIMIT_BAND = 0.005
KITE_TICK = 0.05  # a multiple of 0.05 is a valid price for every NSE equity and ETF tick


def _kite_limit(price: float, buy: bool) -> float:
    steps = price * (1 + KITE_LIMIT_BAND if buy else 1 - KITE_LIMIT_BAND) / KITE_TICK
    ticks = math.ceil(steps - 1e-9) if buy else math.floor(steps + 1e-9)
    return round(ticks * KITE_TICK, 2)


def _kite_orders(
    net: dict[str, float], base_of: dict[str, str], prices: dict[str, float]
) -> list[dict]:
    """The orders as Kite's basket takes them (owner, 2026-11-05): one per stock, sells first, a
    delivery (CNC) limit order on NSE under the stock's base symbol, priced within `KITE_LIMIT_BAND`
    of the plan's price (a name with no price is left out: it cannot be given a limit). `net` is
    shares to buy (+) or sell (-) per strategy name. The dashboard's "Open in Kite basket" posts
    these to Zerodha's own basket page, where the owner reviews and places them; nothing is sent
    from here."""
    out = []
    for name, qty in sorted(net.items(), key=lambda kv: (kv[1] > 0, kv[0])):
        shares = int(abs(qty))
        price = prices.get(name)
        if shares and price:
            out.append(
                {
                    "variety": "regular",
                    "exchange": "NSE",
                    "tradingsymbol": base_of.get(name, name),
                    "transaction_type": "BUY" if qty > 0 else "SELL",
                    "order_type": "LIMIT",
                    "price": _kite_limit(float(price), qty > 0),
                    "product": "CNC",
                    "validity": "DAY",
                    "quantity": shares,
                }
            )
    return out


def _mark_tentative(payload: dict) -> dict:
    payload["tentative"] = True
    payload["made_at"] = datetime.now(IST).isoformat(timespec="seconds")
    return payload


def tentative_orders(save: bool = True, week: date | None = None) -> dict:
    """A week's orders planned ahead (owner, 2026-11-05 and 2026-12-25): the headline's orders for
    `week` (a Friday; default this or the coming one), planned exactly as the order day's run would
    (the lots included), with no orders row, no lot booking and no pending lot. With `save`, kept in
    `momentum_planned_orders` for This week and for the order-day message. The Friday-evening job
    `momentum-next-orders` runs it for the next Friday, whose names that evening's ranks fix."""
    from . import holdings_store

    payload = _compute_orders("tentative", dry_run=True, week=week)
    if "tentative" not in payload:  # no signal yet: still say when this was looked at
        _mark_tentative(payload)
    if save:
        with open_catalog() as con:
            who = holdings_store.owner()
            kept = holdings_store.planned_for(con, who, payload["week"])
            # a run that could plan nothing never replaces a plan already saved
            if payload.get("plan") is not None or not (kept or {}).get("plan"):
                holdings_store.save_planned(con, who, payload)
    return payload


def read_tentative(week: str) -> dict | None:
    """The orders planned ahead for `week` (an ISO Friday), or None."""
    from . import holdings_store

    try:
        with read_catalog() as con:
            return holdings_store.planned_for(con, holdings_store.owner(), week)
    except (FileNotFoundError, duckdb.CatalogException):  # no catalog / table yet
        return None


def _or_none(read, *args):
    """`read(*args)`, or None if it fails: an extra line must never hold back the week's message."""
    try:
        return read(*args)
    except Exception:  # noqa: BLE001 - a busy catalog, an unreadable file
        logging.getLogger(__name__).warning("left out of the message", exc_info=True)
        return None


def _trade_sides(payload: dict | None) -> dict[str, str]:
    """`{name: "BUY" | "SELL"}` of the orders in `payload` (one per stock)."""
    rows = ((payload or {}).get("plan") or {}).get("rows", [])
    return {
        r["symbol"]: "SELL" if r["action"] in ("SELL", "TRIM") else "BUY"
        for r in rows
        if r["quantity"]
    }


def _rule_lines() -> list[str]:
    """The owner's live-money rules that were hit at the last Friday check, one line each. The
    check sends no message of its own (owner, 2026-12-25)."""
    from . import live_rules

    last = live_rules.load_last(this_week.state_dir())
    if not last or not last.get("breached"):
        return []
    hit = [f for f in last.get("findings", []) if f.get("needs_you")]
    return [
        f"🔔 Live-money rule: {f['title']}. {f.get('action') or f.get('detail') or ''}".strip()
        for f in hit
    ] or [f"🔔 Live-money rule: {last.get('title')}"]


def order_day_message(payload: dict) -> Notification:
    """The one Momentum Telegram of the week (owner, 2026-12-25), on the order day's morning: the
    orders sized on that morning's Kite, what changed from the plan saved the Friday before, and a
    live-money rule that was hit."""
    note = _orders_message(payload)
    now = datetime.now(IST)
    lines = [note.body]
    planned = _or_none(read_tentative, payload["week"])
    if planned and planned.get("plan"):
        was, now_sides = _trade_sides(planned), _trade_sides(payload)
        made = pd.Timestamp(planned["made_at"])
        if was == now_sides:
            lines.append(f"Same stocks as decided on {made:%a %d %b}.")
        else:
            added = [f"{side} {n}" for n, side in now_sides.items() if was.get(n) != side]
            gone = [f"{side} {n}" for n, side in was.items() if now_sides.get(n) != side]
            lines.append(
                f"Changed since the plan of {made:%a %d %b}: "
                + "; ".join(
                    part
                    for part in (
                        f"new {', '.join(added)}" if added else "",
                        f"no longer {', '.join(gone)}" if gone else "",
                    )
                    if part
                )
            )
    lines += _or_none(_rule_lines) or []
    return Notification(
        "momentum-orders",
        note.severity,
        f"Today's Momentum orders — {now:%a %d %b %Y}",
        "\n".join(lines),
        type="momentum.orders",
    )


def orders_problem_message(problem: str, week: str) -> Notification:
    """The order day's message when the orders could not be made by the deadline: why, what to do,
    and the plan saved the Friday before (its share counts are not today's)."""
    lines = [
        f"Not ready: {problem}",
        "Fix it (Kite: Broker logins > Kite > Log in), then This week > Make orders now, "
        "or: mbt orders run --send",
    ]
    planned = _or_none(read_tentative, week)
    rows = [r for r in ((planned or {}).get("plan") or {}).get("rows", []) if r["quantity"]]
    if rows:
        made = pd.Timestamp(planned["made_at"])
        lines.append(f"The plan saved on {made:%a %d %b}, not checked against today's Kite:")
        lines += [f"  • {r['action']} {r['symbol']} {r['quantity']} sh" for r in rows]
    else:
        lines.append("No plan was saved for this week either.")
    lines += _or_none(_rule_lines) or []
    return Notification(
        "momentum-orders",
        "error",
        f"Today's Momentum orders are not ready — {datetime.now(IST):%a %d %b %Y}",
        "\n".join(lines),
        type="momentum.orders",
    )


def _lot_label(name: str, week: str, start: str | None, rebalance: dict | None) -> str:
    """ "Lot 2": the sleeve's number counted from the paper start (the sleeve that traded on the
    start Friday is Lot 1), as the Friday sleeves are numbered on the page."""
    import re

    label = this_week.sleeve_label(name, week, start, rebalance) if start else None
    found = re.search(r"Friday (\d+) of \d+$", label or name)
    return f"Lot {found.group(1)}" if found else name


def lot_rule() -> str:
    """How a due lot that holds shares is rebalanced (BL-236, owner 2026-11-19): `equal` (the
    default) trades what the sleeve's backtest trades that week; `target` is the BL-142 rule, an
    order to the sleeve's end weights. `MOMENTUM_LOT_RULE=target` switches it back (read on each
    call; the launchd Momentum API keeps the environment it started with, so restart it)."""
    return (
        "target"
        if os.environ.get("MOMENTUM_LOT_RULE", "equal").strip().lower() == "target"
        else "equal"
    )


def _lot_trades(planned: list[dict], base_of: dict[str, str]) -> dict[str, dict[str, float]]:
    """What orders told each lot to trade: `{sleeve_id: {Kite symbol: signed shares}}`. A name the
    strategy no longer has keeps its base symbol (KARURVYSYA#2 is KARURVYSYA on Kite)."""
    out: dict[str, dict[str, float]] = {}
    for lot in planned:
        for row in (lot.get("plan") or {}).get("rows", []):
            if row["quantity"]:
                sign = -1 if row["action"] in ("SELL", "TRIM") else 1
                base = base_of.get(row["symbol"], str(row["symbol"]).split("#")[0])
                by_symbol = out.setdefault(lot["id"], {})
                by_symbol[base] = by_symbol.get(base, 0.0) + sign * row["quantity"]
    return out


#: How far back a trade is matched to saved orders the ledger no longer keeps as its plan.
EARLIER_PLAN_DAYS = 21


def _earlier_plans(
    con, who: str, group_id: str, today: date, base_of: dict[str, str]
) -> list[dict[str, dict[str, float]]]:
    """The saved orders of the last `EARLIER_PLAN_DAYS` as per-lot trades, newest first, less what
    was booked since each was made (`lots.reconcile`'s `earlier`)."""
    from . import holdings_store, lots

    since = (today - timedelta(days=EARLIER_PLAN_DAYS)).isoformat()
    events = lots.history(con, who, group_id)
    found = [
        lots.unbooked(_lot_trades(row.get("lots") or [], base_of), events, str(row["created_at"]))
        for row in holdings_store.tradable_orders(con, who, group_id, since=since)
    ]
    return [plan for plan in found if plan]


def _compute_lot_orders(
    payload: dict,
    *,
    headline: dict,
    signal: dict,
    settings: dict,
    synced: dict | None,
    rules: dict,
    stored: dict,
    symbols: dict,
    name_of: dict,
    base_of: dict,
    blocked: set,
    trigger: str,
    who: str,
    target_week: pd.Timestamp,
    today: date,
    dry_run: bool = False,
) -> dict:
    """BL-142 Phase 3: orders for a favourite group followed with one lot per sleeve, against the
    Kite holdings. First the ledger takes in what changed in Kite since the last run (booked to the
    lot whose orders were made last; anything else is reported, never guessed), then every lot is
    planned on its own (`lots.plan_lots`): the due lot trades, a new lot is funded with the weekly
    lot size, the others only sell a name their sleeve dropped."""
    from . import holdings_store, lots

    group_id = headline["id"]
    week = payload["week"]
    start = this_week.paper_start()
    cash_names = {IDLE, CASH}
    held: dict[str, float] = {}
    outside: list[str] = []
    excluded: list[str] = []
    kite_symbols = {row["symbol"] for row in (synced or {}).get("rows", [])}
    broker_cash = max(0.0, float((synced or {}).get("cash") or 0.0))
    cash = float(settings["extra_cash_rs"]) + broker_cash
    for row in (synced or {}).get("rows", []):
        treatment = holdings_store.treatment(row["symbol"], rules)
        if treatment == "exclude":
            excluded.append(row["symbol"])
        elif treatment == "cash":
            cash += float(row["quantity"]) * float(row.get("avg_price") or 0)
        elif row["symbol"] not in name_of:
            outside.append(row["symbol"])  # not something this strategy holds or could buy
        else:
            held[row["symbol"]] = held.get(row["symbol"], 0.0) + float(row["quantity"])

    sleeves: dict[str, dict] = {}
    for item in signal["_sleeves"]:
        sig = item["signal"]
        rebalance = sig.get("rebalance") or {}
        sleeves[item["id"]] = {
            "name": item["name"],
            "label": _lot_label(item["name"], week, start, rebalance),
            "due": bool(rebalance.get("on_cadence")),
            "next": rebalance.get("next"),
            "target": {
                k: float(v)
                for k, v in sig.get("target_weights", {}).items()
                if v > 0 and k not in cash_names
            },
            # BL-236: what its backtest trades this week, for a due lot that holds shares.
            "slices": sig.get("slices"),
            "keep": sig.get("keep"),
            "max_position": sig.get("max_position"),
            "cap_band": sig.get("cap_band") or 0.0,
            # What the sleeve itself says to sell this week (a forced exit off its calendar).
            "exits": frozenset(
                str(row["asset"])
                for row in sig.get("rows", [])
                if str(row.get("action") or "").upper() == "SELL"
            ),
        }

    with open_catalog() as con:
        ledger = lots.positions(con, who, group_id)
        if not ledger:
            payload["reason"] = (
                "No lots are recorded yet for this strategy. Run: mbt lots seed "
                "(it books today's Kite holdings to the lot they belong to)."
            )
            return payload
        allowed = {
            sid: {base_of.get(name, name) for name in info["target"]} | set(ledger.get(sid, {}))
            for sid, info in sleeves.items()
        }
        pending_id, planned_before = lots.pending_state(con, who, group_id)
        planned_row = con.execute(
            "SELECT updated_at FROM momentum_lot_state WHERE owner = ? AND group_id = ?",
            [who, group_id],
        ).fetchone()
        planned_at = str(planned_row[0]) if planned_row and planned_row[0] else ""
        # What Kite still holds that is not a strategy name today (outside, excluded, or a name
        # that dropped out of the data) is never booked as sold.
        reconciled = lots.reconcile(
            held,
            ledger,
            pending_id,
            allowed,
            planned=planned_before,
            ignore=kite_symbols - set(held),
            # Orders made again replace the saved plan; the owner may have traded the ones before.
            earlier=_earlier_plans(con, who, group_id, today, base_of),
            # A move between lots is booked from a later day than the plan's: a run on the same
            # day replans from the ledger, and would see the lots already moved.
            book_transfers=bool(planned_at) and planned_at[:10] < today.isoformat(),
        )
        at = (synced or {}).get("synced_at") or datetime.now(IST).isoformat(timespec="seconds")
        if reconciled.events:
            if not dry_run:  # a tentative plan reads Kite's changes but books nothing
                lots.append(con, who, group_id, reconciled.events, at)
                if reconciled.settled:  # booked from the plan: drop it so it is not booked twice
                    left = {
                        sid: {s: q for s, q in p.items() if s not in reconciled.settled}
                        for sid, p in planned_before.items()
                    }
                    lots.set_pending(con, who, group_id, pending_id, planned_at, left)
            ledger = lots.apply(ledger, reconciled.events)
        has_history = lots.funded(con, who, group_id)

    # A lot that holds nothing yet buys the sleeve's fresh picks, split equally (owner,
    # 2026-11-05), not the running model's drifted weights; computed only for the due new lots.
    reqs = signal.get("_sleeve_reqs") or {}
    for sid, info in sleeves.items():
        if info["due"] and sid not in has_history and sid in reqs:
            try:
                target = _fresh_sleeve_target(reqs[sid])
            except (ValueError, KeyError) as error:
                raise ValueError(
                    f"{info['label']} ({info['name']}): the fresh target for a new lot could not "
                    f"be decided: {error}"
                ) from error
            info["target"] = {k: float(v) for k, v in target.items() if k not in cash_names}
            info["fresh"] = True

    # The premium gate (owner, 2026-11-06): an ETF over its limit is no NEW buy for a due lot. A
    # fresh lot spreads its weights equally over what is left; a rebalancing lot just leaves the
    # name out; one the lot already holds is never touched for its premium.
    skips = _premium_skips(target_week)
    premium_skipped: dict[str, dict] = {}
    for sid, info in sleeves.items():
        if not skips or not info["due"]:
            continue
        held_names = {name_of[sym] for sym in ledger.get(sid, {}) if sym in name_of}
        gated = [n for n in info["target"] if n in skips and n not in held_names]
        if not gated:
            continue
        kept = {k: v for k, v in info["target"].items() if k not in gated}
        total = sum(kept.values())
        if info.get("fresh") and total > 0:
            kept = {k: v / total for k, v in kept.items()}
        info["target"] = kept
        if info.get("slices"):  # the equal split spreads a gated name's slice over the rest
            info["slices"] = {k: v for k, v in info["slices"].items() if k not in gated}
        premium_skipped.update({n: skips[n] for n in gated})

    def equal_split(info: dict) -> dict[str, float] | None:
        """The sleeve's slices when a rebalancing lot should copy its backtest (BL-236)."""
        if lot_rule() != "equal" or info.get("fresh") or info.get("slices") is None:
            return None
        return info["slices"] if info.get("keep") is not None else None

    lot_inputs = [
        lots.Lot(
            sid,
            info["label"],
            info["name"],
            info["due"],
            info["next"],
            ledger.get(sid, {}),
            info["target"],
            info["exits"],
            sid in has_history,
            use_leftover=bool(info.get("fresh")),
            slices=equal_split(info),
            keep=frozenset(info["keep"]) if equal_split(info) is not None else None,
            max_position=info.get("max_position"),
            cap_band=float(info.get("cap_band") or 0.0),
        )
        for sid, info in sleeves.items()
    ]
    lot_inputs.sort(key=lambda lot: (len(lot.label), lot.label))
    names = {n for lot in lot_inputs for n in lot.target} | {
        name_of[s] for lot in lot_inputs for s in lot.positions if s in name_of
    }
    prices, source = _order_prices(stored, symbols, names)
    blocked_names = {n for n in names if base_of.get(n, n) in blocked}
    planned = lots.plan_lots(
        lot_inputs,
        name_of=name_of,
        prices=prices,
        free_cash=cash,
        lot_size=float(settings["lot_size_rs"]),
        min_trade_rs=float(settings["min_trade_rs"]),
        blocked=blocked_names,
    )
    # The next change in Kite belongs to the lots these orders name, and the rest to the lot due
    # this Friday. Only a run on the week's order day moves that (the Friday, or the session before
    # a holiday Friday), and only on a snapshot read today: a run on an old snapshot has not seen
    # the Monday trades yet. Its orders are still saved, so the owner's trades from them are
    # matched later (`_earlier_plans`; 4 Dec 2026).
    synced_at = (synced or {}).get("synced_at") or ""
    fresh = synced_at[:10] == today.isoformat()
    due_ids = [sid for sid, info in sleeves.items() if info["due"]]
    if due_ids and fresh and not dry_run:
        with open_catalog() as con:
            if today >= holdings_store.order_day(con, target_week.date()):
                lots.set_pending(
                    con, who, group_id, due_ids[0], at, _lot_trades(planned["lots"], base_of)
                )
    for lot in planned["lots"]:
        lot["fresh"] = bool(sleeves.get(lot["id"], {}).get("fresh"))
    net = lots.net_by_symbol(planned["plan"])
    payload.update(
        {
            "prices": source,
            "sleeves": signal.get("sleeves", []),
            "plan": planned["plan"],
            "lots": planned["lots"],
            "free_cash": round(cash, 2),
            "deposit_needed": planned["deposit_needed"],
            "lot_size": float(settings["lot_size_rs"]),
            "net": net,
            "kite_orders": _kite_orders(net, base_of, prices),
            "premium_skips": [{"name": n, **v} for n, v in sorted(premium_skipped.items())],
            "ledger": {
                "booked": reconciled.events,
                "unexplained": reconciled.unexplained,
                "excluded_from_lots": sorted(outside),
                "stale": not fresh,
            },
            "holdings": {
                "source": "kite",
                "synced_at": (synced or {}).get("synced_at"),
                "excluded": sorted(set(excluded) | {s for s, t in rules.items() if t == "exclude"}),
                "outside": sorted(outside),
                "broker_cash": (synced or {}).get("cash"),
            },
        }
    )
    if dry_run:
        return _mark_tentative(payload)
    with open_catalog() as con:
        payload["created_at"] = holdings_store.save_orders(
            con,
            who,
            week=payload["week"],
            trigger=trigger,
            favourite_id=headline["id"],
            holdings_source=settings["holdings_source"],
            payload=payload,
        )
    return payload


def _premium_skip_line(skip: dict) -> str:
    return (
        f"Not bought, ETF above NAV: {skip['name']} {skip['premium']:+.1%} "
        f"(limit {skip['limit']:.0%}, premium of {pd.Timestamp(skip['as_of']):%d %b})"
    )


def _lot_orders_message(payload: dict, title: str) -> Notification:
    """The orders in words for a group followed lot by lot."""
    from . import orders

    holdings = payload["holdings"]
    how = (
        "Exact (decided by last Friday's ranks)"
        if payload["kind"] == "exact"
        else "From the final data"
    )
    lines = [f"{how} · prices: {payload['prices']}"]
    traded = False
    for lot in payload["lots"]:
        plan = lot["plan"]
        status = {
            "new": "NEW lot",
            "rebalance": "rebalance",
            "exit": "exit only",
            "not due": "not due",
        }[lot["status"]]
        head = f"{lot['label']} · {status}"
        if lot["status"] in ("new", "rebalance") and lot["budget"] is not None:
            head += f" · ₹{lot['budget']:,.0f}"
        if lot.get("fresh"):
            head += " · fresh picks, equal weights"
        elif lot.get("rule") == "equal":
            head += " · what the strategy trades this week, split equally"
        if lot["status"] == "not due" and lot["next"]:
            head += f" · next {pd.Timestamp(lot['next']):%a %d %b}"
        lines.append(head)
    # One order per stock (owner, 2026-11-23): the rows of the combined plan are already netted
    # across the lots, so a stock two lots trade is listed once, for the difference.
    if any(r["quantity"] or r["action"] in ("SKIP", "HOLD") for r in payload["plan"]["rows"]):
        lines.append("Orders, one per stock (all lots together)")
    for row in payload["plan"]["rows"]:
        if row["quantity"]:
            traded = True
            extra = " · leftover cash" if orders.LEFTOVER_NOTE in row.get("note", "") else ""
            lines.append(
                f"  • {row['action']} {row['symbol']} {row['quantity']} sh "
                f"(₹{row['order_value']:,.0f}){extra}"
            )
        elif row["action"] in ("SKIP", "HOLD"):
            lines.append(f"  · not traded: {row['symbol']} ({row['note'] or row['action']})")
    for skip in payload.get("premium_skips") or []:
        lines.append(_premium_skip_line(skip))
    if payload["deposit_needed"] > 0:
        lines.append(
            f"Add ₹{payload['deposit_needed']:,.0f} to Kite before you buy "
            f"(free cash ₹{payload.get('free_cash', 0):,.0f}, the new lot needs "
            f"₹{payload['lot_size']:,.0f})."
        )
    labels = {lot["id"]: lot["label"] for lot in payload["lots"]}
    booked = payload["ledger"]["booked"]
    if booked:
        lines.append(
            "Booked to lots since the last run: "
            + ", ".join(
                f"{labels.get(e['sleeve_id'], '?')} {e['symbol']} {e['delta']:+.0f}"
                + (" (not in the last orders)" if e.get("note") else "")
                for e in booked
            )
        )
    if payload["ledger"].get("stale"):
        lines.append(
            "Kite was last read "
            f"{str(holdings.get('synced_at') or 'never')[:16].replace('T', ' ')}: "
            "log in and press Sync for today's holdings and cash."
        )
    unexplained = payload["ledger"]["unexplained"]
    if unexplained:
        lines.append(
            "Not in any lot (tell me which: mbt lots assign): "
            + ", ".join(f"{u['symbol']} {u['delta']:+.0f}" for u in unexplained)
        )
    plan = payload["plan"]
    lines.append(
        f"Sells ₹{plan['sells']:,.0f} · buys ₹{plan['buys']:,.0f} · charges "
        f"₹{plan['charges']:,.0f} · free cash after ₹{plan['cash_after']:,.0f}"
    )
    return Notification(
        "momentum-orders",
        "action_required" if traded else "info",
        title,
        "\n".join(lines),
        type="momentum.orders",
    )


class NotALotGroup(ValueError):
    """The headline favourite is not a group of sleeves, so it has no lots."""


def _headline_group() -> tuple[dict, list[dict]]:
    """The headline favourite and its sleeves; raises NotALotGroup (a ValueError) when it is
    not a group."""
    with read_catalog() as con:
        favourites = runs_store.list_favorites(con, include_groups=True)
        groups = {g["id"]: g for g in runs_store.list_groups(con)}
    headline = next((f for f in favourites if f["active"]), None)
    members = groups.get(headline["id"], {}).get("members", []) if headline else []
    if not headline or not members:
        raise NotALotGroup("The headline favourite is not a group of sleeves.")
    return headline, members


def lot_labels(members: list[dict], week: pd.Timestamp) -> dict[str, str]:
    """`{sleeve id: "Lot N"}` numbered from the paper start, from each sleeve's cadence around
    `week` (no stock data needed)."""
    start = this_week.paper_start()
    out = {}
    for member in members:
        req = BacktestRequest.model_validate(member["config"])
        out[member["id"]] = _lot_label(
            member["name"], journal_week_string(week), start, _rebalance_info(req, week)
        )
    return out


def seed_lots(*, week: str | None = None, note: str = "", replace: bool = False) -> dict:
    """Book the Kite holdings of the latest snapshot to the lot of `week`'s sleeve (default the
    paper start Friday: the lot bought the Monday after). Holdings the strategy cannot hold, and
    margin or excluded ones, are left out and listed. Refuses when lots exist unless `replace`."""
    from . import holdings_store, lots

    who = holdings_store.owner()
    week = week or this_week.paper_start()
    if not week:
        raise ValueError("No paper start is set: pass the Friday this lot was decided.")
    friday = pd.Timestamp(week)
    if friday.weekday() != 4:
        raise ValueError(f"{week} is not a Friday.")
    headline, members = _headline_group()
    due = [
        m
        for m in members
        if _rebalance_info(BacktestRequest.model_validate(m["config"]), friday)["on_cadence"]
    ]
    if len(due) != 1:
        raise ValueError(f"{len(due)} sleeves rebalance on {week}: expected exactly one.")
    sleeve = due[0]
    with read_catalog() as con:
        snapshot = holdings_store.latest_holdings(con, who, ("kite",))
        rules = holdings_store.rules(con, who)
        existing = lots.has_ledger(con, who, headline["id"])
    if snapshot is None:
        raise ValueError("No Kite snapshot yet: log in to Kite and press Sync first.")
    if existing and not replace:
        raise ValueError("Lots already exist for this strategy; pass --replace to start again.")
    rankings = []
    for member in members:
        ranking = _broad_ranking(BacktestRequest.model_validate(member["config"]))
        if all(ranking is not seen for seen in rankings):
            rankings.append(ranking)
    _stored, symbols = _strategy_symbols(rankings, datetime.now(IST).date())
    name_of = {fyers.nse_symbol(symbol): name for name, symbol in symbols.items()}
    booked: dict[str, float] = {}
    left_out: list[str] = []
    for row in snapshot["rows"]:
        if (
            holdings_store.treatment(row["symbol"], rules) is not None
            or row["symbol"] not in name_of
        ):
            left_out.append(row["symbol"])
        else:
            booked[row["symbol"]] = booked.get(row["symbol"], 0.0) + float(row["quantity"])
    label = lot_labels(members, friday)[sleeve["id"]]
    with open_catalog() as con:
        if replace:
            lots.clear(con, who, headline["id"])
        lots.append(
            con,
            who,
            headline["id"],
            [
                {"sleeve_id": sleeve["id"], "symbol": s, "delta": q, "kind": "seed", "note": note}
                for s, q in sorted(booked.items())
            ],
            snapshot["synced_at"],
        )
        lots.set_pending(con, who, headline["id"], sleeve["id"], snapshot["synced_at"])
    return {
        "group": headline["name"],
        "lot": label,
        "sleeve": sleeve["name"],
        "week": week,
        "booked": booked,
        "left_out": sorted(left_out),
        "snapshot": snapshot["synced_at"],
    }


def lots_status() -> dict:
    """Each lot's shares, what is pending and how Kite's latest snapshot compares."""
    from . import holdings_store, lots
    from .weekly import week_ending_on_or_before

    who = holdings_store.owner()
    headline, members = _headline_group()
    friday = pd.Timestamp(week_ending_on_or_before(datetime.now(IST).date() + timedelta(days=6)))
    labels = lot_labels(members, friday)
    with read_catalog() as con:
        ledger = lots.positions(con, who, headline["id"])
        pending = lots.pending(con, who, headline["id"])
        snapshot = holdings_store.latest_holdings(con, who, ("kite",))
        rules = holdings_store.rules(con, who)
    return _lots_status_from(headline, members, labels, ledger, pending, snapshot, rules)


def _lots_status_from(
    headline: dict,
    members: list[dict],
    labels: dict[str, str],
    ledger: dict[str, dict[str, float]],
    pending: str | None,
    snapshot: dict | None,
    rules: dict[str, str],
) -> dict:
    """`lots_status`'s answer from what it read: shared with `lots_view`, so the Lots panel and
    `mbt lots show` cannot disagree."""
    from . import holdings_store

    kite_qty = {
        r["symbol"]: float(r["quantity"])
        for r in (snapshot or {}).get("rows", [])
        if holdings_store.treatment(r["symbol"], rules) is None
    }
    booked: dict[str, float] = {}
    for lot in ledger.values():
        for symbol, shares in lot.items():
            booked[symbol] = booked.get(symbol, 0.0) + shares
    differences = {
        s: kite_qty.get(s, 0.0) - booked.get(s, 0.0)
        for s in sorted(set(kite_qty) | set(booked))
        if abs(kite_qty.get(s, 0.0) - booked.get(s, 0.0)) > 1e-6
    }
    return {
        "group": headline["name"],
        "lots": {
            labels[m["id"]]: {"id": m["id"], "holds": ledger.get(m["id"], {})}
            for m in sorted(members, key=lambda m: (len(labels[m["id"]]), labels[m["id"]]))
        },
        "pending": labels.get(pending) if pending else None,
        "snapshot": (snapshot or {}).get("synced_at"),
        "not_in_a_lot": differences,
    }


def assign_lot(symbol: str, lot: str, shares: float | None = None) -> dict:
    """Book a change in Kite the ledger could not explain to a lot (`lot`: "Lot 2" or "2"). By
    default all of the difference between Kite's latest snapshot and the ledger for `symbol`."""
    import re

    from . import holdings_store, lots
    from .weekly import week_ending_on_or_before

    who = holdings_store.owner()
    headline, members = _headline_group()
    friday = pd.Timestamp(week_ending_on_or_before(datetime.now(IST).date() + timedelta(days=6)))
    labels = lot_labels(members, friday)
    wanted = lot if lot.lower().startswith("lot") else f"Lot {lot}"
    sleeve_id = next(
        (sid for sid, label in labels.items() if label.lower() == wanted.lower()), None
    )
    if sleeve_id is None:  # a group of different strategies: "… · 2 of 4 (d7b06967be4e)"
        number = re.fullmatch(r"(?:lot\s*)?(\d+)", lot.strip(), re.IGNORECASE)
        found = [
            sid
            for sid, label in labels.items()
            if label.lower() == lot.strip().lower()
            or (number and re.search(rf"· {int(number[1])} of \d+(?: \(|$)", label))
        ]
        sleeve_id = found[0] if len(found) == 1 else None
    if sleeve_id is None:
        raise ValueError(f"No such lot {lot!r}: {', '.join(sorted(labels.values()))}.")
    symbol = symbol.upper()
    with read_catalog() as con:
        ledger = lots.positions(con, who, headline["id"])
        snapshot = holdings_store.latest_holdings(con, who, ("kite",))
    held = sum(r["quantity"] for r in (snapshot or {}).get("rows", []) if r["symbol"] == symbol)
    booked = sum(
        shares_ for sheet in ledger.values() for s, shares_ in sheet.items() if s == symbol
    )
    delta = shares if shares is not None else held - booked
    if abs(delta) < 1e-6:
        raise ValueError(f"Nothing to assign: Kite and the ledger agree on {symbol}.")
    with open_catalog() as con:
        lots.append(
            con,
            who,
            headline["id"],
            [{"sleeve_id": sleeve_id, "symbol": symbol, "delta": delta, "kind": "assigned"}],
            (snapshot or {}).get("synced_at") or datetime.now(IST).isoformat(timespec="seconds"),
        )
    return {"lot": labels[sleeve_id], "symbol": symbol, "delta": delta}


def _last_rebalance(req: BacktestRequest, friday: pd.Timestamp, start: str | None) -> str | None:
    """The newest Friday before `friday` on this sleeve's calendar, from the paper start on (a
    calendar Friday before any money went in rebalanced nothing); None when there is none yet."""
    if not start:
        return None
    first = pd.Timestamp(start).normalize()
    week = pd.Timestamp(friday).normalize() - pd.Timedelta(days=7)
    while week >= first:
        if _rebalance_info(req, week)["on_cadence"]:
            return week.strftime("%Y-%m-%d")
        week -= pd.Timedelta(days=7)
    return None


def lots_view() -> dict:
    """Momentum › This week's Lots panel (BL-142 Phase 4). The ledger exactly as `mbt lots show`
    gives it (`_lots_status_from`, on the same reads), with each lot's value at the last stored
    daily close, its last and next rebalance Friday, whether it is due this Friday, what the last
    Friday orders said for it, and Kite minus the lots beside what those orders told each lot to
    trade (a planned trade Kite does not show yet is listed too).

    Read-only: one read-only catalog read (plus the stock closes), never Kite, never a quote, never
    a booking (only the Friday orders run and `mbt lots seed|assign` write the ledger). Not
    available when the headline is not a group, or no lot is recorded for it yet."""
    from . import holdings_store, lots
    from .weekly import week_ending_on_or_before

    who = holdings_store.owner()
    today = datetime.now(IST).date()
    friday = pd.Timestamp(week_ending_on_or_before(today + timedelta(days=6)))
    week = journal_week_string(friday)
    try:
        headline, members = _headline_group()
        with read_catalog() as con:
            recorded = lots.has_ledger(con, who, headline["id"])
            settings = holdings_store.settings(con, who)
            ledger = lots.positions(con, who, headline["id"])
            pending_id, planned = lots.pending_state(con, who, headline["id"])
            has_history = lots.funded(con, who, headline["id"])
            made = holdings_store.tradable_orders(con, who, headline["id"])
            last_orders = made[0] if made else None
            snapshot = holdings_store.latest_holdings(con, who, ("kite",))
            rules = holdings_store.rules(con, who)
    except NotALotGroup as error:
        return {"available": False, "reason": str(error), "week": week}
    except (FileNotFoundError, duckdb.CatalogException):  # no catalog / tables yet
        return {"available": False, "reason": "No lot ledger yet.", "week": week}
    if not recorded:
        reason = "No lots are recorded for the headline yet (mbt lots seed)."
        return {"available": False, "reason": reason, "week": week}
    labels = lot_labels(members, friday)
    status = _lots_status_from(headline, members, labels, ledger, pending_id, snapshot, rules)
    start = this_week.paper_start()
    # Every symbol the planned trades name, too: a buy the orders said but Kite does not show yet
    # has no difference from the ledger and would otherwise not be listed.
    planned_symbols = {
        s for shares in planned.values() for s, q in shares.items() if abs(q) > lots.EPS
    }
    beyond_symbols = sorted(set(status["not_in_a_lot"]) | planned_symbols)
    held_symbols = {s for lot in status["lots"].values() for s in lot["holds"]}
    closes = (
        db_read.latest_symbol_closes_from_db_or_none(
            sorted(held_symbols | set(beyond_symbols)), today
        )
        or {}
    )
    by_id = {m["id"]: m for m in members}
    label_of = {entry["id"]: label for label, entry in status["lots"].items()}
    told = {lot["id"]: lot for lot in (last_orders or {}).get("lots") or []}

    def priced(symbol: str, shares: float) -> dict:
        close = closes.get(symbol)
        return {
            "symbol": symbol,
            "shares": shares,
            "close": close[0] if close else None,
            "close_day": close[1].isoformat() if close else None,
            "value": round(shares * close[0], 2) if close else None,
        }

    out = []
    for label, entry in status["lots"].items():
        member = by_id[entry["id"]]
        req = BacktestRequest.model_validate(member["config"])
        info = _rebalance_info(req, friday)
        rows = [priced(s, q) for s, q in sorted(entry["holds"].items())]
        ordered = told.get(entry["id"])
        out.append(
            {
                "id": entry["id"],
                "label": label,
                "sleeve": member["name"],
                "holds": rows,
                "value": round(sum(r["value"] for r in rows if r["value"] is not None), 2),
                "unpriced": [r["symbol"] for r in rows if r["value"] is None],
                "funded": entry["id"] in has_history,
                "due": bool(info["on_cadence"]),
                "next": week if info["on_cadence"] else info["next"],
                "last": _last_rebalance(req, friday, start),
                "pending": entry["id"] == pending_id,
                "last_orders": (
                    {
                        "status": ordered["status"],
                        "rule": ordered.get("rule"),
                        "budget": ordered.get("budget"),
                        "next": ordered.get("next"),
                    }
                    if ordered
                    else None
                ),
            }
        )
    beyond = []
    for symbol in beyond_symbols:
        row = priced(symbol, status["not_in_a_lot"].get(symbol, 0.0))
        row["delta"] = row.pop("shares")
        row["planned"] = [
            {"lot": label_of.get(sid, sid), "shares": shares[symbol]}
            for sid, shares in planned.items()
            if abs(shares.get(symbol, 0.0)) > lots.EPS
        ]
        beyond.append(row)
    days = sorted(
        {r["close_day"] for lot in out for r in lot["holds"] if r["close_day"]}
        | {r["close_day"] for r in beyond if r["close_day"]}
    )
    synced_at = status["snapshot"]
    return {
        "available": True,
        "group": status["group"],
        "group_id": headline["id"],
        "week": week,
        "paper_start": start,
        "holdings_source": settings["holdings_source"],
        "snapshot": (
            {
                "synced_at": synced_at,
                "cash": (snapshot or {}).get("cash"),
                "today": str(synced_at)[:10] == today.isoformat(),
            }
            if synced_at
            else None
        ),
        "pending": status["pending"],
        "close_days": [days[0], days[-1]] if days else None,
        "lots": out,
        "total_value": round(sum(lot["value"] for lot in out), 2),
        "unpriced": sum(len(lot["unpriced"]) for lot in out),
        "not_in_a_lot": beyond,
        "not_in_a_lot_value": round(sum(r["value"] for r in beyond if r["value"] is not None), 2),
        "not_in_a_lot_unpriced": sum(1 for r in beyond if r["value"] is None),
        "last_orders": (
            {
                "week": last_orders.get("week"),
                "created_at": last_orders.get("created_at"),
                "trigger": last_orders.get("trigger"),
                "free_cash": last_orders.get("free_cash"),
                "deposit_needed": last_orders.get("deposit_needed"),
                "lot_size": last_orders.get("lot_size"),
            }
            if last_orders and last_orders.get("lots")
            else None
        ),
    }


def _orders_message(payload: dict) -> Notification:
    """Your orders in words, as `mbt orders run` prints them."""
    plan = payload.get("plan")
    head = payload.get("headline", {}).get("name", "Momentum")
    week = pd.Timestamp(payload["week"])
    title = f"Your orders — {head} — {week:%d %b %Y}"
    if plan is None:
        return Notification(
            "momentum-orders",
            "warn",
            title,
            payload.get("reason") or payload.get("error") or "",
            type="momentum.problem",
        )
    if payload.get("lots"):
        return _lot_orders_message(payload, title)
    holdings = payload["holdings"]
    where = (
        f"paper portfolio of ₹{holdings['capital']:,.0f}"
        if holdings["source"] == "paper"
        else f"your {'Kite' if holdings['source'] == 'kite' else 'Fyers'} holdings"
    )
    how = (
        "Exact (decided by last Friday's ranks)"
        if payload["kind"] == "exact"
        else "From the final data"
    )
    lines = [f"{how} · against your {where} · prices: {payload['prices']}"]
    if holdings.get("broker_cash") is not None:
        lines.append(
            f"Free cash in Kite: ₹{holdings['broker_cash']:,.0f} (counted; pledged margin left out)"
        )
    elif holdings["source"] == "kite":
        lines.append("Free cash in Kite: not read (pasted holdings), so none is counted")
    trades = [r for r in plan["rows"] if r["quantity"]]
    for row in trades:
        lines.append(
            f"• {row['action']} {row['symbol']} {row['quantity']} sh (₹{row['order_value']:,.0f})"
        )
    if not trades:
        lines.append("No orders this week.")
    skipped = [r for r in plan["rows"] if r["action"] in ("SKIP", "HOLD")]
    if skipped:
        lines.append(f"Not traded: {', '.join(r['symbol'] for r in skipped)}")
    for skip in payload.get("premium_skips") or []:
        lines.append(_premium_skip_line(skip))
    lines.append(
        f"Sells ₹{plan['sells']:,.0f} · buys ₹{plan['buys']:,.0f} · charges "
        f"₹{plan['charges']:,.0f} · cash after ₹{plan['cash_after']:,.0f}"
    )
    return Notification(
        "momentum-orders",
        "action_required" if trades else "info",
        title,
        "\n".join(lines),
        type="momentum.orders",
    )


def _parse_pasted_holdings(text: str) -> list[dict]:
    """'SBIN 10' / 'SBIN,10' / 'NSE:SBIN-EQ 10' lines -> holdings rows; refuses a line it
    cannot read rather than guessing."""
    rows: dict[str, float] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p for p in line.replace(",", " ").replace("\t", " ").split(" ") if p]
        try:
            quantity = float(parts[-1])
        except (IndexError, ValueError) as error:
            raise ValueError(f"Line {number}: expected 'SYMBOL quantity', got {line!r}.") from error
        if len(parts) < 2 or quantity <= 0:
            raise ValueError(f"Line {number}: expected 'SYMBOL quantity', got {line!r}.")
        symbol = fyers.nse_symbol(parts[0].upper())
        rows[symbol] = rows.get(symbol, 0.0) + quantity
    return [{"symbol": s, "quantity": q, "avg_price": None} for s, q in sorted(rows.items())]


def _now() -> datetime:
    """The current instant in IST; a seam so tests can pin the clock."""
    return datetime.now(IST)


def _journal_line(journal: dict) -> str | None:
    """The Telegram line that witnesses the journal: Telegram's own timestamp then proves how
    long the chain was, and its newest hash, when this message went out."""
    if journal["error"]:
        return (
            f"Forward journal FAILED: {journal['error']}. "
            "This week's signals may be unrecorded; rerun the job."
        )
    if not journal["recorded"]:
        return None
    count = len(journal["recorded"])
    chain = journal["head"]
    return (
        f"Forward journal: {count} new entr{'y' if count == 1 else 'ies'} recorded; "
        f"chain of {chain['entries']}, head {chain['hash'][:16]}."
    )


def _forward_score_line(run: str) -> str | None:
    """BL-024 Phase 2: the headline's newest scored week, one line in its Friday message (never a
    message of its own, BL-173). Final runs only; a failure is a line saying so, never a raise."""
    if run != "final":
        return None
    from . import forward_run

    try:
        return forward_run.headline_line()
    except Exception as error:
        return f"Forward score could not be computed: {type(error).__name__}: {error}"


def _execute_weekly_run(body: WeeklyRunBody) -> dict:
    """Evaluate every favourite and send the active one; the body of a weekly job."""
    from . import notify
    from .weekly import run_favorite_strategies, week_ending_on_or_before

    try:
        # Fyers when its token is valid, else Angel One; None runs on the public sources.
        creds = angelone.resolve_prices()
    except fyers.FyersCredentialsError:
        creds = None
    with open_catalog() as con:
        favorites_by_id = {item["id"]: item for item in runs_store.list_favorites(con)}
        favourite_groups = runs_store.list_groups(con)
    # `catalog`, not an open connection: the run refreshes prices over the network and runs a
    # backtest per favourite, minutes in all, and opens the catalog only around each store.
    outcomes = run_favorite_strategies(
        body.run, DATA_DIR, creds=creds, catalog=open_catalog, log=lambda _m: None
    )
    target_week = (
        pd.Timestamp(week_ending_on_or_before(datetime.now(IST).date()))
        if body.run == "final"
        else None
    )
    if target_week is not None:
        for outcome in outcomes:
            if outcome["result"] is not None or outcome["dataset"] == "etf":
                continue
            favorite = favorites_by_id[outcome["id"]]
            try:
                outcome["result"], outcome["blocked"] = _research_weekly_result(
                    favorite, target_week
                )
            except (HTTPException, ValueError, KeyError, FileNotFoundError) as error:
                outcome["result"] = None
                outcome["blocked"] = str(getattr(error, "detail", error))
    if body.run == "preview":
        _broad_live_previews(outcomes, favorites_by_id, favourite_groups, creds)
    outcomes += _group_outcomes(favourite_groups, outcomes, body.run)
    journal = _journal_weekly(body.run, outcomes, favorites_by_id, datetime.now(IST), target_week)
    journal_line = _journal_line(journal)
    active = next((outcome for outcome in outcomes if outcome["active"]), None)
    active_result = active["result"] if active is not None else None
    # B4: the Friday stock-ingest job re-runs this same orchestration after the regular
    # 16:45 final run, purely so Stock/Custom Index/Broad favourites get a chance once their
    # bhavcopy data lands. If the active favourite is an ETF strategy, that rerun has nothing
    # new to say — restricting it to the datasets it actually cares about avoids a duplicate
    # Telegram ping (or a spurious "blocked" warning for a favourite that isn't blocked, just
    # out of scope for this job).
    in_scope = body.only_if_active_dataset is None or (
        active is not None and active["dataset"] in body.only_if_active_dataset
    )
    # BL-051: a stock-based headline (Stock, Custom Index, Broad) gets its signal from the 19:30
    # stock-ingest rerun, once the bhavcopy is in. The 14:40 preview and 16:45 final cannot
    # evaluate it, and saying "blocked" twice every Friday is noise, not an alert.
    # Only when it is merely waiting for that data: a headline blocked for any other reason is
    # still reported, by every run.
    if (
        body.only_if_active_dataset is None
        and active is not None
        and active_result is None
        and active["dataset"] != "etf"
        and (active.get("awaiting_data") or _awaiting_data(active["blocked"]))
    ):
        in_scope = False
    blocked_note: Notification | None = None
    sent_main = False
    if active_result is not None:
        active_result.notification.run_url = notify.run_url()
        if body.send and in_scope:
            if journal_line:
                active_result.notification.body += f"\n\n{journal_line}"
            score_line = _forward_score_line(body.run)
            if score_line:
                active_result.notification.body += f"\n{score_line}"
            notify.send(active_result.notification)
            sent_main = True
    elif in_scope:
        # The silent-failure bug: previously this branch printed/returned a message but
        # never actually told anyone — a blocked active favourite meant no Telegram message
        # at all, scheduled or manual, with nothing to notice until a human went looking.
        blocked_note = _no_active_signal_notification(body.run, outcomes, active)
        if body.send:
            if journal_line:
                blocked_note.body += f"\n\n{journal_line}"
            notify.send(blocked_note)
            sent_main = True
    if body.send and journal_line and not sent_main:
        # e.g. the 19:30 stock-ingest rerun, which records the Stock/Broad favourites but does
        # not resend an ETF active favourite's signal: the new entries still need a witness.
        notify.send(
            Notification(
                "momentum-weekly",
                "error" if journal["error"] else "info",
                f"Momentum {body.run}: forward journal",
                journal_line,
                type="momentum.journal",
            )
        )
    # BL-051: keep what was (or would have been) sent, for This week's message card.
    message = (
        active_result.notification if active_result else blocked_note if blocked_note else None
    )
    if message is not None:
        # The message card is a convenience; the run has already done its job.
        with contextlib.suppress(OSError):
            this_week.save_message(
                this_week.state_dir(),
                week=(
                    journal_week_string(active_result.signal["week"])
                    if active_result is not None and (active_result.signal or {}).get("week")
                    else (journal_week_string(target_week) if target_week is not None else None)
                ),
                run=body.run,
                title=message.title,
                body=message.body,
                sent=sent_main,
                headline=active["name"] if active is not None else None,
            )
    return {
        "title": (
            active_result.notification.title
            if active_result
            else blocked_note.title
            if blocked_note
            else "Weekly strategies evaluated"
        ),
        "body": (
            active_result.notification.body
            if active_result
            else blocked_note.body
            if blocked_note
            else "Out of scope for this job; nothing sent."
        ),
        "severity": (
            active_result.notification.severity
            if active_result
            else blocked_note.severity
            if blocked_note
            else "info"
        ),
        "sent_to_telegram": body.send and in_scope,
        "signal": active_result.signal if active_result else None,
        "journal": journal,
        "strategies": [
            {
                "id": outcome["id"],
                "name": outcome["name"],
                "dataset": outcome["dataset"],
                "active": outcome["active"],
                "group": bool(outcome.get("group")),
                "blocked": outcome["blocked"],
                "title": outcome["result"].notification.title if outcome["result"] else None,
                "body": outcome["result"].notification.body if outcome["result"] else None,
                "signal": outcome["result"].signal if outcome["result"] else None,
            }
            for outcome in outcomes
        ],
    }


class _SingleFlightJob:
    """One background job at a time, executed off the request thread so the browser can
    leave the page. A second trigger while one is running attaches to it instead of racing
    a second job against the same shared files/Telegram chat. Only the latest job is kept, in
    memory - a service restart forgets it, which is fine for the weekly run (its signal is
    also saved to `momentum_signals`) and harmless for a stock sync (idempotent; just rerun
    it)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latest: dict | None = None

    def latest(self) -> dict | None:
        with self._lock:
            return dict(self._latest) if self._latest is not None else None

    def start(self, work: Callable[[], dict], extra_fields: dict) -> tuple[dict, bool]:
        with self._lock:
            if self._latest is not None and self._latest["status"] == "running":
                return dict(self._latest), False
            job = {
                "id": os.urandom(8).hex(),
                "status": "running",
                "started_at": datetime.now(IST).isoformat(timespec="seconds"),
                "finished_at": None,
                "result": None,
                "error": None,
                **extra_fields,
            }
            self._latest = job
            snapshot = dict(job)
        threading.Thread(target=self._execute, args=(job, work), daemon=True).start()
        return snapshot, True

    def _execute(self, job: dict, work: Callable[[], dict]) -> None:
        try:
            result, error = work(), None
        except Exception as exc:  # the job must always finish, or the UI spins forever
            result, error = None, f"{type(exc).__name__}: {getattr(exc, 'detail', exc)}"
        with self._lock:
            job["status"] = "failed" if error else "done"
            job["result"], job["error"] = result, error
            job["finished_at"] = datetime.now(IST).isoformat(timespec="seconds")


class _PreviewJobs:
    """Rebalance previews run off the request thread. A Broad preview can take minutes on a cold
    cache, and Cloudflare answers 524 for any request open longer than ~100 s, so the dashboard
    starts one (202) and polls it. In memory, newest `MAX_KEPT` kept; a restart forgets them."""

    MAX_KEPT = 20

    def __init__(
        self, run: Callable[[Any], dict] | None = None, *, latest_only: bool = False
    ) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}
        # What a job computes from its argument (default: a rebalance preview), looked up when the
        # job runs so a test can replace `rebalance_preview`.
        self._run = run
        # `latest_only`: one job computes at a time, and a job a newer one was started after
        # while it waited finishes at once as superseded (the page asks only for the newest).
        self._latest_only = latest_only
        self._serial = threading.Lock()
        self._newest: str | None = None

    def start(self, req: Any) -> dict:
        job = {
            "id": os.urandom(8).hex(),
            "status": "running",
            "started_at": datetime.now(IST).isoformat(timespec="seconds"),
            "finished_at": None,
            "result": None,
            "error": None,
            "error_status": None,
        }
        with self._lock:
            self._jobs[job["id"]] = job
            self._newest = job["id"]
            for old in list(self._jobs)[: -self.MAX_KEPT]:
                del self._jobs[old]
        target = self._execute_latest if self._latest_only else self._execute
        threading.Thread(target=target, args=(job, req), daemon=True).start()
        return dict(job)

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job is not None else None

    def _execute_latest(self, job: dict, req: Any) -> None:
        with self._serial:
            with self._lock:
                superseded = self._newest != job["id"]
                if superseded:
                    job["status"], job["error"] = "failed", "Superseded by a newer preview."
                    job["finished_at"] = datetime.now(IST).isoformat(timespec="seconds")
            if not superseded:
                self._execute(job, req)

    def _execute(self, job: dict, req: Any) -> None:
        result, error, error_status = None, None, None
        try:
            result = self._run(req) if self._run is not None else rebalance_preview(req)
        except HTTPException as exc:  # the same refusals the synchronous route gives
            error, error_status = str(exc.detail), exc.status_code
        except Exception as exc:  # the job must always finish, or the UI spins forever
            error, error_status = f"{type(exc).__name__}: {exc}", 500
        with self._lock:
            job["status"] = "failed" if error else "done"
            job["result"], job["error"], job["error_status"] = result, error, error_status
            job["finished_at"] = datetime.now(IST).isoformat(timespec="seconds")


PREVIEW_JOBS = _PreviewJobs()
# Your orders' "Preview for…": a favourite's orders against the same holdings, saved nowhere.
ORDER_PREVIEW_JOBS = _PreviewJobs(
    lambda favourite_id: _compute_orders("manual", favourite=favourite_id, preview=True),
    latest_only=True,  # stepping through the picker never stacks Broad rankings or logins
)
WEEKLY_JOBS = _SingleFlightJob()
LIVE_RULES_JOBS = _SingleFlightJob()
ORDERS_JOBS = _SingleFlightJob()
# Friday's orders planned early (tentative): `tentative_orders`, from the page's button.
TENTATIVE_JOBS = _SingleFlightJob()
STOCK_SYNC_JOBS = _SingleFlightJob()


def _run_options_overlay(body: dict) -> dict:
    from . import overlay_runs

    try:
        return overlay_runs.run_request(body)
    except (ValueError, LookupError, FileNotFoundError) as error:
        raise HTTPException(422, str(error)) from error


# BL-227: the Options overlay page's runs (a favourite re-run on F&O stocks takes minutes cold).
OVERLAY_JOBS = _PreviewJobs(_run_options_overlay)


def _run_overlay_starts(body: dict) -> dict:
    from . import overlay_runs

    try:
        return overlay_runs.starts_request(body)
    except (ValueError, LookupError, FileNotFoundError) as error:
        raise HTTPException(422, str(error)) from error


# The same settings started afresh on many days (the "Fresh starts" card; a run per start).
OVERLAY_STARTS_JOBS = _PreviewJobs(_run_overlay_starts)


class OverlayCustomStrategy(BaseModel):
    """BL-227: a custom Broad strategy on F&O stocks (`overlay_runs.CUSTOM_BASE` plus these)."""

    lookbacks: list[int] = Field([1, 4, 13, 26, 52], min_length=1, max_length=5)
    top_n: int = Field(10, ge=1, le=30)
    exit_rank: int = Field(20, ge=1, le=100)
    rebalance: Literal["weekly", "fortnightly", "monthly"] = "weekly"
    score: Literal["ranksum", "voladj"] = "ranksum"


class OptionsOverlayRequest(BaseModel):
    """BL-227: one Options overlay run (`options_overlay.Settings` plus the strategy)."""

    favourite_id: str | None = None
    custom: OverlayCustomStrategy | None = None  # instead of a favourite
    direction: Literal["calls", "puts", "mirror", "switch", "both"] = "calls"
    moneyness: Literal["ITM2", "ITM1", "ATM", "OTM1", "OTM2", "OTM3", "DELTA"] = "ATM"
    sizing: Literal["one_lot", "premium", "capital_share", "exposure"] = "one_lot"
    sizing_value: float | None = Field(None, gt=0)
    capital: float = Field(1_000_000.0, gt=0, le=1e9)
    n: int = Field(5, ge=1, le=30)
    min_sessions_left: int = Field(10, ge=1, le=60)
    min_oi_lots: int = Field(10, ge=0, le=1000)
    slippage: float | None = Field(None, ge=0, lt=0.5)
    tax: bool = True
    market_filter: Literal["nifty_200dma", "nifty_26w", "breadth"] = "nifty_200dma"
    put_share: float = Field(0.5, ge=0, le=1)
    start: str = "2020-01-01"
    end: str | None = None
    # profit booking: each `profit_step` rupees made, `withdraw_share` of it taken out
    profit_step: float | None = Field(None, gt=0)
    withdraw_share: float = Field(0.75, ge=0, le=1)
    refill: bool = True  # move taken-out money back when the account cannot pay for a pick
    hold: bool = False  # keep a contract while its stock is still picked
    delta_target: float = Field(0.6, ge=0.05, le=0.95)  # moneyness DELTA
    expiry_skip: int = Field(0, ge=0, le=2)
    stop: float | None = Field(None, gt=0, le=10)  # exit on a daily close this far down
    target: float | None = Field(None, gt=0, le=10)  # ... or this far up
    call_filter: Literal["none", "nifty_200dma", "nifty_26w", "breadth"] = "none"
    max_positions: int | None = Field(None, ge=1, le=50)
    max_weekly_premium: float | None = Field(None, gt=0, le=5)
    split: str | None = None  # train / test split day


class OverlayStartsRequest(OptionsOverlayRequest):
    """The page's settings started afresh with `capital` every `every_months` months, each run
    for `years` (`options_overlay.starts`)."""

    every_months: Literal[1, 3, 6] = 3
    years: int = Field(1, ge=1, le=3)
    washout: float = Field(0.2, gt=0, lt=1)  # a start washed out below this share of capital


class _BacktestJobs:
    """Backtest runs executed off the request thread, several at once, so the browser can leave
    the page (or start a second run) while one is still computing. Unlike `_SingleFlightJob` this
    keeps many jobs, in memory (a service restart forgets them; finished runs are also saved
    server-side by the dashboard). At most `MAX_CONCURRENT` compute at a time - the work is
    CPU-bound Python, so more only makes each slower - the rest wait as `queued`. A `fresh` run
    (`DATA.reset()`) runs alone: it waits for the others to finish and holds new ones back, so it
    never wipes caches out from under a run that is mid-computation."""

    MAX_CONCURRENT = 3
    MAX_KEPT = 30
    #: Finished jobs whose sections can still be fetched. A run's builders keep its result and
    #: price frames alive, so only the newest few do; older jobs keep their core result.
    MAX_PARTS = 4

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._jobs: OrderedDict[str, dict] = OrderedDict()
        self._active = 0
        self._fresh_waiting = 0
        self._fresh_running = False
        self._finished = 0  # counts finishes, to tell which runs are the newest

    @staticmethod
    def _public(job: dict, with_result: bool) -> dict:
        view = {k: v for k, v in job.items() if k != "result" and not k.startswith("_")}
        if with_result:
            view["result"] = job["result"]
        return view

    def get(self, job_id: str) -> dict | None:
        with self._cond:
            job = self._jobs.get(job_id)
            return self._public(job, True) if job is not None else None

    def parts_for(self, job_id: str) -> tuple[str, RunParts | None]:
        """("ok", parts), or why there are none: "missing" (no such job), the job's own status
        when it has not finished successfully, or "gone" (finished, but its sections were let
        go to make room for newer runs)."""
        with self._cond:
            job = self._jobs.get(job_id)
            if job is None:
                return "missing", None
            if job["status"] != "done":
                return job["status"], None
            parts = job.get("_parts")
            return ("ok", parts) if parts is not None else ("gone", None)

    def list(self) -> list[dict]:
        """Newest first, without the (large) results."""
        with self._cond:
            return [self._public(job, False) for job in reversed(self._jobs.values())]

    def start(
        self, work: Callable[..., dict | tuple[dict, RunParts]], fresh: bool, extra_fields: dict
    ) -> dict:
        with self._cond:
            job = {
                "id": os.urandom(8).hex(),
                "status": "queued",
                "fresh": fresh,
                "started_at": datetime.now(IST).isoformat(timespec="seconds"),
                "compute_started_at": None,
                "finished_at": None,
                "result": None,
                "error": None,
                # The step a running job has reached (see `Report`); None before and after.
                "stage": None,
                "stages": list(JOB_STAGES),
                # How long the computation took, in milliseconds (the timestamps are whole seconds).
                "compute_ms": None,
                "_parts": None,
                **extra_fields,
            }
            self._jobs[job["id"]] = job
            self._evict()
            if fresh:
                self._fresh_waiting += 1
            snapshot = self._public(job, False)
        threading.Thread(target=self._execute, args=(job, work, fresh), daemon=True).start()
        return snapshot

    def _evict(self) -> None:
        """Drop the oldest finished jobs beyond MAX_KEPT (never a queued/running one)."""
        for job_id in [j for j, v in self._jobs.items() if v["status"] in ("done", "failed")]:
            if len(self._jobs) <= self.MAX_KEPT:
                break
            del self._jobs[job_id]

    def _can_run(self, fresh: bool) -> bool:
        if self._fresh_running:
            return False
        if fresh:
            return self._active == 0
        return self._active < self.MAX_CONCURRENT and self._fresh_waiting == 0

    def _execute(
        self,
        job: dict,
        work: Callable[..., dict | tuple[dict, RunParts]],
        fresh: bool,
    ) -> None:
        with self._cond:
            self._cond.wait_for(lambda: self._can_run(fresh))
            self._active += 1
            if fresh:
                self._fresh_waiting -= 1
                self._fresh_running = True
            job["status"] = "running"
            job["compute_started_at"] = datetime.now(IST).isoformat(timespec="seconds")
        began = perf_counter()
        parts = None

        def report(stage: str) -> None:
            with self._cond:
                job["stage"] = stage

        try:
            # A job that wants to say how far it has got takes `report`; a plain callable does not.
            out = work(report) if _takes_report(work) else work()
            result, parts = out if isinstance(out, tuple) else (out, None)
            error = None
        except Exception as exc:  # the job must always finish, or the UI spins forever
            result, error = None, f"{type(exc).__name__}: {getattr(exc, 'detail', exc)}"
        with self._cond:
            job["status"] = "failed" if error else "done"
            job["stage"] = None
            job["compute_ms"] = round((perf_counter() - began) * 1000)
            job["result"], job["error"], job["_parts"] = result, error, parts
            job["finished_at"] = datetime.now(IST).isoformat(timespec="seconds")
            self._finished += 1
            job["_finished"] = self._finished
            self._release_old_parts()
            self._active -= 1
            if fresh:
                self._fresh_running = False
            self._cond.notify_all()

    def _release_old_parts(self) -> None:
        """Keep the sections of the `MAX_PARTS` jobs that finished most recently. Ordered by when
        they finished, not started: a slow run that ends last is the newest."""
        holders = sorted(
            (j for j in self._jobs.values() if j.get("_parts") is not None),
            key=lambda j: j["_finished"],
        )
        for job in holders[: max(0, len(holders) - self.MAX_PARTS)]:
            job["_parts"] = None


BACKTEST_JOBS = _BacktestJobs()


def _execute_stock_sync() -> dict:
    """B4: incremental bhavcopy fetch + shared-DB migrate, triggerable from the dashboard's
    Data panel instead of waiting for the Friday 19:30 IST job or a terminal. Calls the CLI's
    `stocks_sync` directly (same code the `mbt stocks sync` command and the launchd job run)
    rather than a second implementation."""
    from .cli import stocks_sync

    stocks_sync()
    return {"ok": True}


_SCHEDULED_RUNS = (
    # (run, label, scheduled hour, scheduled minute, log filename) — the hour/minute are
    # launchd's StartCalendarInterval values from the matching plist, used for B5's
    # "ran late" flag (see _schedule_entry below).
    ("orders", "Fri 09:35 IST", 9, 35, "launchd-weekly-orders.log"),
    ("preview", "Fri 14:40 IST", 14, 40, "launchd-weekly-preview.log"),
    ("final", "Fri 16:45 IST", 16, 45, "launchd-weekly-final.log"),
    ("stock-ingest", "Fri 19:30 IST", 19, 30, "launchd-weekly-stock-ingest.log"),
    ("journal-check", "Fri 21:00 IST", 21, 0, "launchd-weekly-journal-check.log"),
    ("live-rules", "Fri 21:30 IST", 21, 30, "launchd-weekly-live-rules.log"),
)
#: The scheduler's job id for each scheduled run (`apps/scheduler/src/jobs.ts`).
_SCHEDULER_JOB_IDS = {
    "orders": "momentum-orders",
    "preview": "momentum-preview",
    "final": "momentum-final",
    "stock-ingest": "momentum-stock-ingest",
    "journal-check": "momentum-journal-check",
    "live-rules": "momentum-live-rules",
}


def _scheduler_last_runs() -> dict[str, tuple[str | None, int | None]]:
    """(ended_at, exit_code) of each job's latest run in the scheduler's own history
    (`apps/scheduler`, SQLite at SCHEDULER_STATE_DIR), read-only. A log file's time moves when a
    run fails too, so only the exit code says whether it worked. Empty when there is none."""
    import sqlite3

    root = os.environ.get("SCHEDULER_STATE_DIR", "").strip() or str(
        Path.home() / "Library" / "Application Support" / "ai-trading-agent"
    )
    path = Path(root) / "scheduler.db"
    if not path.exists():
        return {}
    try:
        with contextlib.closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)) as db:
            rows = db.execute(
                "SELECT job, ended_at, exit_code FROM runs r WHERE id = "
                "(SELECT max(id) FROM runs WHERE job = r.job)"
            ).fetchall()
    except sqlite3.Error:
        return {}
    return {job: (ended, code) for job, ended, code in rows}


# A scheduled job fired more than this many minutes after its scheduled time (typically the
# laptop was asleep, per TODO.md 3.11.5's launchd caveat) is flagged "ran late" rather than
# silently treated as on time.
_LATE_THRESHOLD_MINUTES = 10


def _weekly_status(today: date | None = None) -> dict:
    """How far each weekly input has been ingested, the last saved signals, and when the
    scheduled jobs last ran - what the dashboard needs to explain a blocked strategy."""
    from .weekly import week_ending_on_or_before

    today = today or datetime.now(IST).date()
    target = pd.Timestamp(week_ending_on_or_before(today))

    def dataset(key: str, label: str, through, note: str, error: str | None = None) -> dict:
        return {
            "key": key,
            "label": label,
            "through": through.strftime("%Y-%m-%d") if through is not None else None,
            "ready": through is not None and through.normalize() >= target,
            "note": note,
            "error": error,
        }

    datasets = []
    try:
        datasets.append(
            dataset(
                "etf",
                "Index & ETF prices",
                DATA.get().index[-1],
                "Refreshed automatically by every weekly run (Fyers + public sources).",
            )
        )
    except HTTPException as error:
        datasets.append(
            dataset("etf", "Index & ETF prices", None, "Run `mbt fetch`.", str(error.detail))
        )
    stock_note = (
        "Used by Stock, Custom Index and Broad strategies. Refreshed automatically Fri "
        "19:30 IST, or update now with `mbt stocks sync` / the Data panel's refresh button."
    )
    try:
        datasets.append(
            dataset("stock", "NSE bhavcopy stock data", DATA.get_stock().last_week, stock_note)
        )
    except HTTPException as error:
        datasets.append(
            dataset("stock", "NSE bhavcopy stock data", None, stock_note, str(error.detail))
        )

    try:
        with read_catalog() as con:
            # epoch() rather than the TIMESTAMPTZ itself: returning a TIMESTAMPTZ to Python
            # makes DuckDB import pytz, which this package does not depend on.
            rows = con.execute(
                "SELECT week, run_kind, config_label, payload, epoch(generated_at) "
                "FROM momentum_signals ORDER BY generated_at DESC LIMIT 6"
            ).fetchall()
    except (FileNotFoundError, duckdb.CatalogException):  # no catalog / table yet: no signals
        rows = []
    signals = [
        {
            "week": f"{week:%Y-%m-%d}",
            "run": run_kind,
            # B6: prefer the saved favourite's name (display_name, since 2026-10-02) over the
            # engine's config-derived label; older rows saved before that have no
            # display_name, so label remains the fallback.
            "label": json.loads(payload).get("display_name", label),
            "generated_at": datetime.fromtimestamp(generated, IST).isoformat(timespec="seconds"),
        }
        for week, run_kind, label, payload, generated in rows
    ]

    schedule = []
    scheduler_runs = _scheduler_last_runs()
    for run, when, hour, minute, log_name in _SCHEDULED_RUNS:
        log = DATA_DIR / log_name
        last_ran_at = last_line = None
        ran_late_by_minutes = None
        if log.exists():
            ran_at = datetime.fromtimestamp(log.stat().st_mtime, IST)
            last_ran_at = ran_at.isoformat(timespec="seconds")
            lines = [line for line in log.read_text(errors="replace").splitlines() if line.strip()]
            last_line = lines[-1] if lines else None
            # B5: launchd only fires while the Mac is awake, so a run the schedule missed
            # fires late on wake with no catch-up marker of its own — this is the only way
            # to tell "ran on time" from "ran late because the laptop was asleep".
            scheduled_at = ran_at.replace(hour=hour, minute=minute, second=0, microsecond=0)
            delay = (ran_at - scheduled_at).total_seconds() / 60
            if delay > _LATE_THRESHOLD_MINUTES:
                ran_late_by_minutes = round(delay)
        ended_at, exit_code = scheduler_runs.get(_SCHEDULER_JOB_IDS[run], (None, None))
        schedule.append(
            {
                "run": run,
                "when": when,
                "last_ran_at": last_ran_at,
                "last_line": last_line,
                "ran_late_by_minutes": ran_late_by_minutes,
                # BL-051: the scheduler's verdict on its latest run of this job (None: unknown).
                "last_exit_code": exit_code,
                "last_exit_at": ended_at,
            }
        )

    return {
        "today": today.isoformat(),
        "target_week": target.strftime("%Y-%m-%d"),
        "datasets": datasets,
        "signals": signals,
        "schedule": schedule,
    }


def _rebalance_info(req: BacktestRequest, week: pd.Timestamp) -> dict:
    """Whether `week` is a rebalance week for this config, and the next one (BL-051). Monthly
    trades on the last Friday of the month only, as the engine does (`every` stays None)."""
    every = req.rebalance_every if req.rebalance == "weekly" else 1
    offset = req.rebalance_offset if every > 1 else 0
    if req.rebalance == "weekly" and every == 1:
        return {"on_cadence": True, "every": None, "offset": None, "next": None}
    on, following = analysis.rebalance_weeks(
        pd.Timestamp(week).normalize(), req.rebalance, every, offset
    )
    monthly = req.rebalance == "monthly"
    return {
        "on_cadence": on,
        "every": None if monthly else every,
        "offset": None if monthly else offset,
        "next": following.strftime("%Y-%m-%d") if following is not None else None,
    }


#: Reasons a stock-based favourite has no signal yet that only mean "its data lands at 19:30".
_AWAITING_DATA = ("is not processed yet", "Weekly ingest is not yet available")


def _awaiting_data(blocked: str | None) -> bool:
    return blocked is not None and any(reason in blocked for reason in _AWAITING_DATA)


def _group_outcomes(groups: list[dict], outcomes: list[dict], run: str) -> list[dict]:
    """One outcome per favourite group, combined from its members' outcomes (BL-051). A group
    whose members did not all produce a signal in this run is blocked, naming them."""
    from .forward_journal import week_string
    from .weekly import RunResult

    by_id = {outcome["id"]: outcome for outcome in outcomes}
    combined = []
    for group in groups:
        members = [by_id.get(member["id"]) for member in group["members"]]
        missing = [
            f"{member['name']}: {(outcome or {}).get('blocked') or 'not evaluated in this run'}"
            for member, outcome in zip(group["members"], members, strict=True)
            if outcome is None or outcome["result"] is None or outcome["result"].signal is None
        ]
        result, blocked, awaiting = None, None, False
        weeks = (
            {} if missing else {o["name"]: week_string(o["result"].signal["week"]) for o in members}
        )
        if missing or not members:
            blocked = (
                f"{len(missing)} of {len(group['members'])} sleeves have no signal: "
                + "; ".join(missing)
            )
            awaiting = all(
                outcome is not None and _awaiting_data(outcome["blocked"])
                for outcome in members
                if outcome is None or outcome["result"] is None
            )
        elif len(set(weeks.values())) > 1:
            # Never present a lagging sleeve's old portfolio as this week's.
            blocked = "The sleeves' signals are for different weeks: " + ", ".join(
                f"{name} {week}" for name, week in weeks.items()
            )
        else:
            week = next(iter(weeks.values()))
            signal = groups_mod.combine(
                group,
                [{"id": o["id"], "name": o["name"], "signal": o["result"].signal} for o in members],
                week,
            )
            result = RunResult(groups_mod.notification(signal, run), signal)
        combined.append(
            {
                "id": group["id"],
                "name": group["name"],
                "dataset": group["config"].get("dataset", "etf"),
                "active": group["active"],
                "result": result,
                "blocked": blocked,
                "awaiting_data": awaiting,
                "group": True,
            }
        )
    return combined


def _ist_now() -> datetime:
    """The clock the weekly orchestration reads (patched in tests)."""
    return datetime.now(IST)


def _headline_ids(outcomes: list[dict], groups: list[dict]) -> set[str]:
    """The headline favourite's id, or its sleeves' ids when the headline is a group."""
    for group in groups:
        if group.get("active"):
            return {member["id"] for member in group["members"]}
    return {o["id"] for o in outcomes if o["active"] and o["id"] is not None}


def _broad_live_previews(
    outcomes: list[dict],
    favorites_by_id: dict[str, dict],
    groups: list[dict],
    creds,
    *,
    now: datetime | None = None,
) -> None:
    """The 14:40 preview for a Broad headline: rank on Fyers live prices, held in memory only
    (the same path as the dashboard's rebalance preview), so the trades can be placed before
    the close instead of waiting for the 19:30 bhavcopy run. Only the headline: every other
    Broad favourite still gets its signal at 19:30, and each live run costs a full ranking.
    Fills `result`, or `blocked` with the reason (reported, since the headline is waiting on
    nothing else). Never journalled: a live-price preview is not a reproducible record."""
    now = (now or _ist_now()).astimezone(IST)
    headline = _headline_ids(outcomes, groups)
    market_open = _market_open(now)
    quotes_by_symbols: dict[tuple[str, ...], dict[str, float]] = {}
    for outcome in outcomes:
        if (
            outcome["id"] not in headline
            or outcome["dataset"] != "broad"
            or outcome["result"] is not None
            # Blocked for a real reason (a config error, say): keep that reason, it is reported.
            or not _awaiting_data(outcome["blocked"])
        ):
            continue
        if not market_open:
            # Off hours (or an exchange holiday) "live" quotes are the last session's prices; the
            # outcome stays exactly as it was, waiting for the 19:30 run, so it is not reported
            # (nor is a group made of such sleeves).
            continue
        outcome["journal"] = False
        outcome["awaiting_data"] = False
        if creds is None:
            outcome["blocked"] = (
                "Live Broad preview needs a Fyers token (or Angel One credentials in .env); log "
                "in from Broker logins or run `uv run mbt login`. The 19:30 run will still send "
                "the signal on closing prices."
            )
            continue
        favorite = favorites_by_id[outcome["id"]]
        try:
            outcome["result"] = _broad_live_weekly_result(favorite, creds, now, quotes_by_symbols)
            outcome["blocked"] = None
        except Exception as error:  # noqa: BLE001 - must never cost the run its other signals
            outcome["result"] = None
            reason = str(error) or type(error).__name__
            outcome["blocked"] = f"Live Broad preview failed: {reason}"


def _broad_live_weekly_result(
    favorite: dict,
    creds,
    now: datetime,
    quotes_by_symbols: dict[tuple[str, ...], dict[str, float]],
):
    """One Broad favourite's preview signal on live prices, shaped like `_research_weekly_result`
    so a group can combine it with its other sleeves."""
    from .weekly import RunResult

    config = dict(favorite["config"])
    req = BacktestRequest.model_validate(config)
    if req.broad_universe in LIVE_REFUSED_BROAD_UNIVERSES:
        raise ValueError(_LIVE_REFUSED_WHY[req.broad_universe])
    if split_every(req) > 1:  # All Fridays: no one portfolio for the engine to decide
        raise ValueError(analysis.SPLIT_SIGNAL_NOTE)
    symbols = tuple(sorted(set(rebalance.broad_quote_symbols(_broad_ranking(req)).values())))
    if symbols not in quotes_by_symbols:
        quotes_by_symbols[symbols] = fyers.quotes(list(symbols), creds)
    run = _broad_live_sentinel_run(req, quotes_by_symbols[symbols], now.date())
    outcome, week = run
    latest = _broad_engine_signal(req, run)
    result = outcome.result

    # The model portfolio before this week's trades: last week's weights, moved by this week's
    # live prices (the engine never trades its newest week, so the decision week's own row is
    # the portfolio after them).
    earlier = result.weights.index[result.weights.index < week]
    weights: dict[str, float] = {}
    if len(earlier):
        previous = earlier[-1]
        prices = outcome.ranking.prices
        moved = {}
        for name, weight in result.weights.loc[previous].items():
            if weight <= 1e-9:
                continue
            growth = 1.0
            if name in prices.columns and previous in prices.index and week in prices.index:
                before, after = prices.at[previous, name], prices.at[week, name]
                if pd.notna(before) and pd.notna(after) and before > 0:
                    growth = float(after / before)
            moved[name] = weight * growth
        total = sum(moved.values())
        if total > 0:
            weights = {name: round(value / total, 4) for name, value in moved.items()}
    equity = result.equity.loc[:week]
    rows = latest.get("rows", [])
    actionable = _actionable_rows(rows)
    signal = {
        "week": latest.get("week", week.strftime("%Y-%m-%d")),
        "label": favorite["name"],
        "rows": rows,
        "weights": weights,
        "target_weights": latest.get("target_weights"),
        "config": config,
        "rebalance": _rebalance_info(req, week),
        "sleeve_value": groups_mod.sleeve_value(
            [d.strftime("%Y-%m-%d") for d in equity.index],
            [float(v) if pd.notna(v) else None for v in equity.to_numpy()],
        ),
        "price_mode": "live",
    }
    lines = [f"Strategy: {favorite['name']} · dataset: broad"]
    lines.append(latest.get("explain", ""))
    if actionable:
        lines.extend(
            f"• {row.get('asset', 'Unknown')} — {row.get('action')} · rank {row.get('rank', '-')}"
            for row in actionable
        )
    else:
        lines.append("No trades this week.")
    lines.append(
        f"Ranked on {fyers.price_label(creds)} live prices at {now:%H:%M} IST, held in memory "
        "only. The final "
        "signal on closing prices follows after the 19:30 data sync."
    )
    note = Notification(
        "momentum-weekly",
        "action_required" if actionable else "info",
        f"Momentum PREVIEW — {favorite['name']} — week of {week:%d %b %Y}",
        "\n".join(line for line in lines if line),
        type="momentum.preview",
    )
    return RunResult(note, signal)


def _actionable_rows(rows: list[dict]) -> list[dict]:
    """The rows that are trades to place (not a hold, a capped position or a wait)."""
    return [
        row
        for row in rows
        if row.get("action")
        and str(row.get("action", "")).upper() not in {"HOLD", "AT CAP", "WAIT"}
    ]


def _research_weekly_result(favorite: dict, target_week: pd.Timestamp):
    """Evaluate one bhavcopy-backed favourite after its processed-week gate passes."""
    from .weekly import RunResult

    config = dict(favorite["config"])
    req = BacktestRequest.model_validate(config)
    stock = DATA.get_stock()
    if stock.last_week.normalize() < target_week.normalize():
        return None, (
            f"NSE bhavcopy-backed data is complete through {stock.last_week:%d %b %Y}; "
            f"the week ending {target_week:%d %b %Y} is not processed yet."
        )

    if req.dataset == "stock":
        payload = _stock_backtest(req)
    elif req.dataset == "custom_index":
        payload = _custom_index_backtest(req)
    elif req.dataset == "broad":
        core, lazy = _broad_parts(req, companion=False)
        if split_every(req) > 1:
            # An All Fridays config: its `latest` is the split note (no combined signal), and the
            # engine is never asked to decide the blend as if it were one portfolio.
            payload = _full(core, lazy)
        else:
            # The engine's own decision for the newest STORED week (a lagging outer-market series
            # can end the run itself a week earlier), so the run's own `latest` is not built.
            lazy.pop("latest", None)
            payload = _full(core, lazy)
            payload["latest"] = _broad_engine_signal(req)
    else:
        return None, f"Unsupported weekly dataset {req.dataset!r}."

    latest = payload.get("latest", {})
    if latest.get("split"):  # an All Fridays config: no combined signal, never "No trades"
        return None, analysis.SPLIT_SIGNAL_NOTE
    rows = latest.get("rows", [])
    actionable = _actionable_rows(rows)
    lines = [f"Strategy: {favorite['name']} · dataset: {req.dataset}"]
    if actionable:
        lines.extend(
            f"• {row.get('asset', 'Unknown')} — {row.get('action')} · rank {row.get('rank', '-')}"
            for row in actionable
        )
    else:
        lines.append("No trades this week.")
    lines.append(f"Data complete through {stock.last_week:%d %b %Y} (NSE bhavcopy).")
    # BL-024: the model portfolio at this week's close as weights of the whole portfolio, like the
    # ETF signal's `weights` - BEFORE this week's actions, which the engine never trades on its
    # newest week. The rest is idle cash.
    equity = (payload.get("series", {}).get("strategy") or [None])[-1]
    weights = {}
    if equity:
        for position in payload.get("open_positions", []):
            if position.get("value"):
                weights[position["asset"]] = round(position["value"] / equity, 4)
        idle = round(1 - sum(weights.values()), 4)
        if idle > 1e-4:
            weights[IDLE] = idle
    signal = {
        "week": latest.get("week", target_week.strftime("%Y-%m-%d")),
        "label": favorite["name"],
        "rows": rows,
        "weights": weights,
        "config": config,
        # BL-051: what a group needs to combine this sleeve with the others.
        # The engine's decision week (the newest stored one), which the rows are for.
        "rebalance": _rebalance_info(req, pd.Timestamp(latest.get("week", target_week))),
        "sleeve_value": groups_mod.sleeve_value(
            payload.get("series", {}).get("dates", []),
            payload.get("series", {}).get("strategy", []),
        ),
    }
    if latest.get("target_weights") is not None:
        signal["target_weights"] = latest["target_weights"]
    note = Notification(
        "momentum-weekly",
        "action_required" if actionable else "info",
        f"Momentum FINAL — {favorite['name']} — week of {target_week:%d %b %Y}",
        "\n".join(lines),
        type="momentum.final",
    )
    return RunResult(note, signal), None


def _browser_redirect(url: str, message: str) -> HTMLResponse:
    """Send the browser on to `url` with a page, not an HTTP redirect.

    The hosted dashboard reaches this API through OpenNext's external-rewrite proxy, whose
    fetch follows redirects itself: a 302 here was followed on the Worker, without the
    person's Cloudflare Access sign-in, so the login start came back as Access's 403 page, and
    a 302 to Fyers would have served Fyers' login page under the dashboard's address. A 200
    page passes through untouched and the browser makes the hop itself. Local `next dev`
    (http-proxy) passes either kind through, so this works there too."""
    href = html.escape(url, quote=True)
    target = json.dumps(url).replace("</", "<\\/")
    return HTMLResponse(
        "<!doctype html><meta charset=utf-8><title>Redirecting</title>"
        f'<meta http-equiv="refresh" content="0;url={href}">'
        f'<p>{html.escape(message)} <a href="{href}">Continue</a></p>'
        f"<script>location.replace({target})</script>",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


def create_app() -> FastAPI:
    app = FastAPI(title="Momentum backtest", docs_url="/api/docs")
    # Results are 0.4-2 MB of JSON that compresses ~4x; it matters once the dashboard reaches
    # this service over the tunnel (BL-002). The Fastify proxy's fetch() decompresses for itself.
    # Level 5, not Starlette's default 9: on a real 1.8 MB Broad result level 9 took 233 ms for
    # 0.25 MB and level 6 took 69 ms for 0.26 MB, and a cached re-run pays it on every response.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)

    # Local direct-mode dashboard preview: the normal Fastify OAuth flow stores
    # its token in broker_tokens. This API can run without Postgres, so it
    # uses the existing 0600 mbt token cache and the same Fyers auth-code flow.
    @app.get("/api/auth/fyers/status")
    def local_fyers_status() -> dict:
        load_repo_env()
        try:
            fyers._oauth_config()
            configured = True
        except fyers.FyersCredentialsError:
            configured = False
        credentials = None
        if configured:
            try:
                # Direct-mode dashboards still share the encrypted broker_tokens
                # row whenever Postgres is available; the local 0600 cache remains
                # only as the documented no-database fallback.
                credentials = fyers.resolve_credentials(prefer_dashboard=True)
            except fyers.FyersCredentialsError:
                credentials = None
        # A token inside its date window can still be dead (revoked, or reset early).
        revoked = credentials is not None and fyers.probe_token(credentials) == "rejected"
        connected = credentials is not None and not revoked
        expires_at = credentials.expires_at if credentials else None
        if revoked:
            expires_at = datetime.now(IST)  # shows "Expired", not a countdown
        return {
            "configured": configured,
            "connected": connected,
            "degraded": not connected,
            "needsReauth": not connected,
            "expiresAt": expires_at.isoformat() if expires_at else None,
            "appId": credentials.app_id if credentials else None,
            **({"revoked": True} if revoked else {}),
        }

    @app.get("/api/auth/fyers/start")
    def local_fyers_start(handoff: str = "") -> HTMLResponse:
        load_repo_env()
        try:
            _app_id, _secret, redirect_uri = fyers._oauth_config()
        except fyers.FyersCredentialsError as error:
            raise HTTPException(503, str(error)) from None
        # `handoff` marks a request that already came back from the central start URL. When
        # FYERS_REDIRECT_URI is the dashboard itself (no Fastify server running) that URL is
        # forwarded straight back here; without the marker the two redirected forever and the
        # browser showed a blank page. A returned request runs the local flow instead.
        if os.environ.get("DATABASE_URL", "").strip() and not handoff:
            callback = urllib.parse.urlparse(redirect_uri)
            central_start = urllib.parse.urlunparse(
                (callback.scheme, callback.netloc, "/api/auth/fyers/start", "", "handoff=1", "")
            )
            return _browser_redirect(central_start, "Taking you to the Fyers login…")
        url, state = fyers.build_auth_url()
        now = datetime.now(IST)
        with _LOCAL_OAUTH_LOCK:
            for old_state, expiry in list(_LOCAL_OAUTH_STATES.items()):
                if expiry <= now:
                    del _LOCAL_OAUTH_STATES[old_state]
            _LOCAL_OAUTH_STATES[state] = now + timedelta(minutes=10)
        return _browser_redirect(url, "Taking you to the Fyers login…")

    @app.get("/callback")
    @app.get("/api/auth/fyers/callback")
    def local_fyers_callback(state: str = "", auth_code: str = "", code: str = "") -> HTMLResponse:
        now = datetime.now(IST)
        with _LOCAL_OAUTH_LOCK:
            expiry = _LOCAL_OAUTH_STATES.pop(state, None)
        if not state or expiry is None or expiry <= now:
            raise HTTPException(400, "Fyers login state is missing, expired or already used.")
        actual_code = auth_code or code
        if not actual_code:
            raise HTTPException(400, "Fyers did not return an authorization code.")
        load_repo_env()
        try:
            creds = fyers.exchange_auth_code(actual_code)
            fyers.save_token(creds)
            # The dashboard card and resolve_credentials read broker_tokens first; without this
            # row a fresh login here would be invisible whenever DATABASE_URL is set.
            fyers.save_token_to_db(creds)
        except fyers.FyersCredentialsError as error:
            raise HTTPException(502, str(error)) from None
        return HTMLResponse(
            "<!doctype html><title>Fyers connected</title>"
            "<p>Fyers connected. You can return to the dashboard.</p>"
            "<script>setTimeout(() => window.close(), 1200)</script>",
            headers={"Cache-Control": "no-store"},
        )

    # BL-142: Kite, read-only. The Kite app's redirect URL is this service's /api/kite/callback
    # (http://127.0.0.1:8765/api/kite/callback), so a login finishes on the owner's laptop.
    def _kite_start() -> str:
        load_repo_env()
        try:
            state = secrets.token_urlsafe(16)
            url = kite.login_url(state)
        except kite.KiteCredentialsError as error:
            raise HTTPException(503, str(error)) from None
        now = datetime.now(IST)
        with _LOCAL_OAUTH_LOCK:
            for old_state, expiry in list(_KITE_LOGIN_STATES.items()):
                if expiry <= now:
                    del _KITE_LOGIN_STATES[old_state]
            _KITE_LOGIN_STATES[state] = now + timedelta(minutes=10)
        return url

    @app.get("/api/kite/status")
    def kite_status() -> dict:
        from . import holdings_store

        load_repo_env()
        creds = kite.cached_credentials() if kite.configured() else None
        alive = None
        if creds is not None:
            try:
                alive = kite.probe(creds)
            except RuntimeError:
                alive = None  # Kite unreachable: the token may still be good
        snapshot = None
        source = "paper"
        try:
            with read_catalog() as con:
                who = holdings_store.owner()
                source = holdings_store.settings(con, who)["holdings_source"]
                snapshot = holdings_store.latest_holdings(con, who, ("kite",))
        except (FileNotFoundError, duckdb.CatalogException):
            pass
        connected = creds is not None and alive is not False
        return {
            "configured": kite.configured(),
            "connected": connected,
            "expiresAt": creds.expires_at.isoformat() if creds and connected else None,
            "userId": creds.user_id if creds else None,
            "holdingsSource": source,
            "lastSnapshot": (
                {
                    "syncedAt": snapshot["synced_at"],
                    "cash": snapshot["cash"],
                    "symbols": len(snapshot["rows"]),
                    "excluded": sorted(
                        r["symbol"]
                        for r in snapshot["rows"]
                        if holdings_store.is_margin_symbol(r["symbol"])
                    ),
                }
                if snapshot
                else None
            ),
        }

    @app.post("/api/kite/login")
    def kite_login() -> dict:
        """The Kite login page to send the browser to (the dashboard card's button)."""
        return {"url": _kite_start()}

    @app.post("/api/kite/sync")
    def kite_sync() -> dict:
        """Read the Kite holdings and free cash now (read-only) and keep them as a snapshot,
        whatever the holdings source (the Trade book's Refresh from Kite, BL-200)."""
        from . import holdings_sync

        load_repo_env()
        try:
            return holdings_sync.sync("kite")
        except holdings_sync.LOGIN_ERRORS as error:
            raise HTTPException(409, f"No valid Kite login: {error}") from error
        except RuntimeError as error:
            raise HTTPException(502, str(error)) from error

    @app.get("/api/kite/start")
    def kite_start() -> RedirectResponse:
        """The same, as a redirect (`mbt kite login` opens this)."""
        return RedirectResponse(
            _kite_start(), status_code=302, headers={"Cache-Control": "no-store"}
        )

    @app.get("/api/kite/callback")
    def kite_callback(state: str = "", request_token: str = "", status: str = "") -> HTMLResponse:
        from . import kite_login

        now = datetime.now(IST)
        with _LOCAL_OAUTH_LOCK:
            expiry = _KITE_LOGIN_STATES.pop(state, None)
        if not state or expiry is None or expiry <= now:
            raise HTTPException(400, "Kite login state is missing, expired or already used.")
        if status != "success" or not request_token:
            raise HTTPException(400, "Kite did not complete the login.")
        load_repo_env()
        try:
            # Keeps the token and, when Kite is the holdings source, reads the holdings at once.
            note = kite_login.finish_login(request_token)
        except (kite.KiteCredentialsError, RuntimeError) as error:
            raise HTTPException(502, str(error)) from None
        return HTMLResponse(
            "<!doctype html><title>Kite connected</title>"
            f"<p>{html.escape(note)} You can return to the dashboard.</p>"
            "<script>setTimeout(() => window.close(), 1500)</script>",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/meta")
    def meta(dataset: Literal["etf", "stock", "custom_index", "broad"] = "etf") -> dict:
        if dataset == "stock":
            return _stock_meta()
        if dataset == "custom_index":
            return _custom_index_meta()
        if dataset == "broad":
            return _broad_meta()
        return _etf_meta()

    @app.get("/api/momentum-scores/live")
    def momentum_scores_live() -> dict:
        return _momentum_scores_live_payload()

    @app.get("/api/momentum-scores")
    def momentum_scores() -> dict:
        return _momentum_scores_payload()

    @app.get("/api/momentum-scores/stock/{symbol}")
    def momentum_scores_stock(symbol: str) -> dict:
        return _momentum_stock_payload(symbol)

    @app.get("/api/momentum-scores/stock/{symbol}/circuits")
    def momentum_scores_stock_circuits(symbol: str) -> dict:
        return _momentum_stock_circuits_payload(symbol)

    @app.get("/api/liquidity-preview")
    def liquidity_preview(
        min_turnover_cr: float = 1.0,
        floor_ratio: float = 0.25,
        min_price: float = 20.0,
        circuit: bool = True,
        circuit_run: int = 3,
        max_circuit_days: int | None = None,
        universe: Literal["total_market", "all_liquid", "turnover_rank"] = "total_market",
    ) -> dict:
        """What the Broad Momentum liquidity gate would do *right now* with these thresholds:
        how many Total Market stocks pass, and why each failing one failed. Cheap enough to call
        on every slider move (the heavy features are cached per catalog version)."""
        return _liquidity_preview_payload(
            liquidity_mod.LiquidityConfig(
                min_turnover_cr=min_turnover_cr,
                floor_ratio=floor_ratio,
                min_price=min_price,
                circuit=circuit,
                circuit_run=circuit_run,
                max_circuit_days=max_circuit_days,
            ),
            universe,
        )

    def _dispatch_parts(req: BacktestRequest, report: Report = _no_report) -> tuple[RunParts, bool]:
        """The run for this request (built, or the identical earlier one) and whether it was an
        earlier one. Nothing heavy beyond the core is built here: see run_parts.RunParts."""
        if req.fresh:
            DATA.reset()
        key = (input_version(), request_key(req))
        hit = DATA.cached_result(key)
        if hit is not None:
            return hit, True
        versions = saved_identity.versions_from_input(key[0], saved_identity.code_commit())
        builders = {
            "stock": _stock_parts,
            "broad": _broad_parts,
            "custom_index": _custom_index_parts,
        }
        core, lazy = builders.get(req.dataset, _etf_parts)(req, report)
        parts = RunParts(core, lazy, datetime.now(IST).isoformat(timespec="seconds"))
        # BL-052: what the result was computed from, so a saved run can say why it later moved.
        parts.versions = versions
        DATA.store_result(key, parts)
        return parts, False

    def _dispatch_backtest(req: BacktestRequest) -> dict:
        """The whole result, every section included: what the synchronous endpoint returns."""
        parts, hit = _dispatch_parts(req)
        return {
            **parts.full(),
            "cache": {"hit": hit, "computed_at": parts.computed_at},
            "versions": getattr(parts, "versions", None),
        }

    def _dispatch_job(req: BacktestRequest, report: Report) -> tuple[dict, RunParts]:
        """A job's result is the core plus the names of the sections still to fetch."""
        parts, hit = _dispatch_parts(req, report)
        result = {
            **parts.core,
            "cache": {"hit": hit, "computed_at": parts.computed_at},
            "versions": getattr(parts, "versions", None),
            "sections_available": list(parts.names),
        }
        return result, parts

    @app.post("/api/backtest")
    def backtest(req: BacktestRequest) -> dict:
        return _dispatch_backtest(req)

    @app.post("/api/backtest/jobs", status_code=202)
    def backtest_start_job(req: BacktestRequest) -> dict:
        """Same computation as `/api/backtest`, run in the background so the browser can leave
        the page or start more runs. Body validation (422) still happens here, up front; a failure
        during the computation lands in the job's `error`. Returns the job at once."""
        job = BACKTEST_JOBS.start(
            lambda report: _dispatch_job(req, report),
            req.fresh,
            {"dataset": req.dataset},
        )
        return {"job": job}

    @app.get("/api/backtest/jobs")
    def backtest_list_jobs() -> dict:
        return {"jobs": BACKTEST_JOBS.list()}

    @app.get("/api/backtest/jobs/{job_id}")
    def backtest_get_job(job_id: str) -> dict:
        job = BACKTEST_JOBS.get(job_id)
        if job is None:
            raise HTTPException(404, "backtest job not found (the service may have restarted)")
        return {"job": job}

    @app.get("/api/backtest/jobs/{job_id}/sections/{section}")
    def backtest_job_section(job_id: str, section: BacktestSection) -> dict:
        """One heavy part of a finished job's result (see run_parts.RunParts), built on the
        first request and kept: the same data the synchronous endpoint puts under that key."""
        state, parts = BACKTEST_JOBS.parts_for(job_id)
        if state == "missing":
            raise HTTPException(404, "backtest job not found (the service may have restarted)")
        if state == "gone":
            raise HTTPException(410, "this run's sections were released; run it again to load them")
        if state == "failed":
            raise HTTPException(409, "the run failed, so it has no sections")
        if parts is None:
            raise HTTPException(
                409, f"the run is still {state}; its sections exist once it is done"
            )
        if not parts.has(section):
            raise HTTPException(404, f"this run has no {section!r} section")
        try:
            return {"section": section, "data": parts.section(section)}
        except SectionReleased:
            raise HTTPException(
                410, "this run's sections were released; run it again to load them"
            ) from None

    @app.get("/api/saved-runs")
    def saved_runs(dataset: Literal["etf", "stock", "custom_index", "broad"] = "etf") -> list[dict]:
        # Read-only (`read_catalog`): the dashboard polls this, and a read-write connection
        # excludes every other request's (2026-10-07: `/api/meta` waited 8 s and more).
        try:
            with read_catalog() as con:
                return runs_store.list_runs(con, dataset)
        except (FileNotFoundError, duckdb.CatalogException):  # no catalog / no runs table yet
            return []

    @app.post("/api/saved-runs")
    def create_saved_run(body: SavedRunBody, background: BackgroundTasks) -> dict:
        versions = body.versions or {
            **saved_identity.versions_from_input(input_version(), saved_identity.code_commit()),
            "measured": "at_save",
        }
        with open_catalog() as con:
            record = runs_store.save_run(
                con,
                body.dataset,
                name=body.name,
                config=body.config,
                kpis=body.kpis,
                dates=body.dates,
                strategy=body.strategy,
                overlay=body.overlay,
                versions=versions,
            )
        # After the response: a slow Telegram must not hold up the dashboard's save.
        background.add_task(_alert_if_not_reproducible, record)
        return record

    @app.post("/api/saved-runs/groups")
    def create_saved_run_group(body: SavedRunGroupBody) -> dict:
        try:
            with open_catalog() as con:
                return runs_store.create_group(con, body.name, body.members)
        except runs_store.FavouriteError as error:
            raise HTTPException(409, str(error)) from error

    def _follow_all_fridays(
        run_id: str, *, status: str, active: bool = False, name: str | None = None
    ) -> dict | None:
        """Follow the strategy `run_id` belongs to on every Friday, if it is a split run that no
        one follows yet: the group's strategy record, or None when it is not (the caller then
        treats the request as an ordinary favourite change). The K sleeve backtests run with no
        catalog connection open. The record carries `followed_by`, the group that follows the
        run asked about, so a caller can tell a run that was already followed.

        A run already followed only ever raises its group (`all_fridays.raise_only`): the
        dashboard's star on the split run asks for "watching" and must not demote a Paper or
        Invested group or drop its headline."""
        try:
            with read_catalog() as con:
                plan = all_fridays.plan_for_new(con, run_id)
        except (FileNotFoundError, duckdb.CatalogException):
            return None
        if plan is None:
            return None
        try:
            if plan.group:  # followed already: only a raise goes to its group
                with open_catalog() as con:
                    found = runs_store.strategy_anchor(con, plan.group)
                    summary = found[1] if found else {}
                    raised, headline = all_fridays.raise_only(
                        runs_store.status_of(summary),
                        bool(summary.get("active", False)),
                        status,
                        active,
                    )
                    if raised is not None or headline is not None:
                        runs_store.update_run(con, plan.group, status=raised, active=headline)
                    group_strategy = runs_store.get_strategy(con, plan.group)
                    return {**group_strategy, "followed_by": plan.group} if group_strategy else None
            if status in runs_store.FOLLOWED:
                with read_catalog() as con:
                    runs_store.ensure_followed_slot(con)
            sleeves = all_fridays.run_sleeves(plan, sleeve_summary)
            with open_catalog() as con:
                group = all_fridays.follow(
                    con, plan, sleeves, status=status, active=active, name=name
                )
                return {
                    **(runs_store.get_strategy(con, group["id"]) or group),
                    "followed_by": group["id"],
                }
        except runs_store.FavouriteError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/saved-strategies/{run_id}/follow-all-fridays")
    def follow_all_fridays(run_id: str, body: FollowAllFridaysBody) -> dict:
        strategy = _follow_all_fridays(
            run_id, status=body.status, active=body.active, name=body.name
        )
        if strategy is None:
            raise HTTPException(
                409,
                "Only a run made with Fridays: All (split) that nobody follows yet can be "
                "followed on all Fridays.",
            )
        return strategy

    @app.patch("/api/saved-runs/{run_id}")
    def patch_saved_run(run_id: str, body: SavedRunUpdate) -> dict:
        changes = body.model_dump(exclude_none=True)
        if wants_follow(changes) and (
            followed := _follow_all_fridays(
                run_id,
                status=_follow_status(changes),
                active=bool(changes.get("active")),
            )
        ):
            return followed
        try:
            with open_catalog() as con:
                record = runs_store.update_run(
                    con,
                    run_id,
                    name=body.name,
                    overlay=body.overlay,
                    favorite=body.favorite,
                    active=body.active,
                    status=body.status,
                )
        except runs_store.FavouriteError as error:
            raise HTTPException(409, str(error)) from error
        if record is None:
            raise HTTPException(404, "saved run not found")
        return record

    @app.get("/api/favorite-strategies")
    def favorite_strategies() -> list[dict]:
        """The persisted candidates for the weekly scheduler and dashboard: every favourite, and
        each group with its members' records under `members` (BL-051). The headline is first."""
        try:
            with read_catalog() as con:
                groups = {group["id"]: group for group in runs_store.list_groups(con)}
                return [
                    groups.get(record["id"], record)
                    for record in runs_store.list_favorites(con, include_groups=True)
                ]
        except (FileNotFoundError, duckdb.CatalogException):  # no catalog / no runs table yet
            return []

    @app.delete("/api/saved-runs/{run_id}")
    def remove_saved_run(run_id: str) -> dict:
        try:
            with open_catalog() as con:
                found = runs_store.delete_run(con, run_id)
        except runs_store.FavouriteError as error:
            raise HTTPException(409, str(error)) from error
        if not found:
            raise HTTPException(404, "saved run not found")
        return {"ok": True}

    # --- saved strategies (BL-052): one per set of settings, with why a result moved ---------

    @app.get("/api/saved-strategies")
    def saved_strategies(
        dataset: Literal["etf", "stock", "custom_index", "broad"] | None = None,
    ) -> dict:
        try:
            with read_catalog() as con:
                return {
                    "strategies": runs_store.list_strategies(con, dataset),
                    "unreviewed": len(runs_store.list_changes(con, unreviewed=True)),
                    # The settings each dataset never reads, so the dashboard leaves them out
                    # when it says how a strategy differs from the defaults (and names it).
                    "ignored_fields": _IGNORED_FIELDS,
                }
        except (FileNotFoundError, duckdb.CatalogException):
            return {"strategies": [], "unreviewed": 0, "ignored_fields": _IGNORED_FIELDS}

    # Registered before `/{run_id}`: the static paths must not be read as a strategy id.
    @app.get("/api/saved-strategies/summary")
    def saved_strategies_summary() -> dict:
        """The Momentum tab's label: strategy count and moved results to review."""
        try:
            with read_catalog() as con:
                return runs_store.strategy_summary(con)
        except (FileNotFoundError, duckdb.CatalogException):
            return {"count": 0, "unreviewed": 0}

    @app.get("/api/saved-strategies/merge")
    def saved_strategies_merge_plan() -> dict:
        """The one-time merge as a dry run: what would be folded together. Writes nothing."""
        try:
            with read_catalog() as con:
                return runs_store.merge_plan(con)
        except (FileNotFoundError, duckdb.CatalogException):
            return {"merges": [], "conflicts": [], "runs": 0, "strategies": 0}

    @app.post("/api/saved-strategies/merge")
    def saved_strategies_merge() -> dict:
        with open_catalog() as con:
            return runs_store.apply_merge(con)

    @app.get("/api/saved-strategies/{run_id}")
    def saved_strategy(run_id: str) -> dict:
        try:
            with read_catalog() as con:
                strategy = runs_store.get_strategy(con, run_id)
        except (FileNotFoundError, duckdb.CatalogException):
            strategy = None
        if strategy is None:
            raise HTTPException(404, "saved strategy not found")
        return strategy

    @app.patch("/api/saved-strategies/{run_id}")
    def patch_saved_strategy(run_id: str, body: SavedStrategyUpdate) -> dict:
        changes = body.model_dump(exclude_none=True)
        if wants_follow(changes) and (
            followed := _follow_all_fridays(
                run_id,
                status=_follow_status(changes),
                active=bool(changes.get("active")),
            )
        ):
            return followed
        try:
            with open_catalog() as con:
                strategy = runs_store.update_strategy(
                    con, run_id, **body.model_dump(exclude_none=True)
                )
        except runs_store.FavouriteError as error:
            raise HTTPException(409, str(error)) from error
        if strategy is None:
            raise HTTPException(404, "saved strategy not found")
        return strategy

    @app.delete("/api/saved-strategies/{run_id}")
    def remove_saved_strategy(run_id: str) -> dict:
        try:
            with open_catalog() as con:
                found = runs_store.delete_strategy(con, run_id)
        except runs_store.FavouriteError as error:
            raise HTTPException(409, str(error)) from error
        if not found:
            raise HTTPException(404, "saved strategy not found")
        return {"ok": True}

    @app.get("/api/result-changes")
    def result_changes(unreviewed: bool = False) -> dict:
        """The result-change log (BL-052), newest first; `unreviewed=true` gives the Check and Not
        reproducible changes nobody has marked reviewed."""
        try:
            with read_catalog() as con:
                return {"changes": runs_store.list_changes(con, unreviewed=unreviewed)}
        except (FileNotFoundError, duckdb.CatalogException):
            return {"changes": []}

    @app.post("/api/result-changes/{change_id}/reviewed")
    def review_result_change(change_id: str, body: ResultChangeReview) -> dict:
        with open_catalog() as con:
            change = runs_store.mark_reviewed(con, change_id, body.reviewed_by)
        if change is None:
            raise HTTPException(404, "result change not found")
        return change

    @app.get("/api/alerts")
    def alerts_view() -> dict:
        """What needs a person right now (BL-051 Phase 5), computed from the checks the Telegram
        jobs run: an unclassified split, the headline's data not ready, a journal entry missing
        after its run, an unreviewed Check / Not reproducible result change, a live-money rule
        breached. Open alerts for the bell and the pop-up; `resolved` are those that cleared."""
        from . import alerts, live_rules

        return alerts.collect(
            now=_now(),
            catalog=read_catalog,
            weekly_status=lambda today: _weekly_status(today),
            live_rules_report=lambda: live_rules.load_last(this_week.state_dir()),
            state_dir=this_week.state_dir(),
        )

    @app.post("/api/weekly/run", status_code=202)
    def weekly_run(body: WeeklyRunBody) -> dict:
        """Manual trigger for the Friday signal (TODO.md 3.11.5): the same orchestration the
        launchd-scheduled `mbt weekly` CLI runs. Starts a background job and returns at once;
        the browser polls `/api/weekly/jobs/latest`, so leaving the page loses nothing. A run
        already in progress is returned instead of starting a second one (`started: false`)."""
        job, started = WEEKLY_JOBS.start(
            lambda: _execute_weekly_run(body), {"run": body.run, "send": body.send}
        )
        return {"started": started, "job": job}

    @app.get("/api/weekly/jobs/latest")
    def weekly_latest_job() -> dict:
        """The most recent manual run since this service started (null before the first)."""
        return {"job": WEEKLY_JOBS.latest()}

    @app.get("/api/weekly/status")
    def weekly_status() -> dict:
        return _weekly_status()

    @app.get("/api/week")
    def week_view(week: date | None = None) -> dict:
        return _week_view(week.isoformat() if week else None)

    @app.get("/api/live-rules")
    def live_rules_last() -> dict:
        """The latest live-money rules check (the 21:30 job's, or one run from here)."""
        from . import live_rules

        return {
            "report": live_rules.load_last(this_week.state_dir()),
            "job": LIVE_RULES_JOBS.latest(),
        }

    @app.post("/api/live-rules/run", status_code=202)
    def live_rules_run() -> dict:
        job, started = LIVE_RULES_JOBS.start(_run_live_rules_check, {})
        return {"job": job, "started": started}

    @app.get("/api/orders")
    def orders_view(week: date | None = None) -> dict:
        """Your orders (BL-051 Phase 3): settings, the latest holdings snapshot and its rules,
        every set of orders made for the week (default: this or the coming Friday), the job."""
        from . import holdings_store
        from .weekly import week_ending_on_or_before

        who = holdings_store.owner()
        target = week or week_ending_on_or_before(datetime.now(IST).date() + timedelta(days=6))
        empty = {
            "week": target.isoformat(),
            "settings": {"owner": who, **holdings_store.SETTINGS_DEFAULTS},
            "holdings": None,
            "rules": {},
            "orders": [],
            "job": ORDERS_JOBS.latest(),
            # Friday's orders planned early, when they are for this week (owner, 2026-11-05)
            "tentative": read_tentative(target.isoformat()),
            "tentative_job": TENTATIVE_JOBS.latest(),
            # the public key of the Kite app, for the "Open in Kite basket" form (no secret)
            "kite_api_key": os.environ.get("KITE_API_KEY", "").strip() or None,
        }
        try:
            with read_catalog() as con:
                settings = holdings_store.settings(con, who)
                return {
                    **empty,
                    "settings": settings,
                    "holdings": holdings_store.latest_holdings(
                        con, who, holdings_store.SNAPSHOT_SOURCES.get(settings["holdings_source"])
                    ),
                    "rules": holdings_store.rules(con, who),
                    # BL-142: options-margin holdings, excluded with no rule
                    "margin": {
                        "symbols": sorted(holdings_store.MARGIN_SYMBOLS),
                        "prefixes": list(holdings_store.MARGIN_PREFIXES),
                    },
                    "orders": holdings_store.orders_for(con, who, target.isoformat()),
                }
        except (FileNotFoundError, duckdb.CatalogException):  # no catalog / tables yet
            return empty

    @app.get("/api/lots")
    def lots_panel() -> dict:
        """This week's Lots panel (BL-142 Phase 4): the lot ledger with values and calendars.
        Read-only: no Kite read, no quote, no booking (`lots_view`)."""
        return lots_view()

    @app.get("/api/lots/rebalances")
    def lots_rebalances(
        from_: str | None = Query(None, alias="from"), to: str | None = None
    ) -> dict:
        """Trade book › Momentum's rebalance log (BL-200): one block per lot per due week.
        Read-only, from the Kite fills reconciliation (`forward_run.rebalance_log`)."""
        from . import forward_run

        for day in (from_, to):
            if day is not None:
                try:
                    date.fromisoformat(day)
                except ValueError:
                    raise HTTPException(422, f"Not a date: {day!r}") from None
        return forward_run.rebalance_log(from_, to)

    @app.post("/api/orders/run", status_code=202)
    def orders_run() -> dict:
        job, started = ORDERS_JOBS.start(lambda: _compute_orders("manual"), {})
        return {"job": job, "started": started}

    @app.post("/api/orders/tentative/run", status_code=202)
    def orders_tentative_run() -> dict:
        """The week's orders planned ahead (`tentative_orders`): no orders row, no lot booking."""
        job, started = TENTATIVE_JOBS.start(lambda: tentative_orders(), {})
        return {"job": job, "started": started}

    @app.post("/api/orders/preview/jobs", status_code=202)
    def orders_preview_start(body: OrderPreviewBody) -> dict:
        """The orders a favourite would make against the holdings Your orders reads, as one
        portfolio. Read-only: nothing is saved (`_compute_orders(preview=True)`)."""
        return ORDER_PREVIEW_JOBS.start(body.favourite)

    @app.get("/api/orders/preview/jobs/{job_id}")
    def orders_preview_job(job_id: str) -> dict:
        job = ORDER_PREVIEW_JOBS.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown preview job (the service may have restarted).")
        return job

    @app.put("/api/orders/settings")
    def orders_settings(body: OrderSettingsBody) -> dict:
        from . import holdings_store

        try:
            with open_catalog() as con:
                return holdings_store.save_settings(
                    con, holdings_store.owner(), **body.model_dump(exclude_none=True)
                )
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/api/holdings/sync")
    def holdings_sync() -> dict:
        """Read the owner's holdings (read-only) from the broker their holdings source names —
        Kite (with its free cash) or Fyers — and keep them as a new snapshot."""
        from . import holdings_store, holdings_sync

        load_repo_env()
        with open_catalog() as con:
            source = holdings_store.settings(con, holdings_store.owner())["holdings_source"]
        broker = holdings_sync.broker_source(source)
        try:
            return holdings_sync.sync(broker)
        except holdings_sync.LOGIN_ERRORS as error:
            raise HTTPException(409, f"No valid {broker.title()} login: {error}") from error
        except RuntimeError as error:
            raise HTTPException(502, str(error)) from error

    @app.post("/api/holdings/paste")
    def holdings_paste(body: PastedHoldingsBody) -> dict:
        from . import holdings_store

        try:
            rows = _parse_pasted_holdings(body.text)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        with open_catalog() as con:
            who = holdings_store.owner()
            holdings_store.save_holdings(con, who, "paste", rows)
            return holdings_store.latest_holdings(con, who) or {}

    @app.put("/api/holdings/rules")
    def holdings_rule(body: HoldingRuleBody) -> dict:
        from . import holdings_store

        with open_catalog() as con:
            who = holdings_store.owner()
            holdings_store.set_rule(con, who, body.symbol.upper(), body.treatment)
            return holdings_store.rules(con, who)

    @app.get("/api/journal/forward")
    def forward_journal_score() -> dict:
        """BL-024 Phases 2-3: the stored forward score and the real fills reconciled, live."""
        from . import forward_run

        return forward_run.view()

    @app.get("/api/journal")
    def forward_journal_view(week: str | None = None) -> dict:
        try:
            return _journal_view(week)
        except ValueError as error:  # an unparseable ?week=
            raise HTTPException(422, str(error)) from error

    @app.post("/api/weekly/stock-sync", status_code=202)
    def weekly_stock_sync() -> dict:
        """B4: manual 'Refresh stock data' trigger (bhavcopy fetch + shared-DB migrate) for
        the dashboard's Data panel — the same background-job pattern as `/api/weekly/run`."""
        job, started = STOCK_SYNC_JOBS.start(_execute_stock_sync, {})
        return {"started": started, "job": job}

    @app.get("/api/weekly/stock-sync/jobs/latest")
    def weekly_stock_sync_latest_job() -> dict:
        return {"job": STOCK_SYNC_JOBS.latest()}

    @app.get("/api/stock-actions")
    def stock_action_suggestions() -> dict:
        with open_catalog(read_only=True) as con:
            return stock_actions.review_snapshot(con)

    @app.post("/api/stock-actions/review")
    def review_stock_action(body: StockActionReviewBody) -> dict:
        if body.decision != "crash" and body.factor is None:
            raise HTTPException(422, "Enter the new-share multiplier for a split or bonus.")
        if body.decision != "crash" and not (body.source_url or body.note):
            raise HTTPException(422, "Add a source URL or a note for the confirmed factor.")
        with open_catalog() as con:
            baseline = con.execute(
                "SELECT manual_review_after FROM stock_action_scan_state WHERE id=1"
            ).fetchone()
            if baseline is None or body.ex_date <= baseline[0]:
                raise HTTPException(
                    422, "Dashboard review is for new events after the historical audit."
                )
            try:
                stock_actions.save_review(
                    con,
                    symbol=body.symbol.upper().strip(),
                    ex_date=body.ex_date,
                    decision=body.decision,
                    factor=body.factor,
                    source_url=body.source_url,
                    note=body.note,
                )
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
        return {"ok": True}

    @app.post("/api/rebalance-preview")
    def preview(req: RebalanceRequest) -> dict:
        return rebalance_preview(req)

    @app.get("/api/options-overlay/strategies")
    def options_overlay_strategies() -> dict:
        """BL-227: the Broad favourites the Options overlay can re-run on F&O stocks, and the F&O
        lake's newest day (None when the lake has no F&O files)."""
        from . import options_overlay, overlay_runs

        try:
            newest = options_overlay.LAKE.newest
        except FileNotFoundError:
            newest = None
        return {"strategies": overlay_runs.strategies(), "data_through": newest}

    @app.get("/api/options-overlay/sweeps")
    def options_overlay_sweeps() -> dict:
        """BL-229: the overlay sweeps on disk, with how far each has got."""
        from . import overlay_sweep

        return {"sweeps": overlay_sweep.list_sweeps()}

    @app.get("/api/options-overlay/sweeps/{name}")
    def options_overlay_sweep(name: str) -> dict:
        from . import overlay_sweep

        try:
            return {"name": name, "rows": overlay_sweep.read_sweep(name)}
        except LookupError as error:
            raise HTTPException(404, str(error)) from error

    @app.post("/api/options-overlay/jobs", status_code=202)
    def start_options_overlay(req: OptionsOverlayRequest) -> dict:
        return OVERLAY_JOBS.start(req.model_dump())

    @app.get("/api/options-overlay/jobs/{job_id}")
    def options_overlay_job(job_id: str) -> dict:
        job = OVERLAY_JOBS.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown overlay run (the service may have restarted).")
        return job

    @app.post("/api/options-overlay/starts/jobs", status_code=202)
    def start_overlay_starts(req: OverlayStartsRequest) -> dict:
        return OVERLAY_STARTS_JOBS.start(req.model_dump())

    @app.get("/api/options-overlay/starts/jobs/{job_id}")
    def overlay_starts_job(job_id: str) -> dict:
        job = OVERLAY_STARTS_JOBS.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown starts run (the service may have restarted).")
        return job

    @app.post("/api/rebalance-preview/jobs", status_code=202)
    def start_preview_job(req: RebalanceRequest) -> dict:
        return PREVIEW_JOBS.start(req)

    @app.get("/api/rebalance-preview/jobs/{job_id}")
    def preview_job(job_id: str) -> dict:
        job = PREVIEW_JOBS.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown preview job (the service may have restarted).")
        return job

    return app


app = create_app()
