"""BL-265 (sell sooner than buying, weekly sell-only checks) and BL-266 (when to add the weekly
Rs 10,000) on the headline's four Broad sleeves.

Rules and pass/kill thresholds: search_spaces/bl265_criteria.json and bl266_criteria.json. Research
only: the engine's buffer loop is patched in this process, no product code changes.

    python scripts/bl265_sells_and_deposits.py sleeve <1-4 ...> --out DIR [--validate-only]
    python scripts/bl265_sells_and_deposits.py report --out DIR
    python scripts/bl265_sells_and_deposits.py deposits --out DIR
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import pickle
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from momentum_backtesting import api, engine, monday_fills, runs_store, sweep
from momentum_backtesting.categories import broad, daily_moves
from momentum_backtesting.choose import ensemble_curve
from momentum_backtesting.db_read import data_version, read_catalog
from momentum_backtesting.tax import TaxRules

PACKAGE = Path(__file__).resolve().parents[1]
SPACES = PACKAGE / "search_spaces"
START, END = "2017-01-01", "2026-12-18"
LOOSE_LINE = 25
ARMS = ("A", "E", "W", "L", "WM")
JUDGED = ("E", "W", "L")

# --- the patched engine ---------------------------------------------------------------------------

#: early: None, "rebalance" (E) or "every" (WM); fills/locked: week x column and day x column
#: tables for the early sale; loose: week x column table read on non-rebalance weeks (L)
_OFF = {"early": None, "fills": None, "locked": None, "day": None, "loose": None, "line": None}
_ACTIVE: dict = dict(_OFF)
_Base = engine._Sim

_ANCHOR = "        nxt = weeks[i + 1]\n        if daily is not None:\n"
_HOOK = """        nxt = weeks[i + 1]
        for asset, price, day in sim.early_sales(week, nxt, [a for a in lots if a != _POOL]):
            value_before = units_held(asset) * price
            _, net, tax, fill = sell(asset, 1.0, week, price=price, day=day)
            sim.record(week, "SELL", asset, "early", value_before, tax=tax, **fill)
            uninvested += net
        sim.note_idle(uninvested, sum(value(a, nxt) for a in lots) + uninvested)
        if daily is not None:
"""


class TimingSim(_Base):
    def __post_init__(self) -> None:
        super().__post_init__()
        self.how = dict(_ACTIVE)
        self.idle: list[float] = []
        _ACTIVE["last_sim"] = self

    def early_sales(self, week, nxt, held):
        """Holdings whose rank made on `week` (the engine trades it at `nxt`) is past the line."""
        mode = self.how["early"]
        if mode is None or (mode == "rebalance" and nxt not in self.trade_weeks):
            return []
        out = []
        day = self.how["day"].get(week)
        if day is None:
            return []
        for asset in held:
            rank = _Base.rank(self, nxt, asset)
            if not (np.isnan(rank) or rank > self.config.exit_rank):
                continue
            locked, fills = self.how["locked"], self.how["fills"]
            if asset in locked.columns and bool(locked.at[day, asset]):
                continue  # no trade possible that morning: left for the usual Friday sale
            price = fills.at[week, asset]
            if price > 0:
                out.append((asset, float(price), day))
        return out

    def note_idle(self, idle, total) -> None:
        self.idle.append(idle / total)

    def exit_reason(self, asset, week, slack: int = 0):
        loose = self.how["loose"]
        if loose is None or week in self.trade_weeks:
            return super().exit_reason(asset, week, slack)
        if self.sell_blocked(asset, week):
            return None
        value = loose.at[week, asset]
        return "loose line" if np.isnan(value) or value > self.how["line"] else None


def patch_engine() -> None:
    source = inspect.getsource(engine._run_buffer)
    if source.count(_ANCHOR) != 1:
        raise SystemExit("engine._run_buffer changed: the hook point was not found once")
    exec(compile(source.replace(_ANCHOR, _HOOK), "patched_run_buffer", "exec"), engine.__dict__)
    engine._Sim = TimingSim


# --- one sleeve -----------------------------------------------------------------------------------


def headline_sleeves() -> list[dict]:
    base = json.loads((SPACES / "bl265_criteria.json").read_text())["base"]
    with read_catalog() as con:
        groups = {g["id"]: g for g in runs_store.list_groups(con)}
    members = {m["id"]: m for m in groups[base["group"].split()[0]]["members"]}
    return [members[i] for i in base["sleeves"]]


class Sleeve:
    def __init__(self, member: dict):
        self.name = member["name"]
        self.req = api.BacktestRequest.model_validate(member["config"]).model_copy(
            update={"start": START, "end": END}
        )
        assert self.req.signal_delay == 1 and self.req.broad_category_mode == "on"
        self.ranking = api._broad_ranking(self.req)
        self.outer = api.DATA.get()
        captured: dict = {}
        real = engine.run_backtest

        def spy(prices, includes, config, **kwargs):
            captured.update(prices=prices, includes=includes, config=config, kwargs=kwargs)
            return real(prices, includes, config, **kwargs)

        engine.run_backtest = spy
        try:
            self.outcome = self.broad_run()
        finally:
            engine.run_backtest = real
        self.config, self.prices = captured["config"], captured["prices"]
        self.includes, self.kwargs = captured["includes"], captured["kwargs"]
        assert self.config.defensive != "filter" and self.config.portfolio == "buffer"
        self.planned = self.kwargs["external_ranks"][0]
        self.tax_classes = broad._tax_classes(list(self.prices.columns))
        segments = self.ranking.column_to_base_symbol
        self.monday = monday_fills.build(self.prices, segments, execution="mon_open").prices
        moves = daily_moves.daily_moves(
            {c: segments[c] for c in self.prices.columns if c in segments},
            str(self.prices.index[0].date()),
            str((self.prices.index[-1] + pd.Timedelta(days=14)).date()),
        )
        self.locked = moves.locked
        self.days = {}
        for week in self.prices.index:
            day = moves.next_day(week)
            if day is not None and (day - week).days <= monday_fills.MAX_GAP_DAYS:
                self.days[week] = day
        self.loose = self.sector_positions().shift(1)

    def broad_run(self, **update):
        req = self.req.model_copy(update=update) if update else self.req
        return api._run_broad(req, self.ranking, self.outer)

    def sector_positions(self) -> pd.DataFrame:
        """Week x column: the rank, among every scored sector that week, of the stock's best one.
        NaN when the stock has no rank in the pool; infinite when none of its sectors is scored."""
        ranking, segments = self.ranking, self.ranking.column_to_base_symbol
        members = broad.load_stock_groups(
            api.CATEGORIES_CURATED_DIR,
            extended=self.req.broad_category_tags == "extended",
            dated=True,
        )
        pool = ranking.combined_pool_ranks
        ordered = broad.ordered_categories_by_week(
            broad.collapse_segments(pool, segments),
            members,
            broad.ATOMIC_NAMES,
            self.req.broad_coverage_floor,
            broad.load_group_launches(api.CATEGORIES_CURATED_DIR),
        )
        columns = {c: j for j, c in enumerate(pool.columns)}
        by_sector = {
            cid: np.array([columns[m] for m in names if m in columns], dtype=int)
            for cid, names in broad.segment_members(members, segments).items()
        }
        by_sector.update({n: np.array([columns[n]]) for n in broad.ATOMIC_NAMES if n in columns})
        out = np.full(pool.shape, np.inf)
        for i, order in enumerate(ordered):
            for position in range(len(order), 0, -1):  # best sector written last
                out[i, by_sector[order[position - 1]]] = position
        out[pool.isna().to_numpy()] = np.nan
        frame = pd.DataFrame(out, index=pool.index, columns=pool.columns)
        return frame.reindex(index=self.prices.index, columns=self.prices.columns)

    def run(self, arm: str = "A", *, how: dict | None = None, tax: bool = False, **update):
        """One engine pass; returns (Result, the sim)."""
        weekly = {"W", "L", "WM"}
        settings = {
            "E": {"early": "rebalance"},
            "WM": {"early": "every"},
            "L": {"loose": self.loose, "line": LOOSE_LINE},
        }.get(arm, {})
        if settings.get("early"):
            settings |= {"fills": self.monday, "locked": self.locked, "day": self.days}
        config = replace(self.config, sell_every_week=arm in weekly, **update)
        kwargs = dict(self.kwargs)
        if tax:
            config = replace(config, tax=TaxRules(slab_rate=0.30))
            kwargs["tax_classes"] = self.tax_classes
        _ACTIVE.clear()
        _ACTIVE.update({**_OFF, **settings, **(how or {})})
        try:
            result = engine.run_backtest(self.prices, self.includes, config, **kwargs)
            return result, _ACTIVE["last_sim"]
        finally:
            _ACTIVE.clear()
            _ACTIVE.update(_OFF)

    def validate(self) -> dict:
        def same(a: pd.Series, b: pd.Series) -> bool:
            return a.index.equals(b.index) and bool(np.allclose(a, b, rtol=1e-9, atol=0))

        base, _ = self.run()
        start, end = (str(d.date()) for d in windows()[5])
        checks = {
            "direct_call_full": same(base.equity, self.outcome.result.equity),
            "direct_call_window": same(
                self.run(start=start, end=end)[0].equity,
                self.broad_run(start=start, end=end).result.equity,
            ),
        }
        # Early sales at the rebalance Friday's own close must be the plan itself.
        nxt = dict(zip(self.prices.index[:-1], self.prices.index[1:], strict=True))
        lc = self.kwargs["lc_locked"]
        fri = {
            "early": "rebalance",
            "fills": self.prices.shift(-1),
            "day": nxt,
            "locked": lc if lc is not None else pd.DataFrame(index=self.prices.index),
        }
        early, sim = self.run(how=fri)
        quiet = [w for w in base.equity.index if w not in sim.trade_weeks]
        checks["early_at_friday_close"] = same(base.equity[quiet], early.equity[quiet])
        checks["early_sales_made"] = int((early.trades["reason"] == "early").sum())
        hooked, _ = self.run(
            "W", how={"loose": self.planned.shift(1), "line": self.config.exit_rank}
        )
        checks["loose_hook_is_W"] = same(hooked.equity, self.run("W")[0].equity)
        return checks


def windows() -> list:
    return sweep.rolling_windows(pd.date_range("2017-01-06", END, freq="W-FRI"), 3.0, 13)


def run_sleeve(n: int, out: Path, validate_only: bool) -> None:
    began = time.time()

    def say(text: str) -> None:
        print(f"[sleeve {n + 1} +{time.time() - began:4.0f}s] {text}", flush=True)

    patch = Sleeve(headline_sleeves()[n])
    say("ranking built")
    checks = patch.validate()
    say(f"validation {checks}")
    if not all(checks.values()):
        raise SystemExit("validation failed: no results computed")
    if validate_only:
        return
    curves, sells, idle, cash = {}, {}, {}, None
    every = patch.req.rebalance_every
    for arm in ARMS:
        for offset in range(every):
            result, sim = patch.run(arm, rebalance_offset=offset)
            curves[(arm, offset, "full")] = result.equity
            cash = result.cash if cash is None else cash
            idle[(arm, offset)] = float(np.mean(sim.idle[every:]))
            rows = result.trades[result.trades["action"] == "SELL"]
            off = ~rows["week"].isin(sim.trade_weeks) | (rows["reason"] == "early")
            keep = ["week", "asset", "reason", "fill_price", "value"]
            sells[(arm, offset)] = (rows.loc[off, keep], len(rows), len(sim.trade_weeks))
            curves[(arm, offset, "tax")] = patch.run(arm, tax=True, rebalance_offset=offset)[
                0
            ].equity
            for w, (start, end) in enumerate(windows()):
                curves[(arm, offset, w)] = patch.run(
                    arm, rebalance_offset=offset, start=str(start.date()), end=str(end.date())
                )[0].equity
        say(f"{arm} done")
    with (out / f"sleeve{n}.pkl").open("wb") as fh:
        pickle.dump(
            {
                "name": patch.name,
                "every": every,
                "saved_offset": patch.req.rebalance_offset,
                "validation": checks,
                "curves": curves,
                "sells": sells,
                "idle": idle,
                "cash": cash,
                "nifty": patch.outer["Nifty 50"],
                "prices": patch.prices,
                "data_version": hashlib.sha1(str(data_version()).encode()).hexdigest(),
            },
            fh,
        )
    say("saved")


# --- reports --------------------------------------------------------------------------------------


def load(out: Path) -> list[dict]:
    return [pickle.loads((out / f"sleeve{n}.pkl").read_bytes()) for n in range(4)]


def book(sleeves: list[dict], arm: str, key, which: str) -> pd.Series:
    per_sleeve = {}
    for n, s in enumerate(sleeves):
        offsets = range(s["every"]) if which == "all_fridays" else [s["saved_offset"]]
        frame = pd.DataFrame({o: s["curves"][(arm, o, key)] for o in offsets}).dropna()
        per_sleeve[n] = ensemble_curve(frame, list(frame.columns))
    frame = pd.DataFrame(per_sleeve).dropna()
    return ensemble_curve(frame, list(frame.columns))


def commit() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=PACKAGE, capture_output=True, text=True
    ).stdout.strip()


def moves(prices: pd.DataFrame, rows: pd.DataFrame, weeks: int, own_price: bool) -> list[float]:
    """Return of each sold name from its sale to `weeks` rows after its row's week. `own_price`
    starts from the fill (a Monday open); otherwise the row's Friday close IS the fill."""
    out = []
    at = {w: i for i, w in enumerate(prices.index)}
    for r in rows.itertuples():
        i = at[r.week] + weeks
        if i >= len(prices) or prices.index[i] > pd.Timestamp(END):
            continue
        end = prices[r.asset].iat[i]
        start = r.fill_price if own_price else prices.at[r.week, r.asset]
        if start > 0 and end > 0:
            out.append(end / start - 1)
    return out


def report(out: Path) -> None:
    sleeves = load(out)
    cash = sleeves[0]["cash"]
    result: dict = {
        "criteria": "bl265_criteria.json",
        "period": [START, END],
        "code": commit(),
        "data_versions": sorted({s["data_version"] for s in sleeves}),
        "validation": [s["validation"] for s in sleeves],
        "books": {},
        "judged": {},
    }
    frames = {}
    for which in ("all_fridays", "as_followed"):
        full, by_window = {}, {}
        for arm in ARMS:
            taxed = sweep.window_row(book(sleeves, arm, "tax", which), cash)["CAGR"]
            full[arm] = {
                **sweep.window_row(book(sleeves, arm, "full", which), cash),
                "CAGR after tax": taxed,
            }
            by_window[arm] = pd.DataFrame.from_dict(
                {
                    start: sweep.window_row(book(sleeves, arm, w, which), cash)
                    for w, (start, _) in enumerate(windows())
                },
                orient="index",
            )
        frames[which] = by_window
        compare = sweep.compare_rolling(by_window, "A")
        result["books"][which] = {
            "full": full,
            "windows": json.loads(compare.to_json(orient="index")),
        }
        print(f"\n== {which}")
        print(pd.DataFrame(full).T.round(4).to_string())
        print(compare.drop(columns=["wins most"]).astype(float).round(4).to_string())
    base = frames["all_fridays"]["A"]
    books = result["books"]
    for arm in JUDGED:
        test = frames["all_fridays"][arm]
        d_cagr, d_dd = test["CAGR"] - base["CAGR"], test["max drawdown"] - base["max drawdown"]
        j = {
            "windows": len(base),
            "cagr_win_share": float((d_cagr > 0).mean()),
            "sharpe_win_share": float((test["Sharpe"] > base["Sharpe"]).mean()),
            "median_cagr_diff": float(d_cagr.median()),
            "median_drawdown_diff": float(d_dd.median()),
            "worst_drawdown_diff": float(test["max drawdown"].min() - base["max drawdown"].min()),
            "after_tax_cagr_diff": books["all_fridays"]["full"][arm]["CAGR after tax"]
            - books["all_fridays"]["full"]["A"]["CAGR after tax"],
            "as_followed_cagr_diff": books["as_followed"]["full"][arm]["CAGR"]
            - books["as_followed"]["full"]["A"]["CAGR"],
        }
        confirm = min(j["after_tax_cagr_diff"], j["as_followed_cagr_diff"])
        gain = (
            j["cagr_win_share"] > 0.5
            and j["sharpe_win_share"] > 0.5
            and j["median_cagr_diff"] >= 0.01
            and j["median_drawdown_diff"] >= -0.03
            and j["worst_drawdown_diff"] >= -0.05
            and confirm >= 0
        )
        calm = (
            j["median_drawdown_diff"] >= 0.03
            and j["median_cagr_diff"] >= -0.005
            and j["sharpe_win_share"] > 0.5
            and confirm >= -0.005
        )
        result["judged"][arm] = {**j, "return_branch": bool(gain), "risk_branch": bool(calm)}
        result["judged"][arm]["verdict"] = "pass" if gain or calm else "kill"
        print(
            arm,
            {
                k: round(v, 4) if isinstance(v, float) else v
                for k, v in result["judged"][arm].items()
            },
        )

    cash_rate = float(
        (cash.iloc[-1] / cash.iloc[0]) ** (365.25 / (cash.index[-1] - cash.index[0]).days) - 1
    )
    activity = {}
    for arm in ARMS:
        idle = float(np.mean([v for s in sleeves for (a, _), v in s["idle"].items() if a == arm]))
        row = {"idle_share": idle, "idle_cash_upper_bound_cagr": idle * cash_rate}
        pooled: dict[str, list] = {"to usual sale": [], "1w": [], "4w": []}
        count = rebalances = 0
        for s in sleeves:
            for (a, _), (rows, _, n_reb) in s["sells"].items():
                if a != arm:
                    continue
                count += len(rows)
                rebalances += n_reb
                early = rows[rows["reason"] == "early"]
                other = rows[rows["reason"] != "early"]
                pooled["to usual sale"] += moves(s["prices"], early, 1, True)
                for h in (1, 4):
                    pooled[f"{h}w"] += moves(s["prices"], other, h, False)
        row |= {"early_or_offweek_sells": count, "per_rebalance": count / rebalances}
        for key, v in pooled.items():
            if v:
                row[f"return {key}"] = {
                    "n": len(v),
                    "mean": float(np.mean(v)),
                    "median": float(np.median(v)),
                }
        activity[arm] = row
    result["activity"] = activity
    print(json.dumps(activity, indent=1))
    (SPACES / "bl265_result.json").write_text(json.dumps(result, indent=1) + "\n")


# --- BL-266: when to add the weekly money ---------------------------------------------------------

DEPOSIT = 10_000.0
BUY_COST = engine.STT_RATE + engine.STAMP_DUTY_BUY_RATE + engine.EXCHANGE_FEES_RATE + 15 / 10_000
RULES = ("D", "H", "P2", "P3", "DIP")


def signal(rule: str, nav: np.ndarray, seen: int) -> bool:
    """Whether the rule says invest, knowing the book's value up to row `seen` (-1 = nothing)."""
    if rule == "D":
        return True
    if rule == "H":
        return seen < 0 or nav[seen] >= nav[: seen + 1].max() - 1e-12
    if rule == "DIP":
        return seen >= 0 and nav[seen] <= 0.95 * nav[: seen + 1].max()
    back = int(rule[1])
    return seen >= back and nav[seen] > nav[seen - back]


def plan(rule: str, nav: np.ndarray, cash: np.ndarray, *, lag: int = 1, idle_earns: bool = True):
    """Rs 10,000 arrives every week but the last. Final wealth, worst fall, waiting share."""
    units = waiting = 0.0
    index, twr, shares, wait, longest, buys = 1.0, [1.0], [], 0, 0, 0
    for t in range(len(nav) - 1):
        waiting += DEPOSIT
        before = units * nav[t] + waiting  # before the buying fee, so the fall includes it
        if signal(rule, nav, t - lag):
            units += waiting * (1 - BUY_COST) / nav[t]
            waiting, wait, buys = 0.0, 0, buys + 1
        else:
            wait += 1
            longest = max(longest, wait)
        shares.append(waiting / (units * nav[t] + waiting))
        if idle_earns:
            waiting *= cash[t + 1] / cash[t]
        index *= (units * nav[t + 1] + waiting) / before
        twr.append(index)
    curve = np.array(twr)
    return {
        "wealth": units * nav[-1] + waiting,
        "fall": float((curve / np.maximum.accumulate(curve) - 1).min()),
        "waiting": float(np.mean(shares)),
        "longest_wait": longest,
        "deposits": buys,
    }


def matched(nav: np.ndarray, cash: np.ndarray, share: float) -> dict:
    """D with a constant `share` of the money kept in the liquid fund."""
    wealth, index, twr = 0.0, 1.0, [1.0]
    for t in range(len(nav) - 1):
        before = wealth + DEPOSIT
        wealth += DEPOSIT * (1 - BUY_COST * (1 - share))
        r = (1 - share) * nav[t + 1] / nav[t] + share * cash[t + 1] / cash[t]
        wealth *= r
        index *= wealth / before
        twr.append(index)
    curve = np.array(twr)
    return {"wealth": wealth, "fall": float((curve / np.maximum.accumulate(curve) - 1).min())}


def score(curve: pd.Series, cash: pd.Series, **how) -> pd.DataFrame:
    nav, idle = curve.to_numpy(float), cash.reindex(curve.index).ffill().to_numpy(float)
    rows = {}
    for rule in RULES:
        row = plan(rule, nav, idle, **how)
        m = matched(nav, idle, row["waiting"])
        rows[rule] = {**row, "matched_wealth": m["wealth"], "matched_fall": m["fall"]}
    return pd.DataFrame(rows).T


def deposits(out: Path) -> None:
    sleeves = load(out)
    cash, nifty = sleeves[0]["cash"], sleeves[0]["nifty"].dropna()
    result: dict = {"criteria": "bl266_criteria.json", "period": [START, END], "code": commit()}
    tables: dict = {}

    def study(label: str, curve_of, **how) -> None:
        full = score(curve_of("full"), cash, **how)
        per = [score(curve_of(w), cash, **how) for w in range(len(windows()))]
        rows = {}
        for rule in RULES:
            gain = pd.Series([p.at[rule, "wealth"] / p.at["D", "wealth"] - 1 for p in per])
            fall = pd.Series([p.at[rule, "fall"] - p.at["D", "fall"] for p in per])
            over = pd.Series([p.at[rule, "wealth"] / p.at[rule, "matched_wealth"] - 1 for p in per])
            rows[rule] = {
                "win_share": float((gain > 0).mean()),
                "median_wealth_diff": float(gain.median()),
                "worst_wealth_diff": float(gain.min()),
                "best_wealth_diff": float(gain.max()),
                "median_fall_diff": float(fall.median()),
                "beats_matched_share": float((over > 0).mean()),
                "median_over_matched": float(over.median()),
                "median_waiting": float(np.median([p.at[rule, "waiting"] for p in per])),
                "full_wealth_diff": float(full.at[rule, "wealth"] / full.at["D", "wealth"] - 1),
            }
        tables[label] = rows
        result[label] = {"full": json.loads(full.to_json(orient="index")), "windows": rows}
        print(
            f"\n== {label}\n{full.round(3).to_string()}\n"
            f"{pd.DataFrame(rows).T.round(4).to_string()}"
        )

    def nifty_curve(key):
        start, end = (START, END) if key == "full" else windows()[key]
        part = nifty.loc[start:end]
        return part / part.iloc[0]

    def curves(which):
        return lambda key: book(sleeves, "A", key, which)

    study("all_fridays", curves("all_fridays"))
    study("as_followed", curves("as_followed"))
    study("all_fridays, same Friday", curves("all_fridays"), lag=0)
    study("all_fridays, waiting money earns nothing", curves("all_fridays"), idle_earns=False)
    study("Nifty 50", nifty_curve)

    result["judged"] = {}
    for rule in ("H", "P2", "P3"):
        r = tables["all_fridays"][rule]
        confirm = min(r["full_wealth_diff"], tables["as_followed"][rule]["full_wealth_diff"])
        gain = r["win_share"] > 0.5 and r["median_wealth_diff"] >= 0.005 and confirm >= 0
        calm = (
            r["median_fall_diff"] >= 0.03
            and r["median_wealth_diff"] >= -0.01
            and r["beats_matched_share"] > 0.5
        )
        result["judged"][rule] = {
            "return_branch": bool(gain),
            "risk_branch": bool(calm),
            "verdict": "pass" if gain or calm else "kill",
        }
    print("\njudged", json.dumps(result["judged"]))

    nav = book(sleeves, "A", "full", "all_fridays").to_numpy(float)
    after = {}
    for rule in ("H", "P2", "P3", "DIP"):
        on = np.array([signal(rule, nav, t - 1) for t in range(len(nav))])
        for h in (4, 13):
            ahead = nav[h:] / nav[:-h] - 1
            yes, no = ahead[on[: len(ahead)]], ahead[~on[: len(ahead)]]
            after[f"{rule} {h}w"] = {
                "signal": float(yes.mean()),
                "no_signal": float(no.mean()),
                "n": [len(yes), len(no)],
            }
    result["book_after_signal"] = after
    print(pd.DataFrame(after).T.to_string())
    (SPACES / "bl266_result.json").write_text(json.dumps(result, indent=1) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sleeve", "report", "deposits"])
    parser.add_argument("sleeves", nargs="*", type=int, help="1-4")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.command == "report":
        report(args.out)
    elif args.command == "deposits":
        deposits(args.out)
    else:
        patch_engine()
        for n in args.sleeves:
            run_sleeve(n - 1, args.out, args.validate_only)
            api.DATA.reset()


if __name__ == "__main__":
    main()
