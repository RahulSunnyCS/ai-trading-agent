# Options: how far paper overstates live

**Status:** Tested · **Last updated:** 2026-11-02

## What it is

The gap between the engine's paper result and what the same picks make live, from where each checks
the stops. The engine checks the overall MTM stop at each 1-minute candle close and leg stops on the
bar's high / low; Quantiply checks both on every tick. AlgoTest can be set to "Trade monitoring: on
Candle Close" for the overall stop; Quantiply cannot (`docs/algotest-execution.md`).

## Live value

Live trades check every stop on tick. Paper (every stored rotation result) checks the overall stop at
the candle close and leg stops on tick, so leg stops add no gap; the overall stop does.

## Tested

| Item | Values tried | Data / period | Verdict | Evidence |
|---|---|---|---|---|
| BL-156 | Overall stop at the candle close (paper) vs on every tick (live; modelled from each minute's high / low with a 2% overshoot, calibrated on the 23 Oct live stop) | T1's and Core's Adaptive picks, 2025-01-10 → 2026-10-22, 1 lot, after brokerage | **No meaningful difference**: paper − live +₹56 / day on T1, 90% [−17, +144]; Core +₹38 [−35, +130] | [BL-156][bl156] |
| BL-196 | The same question over every ranked variant (Core-298 + T1-223) with two intrabar models (one leg at its extreme; BL-156's), checked against 53 one-lot live copies since 2026-10-19 | 2025-01-10 → 2026-11-02 (437 days), 1 lot, after brokerage | **Paper − live ~₹60 a day a book** with BL-156's model (Core +₹59 [−21, +150], T1 +₹64 [−10, +160]), the better fit to live (mean error ₹308 a copy, against ₹386 pessimistic and ₹465 for the close); up to ~₹200 under the pessimistic model | [BL-196][bl196] |

## What we know

- Paper overstates live by about ₹40–55 a day for a 3-lot book, roughly 3–4% of paper's +₹1,526
  (T1) and +₹917 (Core) a day. The interval includes zero on both books.
- The gap grows with the overshoot: at 0% T1's is +₹34 [−40, +128], at 5% +₹90 [+13, +182]. The 2%
  is one day's figure (23 Oct: −₹2,554 at a ₹2,500 stop).
- On a spike that comes back inside the minute, live stops out where paper does not (23 Oct
  `N_p100_1217`: −₹2,554 live, +₹1,053 on paper). Tick caps the worst day better but has the deeper
  drawdown.
- The model covers the stop check only. Slippage, fill delays and order rejections are not in it;
  BL-141's `obt rotation live-compare` measures the whole gap on captured live days.
- Over a longer window and all 521 variants (BL-196) the gap is the same size: about ₹60 a day a book,
  from a stop the close misses on ~1% of strategy-days, once a month on a book's picks. Of the 17 live
  stops since 19 Oct the close check shows 15; BL-156's model shows all 17 and 4 that live did not have.
- Ranking on intrabar-checked results does not help (BL-196: Core −₹134, T1 −₹228 a day), so the
  stored (close-check) results stay what the ranking reads.

## Not yet tested

- The real overshoot distribution, from the live captures once enough stopped days are in.

## Related

- [Widesl MTM stop](../strategies/widesl/mtm-sl.md), [Dir MTM stop](../strategies/directional/mtm-sl.md),
  [Buy MTM stop](../strategies/buy-breakout/mtm-sl.md); leg stops: [Widesl](../strategies/widesl/leg-sl.md),
  [Dir](../strategies/directional/leg-sl.md), [Buy](../strategies/buy-breakout/leg-sl.md).
- [Charges](charges.md).
- Results: `packages/option-backtesting/research/bl156/out/result.json` (git-ignored; regenerate with
  `replay.py --until 2026-10-22`).

[bl156]: ../../../backlog/BL-156-mtm-stop-tick-vs-candle-close.md
[bl196]: ../../../backlog/BL-196-intrabar-mtm-stop.md
