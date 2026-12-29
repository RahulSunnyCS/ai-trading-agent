"""BL-263 inputs: the picks of both books, each pick-day simulated once, each index's rolling straddle.

    uv run python research/bl263/prepare.py picks --book t1        # and --book core
    uv run python research/bl263/prepare.py sim --half learning [--workers 4]
    uv run python research/bl263/prepare.py sim --half test        # only after an arm is chosen

Writes only under research/bl263/out/ (git-ignored). `sim` refuses days outside its half, so the test half
stays unsimulated until it is asked for. Resumable: a day already written is skipped.
"""

from __future__ import annotations

import argparse
import csv
import functools
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

from common.adaptive_picks import picks_for, strategy_path  # noqa: E402
from common.straddle_series import load_chain_day, rolling_straddle  # noqa: E402

from option_backtesting.data.reference.loader import default_reference_data  # noqa: E402
from option_backtesting.legwise.engine import simulate_day  # noqa: E402
from option_backtesting.legwise.market import load_day  # noqa: E402
from option_backtesting.legwise.schema import load_legwise  # noqa: E402
from option_backtesting.rotation import store  # noqa: E402
from option_backtesting.rotation.lists import SIZING_DATE  # noqa: E402
from option_backtesting.rotation.variants import underlying_of  # noqa: E402

OUT = HERE / "out"
ROOT = Path(os.environ.get("TRADING_DATA_ROOT", "/Volumes/TradingData"))
FIRST, SPLIT, LAST = date(2025, 1, 10), date(2025, 10, 8), date(2026, 12, 24)
HALVES = {"learning": (FIRST, SPLIT), "test": (date(2025, 10, 9), LAST)}
INDICES = ("NIFTY", "SENSEX")


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


def read_picks(book: str) -> dict[date, list[str]]:
    raw = json.loads((OUT / f"picks_{book}.json").read_text())
    return {date.fromisoformat(d): v for d, v in raw.items()}


@functools.cache
def spec(name: str):
    return load_legwise(strategy_path(name))


def replay(root: Path, day: date, names: list[str]) -> dict:
    """The picks run over one day's bars under `root`: trades, the minute MTM at 0% slippage and each
    trade's contract closes."""
    loaded: dict = {}
    out = {}
    for name in names:
        u = underlying_of(name)
        if u not in loaded:
            loaded[u] = load_day(root, u, day)
        r = simulate_day(
            spec(name), loaded[u], default_reference_data(), date.fromisoformat(SIZING_DATE)
        )
        trades = []
        for t in r.trades:
            if t.exit_price is None:
                continue
            closes = loaded[u].chain[t.contract].close[t.entry_min : t.exit_min + 1]
            trades.append(
                [t.position, t.qty, t.entry_min, t.entry_price, t.exit_min, t.exit_price, closes]
            )
        out[name] = {"gross": r.gross, "mtm": r.mtm, "trades": trades}
    return out


def sim_day(day: date, names: list[str]) -> str:
    target = OUT / "days" / f"{day}.json"
    if target.exists():
        return "kept"
    write(target, replay(ROOT, day, names))
    return "done"


def straddle_day(u: str, day: date) -> str:
    target = OUT / "straddle" / f"{u}_{day}.json"
    if target.exists():
        return "kept"
    try:
        chain = load_chain_day(ROOT, u, day)
    except (FileNotFoundError, LookupError) as error:
        write(target, {"error": str(error)})
        return "missing"
    s = rolling_straddle(chain).s
    # look-ahead check (every tenth of a month): with every bar after a check removed, the values up
    # to that check are the same
    for m in (5, 60, 160) if day.day % 10 == 0 else ():
        cut = load_chain_day(ROOT, u, day)
        for series in (cut.spot, *cut.close.values()):
            series[m + 1 :] = [None] * (len(series) - m - 1)
        assert rolling_straddle(cut).s[: m + 1] == s[: m + 1], (u, day, m)
    write(target, {"s": s})
    return "done"


def job(args):
    kind, *rest = args
    return straddle_day(*rest) if kind == "straddle" else sim_day(*rest)


def stored_gross(name: str) -> dict[str, float]:
    folder = store.results_dir(ROOT)
    if "-t1s" in name:
        folder = store.track_dir("t1", ROOT) / "results"
    with (folder / f"{name}.csv").open() as f:
        return {r["day"]: float(r["gross"]) for r in csv.DictReader(f)}


def check_stored(days: list[date]) -> None:
    """The unchanged replay equals the stored result to the rupee, at 0% slippage."""
    cells, off = 0, []
    cache: dict[str, dict] = {}
    for d in days:
        for name, v in json.loads((OUT / "days" / f"{d}.json").read_text()).items():
            stored = cache.setdefault(name, stored_gross(name)).get(str(d))
            cells += 1
            if stored is None or abs(stored - v["gross"]) > 1:
                off.append((str(d), name, stored, round(v["gross"], 2)))
    print(f"stored check: {cells} pick-days, {len(off)} differ by more than Rs 1")
    for row in off[:20]:
        print("  ", row)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["picks", "sim"])
    p.add_argument("--book", choices=["t1", "core"])
    p.add_argument("--half", choices=list(HALVES))
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    if a.what == "picks":
        picks = picks_for(a.book, ROOT, FIRST, LAST)
        write(OUT / f"picks_{a.book}.json", {str(d): v for d, v in picks.items()})
        attrs = store.read_days(ROOT, "weekdays")
        write(OUT / "attrs.json", {str(d): [v["dte_n"], v["dte_s"]] for d, v in attrs.items()})
        print(a.book, len(picks), "days")
        return
    lo, hi = HALVES[a.half]
    books = [read_picks(b) for b in ("t1", "core")]
    days = sorted({d for b in books for d in b if lo <= d <= hi})
    attrs = [date.fromisoformat(d) for d in json.loads((OUT / "attrs.json").read_text())]
    jobs = [("sim", d, sorted({n for b in books for n in b.get(d, [])})) for d in days]
    jobs += [("straddle", u, d) for d in sorted(attrs) if d <= hi for u in INDICES]
    with ProcessPoolExecutor(a.workers) as pool:
        states = list(pool.map(job, jobs, chunksize=4))
    print({s: states.count(s) for s in set(states)})
    check_stored(days)


if __name__ == "__main__":
    main()
