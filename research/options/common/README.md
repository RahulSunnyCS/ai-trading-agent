# Options: shared findings

**Last updated:** 2026-11-12
**Last updated:** 2026-11-03

These pages hold findings that belong to no single strategy: they concern the basket, the money, the
ranking that picks strategies each day, or the market state that might time them. A strategy's
variable page links here instead of repeating them.

| Page | Status | One-line takeaway |
|---|---|---|
| [One book on two brokers](two-broker-split.md) | Tested | Clubbing T1's lots (1 pick on both brokers, 2 lots of each other pick on one) beats mirrored copies by about ₹226 a day after brokerage; a ₹9k stop per broker costs nothing |
| [Portfolio stop](portfolio-stop.md) | Tested | A daily stop on the whole book trims the worst day; its effect on total and drawdown changes sign from mix to mix; no level passes |
| [Paper vs live](paper-vs-live.md) | Tested | Paper checks the overall stop at the candle close, live on tick: paper overstates live by about ₹40–55 a day a book (3–4%), interval includes zero |
| [Charges](charges.md) | Descriptive | Charges take 19–37% of gross in the rotations; at ₹20 an order Buy turns negative, Dir and Widesl survive thinly |
| [Rotation ranking](rotation-ranking.md) | Tested | The ranked basket beats random picks on the 2022–24 hold-out when the weekday / expiry / VIX fits carry it; recent return helps in one year and hurts in 2½ |
| [Evening prediction vs the 09:16 pick](evening-prediction-vs-0916.md) | Tested | The previous-close prediction names the same three Adaptive picks on 97% of days and earns the same: the real open adds +₹1 a day (interval −₹45 to +₹50) on Core-298; T1 reads −₹62 a day on 13 changed days; over two years Core is −₹18 (interval −₹73 to +₹33) and T1 −₹80 |
| [Intraday state](intraday-state.md) | Tested | No hourly market-state variable or VIX reading passes; two Dir trigger leads hold only in 2024–26 |
| [Index range persistence](index-range-persistence.md) | Tested | NIFTY's daily range persists in both directions: after an expanded session the next days run about 0.14 above a typical session, after a quiet one about 0.09–0.15 below it; VIX carries part of it, not all; expansion confirmed on 2016–21 with a close-to-close proxy |
| [Moved expiry days](moved-expiry-days.md) | Tested | Inconclusive: 11 holiday-shifted expiry days cannot show whether Adaptive on Core-298 or T1 earns less (intervals ±₹1,000–1,500; the positive point estimate rests on one day); NIFTY Buy reads worse, borderline |
| [Previous-session state](previous-session-state.md) | Descriptive | The previous session's VRP, skew and put/call ratio do not separate good Widesl or Dir days from bad (no t reaches 2 in size, 2024–26 NIFTY); asymmetric Widesl legs do not help |
| [Two-session sweep](two-session-sweep.md) | Tested | Half-day sets (morning + afternoon) chosen by a T1-style one-year selection do not beat T1 as traded (−₹260 [−446, −85] net per margin lot-day, drawdown 3× deeper) and are level with the sweep's own whole-day winners (+₹16); the afternoon set is the part that earns on non-expiry days (BL-185) |
| [Correlation](correlation.md) | Tested | Widesl variants are near-copies (0.85–0.92); Buy moves against Widesl; a trailing-correlation cap on the lists was killed (BL-090 Phase 3) |
| [Trading less on Fridays](friday-size-down.md) | Tested (forward verdict pending) | Fridays far from expiry earn less (NIFTY 2022–24: ₹81 vs ₹192, narrow pass); on 2021–24 NIFTY T1, skipping Fridays or dropping the weakest Friday pick passed, dropping afternoon starts failed; the decision reads 20 live Fridays (~Apr 2027) |

## The periods these pages use

| Name | Dates | Index | Used as |
|---|---|---|---|
| P1 | 2025-12-03 → 2026-10-08 (202 selection days) | NIFTY + SENSEX | the year the rotation rule was built on |
| P2 | 2025-01-10 → 2025-08-29 (157 days) | NIFTY + SENSEX | out-of-period slice (BL-071 part A) |
| P3 | 2022-04-05 → 2024-10-08 (618 days) | NIFTY only | the hold-out (BL-071 part B; imported vendor data) |
| BL-096–099 split | fit 2024-10-09 → 2025-10-08, holdout 2025-10-09 → 2026-10-09 | NIFTY + SENSEX | the parameter sweeps |

Most rotation results are **before charges** (stored variant results carry costs 0). Each page says
which.

## Related

- Strategy pages: [Widesl](../strategies/widesl/README.md), [Directional](../strategies/directional/README.md),
  [Buy](../strategies/buy-breakout/README.md).
- The forward journal that judges the lists on unseen days: [BL-058][bl058].

[bl058]: ../../../backlog/BL-058-options-rotation-forward-journal-and-ui.md
