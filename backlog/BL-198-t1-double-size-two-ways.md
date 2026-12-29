# BL-198 — T1 at double size: two copies of today's T1, or the top two Widesl and top two Dir at 2 lots

| | |
|---|---|
| **Priority** | P1 — the owner plans to double T1's size and asked which way |
| **Status** | Done |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-02 |
| **Depends on** | BL-183 (Dir ×2 on a non-expiry day), BL-194 (its replay and the book-stop rule), BL-122, BL-192 |
| **TODO.md row** | 3.10.58 |

## Context

Owner, 2026-11-02: T1 trades 3 picks a day (list C over Core-298 + T1-223; at least two Widesl, so a day
is 3 Widesl or 2 Widesl + 1 Dir), the Dir at 2 lots on a non-expiry day (4 lots), 3 lots on an expiry
day. To double it there are two ways:

- **A — two copies of today's T1:** 8 lots on a non-expiry day with a Dir (Dir ×4, each Widesl ×2),
  6 lots otherwise (each pick ×2).
- **B — by type, each at 2 lots:** if the picks are all Widesl, the three Widesl ×2 (6 lots, expiry day
  or not). Otherwise, on a non-expiry day the two picked Widesl ×2, the picked Dir ×2 and the next-best
  Dir ×2 (8 lots); on an expiry day the two Widesl ×2 and the two Dir ×1 (6 lots).

Answers (2026-11-02): an all-Widesl expiry day is 3 Widesl ×2; the book stop is the live rule scaled;
₹ a day decides.

## Plan

### Phase 0 — Pre-register (2026-11-02, before any run)

- **Hypothesis:** B earns more a day than A, without a deeper drawdown.
- **Picks (both arms):** every replay day, T1's core as live (`pick._rank`, list C; BL-122's
  expiring-index filter `expiry.filter_picks` on an expiry day; BL-192's SL150 cap `sl150_cap.cap_picks`
  on a non-expiry day), applied to every day as BL-194 did. The Buy add-on is not counted.
- **B's next-best Dir:** the highest-composite Dir not picked, from the same pool (the expiring index's
  variants on an expiry day): `score.runners_up` over that pool. A day with no eligible Dir left trades
  the picked Dir alone at B's lots for it (reported: how many days).
- **Expiry day:** NIFTY or SENSEX DTE label "0" (as `live_lots.is_expiry`); an unknown label counts as
  non-expiry only where `live_lots` would boost (it does not boost unknown labels: such a day trades
  A without the Dir ×2, and B as a non-expiry day without a second-Dir rule change — recorded).
- **Book stop (the live rule, scaled):** ₹18,000 on a 6-lot day; ₹18,000 + 2 × the picked Dir's own
  `stop_loss_inr` on an 8-lot day; both arms the same (`portfolio.apply_book` over 1-lot paths,
  `portfolio.one_lot_path`, as BL-194). Also reported with no book stop.
- **Money:** gross from the paths at the arm's lots; brokerage ₹20 + 18% GST per order, 2 orders a trade,
  orders counted per strategy whatever its lots (a multiplier, one order a leg). Also reported: A as two
  separate copies (each copy's own orders). 0.5% slippage reported from the slippage copies per
  strategy-day × lots (outside the book stop), never deciding.
- **Periods:** the replay from 2025-01-10 (63-session warm-up) to the last stored day. **Decides:** the
  last year, 2025-11-03 → the last stored day; all days reported.
- **Rule** (B − A a day, 5-day block bootstrap, 2,000 resamples, seed 20261102, 90% interval):
  - **Adopt B:** mean ≥ +₹100 a day **and** the lower bound > 0 **and** B's max drawdown at most 10% deeper
    than A's.
  - **Kill B:** mean < 0.
  - Anything else: **no clear difference**.
- **Reported, not deciding:** per arm ₹ a day, total, max drawdown, worst day, 5th-percentile day, win
  rate, book stops fired; by expiry / non-expiry; days by pattern (3 Widesl / 2 Widesl + Dir); lots a day.
- **Look-ahead check:** each day ranks on earlier days only (`daylog.reconstruction` + `pick.History`
  sliced before the day); both arms use the same picks and paths; the rule is fixed now.
- **Known weaknesses:** in-sample (the ranking and its weights were tuned on these days); the expiry
  filter and SL150 cap are applied before their live dates; margin is not modelled (8 lots need about
  twice T1's margin, ~₹2L a lot on Angel One by `margin.csv`, which is stale).
- **Will not run:** other lot mixes, other stop levels. `override: <reason>` in the Log for any.

### Phase 0 — Amendment 1 (2026-11-02, after the result, before this run): two in-between mixes

Owner, after the result: B was meant to limit concentration (A puts 4 lots on one Dir); test the
in-between mixes. Registered before running them. Both change only the non-expiry days with a Dir (A's
8-lot days) and equal A on every other day; same picks, paths, book stop (₹18,000 + 2 × the picked Dir's
MTM SL), money and periods as Phase 0.

- **C:** the picked Dir ×3 and the next-best Dir ×1 (as B's), each Widesl ×2.
- **D:** no strategy above 3 lots: the picked Dir ×3, the top-composite Widesl ×3, the other Widesl ×2.
- **Rule**, each of C − A and D − A on 2025-11-03 → the last stored day, the same thresholds as Phase 0:
  adopt (mean ≥ +₹100 a day, lower bound > 0, max drawdown at most 10% deeper than A's), kill (mean < 0),
  else no clear difference. Two arms, not adjusted. Also reported: each arm on A's 10 worst Dir days.

### Phase 1 — Replay and read out

- **Deliverables:** `research/bl198/double_size.py` (output git-ignored), the result here, the findings
  page (`research/options/common/portfolio-stop.md` or a sizing page), TODO and INDEX.
- **Done when:** the rule is applied and recorded.

## Result (2026-11-02): kill B

`research/bl198/double_size.py`; output `research/bl198/out/` (git-ignored). 438 replay days
(2025-01-10 → 2026-11-02), none skipped; 185 expiry days; 70 all-Widesl days, 368 with a Dir; a next-best
Dir was always available. Both arms average 7.0 lots a day. ₹ a day, net after brokerage, book stop as
registered:

| Window | A: two copies of T1 | B: by type | B − A [90%] | Max drawdown A / B | 5th-percentile day A / B |
|---|---|---|---|---|---|
| **2025-11-03 → 2026-11-02 (decides), 239 days** | +4,735 | +4,095 | **−640 [−1,006, −292]** | −50,990 / −50,557 | −15,806 / −15,340 |
| 2025-01-10 → 2026-11-02, 438 days | +4,365 | +3,955 | −410 [−714, −107] | −63,077 / −57,059 | −18,216 / −16,781 |

**By the registered rule: kill B** (the mean is below zero, the interval wholly below it).

- **Where B loses:** both on non-expiry days (deciding year A +4,233, B +3,490) and on expiry days (A
  +5,422, B +4,923). The second Dir earns less than the picked Dir's extra lots; the extra strategy also
  adds orders.
- **No book stop:** the same (−₹644 a day [−1,009, −295]); the stop fired on 6 (A) and 8 (B) days of 239.
- **0.5% slippage:** −₹586 [−984, −224]; A +3,404, B +2,818 a day.
- **A as two separate copies** (each copy pays its own orders, ~₹360 a day more): B − A −₹281
  [−644, +65] on the deciding year, −₹49 [−354, +256] over all days. Even then B is not better; running A
  as one copy at a multiplier of 2 is the cheaper way to do A.

So, to double T1: double what T1 picks (A), preferably as one algo with a multiplier of 2, not a second
copy. In-sample, before the live dates of the expiry filter and SL150 cap; margin not modelled.

## Result, Amendment 1 (2026-11-02): kill C and D

The same 438 days; 120 of the deciding year's 239 days are 8-lot days (the only days C and D differ from
A). ₹ a day, net after brokerage, book stop:

| Arm | Deciding year (2025-11-03 →) | − A [90%] | Max DD | A's 10 worst 8-lot days | All 438 days | − A [90%] | Max DD | A's 10 worst 8-lot days |
|---|---|---|---|---|---|---|---|---|
| A: picked Dir ×4 | +4,735 | | −50,990 | −17,185 | +4,365 | | −63,077 | −23,124 |
| C: Dir ×3 + next Dir ×1 | +4,468 | **−268 [−441, −110]** | −49,846 | −17,298 | +4,222 | −143 [−292, +13] | −56,417 | −20,078 |
| D: Dir ×3 + top Widesl ×3 | +4,542 | **−194 [−385, −2]** | −49,186 | −16,172 | +4,186 | −179 [−345, −12] | −62,815 | −21,995 |
| B (Phase 0) | +4,095 | −640 [−1,006, −292] | −50,557 | −17,158 | +3,955 | −410 [−714, −107] | −57,059 | −17,881 |

**By the rule: kill C and kill D** (both means below zero on the deciding year). Every lot moved off the
picked Dir costs money: its non-expiry days earn A +4,233, D +3,897, C +3,769, B +3,490. The protection
is small: on A's 10 worst 8-lot days of the deciding year none of the mixes is better than about ₹1,000
a day; over all 438 days C saves ~₹3,000 a day on those 10 days and has an 11% shallower drawdown, for
₹143 a day less. With 0.5% slippage the order holds (C −253, D −141 a day on the deciding year).

## Log

- 2026-11-02 — created from the owner's request and answers; Phase 0 committed before any run.
- 2026-11-02 — run: kill B (−₹640 a day [−1,006, −292] on the deciding year; −₹410 over all days). Done.
- 2026-11-02 — Amendment 1 (arms C and D, the owner's concentration question) committed before running them.
- 2026-11-02 — Amendment 1 run: kill C (−₹268 a day [−441, −110]) and D (−₹194 [−385, −2]); A stays best. Done.
