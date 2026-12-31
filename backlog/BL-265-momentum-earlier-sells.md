# BL-265 — Momentum: sell a week before buying, and sell-only checks between rebalances

| | |
|---|---|
| **Priority** | P1 — it changes the orders on the strategy that carries real money |
| **Status** | Done: killed |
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

## Result (2026-12-30): killed, all three

Numbers: [`bl265_result.json`](../packages/momentum-backtesting/search_spaces/bl265_result.json). 2017-01 to 2026-12-18, ₹2 lakh a sleeve,
itemised costs. All-Fridays book (judged):

| Arm | CAGR | Max drawdown | Sharpe | CAGR after tax | Median window CAGR change | CAGR wins | Sharpe wins | Median drawdown change |
|---|---|---|---|---|---|---|---|---|
| A, as followed | 31.3% | -28.5% | 1.06 | 25.4% | | | | |
| E, sell Monday, buy Friday | 30.0% | -26.1% | 1.07 | 24.2% | -1.4 pts | 4% | 64% | 2.2 shallower |
| W, weekly sells, today's line | 29.0% | -26.3% | 1.08 | 23.4% | -3.0 pts | 14% | 43% | 4.8 shallower |
| L, weekly sells, sector worse than 25 | 30.7% | -27.2% | 1.06 | 24.8% | -0.5 pts | 21% | 64% | 1.2 shallower |
| WM, W sold on Monday (report only) | 26.5% | -25.8% | 1.04 | 21.3% | -6.4 pts | 0% | 50% | 6.7 shallower |

As followed, full period: A 31.1%, E 29.9%, W 29.4%, L 31.5%. L is within noise of A either way.

**Why.** Names on the way out keep rising with the market. E's early sells gained 0.35% on average
between Monday's open and the usual Friday sale; W's gained 2.0% and L's 2.2% over the 4 weeks after
the sale. Meanwhile the money sat idle: 7% of the book on average in E, 13% in W, 2% in L. Paying the
liquid fund's return on it would add at most 0.4, 0.8 and 0.2 points of CAGR, which changes no verdict.
The shallower drawdowns come with less money invested; no matched-cash comparison was registered, so
that is a reading, not a test.

**Checks.** All four validations passed on all four sleeves.

## Risks

- The headline's past return is in-sample, so differences are read pair by pair, never as forecasts.

## Log

- 2026-12-30 — created and pre-registered; the owner asked for the test in chat ("test both ideas on my live mix").
- 2026-12-30 — run at `1e6ccb3f` and judged on the committed rule: all three arms **killed**. The live strategy is unchanged.
