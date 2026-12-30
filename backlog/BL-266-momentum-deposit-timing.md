# BL-266 — Momentum: add the weekly ₹10,000 only at an all-time high, or after a positive 2-3 weeks

| | |
|---|---|
| **Priority** | P1 — it decides when new real money goes in |
| **Status** | In progress |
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

## Risks

- The headline's past return is in-sample, so differences are read pair by pair, never as forecasts.

## Log

- 2026-12-30 — created and pre-registered; the owner asked for the test in chat ("test both ideas on my live mix", then added the deposit idea).
