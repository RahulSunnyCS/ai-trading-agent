"""BL-263 checks run before any result is read (learning half).

    uv run python research/bl263/check.py

1. A pick cut at any check equals the engine's own MTM at that minute (0% slippage, before charges).
2. An uncut pick equals the engine's gross.
3. A trigger found from the bars up to its minute alone is the same trigger.
4. One fired day printed in full, to be worked by hand. It prints no comparison with the unchanged book.
"""

import dataclasses
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import evaluate as ev  # noqa: E402

gross = lambda p, cut: p.net(cut) + ev.day_charges(p.u, str(p.day), *turnover(p, cut)).total  # noqa: E731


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


books = ev.load_books("t1", "learning", 0.0)
cells = 0
for b in books:
    for p in b.picks:
        for m in ev.CHECKS:
            if p.open_at(m + 1):
                assert abs(gross(p, m + 1) - p.curve[m + 1]) < 0.05, (b.day, p.name, m)
                cells += 1
        assert abs(gross(p, None) - p.curve[-1]) < 0.05, (b.day, p.name)
print(
    f"cut = engine MTM on {cells} pick-checks; uncut = gross on {sum(len(b.picks) for b in books)}"
)

real = ev.decay
fires = [(b, arm, f) for b in books for arm in ev.ARMS if (f := ev.fire(b, arm))]
for b, arm, f in fires:

    def cut_decay(u, day, m=f.m):
        d = real(u, day)
        return dataclasses.replace(
            d,
            share=tuple(s if c <= m else None for c, s in zip(ev.CHECKS, d.share, strict=False)),
        )

    ev.decay = cut_decay
    again = ev.fire(b, arm)
    assert (again.m, again.name) == (f.m, f.name), (b.day, arm)
ev.decay = real
print(f"{len(fires)} triggers found again from the bars up to their minute")

b, arm, f = next((x for x in fires if x[1] == (0.75, None) and x[2].dte == "1"), fires[0])
d = real(f.u, b.day)
past = sorted(x for x, v in ev.attrs().items() if x < b.day and v[f.u] == f.dte)[-2:][::-1]
print("\nby hand:", b.day, f.u, "DTE", f.dte, "arm", ev.label(arm))
print(" past closes 15:28:", [(str(x), ev.straddle(f.u, x)[ev.CLOSE]) for x in past])
print(
    " start 09:17:", d.start, "expected close:", d.expected, "expected decay:", d.start - d.expected
)
i = ev.CHECKS.index(f.m)
for c, s in list(zip(ev.CHECKS, d.share, strict=True))[max(0, i - 2) : i + 1]:
    print(
        f"  {9 + (15 + c) // 60:02d}:{(15 + c) % 60:02d} straddle {ev.straddle(f.u, b.day)[c]} share {s:.3f}"
    )
for p in b.picks:
    print(" ", p.name, "entry", p.entry, "stop %", ev.leg_stop(p.name) if ev.is_wide(p.name) else "-",
          "open", p.open_at(f.m), "P&L at check", round(p.curve[f.m], 2), "at fill", round(p.curve[f.m + 1], 2))  # fmt: skip
print("  closed:", f.name)
