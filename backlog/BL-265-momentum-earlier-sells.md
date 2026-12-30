# BL-265 — Momentum: sell a week before buying, and sell-only checks between rebalances

| | |
|---|---|
| **Priority** | P1 — it changes the orders on the strategy that carries real money |
| **Status** | In progress |
| **Type** | research |
| **Area** | momentum |
| **Created** | 2026-12-30 |
| **Depends on** | none |
| **TODO.md row** | 3.9.29 |

## Context

The headline (Four-Strategy Mix, BSE Tags) sells and buys on the same Friday, on ranks a week old, every
4 / 4 / 4 / 2 weeks, and sells nothing in between. Owner, 2026-12-30: (1) sell what drops out at
once and buy its replacement a week later; (2) between rebalances, check weekly and only sell what
has fallen past rank 20-25.

Earlier work: re-checking on Thursday was killed ([BL-246](BL-246-momentum-trade-day-recheck.md));
`sell_every_week` lost 8 to 15 points on an older default Broad
([cadence](../research/momentum/common/cadence.md)); price stops were killed
([stop](../research/momentum/strategies/broad/stop.md)). Neither idea was tested on the headline.

## Goal

A verdict on each, under a rule written first.

## Out of scope

Changing live orders, alerts or the dashboard.

## Plan

### Phase 0 — Pre-register
Full rule: [`bl265_criteria.json`](../packages/momentum-backtesting/search_spaces/bl265_criteria.json), committed before any run.

- **Hypothesis:** selling sooner than buying, or selling between rebalances, raises return or cuts the drawdown of the headline.
- **Universe:** the headline's four sleeves on their own point-in-time universes, unchanged.
- **Look-ahead check:** early sells use Friday-evening ranks and fill at the next session's open; weekly sells use ranks a week old.
- **Pass / kill rule:** arms E, W and L against as followed, all-Fridays book, rolling 3-year windows; a return branch and a risk branch.
- **Hold-out:** none. 2017-2026 chose the sleeves, so the base is in-sample; data to 2026-12-18.
- **Will not run:** listed in the JSON.

### Phase 1 — Test
- **Tasks:** `scripts/bl265_sells_and_deposits.py` (research only, no product code changes).
- **Deliverables:** `search_spaces/bl265_result.json`, the Result below, the findings page.
- **Done when:** the validations pass and the verdict is recorded.

## Risks

- The headline's past return is in-sample, so differences are read pair by pair, never as forecasts.

## Log

- 2026-12-30 — created and pre-registered; the owner asked for the test in chat ("test both ideas on my live mix").
