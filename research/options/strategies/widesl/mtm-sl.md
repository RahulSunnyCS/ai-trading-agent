# Widesl: overall MTM stop

**Status:** Tested · **Last updated:** 2026-11-19

## What it is

A rupee cap on the strategy's combined mark-to-market for the day, per lot. When it is reached every open
leg is closed and the strategy is done for the day. Set by `overall.stop_loss_inr`. The engine closes at
the end of the 1-minute bar, so on fast days the realised loss overshoots the level ([BL-066][bl066]).

## Live value

₹2,500 per lot in all three live Widesl files and every Core rotation Widesl file. T1's own Widesl settings
use ₹3,000 (`N_wide-t1s8`) or ₹4,000 (`N_wide-t1s4`, `N_p150-t1s11`, `S_p285-t1s22`).

## Tested

| Item | Values tried | Data / period | Verdict | Evidence |
|---|---|---|---|---|
| [BL-182][bl182] E3 | profit target ₹500 … ₹4,000 (11 levels), profit lock (arm → lock) at 2k→1k, 3k→1.5k, 3k→2k, 4k→2k, 4k→3k, lock-and-trail (arm, breakeven, 1:1) at 2k / 3k / 4k — on a **morning-only** set (09:17–11:47 → 12:00), Adaptive's two picks, replayed on the engine's per-minute profit path | 434 pick days 2025-01-10 → 2026-10-27, after charges, seen data, descriptive sweep | Targets hurt at every level (a morning Widesl earns by decay); locks neutral to mildly helpful; the ₹3,000 lock-and-trail +91 / −13,836 against the plain +64 / −16,609, never hurting by period, while the fixed 09:17 files do not gain. A lead | [Session split](session-split.md) |
| [BL-182][bl182] E2 | ₹500, 750, 1,000, 1,250, 1,500, 1,750, 2,000, 3,000, 4,000 on a **morning-only** set (09:17–11:47 → 12:00), Adaptive's two picks, the files' ₹2,500 as the base | 434 pick days 2025-01-10 → 2026-10-27, after charges, seen data, descriptive sweep | Tighter stops earn less (hit on 41–99 % of pick-days); ₹3,000 / ₹4,000 earn +140 / +168 a day against +64, in every half-year, with a deeper morning drawdown; the fixed 09:17 files barely move. A lead: a morning set needs a looser stop than a whole-day one | [Session split](session-split.md) |
| BL-070 | ₹2,500 vs no overall stop (leg stops kept), all 150 Widesl variants | 2025-09-01 → 2026-10-08, 1 lot, before charges | **Keep only for SENSEX OTM2**; elsewhere the stop costs more than it saves | [BL-070][bl070] |
| BL-098 Phase 2 | none, ₹1,000, ₹1,500, ₹2,000, ₹2,500, ₹3,000, ₹3,500, ₹4,000 | holdout 2025-10-09 → 2026-10-09, **after charges** | Descriptive ranking; Phase 3 pending | [BL-098 report][bl098q] |
| BL-156 | Overall stop checked at each 1-minute candle close (the engine) vs on every tick (live; modelled from each minute's high / low, calibrated on the 23 Oct live stop) | T1's and Core's Adaptive picks, 2025-01-10 → 2026-10-22, 1 lot, after brokerage | **No meaningful difference**: close +₹56 / day on T1, 90% [−17, +144]; Core +₹38 [−35, +130] | [BL-156][bl156] |
| BL-193 | ₹3,000 instead of ₹2,500 on all 150 Core Widesl files (NIFTY OTM1 / ₹80 / ₹100, SENSEX OTM2 / ₹250 / ₹320, 25 slots each), standalone and in Adaptive (Core and T1) | Standalone 2024-10-09 → 2026-10-29; Adaptive replay 2025-01-10 → 2026-10-29; 1 lot, after brokerage; 2025-10-09 → 2026-10-09 decides | **Killed**: Core −₹72 a day [−204, +49], T1 −₹146 [−241, −62] (drawdown 19% deeper). Standalone −₹2 to +₹11 a strategy-day (five of six rise), 5th-percentile day 14–16% deeper, stop fires ~25% less | [BL-193][bl193] |
| BL-196 | The stop checked inside the minute (one leg at its extreme; and BL-156's index-driven model) vs the close; every stop + ₹500; all 521 ranked variants, standalone and in Adaptive | 2024-10-09 → 2026-11-02; Adaptive 2025-01-10 → 2026-11-02; 1 lot, after brokerage; 2025-10-09 → 2026-10-09 decides | **Keep ₹2,500 and the close-ranked list**: the close misses a stop on 1.4–2.2% of Core Widesl strategy-days (BL-156's model; 2.8–4.4% pessimistic); ranking on intrabar results killed; + ₹500 no clear gain (T1 −₹210 a day against today under BL-156's model) | [BL-196][bl196] |
| BL-235 | SENSEX OTM1 with the overall stop ₹3,000 beside OTM1 at ₹2,500 and the live OTM2 at ₹2,500, 25 start times | fit 2024-10-09 → 2025-10-08, test 2025-10-09 → 2026-11-18, after charges and 0.5% slippage | Descriptive: ₹3,000 − ₹2,500 on OTM1 is +₹11.9 [−1.8, +25.9] a lot-day in the fit year and −₹5.1 [−20.2, +10.0] in the test year (the stop fires on 12.6% of slot-days instead of 16.3%); as a swap for the live OTM2 it was killed (−₹25.7 [−47.3, −3.6] in the test year, a deeper drawdown) | [BL-235](../../../../backlog/BL-235-sensex-widesl-otm1.md) |

Family means, 1 lot, with ₹2,500 → without ([BL-070][bl070], before charges):

| Family | Total | Max drawdown | Days the stop fired |
|---|---|---|---|
| NIFTY OTM1 | ₹41,881 → ₹55,512 | −₹27,702 → −₹24,016 | 35 |
| NIFTY closest premium | ₹34,815 → ₹43,418 | −₹25,199 → −₹24,541 | 41 |
| SENSEX OTM2 | ₹19,657 → ₹16,513 | −₹27,384 → −₹36,102 (**+32%**) | 33 |
| SENSEX closest premium | ₹23,260 → ₹29,900 | −₹30,371 → −₹32,624 | 40 |

MTM rows in the BL-098 post-charge top four: NIFTY 13:00–15:30 ₹100 with **no** MTM stop leads (₹22,798,
₹94 a day, worst day −₹5,021); ₹3,500 and ₹4,000 follow at ₹20.6k. NIFTY OTM1 midday with no MTM stop is
fourth (₹13,255) but with a worst day of −₹8,125 and CVaR −₹4,900, against about −₹4,000 / −₹3,200 for
the stopped rows. SENSEX ₹250 at ₹4,000 makes ₹11,718 (morning) and ₹18,034 (afternoon) against the
baseline ₹13,883 in the afternoon.

## What we know

- Before charges, the ₹2,500 stop lowers NIFTY Widesl's total and does not deepen its drawdown when
  removed. On the days it fired, the stopped strategy lost more than the unstopped one would have: the
  end-of-bar overshoot.
- SENSEX OTM2 is the exception: without the stop its drawdown is 32% deeper and its total lower.
- Without the stop the worst single day roughly doubles (about −₹3,800 → −₹7,500 per lot across all 248
  variants, BL-070). After charges, the no-stop NIFTY rows lead on net but carry that tail (BL-098).
- In the rotation the stops help the ranking: every DRB list earns less on the no-stop results although
  the variants earn more (BL-070). The stop is part of what the ranking learns to pick.

- **₹3,000 instead of ₹2,500 (BL-193):** each Widesl alone moves by −₹2 to +₹11 a day (five of six families rise; three fall on 2025-10 → 2026-10) but its bad
  days are 14–16% deeper, and Adaptive does worse with them (Core −₹72, T1 −₹146 a day on 2025-10 →
  2026-10). ₹2,500 stays.

- **Paper checks this stop at each minute's close; Quantiply checks every tick** (BL-156). On a spike that
  comes back inside the minute, live stops out where paper does not: 23 Oct `N_p100_1217` made −₹2,554
  live against +₹1,053 on paper. Over 431 days of T1's picks, the candle close earned about ₹56 a day
  more, but the interval includes zero. Paper therefore overstates live by about ₹40–55 a day for the
  book. AlgoTest can be set to check on candle close; Quantiply cannot.

- **How often the close check misses a stop (BL-196):** on 1.4–2.2% of Core Widesl strategy-days
  under BL-156's model (0.5–1.1% for T1's own; 2.8–4.4% for Core's under the pessimistic one), once a month on a book's picks (2 Nov `N_p80_1032`:
  −₹2,568 live, +₹2,022 on paper). Raising the stop by ₹500 removes most of those, but each Widesl's bad
  days deepen (5th-percentile day about −₹2,550 → −₹3,060) and Adaptive earns no more; ₹2,500 stays.

## Not yet tested

- Per-family levels as a pre-registered rule on unseen days (BL-070 ran no other level).
- Stop × leg-stop and stop × trail interactions (BL-098 Phase 3, now BL-104).
- Daily stops on a whole mix: see [portfolio stop](../../common/portfolio-stop.md).

## Related

- [Directional MTM stop](../directional/mtm-sl.md); [leg stop](leg-sl.md).
- Scripts: `research/bl070/` (`gen_variants.py`, `run_variant.py`, `analyse.py`); BL-098 rows in
  `research/bl097/results/widesl_sweep_postcharge.csv`. Both git-ignored; regenerate with those scripts.

[bl156]: ../../../../backlog/BL-156-mtm-stop-tick-vs-candle-close.md
[bl193]: ../../../../backlog/BL-193-widesl-mtm-stop-3000.md
[bl196]: ../../../../backlog/BL-196-intrabar-mtm-stop.md
[bl066]: ../../../../backlog/BL-066-drb-6w3l2-daily-stop.md
[bl070]: ../../../../backlog/BL-070-drb-without-per-strategy-stops.md
[bl098q]: ../../../../backlog/BL-098-widesl-qualified-list-post-charge.md
[bl182]: ../../../../backlog/BL-182-widesl-split-session.md
