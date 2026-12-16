# BL-246 — Momentum: re-check last Friday's buys and sells just before trading them

| | |
|---|---|
| **Priority** | P1 — it changes the orders on the strategy that carries real money |
| **Status** | Done: killed |
| **Type** | research |
| **Area** | momentum |
| **Created** | 2026-11-26 |
| **Depends on** | none |
| **TODO.md row** | 3.9.28 |

## Context

The headline (Four-Strategy Mix, BSE Tags: four Broad sleeves, every 4 / 4 / 4 / 2 weeks) ranks on
one Friday and trades at the next Friday's close (`signal_delay` 1). By then a week has passed.

Owner, 2026-11-26: on the Thursday evening (or the Friday) before trading, recalculate the sectors
and stocks. A stock on the buy list that has fallen below the sell line is not bought; it is sold.
A stock on the sell list that is back inside the line is kept.

Nearest earlier work: the one-week delay itself beat no delay on Broad
([execution](../research/momentum/common/execution.md)); price stop-losses were killed
([stop](../research/momentum/strategies/broad/stop.md)). The mix of the two (stale picks, fresh
veto) has not been tested.

## Goal

A verdict, under a rule written first, on whether the headline should re-check before trading.

## Out of scope

Changing the live orders, the Thursday tentative message or the dashboard.

## Plan

### Phase 0 — Pre-register
The full rule: [`bl246_criteria.json`](../packages/momentum-backtesting/search_spaces/bl246_criteria.json).

- **Hypothesis:** cancelling stale buys and sells on Thursday's data raises return or cuts the
  drawdown of the headline.
- **Universe:** the sleeves' own point-in-time universes, unchanged.
- **Look-ahead check:** the Thursday check uses closes up to the session before the fill, with the
  liquidity gate and membership of the week before. The check-ranking builder must reproduce the
  engine's own row when given Friday's close.
- **Pass / kill rule:** arm T (Thursday) against as followed, all-Fridays book, 28 rolling 3-year
  windows; a return branch and a risk branch (see the JSON).
- **Hold-out:** none. 2017-2026 chose the sleeves, so this is in-sample for the base; data to
  2026-11-20.
- **Will not run:** price stops, other sell lines or check days, cash for freed money, re-tuning,
  the 2012-2016 backcast.

### Phase 1 — Test
- **Tasks:** `scripts/bl246_trade_day_recheck.py` (research only, no product code changes);
  validation runs; arms A, T, F, T_split, T_sells, T_buys.
- **Deliverables:** `search_spaces/bl246_result.json`; Result below; the execution findings page.
- **Done when:** both validations pass and the verdict is recorded.

### Phase 2 — Only if it passes
Build the re-check into Friday's orders. Needs the owner's yes.

## Result (2026-11-27): killed

The Thursday re-check (arm T) passes neither branch of the registered rule. The headline stays as
it is. Numbers: [`bl246_result.json`](../packages/momentum-backtesting/search_spaces/bl246_result.json),
2017-01 to 2026-11-20, Rs 2 lakh, itemised costs.

All-Fridays book (judged), full period:

| Arm | CAGR | Max drawdown | Sharpe | CAGR after tax |
|---|---|---|---|---|
| A, as followed | 31.07% | -28.45% | 1.05 | 25.17% |
| **T, Thursday re-check** | **31.37%** | **-27.07%** | **1.06** | **25.26%** |
| F, Friday re-check (report only) | 31.59% | -27.63% | 1.07 | 25.45% |
| T, no replacement pick | 31.38% | -27.39% | 1.06 | 25.34% |
| T, holdings only | 31.41% | -27.63% | 1.06 | 25.26% |
| T, buys only | 31.38% | -28.07% | 1.06 | 25.42% |

Against A over 28 rolling 3-year windows:

| Arm, book | Median CAGR change | CAGR wins | Sharpe wins | Median drawdown change |
|---|---|---|---|---|
| **T, all Fridays (judged)** | **-0.11 pts** | **46%** | **43%** | **0.70 pts shallower** |
| T, as followed | -1.67 pts | 32% | 32% | 0.98 pts shallower |
| F, all Fridays | +1.17 pts | 61% | 61% | 0.80 pts shallower |
| F, as followed | +1.72 pts | 68% | 68% | 1.72 pts shallower |
| T, no replacement, all Fridays | +0.06 pts | 50% | 57% | 0.86 pts shallower |
| T, holdings only, all Fridays | -0.24 pts | 43% | 46% | 0.66 pts shallower |
| T, buys only, all Fridays | +0.33 pts | 86% | 86% | 0.14 pts deeper |

As followed, full period: CAGR 30.68% (A) against 30.24% (T) and 31.70% (F).

**What the re-check changed**, per sleeve rebalance, averaged over the four sleeves: about 0.7
planned buys cancelled, 0.8 extra sells and 0.2 planned sells kept.

**Why it adds nothing** (mean return over the next 4 weeks from the fill, median in brackets,
arm T):

| Names | n | Next 4 weeks |
|---|---|---|
| Cancelled buys | 1,444 | +1.87% (+0.80%) |
| Their replacements | 1,715 | +1.94% (+0.82%) |
| Planned sells kept | 500 | +1.89% (+1.57%) |
| Extra sells | 1,573 | +2.42% (+1.51%) |

A fall past the exit rank by Thursday did not predict a further fall. No market baseline is
subtracted, so read the rows against each other only.

**On the Friday version.** F's numbers are over the return branch's lines, but F was declared
report-only before the run: it ranks on the very close it fills at, which cannot be traded. T and
F are the same rule one day apart and differ by 1.3 to 3.4 points of median window CAGR, the size of
change this strategy shows from moving a trade by a few days (BL-161), so F is not read as an edge.

**Checks.** On all four sleeves a re-check equal to the plan reproduced the equity and trades
exactly, and the weekly re-ranking given Friday's close matched the engine's rank row in all 529
weeks. Thursday prices were spot-checked against daily bars.

## Risks

- A fresh veto may undo the benefit of the one-week delay (buying after a pullback).
- Live, the check can run only after Thursday's stock data has arrived.

## Log

- 2026-11-26 — created. Owner's answers: judge on Thursday data, show Friday beside it; the sell
  line is the existing exit rank; any holding past the line is sold, not only the listed ones; no
  preference on freed money, so "next best fresh pick" is the judged form (Claude's choice, before
  any run).
- 2026-11-27 — Phase 1 done: **killed**. Run from `scripts/bl246_trade_day_recheck.py` at
  `b7612b0f` against the main checkout's data. Between the validation-only run (no results) and the
  judged run: the history window per re-ranked week went from 130 to 66 weekly rows (validated again
  inside the judged run), a name with no check price was made to keep its planned rank in every
  case as the rule says, and a name just sold is no longer also counted as a cancelled buy. No
  threshold or arm changed.
