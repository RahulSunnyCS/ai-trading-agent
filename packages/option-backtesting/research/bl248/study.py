"""BL-248: ITM2 Widesl added to the T1 ranking pool (Core-298 + T1 + 50 variants).

    TRADING_DATA_ROOT=/Volumes/TradingData uv run python research/bl248/study.py parity|simulate|study

The method and every reported number are fixed in BL-248 Phase 0. Nothing in the repo's ranking code
or stored results is changed; output goes to research/bl248/results/ (git-ignored).
"""

from __future__ import annotations

import csv
import json
import pathlib
import sys
from datetime import date, timedelta

import numpy as np

from option_backtesting.data.reference.loader import (
    MissingReferenceData,
    default_reference_data,
)
from option_backtesting.fyers.daily import data_dir
from option_backtesting.legwise.engine import simulate_day
from option_backtesting.legwise.market import load_day
from option_backtesting.legwise.schema import load_legwise
from option_backtesting.rotation import (
    daylog,
    expiry,
    lot_plans,
    pick,
    readout,
    score,
    store,
    variants,
)
from option_backtesting.rotation.lists import SIZING_DATE

HERE = pathlib.Path(__file__).parent
OUT = HERE / "results"
VARIANTS = HERE / "variants"
END = date(2026, 11, 30)
HOLD = date(2025, 12, 1)
SEED, RESAMPLES, BLOCK, LEVEL = 20261201, 2000, 5, 0.90
SLIP = 0.5
SLOTS = [
    s
    for s in (f"{h:02d}{m:02d}" for h in range(9, 16) for m in (2, 17, 32, 47))
    if "0917" <= s <= "1517"
]
INDICES = (("N", "NIFTY", "OTM1"), ("S", "SENSEX", "OTM2"))


class EarliestRowReference:
    """BL-181's research-only override: days before the first reference row use that row."""

    def __init__(self, ref):
        self._ref = ref

    def __getattr__(self, name):
        return getattr(self._ref, name)

    def _early(self, call, underlying, when):
        try:
            return call(underlying, when)
        except MissingReferenceData:
            return call(underlying, date(2024, 10, 3))

    def lot_size(self, underlying, expiry_day):
        return self._early(self._ref.lot_size, underlying, expiry_day)

    def strike_step(self, underlying, as_of):
        return self._early(self._ref.strike_step, underlying, as_of)


def is_itm2_wide(name: str) -> bool:
    return "_witm2_" in name


_is_wide = variants.is_wide


def widened_is_wide(name: str) -> bool:
    return is_itm2_wide(name) or _is_wide(name)


def reconstruction():
    root = data_dir()
    core = list(variants.variant_names())
    names = core + [n for n in variants.track_names("t1") if n not in core]
    return root, daylog.reconstruction(root, names)


def make_variants() -> list[pathlib.Path]:
    VARIANTS.mkdir(exist_ok=True)
    out = []
    for letter, _, strike in INDICES:
        for slot in SLOTS:
            text = (variants.STRATEGIES_DIR / f"{letter}_wide_{slot}.yaml").read_text()
            assert text.count(f"strike_type: {strike}") == 2, (letter, slot)
            text = text.replace(f"strike_type: {strike}", "strike_type: ITM2")
            lines = text.split("\n")
            ids = [i for i, line in enumerate(lines) if line.startswith("  id: ")]
            assert len(ids) == 1
            lines[ids[0]] = f"  id: bl248_{letter}_witm2_{slot}"
            path = VARIANTS / f"{letter}_witm2_{slot}.yaml"
            path.write_text("\n".join(lines))
            out.append(path)
    return out


def slip_cost(day) -> float:
    """0.5% of every entry and exit on the path actually traded (the method of commit 8c4c3d29:
    the day is not simulated again with moved prices, so no stop or re-entry diverges)."""
    return sum(
        t.qty * (SLIP / 100) * (t.entry_price + t.exit_price)
        for t in day.trades
        if t.exit_price is not None
    )


def both(spec, data, ref) -> dict:
    """One day's row: unslipped (what the ranking reads) and after 0.5% slippage."""
    a = simulate_day(spec, data, ref, date.fromisoformat(SIZING_DATE))
    return {
        "net": round(a.gross - a.costs, 2), "gross": round(a.gross, 2), "n": len(a.trades),
        "gross_slip": round(a.gross - slip_cost(a), 2), "n_slip": len(a.trades),
    }  # fmt: skip


def stored(name: str, root) -> dict[date, dict]:
    path = store.result_path(name, root)
    with path.open(newline="") as f:
        return {date.fromisoformat(r["day"]): r for r in csv.DictReader(f)}


def parity() -> None:
    """The Core Widesl files re-simulated here must equal the rotation store (no ITM2 read)."""
    root, rec = reconstruction()
    ref = EarliestRowReference(default_reference_data())
    days = [d for d in rec.days if d <= END][::60]
    checked = bad = 0
    for letter, underlying, _ in INDICES:
        names = [f"{letter}_wide_{s}" for s in ("0917", "1317")]
        want = {n: stored(n, root) for n in names}
        for d in days:
            data = load_day(root, underlying, d)
            for n in names:
                got = both(load_legwise(variants.strategy_path(n)), data, ref)
                checked += 1
                if abs(got["gross"] - float(want[n][d]["gross"])) > 0.05:
                    bad += 1
                    print("differs", n, d, got["gross"], want[n][d]["gross"])
    print(f"parity: {checked} rows checked, {bad} differ")


def simulate() -> None:
    root, rec = reconstruction()
    ref = EarliestRowReference(default_reference_data())
    days = [d for d in rec.days if d <= END]
    OUT.mkdir(exist_ok=True)
    files = make_variants()
    for letter, underlying, _ in INDICES:
        specs = {f.stem: load_legwise(f) for f in files if f.stem.startswith(letter + "_")}
        rows: dict[str, list[dict]] = {n: [] for n in specs}
        for i, d in enumerate(days):
            data = load_day(root, underlying, d)
            for n, spec in specs.items():
                rows[n].append({"day": d.isoformat(), **both(spec, data, ref)})
            if (i + 1) % 50 == 0:
                print(f"{underlying} {i + 1}/{len(days)}", flush=True)
        for n, r in rows.items():
            with (OUT / f"{n}.csv").open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(r[0]))
                w.writeheader()
                w.writerows(r)
        print(f"{underlying}: {len(specs)} variants x {len(days)} days written", flush=True)


def previous_session(day: date, holidays) -> date:
    d = day - timedelta(days=1)
    while not daylog.is_trading_day(d, holidays):
        d -= timedelta(days=1)
    return d


def metrics(rows: list[dict], key: str = "net") -> dict:
    net = np.array([r[key] for r in rows])
    cum = np.cumsum(net)
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    return {
        "days": int(net.size), "total": float(net.sum()), "mean": float(net.mean()),
        "win": float((net > 0).mean()), "worst_day": float(net.min()),
        "max_drawdown": float((peak - cum).max()),
    }  # fmt: skip


def interval(diff: np.ndarray) -> dict:
    mean, lo, hi = readout.block_bootstrap_mean(diff, RESAMPLES, BLOCK, SEED, LEVEL)
    return {"n": int(diff.size), "mean": mean, "lower": lo, "upper": hi}


def family_of(name: str) -> str:
    if is_itm2_wide(name):
        return "ITM2 Widesl"
    if _is_wide(name):
        return "other Widesl"
    return "Dir" if variants.is_dir(name) else "other"


def study() -> None:
    root, rec = reconstruction()
    holidays = daylog.holiday_names()
    names = list(rec.cols)

    new, extra = [], {}
    for letter, _, _ in INDICES:
        for slot in SLOTS:
            name = f"{letter}_witm2_{slot}"
            with (OUT / f"{name}.csv").open(newline="") as f:
                extra[name] = {date.fromisoformat(r["day"]): r for r in csv.DictReader(f)}
            new.append(name)
    n_days = sum(d <= END for d in rec.days)
    values = rec.values[:n_days]
    days = rec.days[:n_days]
    add = np.array([[float(extra[n][d]["net"]) for n in new] for d in days])

    done: dict[tuple[str, date], tuple[float, float]] = {}

    def price(wanted: set[tuple[str, date]]) -> None:
        """Slippage for every picked (strategy, day): one day's bars held at a time."""
        ref = EarliestRowReference(default_reference_data())
        rows = {n: stored(n, root) for n in {n for n, _ in wanted}}
        specs = {n: load_legwise(variants.strategy_path(n)) for n in rows}
        by_day: dict[date, list[str]] = {}
        for n, d in wanted:
            by_day.setdefault(d, []).append(n)
        for i, day in enumerate(sorted(by_day)):
            loaded: dict = {}
            for n in by_day[day]:
                underlying = variants.underlying_of(n)
                if underlying not in loaded:
                    loaded[underlying] = load_day(root, underlying, day)
                sim = simulate_day(specs[n], loaded[underlying], ref, date.fromisoformat(SIZING_DATE))
                r = rows[n][day]
                gross = float(r["gross"])
                fee = lot_plans.brokerage(int(float(r["n_trades"])))
                done[n, day] = (gross - slip_cost(sim) - fee, gross - fee)
            if (i + 1) % 50 == 0:
                print(f"slippage {i + 1}/{len(by_day)} days", flush=True)

    def figures(name: str, day: date) -> tuple[float, float]:
        """(net after slippage and brokerage, net after brokerage only) of one pick."""
        if name in extra:
            r = extra[name][day]
            fee = lot_plans.brokerage(int(r["n"]))
            return float(r["gross_slip"]) - fee, float(r["gross"]) - fee
        return done[name, day]

    def run(cols: list[str], matrix: np.ndarray) -> list[dict]:
        out = []
        for i, day in enumerate(days):
            if i < 63 or day.weekday() >= 5 or days[i - 1] != previous_session(day, holidays):
                continue
            a = rec.attrs[day]
            hist = pick.History(
                days[:i], cols, matrix[:i], rec.weekday[:i], rec.band[:i], rec.dte_n[:i], rec.dte_s[:i], ""
            )  # fmt: skip
            assert all(d < day for d in hist.days)
            rule = expiry.expiring_index(a["dte_n"], a["dte_s"])
            core = pick.score_history(
                hist, day, float(a["vix_open"]),
                {"dte_n": a["dte_n"], "dte_s": a["dte_s"]}, expiry_only=rule,
            )["C"]["core"]  # fmt: skip
            out.append({"day": day, "picks": core, "expiry": rule is not None})
            if len(out) % 50 == 0:
                print(f"ranked {len(out)} days", flush=True)
        return out

    base = run(names, values)
    score.is_wide = widened_is_wide  # ITM2 Widesl counts as Widesl, for the arm only
    arm = run(names + new, np.hstack([values, add]))
    score.is_wide = _is_wide
    assert [r["day"] for r in base] == [r["day"] for r in arm]
    slot_names = [f"{x}_wide_{s}" for x, _, _ in INDICES for s in SLOTS]
    wanted = {(n, r["day"]) for r in base + arm for n in r["picks"] if n not in extra}
    wanted |= {(n, r["day"]) for r in base for n in slot_names}
    price(wanted)
    for r in base + arm:
        money = [figures(n, r["day"]) for n in r["picks"]]
        r["net"], r["noslip"] = sum(m[0] for m in money), sum(m[1] for m in money)

    diff = np.array([a["net"] - b["net"] for a, b in zip(arm, base, strict=True)])
    year = {y: np.array([r["day"].year == y for r in base]) for y in (2025, 2026)}
    held = [r["day"] >= HOLD for r in base]
    picked = [(p, r["expiry"]) for r in arm for p in r["picks"] if is_itm2_wide(p)]
    dropped: dict[str, int] = {}
    for b, a in zip(base, arm, strict=True):
        for p in set(b["picks"]) - set(a["picks"]):
            dropped[family_of(p)] = dropped.get(family_of(p), 0) + 1
    base_n: dict[str, int] = {}
    for r in base:
        for p in r["picks"]:
            base_n[family_of(p)] = base_n.get(family_of(p), 0) + 1

    slots = {}
    ranked_days = [r["day"] for r in base]
    for letter, _, _ in INDICES:
        for slot in SLOTS:
            itm = np.array([figures(f"{letter}_witm2_{slot}", d)[0] for d in ranked_days])
            otm = np.array([figures(f"{letter}_wide_{slot}", d)[0] for d in ranked_days])
            slots[f"{letter}_{slot}"] = [float(itm.mean()), float(otm.mean())]

    # the daily figures, for reading any slice without replaying again
    with (OUT / "daily.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["day", "expiry_rule", "base_net", "arm_net", "base_picks", "arm_picks"])
        for b, a in zip(base, arm, strict=True):
            w.writerow([b["day"], int(b["expiry"]), round(b["net"], 2), round(a["net"], 2),
                        " ".join(b["picks"]), " ".join(a["picks"])])  # fmt: skip
    with (OUT / "slot_daily.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["day", "index", "slot", "itm2_net", "core_net", "own_expiry"])
        for d in ranked_days:
            a = rec.attrs[d]
            for letter, _, _ in INDICES:
                own = str(a["dte_n" if letter == "N" else "dte_s"]) == "0"
                for slot in SLOTS:
                    w.writerow([d, letter, slot, round(figures(f"{letter}_witm2_{slot}", d)[0], 2),
                                round(figures(f"{letter}_wide_{slot}", d)[0], 2), int(own)])  # fmt: skip

    m, bm = metrics(arm), metrics(base)
    d = interval(diff)
    halves = {y: interval(diff[k]) for y, k in year.items()}
    if (
        d["lower"] > 0
        and all(h["mean"] > 0 for h in halves.values())
        and m["max_drawdown"] <= 1.25 * bm["max_drawdown"]
    ):
        verdict = "adds value"
    elif d["mean"] <= 0:
        verdict = "no gain"
    else:
        verdict = "inconclusive"
    out = {
        "window": [ranked_days[0], ranked_days[-1]], "days": len(ranked_days), "verdict": verdict,
        "base": bm, "arm": m, "diff": d, "diff_by_year": halves,
        "last_year": {
            "base": metrics([r for r, h in zip(base, held, strict=True) if h]),
            "arm": metrics([r for r, h in zip(arm, held, strict=True) if h]),
            "diff": interval(diff[np.array(held)]),
        },
        "no_slippage": {"base": metrics(base, "noslip"), "arm": metrics(arm, "noslip")},
        "days_picks_differ": sum(set(a["picks"]) != set(b["picks"]) for a, b in zip(arm, base, strict=True)),
        "core_picks": 3 * len(arm),
        "itm2_picks": len(picked),
        "itm2_by_index": {x: sum(p.startswith(x) for p, _ in picked) for x in "NS"},
        "itm2_on_expiry_days": sum(e for _, e in picked),
        "expiry_days": sum(r["expiry"] for r in arm),
        "base_picks_by_family": base_n, "dropped_by_family": dropped,
        "slot_means_itm2_vs_core_wide": slots,
    }  # fmt: skip
    (OUT / "study.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v for k, v in out.items() if not k.startswith("slot_")}, indent=1, default=str))
    for x in "NS":
        pairs = [v for k, v in slots.items() if k.startswith(x)]
        print(x, "slot mean ITM2", np.mean([p[0] for p in pairs]), "core wide", np.mean([p[1] for p in pairs]),
              "slots where ITM2 higher", sum(p[0] > p[1] for p in pairs), "of", len(pairs))  # fmt: skip


if __name__ == "__main__":
    {"parity": parity, "simulate": simulate, "study": study}[sys.argv[1]]()
