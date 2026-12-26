"""Fallback weekly top-up via Fyers when NSE's bhavcopy/corporate-actions feed is
unreachable (TODO.md 3.11.16 — see nse.py's module docstring for why NSE itself can be
down for days at a time: Akamai's bot detection, not a permanent block).

**This is a stopgap, not a second data source for the survivorship-free stock layer.**
Fyers has no corporate-actions feed, so it cannot produce a correct total-return price —
only a plain close. The rows this writes use that plain close for BOTH the `tr` and
`price` kinds in `stock_weekly_prices`, which is wrong by exactly the dividend/split
amount for any company that had a corporate action during the gap week (rare for any one
name in any one week). This is an acceptable, bounded, TEMPORARY error because every
table this touches is wholesale-replaced (DELETE + re-insert of the whole table, see
`db_migrate.import_stock_weekly`), never merged, by the next successful `mbt stocks
sync`/`stocks fetch` — so a top-up row never outlives the next real sync.

`run_fyers_topup` covers the Nifty 50 "stock" dataset (`stock_weekly_prices`/
`stock_membership_weekly`). `run_fyers_topup_total_market` covers Broad Momentum/Custom
Index's much larger ~755-symbol Total Market pool (`bars_1d_stock`) the same way, but
writes real daily OHLCV bars (Fyers gives a full bar, not just a close) tagged
`synthetic_close=True` — the same flag `stocks/adjust.py`'s own archive-gap fill already
uses, so the existing guard/stats pipeline (`stocks/guards.py`) already knows to treat
these specially rather than flagging them as suspicious price jumps. Both top-ups write
directly into the shared catalog, bypassing `daily.parquet`/`adjust.build_all` entirely —
intentional, since that pipeline needs NSE's corporate-actions feed to run correctly and
this only exists because that feed is down.
"""

from __future__ import annotations

import csv
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from trading_data import lake
from trading_data.db import data_root

from .. import db_migrate, fyers
from ..db_read import open_catalog
from ..weekly import IST, week_ending_on_or_before

CURATED_DIR = Path(__file__).parent / "curated"

#: Matches `db_migrate.migrate_stock_bars`'s own output shape exactly (daily.parquet's
#: DAILY_SCHEMA with `symbol` replaced by `instrument_id`) — anything else here would
#: silently create a `bars_1d_stock` partition file the DuckDB view can't read back the
#: same way as the rest.
_BARS_1D_STOCK_SCHEMA = pa.schema(
    [
        pa.field("instrument_id", pa.int64(), nullable=False),
        pa.field("date", pa.date32(), nullable=False),
        pa.field("series", pa.string(), nullable=False),
        pa.field("isin", pa.string(), nullable=True),
        pa.field("open", pa.float64(), nullable=False),
        pa.field("high", pa.float64(), nullable=False),
        pa.field("low", pa.float64(), nullable=False),
        pa.field("close", pa.float64(), nullable=False),
        pa.field("prevclose", pa.float64(), nullable=False),
        pa.field("volume", pa.int64(), nullable=False),
        pa.field("turnover", pa.float64(), nullable=False),
        pa.field("synthetic_close", pa.bool_(), nullable=False),
    ]
)


@dataclass
class TopUpResult:
    week: pd.Timestamp
    companies_updated: int
    companies_skipped: list[str]  # company_id with no Fyers symbol or no fetchable price


@dataclass
class MarketTopUpResult:
    through: pd.Timestamp
    symbols_updated: int
    rows_written: int
    symbols_skipped: list[str]  # no fetchable Fyers price for the whole gap


def _current_aliases() -> dict[str, str]:
    """company_id -> its current (non-superseded) NSE symbol: the alias row whose `to`
    column is blank, one per company_id, same source `stocks/adjust.py` uses."""
    aliases: dict[str, str] = {}
    with (CURATED_DIR / "aliases.csv").open() as f:
        for row in csv.DictReader(f):
            if not row["to"].strip():
                aliases[row["company_id"]] = row["symbol"]
    return aliases


def _current_members(con) -> list[str]:
    """company_id list for the latest known membership week — carried forward as this
    week's membership too (Nifty 50 reconstitution is quarterly, not weekly, so this is
    correct in every ordinary week)."""
    rows = con.execute(
        "SELECT company_id FROM stock_membership_weekly "
        "WHERE week = (SELECT max(week) FROM stock_membership_weekly) AND is_member"
    ).fetchall()
    return [r[0] for r in rows]


#: How far back a sync looks for sessions a stock missed: far enough to reach the last day NSE's own
#: files gave (25 Sep 2026) for a stock first covered months later, whose price then is the check
#: that no split happened in between (`_fillable`).
HOLE_DAYS = 120
#: How long one pass over the market may ask for prices. The scheduler stops the job at 120 minutes
#: and the rows are written at the end, so a source that goes on refusing (Angel One) must not take
#: the prices already fetched down with it.
PASS_LIMIT_S = 75 * 60
#: Stocks that gave nothing are asked once more after this pause: Angel One refuses requests in
#: bursts, and a stock skipped for that is not one without prices.
RETRY_PAUSE_S = 60
#: How long one sync may wait out Angel One's rate limit in all.
RATE_BUDGET_S = 20 * 60


def _patient(creds: fyers.Credentials) -> None:
    """Let the Angel One stand-in, when it serves the prices, wait out a rate limit."""
    source = fyers.substitute(creds)
    if source is not None:
        source.rate_budget_s = RATE_BUDGET_S


def _with_second_pass(names: list[str], fetch, limit_s: float = PASS_LIMIT_S) -> list[str]:
    """Call `fetch(name)` (True when it gave data) for each name, then once more for those that
    gave nothing; the names still without data. After `limit_s` no further name is asked."""
    stop = time.monotonic() + limit_s
    left = names
    for attempt in range(2):
        if time.monotonic() >= stop:
            break
        if attempt and left:
            time.sleep(RETRY_PAUSE_S)
        failed = []
        for i, name in enumerate(left):
            if time.monotonic() >= stop:
                failed += left[i:]
                break
            try:
                ok = fetch(name)
            except Exception:  # noqa: BLE001 - one bad symbol must not fail the whole top-up
                ok = False
            finally:
                time.sleep(fyers.PAUSE_S)
            if not ok:
                failed.append(name)
        left = failed
    return left


#: A vendor's price this far from the stored one on the same day has been adjusted since for a
#: split or bonus (the smallest usual one, 1:10, moves it 9 %).
SAME_PRICE = 0.05


def _missed_sessions(
    con, symbols: list[str], today: date
) -> tuple[dict[str, set[date]], dict[str, dict[date, float]]]:
    """Each symbol's sessions of the last `HOLE_DAYS` days that other stocks have a bar for and it
    does not. Without this a stock skipped one week kept that hole for good: the next sync started
    after the newest stored day (128 stocks lost 7-11 Dec 2026 that way). Also the closes stored in
    that time, per symbol (`_fillable`)."""
    since = today - timedelta(days=HOLE_DAYS)
    have: dict[str, dict[date, float]] = {}
    sessions: set[date] = set()
    for symbol, day, close in con.execute(
        "SELECT i.symbol, b.date, b.close FROM bars_1d_stock b "
        "JOIN instruments i USING (instrument_id) WHERE b.date >= ?",
        [since],
    ).fetchall():
        have.setdefault(symbol, {})[day] = close
        sessions.add(day)
    return {s: gap for s in symbols if (gap := sessions - have.get(s, {}).keys())}, have


def _fillable(gap: set[date], stored: dict[date, float], bars: pd.DataFrame) -> set[date]:
    """The missed days that may be filled from `bars`. The lake keeps prices as traded and the
    reader applies splits, but a vendor may restate its history after one: a day is left empty when
    the last stored day before it no longer has the price stored then."""
    vendor = {day.date(): float(close) for day, close in bars["close"].items()}
    out = set()
    for day in gap:
        before = max((d for d in stored if d < day), default=None)
        if before is None or (
            before in vendor and abs(vendor[before] / stored[before] - 1) <= SAME_PRICE
        ):
            out.add(day)
    return out


def run_fyers_topup(creds: fyers.Credentials, *, now: date | None = None) -> TopUpResult | None:
    """Fill the gap between `stock_weekly_prices`'s latest week and this week's Friday
    with a plain-price proxy, for every currently-listed Nifty 50 company. Returns None
    if the data is already current (nothing to do) — callers should treat that the same
    as success.
    """
    _patient(creds)
    today = now or pd.Timestamp.now(IST).date()
    target_week = week_ending_on_or_before(today)

    # Three steps, the catalog open only for the first and the last: the Fyers calls between
    # them take minutes (a pause per symbol), and `obt daily` / `tdata` wait on the catalog.
    with open_catalog() as con:
        last_week_row = con.execute("SELECT max(week) FROM stock_weekly_prices").fetchone()
        last_week = last_week_row[0] if last_week_row else None
        if last_week is not None and pd.Timestamp(last_week).normalize() >= pd.Timestamp(
            target_week
        ):
            return None  # already current — no top-up needed
        members = _current_members(con)

    aliases = _current_aliases()
    fetch_start = (
        pd.Timestamp(last_week).date() + timedelta(days=1)
        if last_week is not None
        else target_week - timedelta(days=7)
    )

    unknown = [c for c in members if c not in aliases]
    rows: list[tuple[str, float]] = []

    def fetch(company_id: str) -> bool:
        symbol = f"NSE:{aliases[company_id]}-EQ"
        closes = fyers.daily_closes(symbol, fetch_start, today, creds)
        if closes.empty:
            return False
        rows.append((company_id, float(closes.iloc[-1])))
        return True

    skipped = unknown + _with_second_pass([c for c in members if c in aliases], fetch)

    with open_catalog() as con:
        for kind in ("tr", "price"):
            con.execute(
                "DELETE FROM stock_weekly_prices WHERE kind = ? AND week = ?",
                [kind, target_week],
            )
            con.executemany(
                "INSERT INTO stock_weekly_prices (company_id, kind, week, close) "
                "VALUES (?, ?, ?, ?)",
                [(company_id, kind, target_week, close) for company_id, close in rows],
            )
        con.execute("DELETE FROM stock_membership_weekly WHERE week = ?", [target_week])
        con.executemany(
            "INSERT INTO stock_membership_weekly (company_id, week, is_member) VALUES (?, ?, ?)",
            [(company_id, target_week, True) for company_id in members],
        )

    return TopUpResult(
        week=pd.Timestamp(target_week), companies_updated=len(rows), companies_skipped=skipped
    )


#: A company outside the Total Market list is kept current when its median day over the last year
#: was worth at least this. Far below the followed strategies' own gate (Rs 2 crore), so a stock
#: that grows into the gate already has its prices.
MIN_TYPICAL_TURNOVER = 2_500_000
#: How far back a company may have traded last and still be asked for.
ACTIVE_DAYS = 365


def _wanted_symbols(con, listed: set[str], today: date) -> tuple[list[str], dict[str, str]]:
    """The symbols to keep current, most traded first (a run cut short by a rate limit loses the
    smallest), and each one's last known ISIN. The Total Market list alone is not enough: the
    `turnover_rank` universe is the 750 most-traded stocks of the year before (113 of them were
    not on the list in 2026) and `all_liquid` is every tradable company, and both quietly lost
    those stocks from 28 Sep 2026, when NSE's own files stopped."""
    rows = con.execute(
        "SELECT i.symbol, median(b.turnover), "
        "       arg_max(b.isin, b.date) FILTER (b.isin IS NOT NULL) "
        "FROM bars_1d_stock b JOIN instruments i USING (instrument_id) "
        "WHERE b.date >= ? GROUP BY 1",
        [today - timedelta(days=ACTIVE_DAYS)],
    ).fetchall()
    typical = {symbol: turnover or 0.0 for symbol, turnover, _ in rows}
    isins = {symbol: isin for symbol, _, isin in rows if isin}
    traded = {
        symbol
        for symbol, turnover in typical.items()
        if turnover >= MIN_TYPICAL_TURNOVER and isins.get(symbol, "").startswith("INE")
    }
    wanted = sorted(listed | traded, key=lambda s: (-typical.get(s, 0.0), s))
    return wanted, isins


def run_fyers_topup_total_market(
    creds: fyers.Credentials,
    categories_data_dir: Path,
    *,
    now: date | None = None,
) -> MarketTopUpResult | None:
    """Fill the gap in `bars_1d_stock` for the current Total Market pool (~755 symbols) and
    every other reasonably traded company (`_wanted_symbols`) — what Broad Momentum/Custom
    Index actually read from
    (`categories/prices.py::load_daily_prices`), as opposed to `run_fyers_topup`'s Nifty
    50-only `stock_weekly_prices`. Returns None if already current. Can take several
    minutes (one Fyers request per symbol, throttled at `fyers.PAUSE_S`)."""
    from ..categories.broad import total_market_members_by_year

    _patient(creds)
    today = now or pd.Timestamp.now(IST).date()
    root = data_root()

    # DuckDB allows only one open connection per process against a given catalog file
    # with a given read-only/read-write configuration — this gate check must close its
    # own connection before `total_market_members_by_year` opens its (read-only) one,
    # and that in turn must close before the write connection below opens, or all three
    # collide with `ConnectionException: ... different configuration`.
    with open_catalog() as con:
        last_date_row = con.execute("SELECT max(date) FROM bars_1d_stock").fetchone()
        last_date = last_date_row[0] if last_date_row else None

    members_by_year = total_market_members_by_year(categories_data_dir)
    with open_catalog() as con:
        symbols, isins = _wanted_symbols(con, members_by_year[max(members_by_year)], today)
        missed, closes = _missed_sessions(con, symbols, today)
    if last_date is not None and pd.Timestamp(last_date).normalize() >= pd.Timestamp(today):
        symbols = [s for s in symbols if s in missed]
        if not symbols:
            return None  # already current — no top-up needed
    fetch_start = (
        pd.Timestamp(last_date).date() + timedelta(days=1)
        if last_date is not None
        else today - timedelta(days=7)
    )

    new_rows: list[dict] = []

    def fetch(symbol: str) -> bool:
        gap = missed.get(symbol, set())
        stored = closes.get(symbol, {})
        start = min(gap | {fetch_start})
        if gap:  # from the last stored day before the hole, to compare its price
            start = max((d for d in stored if d < start), default=start)
        bars = fyers.daily_ohlcv(f"NSE:{symbol}-EQ", start, today, creds)
        if bars.empty:
            return False
        gap = _fillable(gap, stored, bars)
        for day, row in bars.iterrows():
            if day.date() < fetch_start and day.date() not in gap:
                continue  # a stored bar is never replaced
            new_rows.append(
                {
                    "symbol": symbol,
                    "date": day.date(),
                    "series": "EQ",
                    # Kept, so the whole-market universe (ISIN "INE...") still counts the
                    # stock in a year that has only top-up rows.
                    "isin": isins.get(symbol),
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    # No real previous-close source here; the prior row's open is the
                    # best available same-fetch proxy rather than leaving it null (the
                    # lake schema requires a value).
                    "prevclose": float(row["open"]),
                    "volume": int(row["volume"]),
                    "turnover": float(row["close"]) * float(row["volume"]),
                    "synthetic_close": True,
                }
            )
        return True

    skipped = _with_second_pass(symbols, fetch)

    if not new_rows:
        return MarketTopUpResult(
            through=pd.Timestamp(today), symbols_updated=0, rows_written=0, symbols_skipped=skipped
        )

    with open_catalog() as con:
        updated_symbols = sorted({r["symbol"] for r in new_rows})
        instrument_ids = db_migrate.register_stock_instruments(con, updated_symbols, CURATED_DIR)
        for r in new_rows:
            r["instrument_id"] = instrument_ids[r.pop("symbol")]

        by_year: dict[int, list[dict]] = {}
        for r in new_rows:
            by_year.setdefault(r["date"].year, []).append(r)

        for year, rows in by_year.items():
            path = lake.bars_1d_stock_path(root, year)
            new_table = pa.Table.from_pylist(rows, schema=_BARS_1D_STOCK_SCHEMA)
            if path.exists():
                existing = pq.read_table(path, schema=_BARS_1D_STOCK_SCHEMA)
                # Drop any existing (instrument, date) rows this top-up is about to
                # rewrite, so a re-run of the same gap never duplicates rows.
                new_keys = {(r["instrument_id"], r["date"]) for r in rows}
                keep = [
                    (iid, d) not in new_keys
                    for iid, d in zip(
                        existing.column("instrument_id").to_pylist(),
                        existing.column("date").to_pylist(),
                        strict=True,
                    )
                ]
                existing = existing.filter(pa.array(keep))
                combined = pa.concat_tables([existing, new_table])
            else:
                combined = new_table
            lake.write_parquet(combined, path)

    return MarketTopUpResult(
        through=pd.Timestamp(today),
        symbols_updated=len(updated_symbols),
        rows_written=len(new_rows),
        symbols_skipped=skipped,
    )
