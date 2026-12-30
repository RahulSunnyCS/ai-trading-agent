# BL-266 — Momentum: add the weekly ₹10,000 only at an all-time high, or after a positive 2-3 weeks

| | |
|---|---|
| **Priority** | P1 — it decides when new real money goes in |
| **Status** | Done: killed |
| **Type** | research |
| **Area** | momentum |
| **Created** | 2026-12-30 |
| **Depends on** | BL-265 (its arm A curves) |
| **TODO.md row** | 3.9.30 |

## Context

Owner, 2026-12-30: with ₹10,000 a week to add, invest only when the portfolio is at an all-time high;
otherwise keep it and put the whole pile in at the next high, split equally over the four
strategies. Alternative: invest only when the last 2 or 3 weeks were positive.

Nothing in `research/` or the backlog tests when to add money.

## Goal

A verdict on whether waiting beats adding the money every week.

## Out of scope

Lot sizes, the weekly ₹50k lot plan ([BL-142](BL-142-momentum-kite-weekly-lots.md)) and taking money out.

## Plan

### Phase 0 — Pre-register
Full rule: [`bl266_criteria.json`](../packages/momentum-backtesting/search_spaces/bl266_criteria.json), committed before any run.

- **Hypothesis:** money added after strength ends up worth more, or falls less, than money added every week.
- **Universe:** the headline's four sleeves on their own point-in-time universes, unchanged.
- **Look-ahead check:** the signal is the previous Friday's book value; the money goes in at this Friday's close.
- **Pass / kill rule:** H, P2 and P3 against a deposit every week; a return branch, and a risk branch that must also beat simply holding the same share in cash.
- **Hold-out:** none. 2017-2026 chose the sleeves, so the base is in-sample; data to 2026-12-18.
- **Will not run:** listed in the JSON.

### Phase 1 — Test
- **Tasks:** `scripts/bl265_sells_and_deposits.py` (research only, no product code changes).
- **Deliverables:** `search_spaces/bl266_result.json`, the Result below, the findings page.
- **Done when:** the validations pass and the verdict is recorded.

## Result (2026-12-30): killed, all three

Numbers: [`bl266_result.json`](../packages/momentum-backtesting/search_spaces/bl266_result.json). ₹10,000 a week, waiting money in the liquid fund.
Median over 28 rolling 3-year plans, all-Fridays book, against adding the money every week:

| Rule | Final wealth | Plans that ended richer | Worst fall | Average share waiting | Beats holding the same share in cash |
|---|---|---|---|---|---|
| H, only at an all-time high | -5.7% | 0% | 0.9 pts shallower | 13% | 50% of plans |
| P2, last 2 weeks positive | -0.3% | 18% | 0.5 pts shallower | 4% | 86% |
| P3, last 3 weeks positive | -0.6% | 25% | 0.2 pts shallower | 4% | 89% |
| DIP, only 5%+ below the high (report only) | -3.6% | 14% | 0.6 pts shallower | 18% | 75% |

Full period (519 deposits, ₹51.9 lakh in): every week ₹2.96 crore; H ₹2.72 crore (-8.0%), with a longest
wait of 108 weeks; P2 -0.4%; P3 -0.7%. As followed: H -9.0%, P2 -0.4%, P3 -0.6%. Deciding on the same
Friday, or waiting money earning nothing, changes no verdict.

On Nifty 50, which nobody selected, H also ends lower (-2.5% median, 4% of plans richer) and does worse
than plain cash holding. DIP is slightly ahead there (+0.3%, 64% of plans); descriptive only.

**Why.** The book did well after highs (12.1% over the next 13 weeks against 6.0% otherwise), but the
money for H goes in after the recovery has already happened, at a higher price than it could have had.

## Risks

- The headline's past return is in-sample, so differences are read pair by pair, never as forecasts.

## Log

- 2026-12-30 — created and pre-registered; the owner asked for the test in chat ("test both ideas on my live mix", then added the deposit idea).
- 2026-12-30 — run at `1e6ccb3f` and judged on the committed rule: all three arms **killed**. The live strategy is unchanged.
- 2026-12-31 — review fix: the worst-fall figure left out each deposit's buying fee. Re-run with it counted: wealth figures identical, falls move by at most 0.2 points, no rounded figure above and no verdict changes.
