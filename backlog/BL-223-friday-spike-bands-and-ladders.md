# BL-223 — Friday straddle spike: which rise works, and one lot early plus one lot later

| | |
|---|---|
| **Priority** | P2 — the owner's follow-up to BL-258: frequency against edge across spike sizes, as a two-lot ladder |
| **Status** | Done — killed: D3 (2 lots at 40/120) failed its test (p 0.112, BL-258's events); small rises lose, rises of 40+ positive in both periods (descriptive) |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-12 |
| **Depends on** | BL-258 (the trigger, the trade, the placebo; its 40-point read), BL-091 |
| **TODO.md row** | 3.10.71 |

## Context

BL-258 sold the base Widesl after the rolling ATM straddle held 40 points (SENSEX 120) above its day's low on
a non-expiry Friday: +₹878 a trigger day against −₹113 for the same minute on quiet Fridays (2025–26, 28
events), the same sign on NIFTY 2022–24 (8 events) but too few to pass; on Monday–Thursday the same trade
lost. The owner, 2026-11-12: try 20, 30, 50 and 60 points too (SENSEX 3×); a smaller rise fires more often,
so if it also pays, put one lot on the small rise and the second on a larger one — "mix and match" and see
which band works.

## Goal

The band or two-lot ladder with the best total over the last two years' Fridays, and one test of it on
NIFTY 2022–24 Fridays.

## Out of scope

Other weekdays (BL-258's Mon–Thu read), other hold lengths, entry windows, trades or stops; more than two
lots; changing what trades.

## Plan

### Phase 0 — Pre-register (owner's answers 2026-11-12; committed before any run)
- **Days, trigger, trade, costs:** as BL-258 Phase 0 (non-expiry Fridays not excluded by `data_quality`;
  rolling ATM straddle from `research/common/straddle_series.py`; a band fires at the first minute m whose
  minutes m−4 … m all sit at least the band above the running low; entry at m + 1, none after 15:00; the
  live base Widesl of the index, `N_wide_0917.yaml` / `S_wide_0917.yaml`, entry moved to that minute; 0.5 %
  slippage; brokerage ₹20 × 1.18 × 2 per trade). One entry per band a day.
- **Bands:** k = 1 … 5: **NIFTY 20 / 30 / 40 / 50 / 60, SENSEX 60 / 90 / 120 / 150 / 180** points.
- **Combinations (15, all at two lots):** **D_k** = 2 lots on band k's entry (5); **L_a,b** = 1 lot on band
  a's entry and 1 lot on band b's entry, a < b (10). A lot is the Widesl at one lot per leg; 2 lots on one
  entry = twice its result before brokerage (its ₹2,500 overall stop scales with the lots, as a book stop
  does), with one brokerage per order.
- **Learning (selection):** Fridays **2025-01-10 → 2026-11-12, NIFTY + SENSEX** (the same combination on
  both indices, their results added per Friday). Per combination: total net, its worst drawdown (the
  cumulative Friday series, running high from zero), entries, net per entry. **Chosen:** the highest total
  net among the combinations whose worst drawdown is no deeper than **D_3** (2 lots at 40 / 120); a tie goes
  to the shallower drawdown. Per band (1 lot): events, event mean, the BL-258 placebo (same minute, 10
  nearest Fridays where that band had not fired before it), event − placebo — reported, not used to choose.
- **The choice is written into this Log and committed before the test runs.**
- **Test (once):** the chosen combination on **NIFTY Fridays 2022-01-03 → 2024-10-08** (BL-214's lot-size
  fallback; no SENSEX in the lake). **Pass** if its total net is above 0 **and**, pooled over its entries
  (each at its lots), event − placebo is above 0 with one-sided p ≤ 0.05 (2,000 bootstrap resamples of
  entries, seed 20261112). Otherwise **killed**. The other 14 combinations on 2022–24 are reported beside
  it, descriptive only.
- **Look-ahead check:** as BL-258: a band at m reads bars ≤ m, the entry is m + 1, the placebo reads minutes
  before the entry, the expiry test reads the day's listed expiries.
- **What is not clean:** the learning Fridays were read by BL-220 / BL-221 / BL-258; on NIFTY 2022–24 the
  40-point Fridays (8 events) were read by BL-258; the other bands there were not.
- **Will not run:** other bands, hold lengths, windows, lot counts, weekdays; a second test. Running one
  needs `override: <reason>` in the Log.
- **Tests counted:** 15 combinations searched, 1 test.

### Phase 1 — Learning sweep and the choice
- **Tasks:** `research/bl223/ladder.py learn`; the tables and the choice in this file, committed.
- **Done when:** the chosen combination is in the Log.

### Phase 2 — Test
- **Tasks:** `research/bl223/ladder.py test <combination>`, once.
- **Done when:** pass or kill is logged; the straddle-exhaustion research page cites it.

## Results (2026-11-12)

₹ at one lot per leg, after 0.5 % slippage and brokerage. Outputs `research/bl223/out_learn_2026-11-12.txt`,
`out_test_2026-11-12.txt` (tracked).

**Per band, one lot, the trigger's Widesl against the same minute on quiet Fridays (learning, 2025–26):**

| Band (NIFTY / SENSEX) | NIFTY events | NIFTY per event | NIFTY vs quiet | SENSEX events | SENSEX per event | SENSEX vs quiet |
|---|---|---|---|---|---|---|
| 20 / 60 | 34 | −440 | −425 | 38 | +88 | +451 |
| 30 / 90 | 21 | +685 | +804 | 26 | −153 | +91 |
| 40 / 120 | 13 | +1,322 | +1,207 | 15 | +493 | +803 |
| 50 / 150 | 7 | +1,237 | +1,153 | 11 | +569 | +904 |
| 60 / 180 | 4 | +2,324 | +2,256 | 7 | +905 | +1,199 |

**Two-lot combinations, total over the Fridays:**

| Combination | Learning 2025–26 (NIFTY + SENSEX) | max DD | Test NIFTY 2022–24 | max DD |
|---|---|---|---|---|
| D1 2 @ 20 | −16,480 | 68,006 | −4,613 | 15,115 |
| D2 2 @ 30 | 25,209 | 29,921 | −9,461 | 19,919 |
| **D3 2 @ 40 (chosen)** | **51,808** | 20,933 | **13,372** | 6,680 |
| D4 2 @ 50 | 31,525 | 25,603 | 13,869 | 5,980 |
| D5 2 @ 60 | 32,297 | 8,310 | 23,895 | 1,545 |
| L12 20 + 30 | −1,205 | 48,022 | −9,303 | 17,186 |
| L13 20 + 40 | 12,968 | 29,679 | 2,256 | 7,594 |
| L14 20 + 50 | 3,298 | 29,757 | 2,646 | 6,385 |
| L15 20 + 60 | 4,014 | 27,476 | 7,658 | 5,730 |
| L23 30 + 40 | 34,992 | 14,158 | 1,059 | 9,428 |
| L24 30 + 50 | 25,323 | 13,230 | 1,449 | 6,930 |
| L25 30 + 60 | 26,039 | 10,009 | 6,461 | 4,175 |
| L34 40 + 50 | 39,495 | 23,740 | 13,007 | 6,198 |
| L35 40 + 60 | 40,212 | 14,660 | 18,020 | 3,981 |
| L45 50 + 60 | 30,542 | 16,901 | 18,410 | 3,857 |

**Verdict: killed.** The chosen D3 on NIFTY 2022–24: total ₹13,372 over 8 entries, event − placebo +₹1,881
per entry (two lots), one-sided p 0.112 > 0.05 — BL-258's same eight events.

Reading (descriptive):
- **Small rises lose.** The 20-point band lost in both periods on NIFTY (−₹440 an event; every ladder with a
  20-point lot is near zero or below); the 30-point band was positive in 2025–26 and negative in 2022–24.
- **Larger rises pay more per trade in both periods**, roughly in order 40 < 50 < 60, but fire rarely
  (NIFTY 60: 4 events in 2025–26, 5 in 2022–24). Every combination built only from 40, 50 and 60 was
  positive in both periods.
- **The frequency idea did not work:** adding a lot on a smaller, more frequent rise lowered the total.
  The best totals came from two lots on one large band or 40 + 60.
- Nothing here passed a test; the pattern across bands, repeated in both periods, is the lead.

## Risks

- A 15-way search on Fridays already read heavily: the best learning number is biased up; the test is the
  check, and it is NIFTY-only with a Thursday expiry.
- Small bands may fire on many Fridays; ladders share days, so their entries are not independent.

## Open questions

Answered 2026-11-12 (owner): choose by total net with a drawdown check; test once on NIFTY 2022–24; keep
everything else as BL-258.

## Log

- 2026-11-12 — created from the owner's request; Phase 0 written from the owner's answers and committed
  before any run.
- 2026-11-12 — learning sweep run once (`out_learn_2026-11-12.txt`): band 3 reproduced BL-258 exactly.
  **Chosen by the registered rule: D3** (2 lots at 40 / 120): total ₹51,808, drawdown ₹20,933 (the bar);
  no combination with a drawdown at or under the bar had a higher total. Note before the test: D3's NIFTY
  2022–24 entries are BL-258's 8 confirmation events, already read and failed on p; the test runs as
  registered and repeats that read; the other 14 combinations there are unread and reported beside it.
- 2026-11-12 — test run once: D3 on NIFTY 2022–24 total ₹13,372, p 0.112: **killed**. Descriptive: the 20-point
  band loses in both periods; combinations of 40 / 50 / 60 are positive in both.
