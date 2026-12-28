"""BL-263: the book with and without closing one Widesl early, and the same-minute placebo.

    uv run python research/bl263/evaluate.py --half learning
    uv run python research/bl263/evaluate.py --half test --arm 75:500   # the chosen arm, read once

The rule, the arms and the pass marks are in backlog/BL-263-close-one-widesl-on-early-decay.md (Phase 0).
Minute indices: 09:15 = 0. A check at minute m reads bars stamped <= m; the close fills at m + 1.
"""

from __future__ import annotations

import argparse
import functools
import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from prepare import HALVES, INDICES, OUT, read_picks, spec  # noqa: E402

from option_backtesting.rotation.readout import block_bootstrap_mean, max_drawdown  # noqa: E402
from option_backtesting.rotation.score import is_wide  # noqa: E402
from option_backtesting.rotation.variants import underlying_of  # noqa: E402
from option_backtesting.ruletest.charges import day_charges  # noqa: E402

N = 375
START, CLOSE = 2, 373  # 09:17, 15:28
CHECKS = tuple(range(5, 161, 5))  # 09:20 ... 11:55
WEIGHTS = (0.75, 0.25)  # last same-DTE session, the one before
MAX_AGE_DAYS, FLOOR = 21, 0.05
THRESHOLDS, GATES = (0.60, 0.75), (None, 500.0, 2000.0)
ARMS = tuple((t, g) for t in THRESHOLDS for g in GATES)
BOOK_STOP = {"t1": 9000.0, "core": 8000.0}
MIN_FIRED, MIN_MATCHES, SEED = 20, 5, 20261229
PROTECT_COST, PROTECT_DD = -75.0, 0.15


def label(arm) -> str:
    return f"{arm[0] * 100:.0f}% / {'no gate' if arm[1] is None else f'Rs {arm[1]:.0f}'}"


@functools.cache
def leg_stop(name: str) -> float:
    return max((leg.stop_loss.percent or 0.0) for leg in spec(name).legs if leg.stop_loss)


# --- the straddle ----------------------------------------------------------------------------


@functools.cache
def attrs() -> dict[date, dict[str, str]]:
    raw = json.loads((OUT / "attrs.json").read_text())
    return {date.fromisoformat(d): dict(zip(INDICES, v, strict=True)) for d, v in raw.items()}


@functools.cache
def straddle(u: str, day: date) -> tuple:
    return tuple(json.loads((OUT / "straddle" / f"{u}_{day}.json").read_text()).get("s") or ())


@dataclass(frozen=True)
class Decay:
    why: str  # "ok" or why the rule does nothing
    start: float = 0.0
    expected: float = 0.0  # the expected close
    share: tuple = ()  # decay so far / expected decay at each of CHECKS


@functools.cache
def decay(u: str, day: date) -> Decay:
    dte = attrs()[day][u]
    if dte == "unknown":
        return Decay("DTE unknown")
    past = sorted(d for d, v in attrs().items() if d < day and v[u] == dte)[-2:][::-1]
    if len(past) < 2 or (day - past[1]).days > MAX_AGE_DAYS:
        return Decay("no two same-DTE sessions in 21 days")
    today, closes = straddle(u, day), [straddle(u, d) for d in past]
    if not today or today[START] is None or any(not c or c[CLOSE] is None for c in closes):
        return Decay("straddle not priced")
    start = today[START]
    expected = sum(w * c[CLOSE] for w, c in zip(WEIGHTS, closes, strict=True))
    if start - expected < FLOOR * start:
        return Decay("expected decay under 5%", start, expected)
    share = tuple(
        None if today[m] is None else (start - today[m]) / (start - expected) for m in CHECKS
    )
    return Decay("ok", start, expected, share)


def fired_by(u: str, day: date, threshold: float, m: int) -> bool:
    d = decay(u, day)
    return any(
        s is not None and s >= threshold for c, s in zip(CHECKS, d.share, strict=False) if c <= m
    )


# --- one pick, cut at any minute -------------------------------------------------------------


class Pick:
    def __init__(self, name: str, day: date, raw: dict, slip: float):
        self.name, self.day, self.slip = name, day, slip
        self.u = underlying_of(name)
        self.trades = raw["trades"]
        self.entry = min((t[2] for t in self.trades), default=N)
        self.curve = np.zeros(N)
        for m, v in raw["mtm"]:
            self.curve[m] = v
        if raw["mtm"]:
            self.curve[raw["mtm"][-1][0] + 1 :] = raw["gross"]
        for _, qty, em, ep, xm, xp, _ in self.trades:  # each fill's slippage from its minute on
            self.curve[em:] -= qty * slip * ep
            self.curve[xm:] -= qty * slip * xp

    def open_at(self, m: int) -> bool:
        return any(t[2] <= m < t[4] for t in self.trades)

    def net(self, cut: int | None = None) -> float:
        """Net after slippage and charges; `cut` closes what is open at that minute's close and
        enters nothing later."""
        gross = buy = sell = 0.0
        orders = 0
        for position, qty, em, ep, xm, xp, closes in self.trades:
            if cut is not None:
                if em > cut:
                    continue
                if xm > cut:
                    xp = closes[cut - em]
            sign = 1 if position == "buy" else -1
            entry, exit_ = ep * (1 + sign * self.slip), xp * (1 - sign * self.slip)
            gross += sign * (exit_ - entry) * qty
            orders += 2
            buy += (entry if sign == 1 else exit_) * qty
            sell += (exit_ if sign == 1 else entry) * qty
        return gross - day_charges(self.u, str(self.day), orders, buy, sell).total


class Book:
    """One day of one book, one lot a pick, under the book stop."""

    def __init__(self, day: date, names: list[str], raw: dict, stop: float, slip: float):
        self.day, self.stop = day, stop
        self.picks = [Pick(n, day, raw[n], slip) for n in names]
        self.base_stop_min = self._stop([p.curve for p in self.picks])
        self.base = sum(p.net(self.base_stop_min) for p in self.picks)

    def _stop(self, curves) -> int | None:
        hit = np.flatnonzero(np.sum(curves, axis=0) <= -self.stop)
        return int(hit[0]) if hit.size else None

    def eligible(self, m: int, gate: float | None, indices) -> Pick | None:
        """The Widesl the rule would close at check m: the widest leg stop, then the higher P&L."""
        if self.base_stop_min is not None and self.base_stop_min <= m + 1:
            return None
        able = [
            p
            for p in self.picks
            if is_wide(p.name)
            and p.u in indices
            and p.open_at(m)
            and (gate is None or p.curve[m] >= gate)
        ]
        return max(able, key=lambda p: (leg_stop(p.name), p.curve[m], p.name), default=None)

    def closed(self, chosen: Pick, m: int) -> float:
        """The day's net when `chosen` is closed at m + 1 and no later Widesl enters."""
        fill = m + 1
        cuts: list[tuple[Pick, int | None]] = []
        curves = []
        for p in self.picks:
            if p is chosen:
                curve = p.curve.copy()
                curve[fill:] = curve[fill]
                cuts.append((p, fill))
                curves.append(curve)
            elif not (is_wide(p.name) and p.entry > fill):
                cuts.append((p, None))
                curves.append(p.curve)
        stop = self._stop(curves)
        return sum(
            p.net(c if stop is None else stop if c is None else min(c, stop)) for p, c in cuts
        )


@dataclass(frozen=True)
class Fire:
    day: date
    u: str
    dte: str
    m: int
    name: str
    booked: float
    change: float
    skipped: int


def fire(book: Book, arm) -> Fire | None:
    threshold, gate = arm
    for i, m in enumerate(CHECKS):
        on = [
            u
            for u in INDICES
            if (d := decay(u, book.day)).why == "ok"
            and d.share[i] is not None
            and d.share[i] >= threshold
        ]
        p = book.eligible(m, gate, on) if on else None
        if p is not None:
            skipped = sum(is_wide(q.name) and N > q.entry > m + 1 for q in book.picks)
            change = book.closed(p, m) - book.base
            dte = attrs()[book.day][p.u]
            return Fire(book.day, p.u, dte, m, p.name, p.net(m + 1), change, skipped)
    return None


def group(dte: str) -> str:
    return dte if dte in ("0", "1") else "2+"


def placebo(f: Fire, books: list[Book], arm) -> float | None:
    """P1: the mean change of the same close at the same minute on days the trigger had not fired."""
    threshold, gate = arm
    same, wider = [], []
    for b in books:
        if b.day == f.day or decay(f.u, b.day).why != "ok" or fired_by(f.u, b.day, threshold, f.m):
            continue
        p = b.eligible(f.m, gate, (f.u,))
        if p is None:
            continue
        change = b.closed(p, f.m) - b.base
        wider.append(change)
        if group(attrs()[b.day][f.u]) == group(f.dte):
            same.append(change)
    pool = same if len(same) >= MIN_MATCHES else wider
    return float(np.mean(pool)) if len(pool) >= MIN_MATCHES else None


def random_time(fires: list[Fire], books: dict[date, Book], arm) -> tuple[float, float]:
    """P2: (mean change of a random check, share of 1,000 draws the rule's mean beats)."""
    rng = np.random.default_rng(SEED)
    draws = np.zeros((len(fires), 1000))
    for i, f in enumerate(fires):
        b = books[f.day]
        p = next(q for q in b.picks if q.name == f.name)
        at = [
            m
            for m in CHECKS
            if p.open_at(m)
            and (arm[1] is None or p.curve[m] >= arm[1])
            and not (b.base_stop_min is not None and b.base_stop_min <= m + 1)
        ]
        changes = np.array([b.closed(p, m) - b.base for m in at])
        draws[i] = rng.choice(changes, size=1000)
    means = draws.mean(axis=0)
    return float(means.mean()), float((np.mean([f.change for f in fires]) > means).mean())


def interval(x) -> list[float]:
    return [round(v, 1) for v in block_bootstrap_mean(np.asarray(x, float), seed=SEED)]


def split(fires: list[Fire], key) -> dict:
    out: dict = {}
    for f in fires:
        out.setdefault(key(f), []).append(f.change)
    return {
        k: {"fired": len(v), "mean": round(float(np.mean(v)), 1), "better": int(np.sum(np.array(v) > 0))}
        for k, v in sorted(out.items())
    }  # fmt: skip


def read(books: list[Book], arm, full: bool = True) -> dict:
    base = np.array([b.base for b in books])
    fires = [f for b in books if (f := fire(b, arm))]
    change = {f.day: f.change for f in fires}
    delta = np.array([change.get(b.day, 0.0) for b in books])
    rule = base + delta
    worst = max(1, round(len(books) * 0.05))
    out = {
        "arm": label(arm),
        "days": len(books),
        "fired": len(fires),
        "base_mean": round(float(base.mean()), 1),
        "change_a_day": interval(delta),
        "change_a_fired_day": round(float(np.mean([f.change for f in fires])), 1) if fires else None,
        "fired_better": sum(f.change > 0 for f in fires),
        "drawdown": [round(max_drawdown(base)), round(max_drawdown(rule))],
        "losing_days": [int((base < 0).sum()), int((rule < 0).sum())],
        "worst5": [round(float(np.sort(x)[:worst].mean())) for x in (base, rule)],
    }  # fmt: skip
    if full and fires:
        pairs = [(f, placebo(f, books, arm)) for f in fires]
        gap = [f.change - q for f, q in pairs if q is not None]
        p2 = random_time(fires, {b.day: b for b in books}, arm)
        out |= {
            "placebo_mean": round(float(np.mean([q for _, q in pairs if q is not None])), 1) if gap else None,
            "beats_placebo_by": interval(gap) if gap else None,
            "unmatched": len(fires) - len(gap),
            "random_time_mean": round(p2[0], 1),
            "beats_random_draws": round(p2[1], 3),
            "median_minute": int(np.median([f.m for f in fires])),
            "booked_at_close": round(float(np.mean([f.booked for f in fires])), 1),
            "later_widesl_skipped": sum(f.skipped for f in fires),
            "by_dte": split(fires, lambda f: f"{f.u} {f.dte}"),
            "by_index": split(fires, lambda f: f.u),
        }  # fmt: skip
    return out


def load_books(book: str, half: str, slip: float) -> list[Book]:
    lo, hi = HALVES[half]
    return [
        Book(d, names, json.loads((OUT / "days" / f"{d}.json").read_text()), BOOK_STOP[book], slip)
        for d, names in sorted(read_picks(book).items())
        if lo <= d <= hi
    ]


def chosen(rows: list[dict]) -> str | None:
    """The registered selection on the learning half: fires on 20+ days, gains, beats P1."""
    able = [
        r
        for r in rows
        if r["fired"] >= MIN_FIRED
        and r["change_a_day"][0] > 0
        and r.get("beats_placebo_by")
        and r["beats_placebo_by"][0] > 0
    ]
    return max(able, key=lambda r: r["change_a_day"][0])["arm"] if able else None


def verdict(r: dict) -> str:
    if r["fired"] < MIN_FIRED:
        return "inconclusive: fewer than 20 fired days"
    if r["change_a_day"][1] > 0 and r["beats_placebo_by"] and r["beats_placebo_by"][1] > 0:
        return "pass: return"
    base_dd, rule_dd = r["drawdown"]
    if (
        r["change_a_day"][0] >= PROTECT_COST
        and rule_dd >= base_dd * (1 - PROTECT_DD)
        and r["worst5"][1] >= r["worst5"][0]
    ):
        return "pass: protection"
    return "fail"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--half", choices=list(HALVES), required=True)
    p.add_argument("--arm", help="test half only: the chosen arm, e.g. 75:500 or 60:none")
    a = p.parse_args()
    if (a.half == "test") != bool(a.arm):
        raise SystemExit("--arm goes with --half test, and only with it")
    arms = ARMS
    if a.arm:
        t, g = a.arm.split(":")
        arms = ((float(t) / 100, None if g == "none" else float(g)),)
        assert arms[0] in ARMS
    result: dict = {"half": a.half}
    for book in ("t1", "core"):
        books = load_books(book, a.half, 0.005)
        result[book] = [read(books, arm) for arm in arms]
        rough = load_books(book, a.half, 0.01)
        for r, arm in zip(result[book], arms, strict=True):
            r["change_a_day_at_1pct"] = read(rough, arm, full=False)["change_a_day"]
        if book == "t1":
            result["no_action"] = {
                u: {
                    w: sum(decay(u, b.day).why == w for b in books)
                    for w in sorted({decay(u, b.day).why for b in books})
                }
                for u in INDICES
            }
    if a.half == "learning":
        result["goes_to_test"] = chosen(result["t1"])
    else:
        result["verdict"] = verdict(result["t1"][0])
    (HERE / f"result_{a.half}.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
