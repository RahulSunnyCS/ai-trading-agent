"""BL-263 checks on the replay and the trigger. They print no comparison with the unchanged book.

    uv run python research/bl263/check.py --half learning
    uv run python research/bl263/check.py --half test --arm 75:none   # the chosen arm only

1. A pick cut at any check equals the engine's own MTM at that minute (0% slippage, before charges).
2. An uncut pick equals the engine's gross.
3. Look-ahead: for every day, copies of its bar files (options, index, VIX) that stop at the firing minute
   of each arm, and at 11:55, go through the same loaders, straddle and engine. The straddle and every
   pick's P&L up to that minute, and the trigger itself (minute, Widesl, or none), must be the same.
4. Learning half: one fired day printed in full, to be worked by hand.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).parent))
import evaluate as ev  # noqa: E402
import prepare as pre  # noqa: E402
from common.straddle_series import load_chain_day, rolling_straddle  # noqa: E402
from trading_data import lake  # noqa: E402

from option_backtesting.legwise.market import _minutes  # noqa: E402

SLIP = 0.005
LAST_CHECK = ev.CHECKS[-1]


def gross(p, cut):
    return p.net(cut) + ev.day_charges(p.u, str(p.day), *turnover(p, cut)).total


def turnover(p, cut):
    orders = buy = sell = 0
    for position, qty, em, ep, xm, xp, closes in p.trades:
        if cut is not None and em > cut:
            continue
        if cut is not None and xm > cut:
            xp = closes[cut - em]
        orders += 2
        a, b = ep * qty, xp * qty
        buy, sell = (buy + a, sell + b) if position == "buy" else (buy + b, sell + a)
    return orders, buy, sell


def check_replay(half: str) -> None:
    for book in ("t1", "core"):
        books = ev.load_books(book, half, 0.0)
        cells = 0
        for b in books:
            for p in b.picks:
                for m in ev.CHECKS:
                    if p.open_at(m + 1):
                        assert abs(gross(p, m + 1) - p.curve[m + 1]) < 0.05, (b.day, p.name, m)
                        cells += 1
                assert abs(gross(p, None) - p.curve[-1]) < 0.05, (b.day, p.name)
        picks = sum(len(b.picks) for b in books)
        print(
            f"{book}: cut = engine MTM on {cells} pick-checks; uncut = gross on {picks} pick-days"
        )


def cut_root(day: date, m: int, tables: dict, into: Path) -> Path:
    """A data root holding only this day, every bar file ending with the bar of minute m."""
    for (asset, name), table in tables.items():
        path = lake.bars_1m_path(into, asset, name, day)
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table.filter(pa.array([x <= m for x in _minutes(table)])), path)
    master = lake.symbol_master_path(pre.ROOT, "fyers", day)  # published before the open
    if master.exists():
        link = lake.symbol_master_path(into, "fyers", day)
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(master)
    return into


def check_day(job) -> tuple[int, int, list[str]]:
    """(cuts, fired triggers found again, what differs) for one day of both books."""
    day, picks, arms = job
    full_straddle = ev.straddle
    raw = pre.json.loads((pre.OUT / "days" / f"{day}.json").read_text())
    books = {b: ev.Book(day, n, raw, ev.BOOK_STOP[b], SLIP) for b, n in picks.items()}
    fired = {(b, arm): ev.fire(book, arm) for b, book in books.items() for arm in arms}
    names = sorted({n for v in picks.values() for n in v})
    tables = {}
    for asset, name in [(a, u) for a in ("option", "index") for u in ev.INDICES] + [
        ("index", "INDIAVIX")
    ]:
        path = lake.bars_1m_path(pre.ROOT, asset, name, day)
        if path.exists():
            tables[asset, name] = pq.ParquetFile(path).read()
    bad, again, cuts = [], 0, sorted({f.m for f in fired.values() if f} | {LAST_CHECK})
    for m in cuts:
        with tempfile.TemporaryDirectory() as tmp:
            root = cut_root(day, m, tables, Path(tmp))
            short = {}
            for u in ev.INDICES:
                if full_straddle(u, day):
                    short[u] = tuple(rolling_straddle(load_chain_day(root, u, day)).s)
                    if short[u][: m + 1] != full_straddle(u, day)[: m + 1]:
                        bad.append(f"{day} {u} straddle up to minute {m}")
            replay = pre.replay(root, day, names)
        ev.straddle = lambda u, d, short=short: (
            short.get(u, ()) if d == day else full_straddle(u, d)
        )
        ev.decay.cache_clear()
        for b, book in books.items():
            cut = ev.Book(day, picks[b], replay, ev.BOOK_STOP[b], SLIP)
            for p, q in zip(book.picks, cut.picks, strict=True):
                if not np.allclose(p.curve[: m + 1], q.curve[: m + 1], atol=0.01):
                    bad.append(f"{day} {p.name} P&L up to minute {m}")
            for arm in arms:
                f, g = fired[b, arm], ev.fire(cut, arm)
                want = (f.m, f.name) if f and f.m <= m else None
                got = (g.m, g.name) if g and g.m <= m else None
                if want != got:
                    bad.append(f"{day} {b} {ev.label(arm)} cut at {m}: {want} became {got}")
                elif f and f.m == m:
                    again += 1
        ev.straddle = full_straddle
        ev.decay.cache_clear()
    return len(cuts), again, bad


def check_lookahead(half: str, arms, workers: int) -> None:
    lo, hi = ev.HALVES[half]
    picks: dict[date, dict[str, list[str]]] = {}
    for b in ("t1", "core"):
        for d, names in ev.read_picks(b).items():
            if lo <= d <= hi:
                picks.setdefault(d, {})[b] = names
    jobs = [(d, v, arms) for d, v in sorted(picks.items())]
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(check_day, jobs, chunksize=2))
    bad = [x for r in rows for x in r[2]]
    print(
        f"look-ahead, {half}: {len(jobs)} days, {sum(r[0] for r in rows)} cuts, "
        f"{sum(r[1] for r in rows)} triggers found again, {len(bad)} differences"
    )
    for x in bad[:40]:
        print("  ", x)
    if bad:
        raise SystemExit(1)


def by_hand() -> None:
    books = ev.load_books("t1", "learning", 0.0)
    fires = [(b, arm, f) for b in books for arm in ev.ARMS if (f := ev.fire(b, arm))]
    b, arm, f = next((x for x in fires if x[1] == (0.75, None) and x[2].dte == "1"), fires[0])
    d = ev.decay(f.u, b.day)
    past = sorted(x for x, v in ev.attrs().items() if x < b.day and v[f.u] == f.dte)[-2:][::-1]
    print("\nby hand:", b.day, f.u, "DTE", f.dte, "arm", ev.label(arm))
    print(" past closes 15:28:", [(str(x), ev.straddle(f.u, x)[ev.CLOSE]) for x in past])
    print(f" start 09:17: {d.start} expected close: {d.expected} decay: {d.start - d.expected}")
    i = ev.CHECKS.index(f.m)
    for c, s in list(zip(ev.CHECKS, d.share, strict=True))[max(0, i - 2) : i + 1]:
        at = f"{9 + (15 + c) // 60:02d}:{(15 + c) % 60:02d}"
        print(f"  {at} straddle {ev.straddle(f.u, b.day)[c]} share {s:.3f}")
    for p in b.picks:
        stop = ev.leg_stop(p.name) if ev.is_wide(p.name) else "-"
        print(f"  {p.name} entry {p.entry} stop % {stop} open {p.open_at(f.m)}", end=" ")
        print(f"P&L at check {p.curve[f.m]:.2f} at fill {p.curve[f.m + 1]:.2f}")
    print("  closed:", f.name)


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--half", choices=list(ev.HALVES), default="learning")
    a.add_argument("--arm", help="test half only: the chosen arm, e.g. 75:none")
    a.add_argument("--workers", type=int, default=4)
    args = a.parse_args()
    if (args.half == "test") != bool(args.arm):
        raise SystemExit("--arm goes with --half test, and only with it")
    arms = ev.ARMS
    if args.arm:
        t, g = args.arm.split(":")
        arms = ((float(t) / 100, None if g == "none" else float(g)),)
        assert arms[0] in ev.ARMS
    check_replay(args.half)
    if args.half == "learning":
        by_hand()
    check_lookahead(args.half, arms, args.workers)


if __name__ == "__main__":
    main()
