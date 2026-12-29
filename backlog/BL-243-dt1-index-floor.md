# BL-243 — Day before expiry: require at least 1, 2 or 3 of Adaptive's picks from the index expiring tomorrow

| | |
|---|---|
| **Priority** | P2 — a possible change to the live picks on two days a week; nothing changes without the owner's word |
| **Status** | Done — floor 2 passes the registered rule narrowly (in-sample); floor 3 no difference; floor 1 too few days; nothing changed live |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-25 |
| **Depends on** | BL-122 (the expiry-day rule, the filter pattern), BL-111 (H3 / H3b, the same question on expiry day), BL-192 (SL150% cap) |
| **TODO.md row** | — |

## Context

BL-122 restricts Adaptive to the expiring index on an expiry day. On the day before (DT1) there is no
rule. Owner (chat, 2026-11-25): "what if we add at least there should be one Sensex in the DT1 of
Sensex, at least two ..., at least three expiry strategies. So this also needs to be tested."

## Goal

For each floor (1, 2, 3 picks), whether it earns more or less than the unrestricted list on DT1 days.

## Out of scope

Any change to the live picks, lists or journal.

## Plan

### Phase 0 — Pre-register
Written and committed before any P&L of any arm was read. The definitions were chosen by the assistant
from the owner's words and may be changed by the owner only by a new dated rule.

- **Hypothesis (two-sided):** on the day before exactly one index expires, requiring at least k of the
  three core picks from that index changes the result against the unrestricted list.
- **DT1 day for an index:** its weekday days-to-expiry label (BL-109) is `1`, the other index's is not
  `1`, and neither is `0` (the expiry-day rule owns those days). Unknown labels are left out.
- **Arms:** FREE = list C's core picks as live (SL150% cap applied); F1, F2, F3 = at least 1, 2, 3 of
  them from the DT1 index. A filter of the same ranking, never a re-ranking: top variants in composite
  order, an other-index one only while fewer than 3 − k are in; the minimum of 2 Widesl is kept within
  that limit; the SL150% cap applies to every arm. A floor already met changes nothing.
- **Universe:** T1 (primary, the book real money trades) and Core-298 (sign check). One lot a pick,
  Buy add-on left out.
- **Outcome:** mean per lot-day, net after estimated costs and 0.5 % slippage (the owner's paper
  basis); gross reported beside it. A day with any arm's result missing is dropped from every arm.
- **Window:** 2025-01-10 → 2026-10-08 (H3's). Primary: NIFTY and SENSEX DT1 days pooled; each index
  alone is descriptive.
- **Look-ahead check:** the ranking for day D reads only stored days before D (`rec.values[:i]`), D's
  opening VIX and D's calendar labels; a floor of 0 must reproduce FREE on every day (asserted).
- **Pass rule (per floor, T1, net), all of:** at least 20 changed days; the 96.7 % interval (90 % with a
  Bonferroni correction for three floors; 5-day circular block bootstrap, 2,000, seed 20261125) of
  floor − FREE on changed days above zero; mean still positive without the 3 most favourable days;
  positive in both halves (split 2025-11-30); Core-298 mean positive; maximum drawdown over the DT1 days
  no more than 10 % deeper than FREE's. **Hurts:** at least 20 changed days and the 90 % interval below
  zero. Otherwise **no difference by the rule**.
- **Picks only, read before this was committed (no P&L):** 163 DT1 days (84 NIFTY, 79 SENSEX), none with
  both indices at DT1. T1 days changed by F1 / F2 / F3: 10 / 39 / 88 (SENSEX 8 / 29 / 52, NIFTY
  2 / 10 / 36); Core-298: 15 / 38 / 79. So F1 on T1 is below the 20-day minimum and cannot pass; it is
  reported only.
- **Hold-out:** sessions after 2026-10-08 are not read. There is no older confirmation period: before
  2024-10 only NIFTY results exist (BL-214), where a floor has nothing to restrict.
- **Known weaknesses:** in-sample; the same window has been cut before (H3, H3b), so this is another
  look at it; T1's settings were chosen on part of it; the research ranks with the day's opening VIX
  while live has used the previous close since 2026-11-09 (BL-180).
- **Will not run:** floors at two or more days to expiry, different floors per index chosen after
  seeing results, other lot sizes or Dir ×2, a book stop. Running one needs `override: <reason>`.

### Phase 1 — Run
- **Tasks:** `packages/option-backtesting/research/bl243/dt1_floor.py`.
- **Done when:** the verdict per floor is in the Log and on the research page.

## Risks

A floor that passes in-sample is still a lead, not a finding: it would need the forward record before
the owner relies on it.

## Open questions

None before the run.

## Log

- 2026-11-25 — created and pre-registered from the owner's message; picks-only counts above.
- 2026-11-25 — **run** (`research/bl243/dt1_floor.py`; `dt1_floor_results.json`), as registered; 163 DT1
  days, none dropped. Per lot-day, floor − FREE on the days the picks change, net after 0.5 % slippage;
  the last column is the mean over all 163 DT1 days (FREE: T1 +243, Core +33).

  | Floor | T1 changed days | T1 difference [90 %] | T1 without 3 best days | Core difference [90 %] | All DT1 days, T1 / Core |
  |---|---|---|---|---|---|
  | 1 | 10 | +72 [−93, +237] | −262 | +64 [−60, +195] (15 days) | +248 / +39 |
  | 2 | 39 | **+257 [+125, +382]**, 96.7 % [+84, +417] | +123 [−34, +256] | +172 [−19, +355] (38 days) | +305 / +73 |
  | 3 | 88 | +105 [−41, +256] | +25 | +186 [+12, +382] (79 days) | +300 / +123 |

  **Verdicts:** F1 too few days (10 < 20); **F2 pass**; F3 no difference by the rule.
  Gross reads the same way (F2 T1 +240 [+106, +368]).
- 2026-11-25 — what limits the F2 pass (descriptive, same run): it is NIFTY that carries it. NIFTY DT1
  alone: +499 [+347, +651] on only 10 days. SENSEX DT1 alone (T1): +174 [+27, +311] on 29 days, but
  median +10, +1 without the 3 best days, −45 in the second half, and the drawdown over SENSEX DT1 days
  slightly deeper (−6,928 against −6,444 per lot). Pooled, the second half is +56 against +397 in the
  first. Without the 3 best days the interval includes zero. Core's pooled F2 is inconclusive (sign
  positive, as the rule required). Same window as H3 / H3b, so this is a lead, not a finding.

