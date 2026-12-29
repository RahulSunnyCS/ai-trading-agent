# BL-259 — Late Widesl on non-expiry Fridays: sell the base Widesl at 14:30, 14:45 or 15:00

| | |
|---|---|
| **Priority** | P2 — the owner's quick test, alongside BL-220's skip-Friday finding |
| **Status** | Done — none holds: the late Widesl lost on non-expiry Fridays at 14:30, 14:45 and 15:00 in both periods |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-13 |
| **Depends on** | BL-221 (Fridays by family), BL-258 / BL-223 (the base Widesl, the Friday tooling) |
| **TODO.md row** | 3.10.73 |

## Context

The owner, 2026-11-13: "one more test: just sell Widesl at 2:30, 2:45, 3 only on non-expiry Fridays". BL-221
found that Friday falls behind from 13:00 to the close (the universe's Widesl, Jan 2025 on), while BL-091's
post-hoc lead F1450 was Widesl entries at or after 14:50 on spike days. The rotation stores Widesl starts at
14:32, 14:47 and 15:02, whose Friday results fed BL-221's 13:01–15:17 band (descriptive); the exact 14:30,
14:45 and 15:00 entries were never run.

## Goal

For each of the three entry times, whether the base Widesl sold then and held to 15:28 makes money on
non-expiry Fridays after slippage and brokerage, in 2025–26 and on NIFTY 2022–24.

## Out of scope

Other times, other strategies, stops or lots; a trigger; changing what trades.

## Plan

### Phase 0 — Pre-register (committed before any run)
- **Trade:** the live base Widesl of the index (`N_wide_0917.yaml`: OTM1 strangle, SL 115 % trailed 15 / 10,
  ₹2,500 overall stop; `S_wide_0917.yaml`: OTM2, SL 114 / 115 %), entry moved to **14:30, 14:45 or 15:00**,
  exit 15:28, one lot, 0.5 % slippage, brokerage ₹20 × 1.18 × 2 a trade, the lot-sizing date the rotation
  uses (`research/common/friday_spike.Sim`; BL-214's lot-size fallback before 2024-10).
- **Days:** Fridays that are not the index's expiry day (nearest listed expiry ≠ the day) and that
  `data_quality` does not exclude. **Learning: 2025-01-10 → 2026-11-12, NIFTY and SENSEX. Check: NIFTY
  2022-01-03 → 2024-10-08.** Beside them, descriptive only: the same entries on non-expiry Monday–Thursday.
- **Read:** per entry time and index: days, mean, win rate, total, worst day, worst drawdown (running high
  from zero), and a one-sided p that the mean is above 0 (2,000 bootstrap resamples of days, seed 20261113).
- **Rule (per entry time):** **holds** if the Friday mean is above 0 with one-sided p ≤ **0.0167**
  (0.05 / 3 times) in the learning period (NIFTY and SENSEX days pooled) **and** above 0 with p ≤ 0.0167 on
  NIFTY 2022–24. Otherwise it does not hold. A time that holds is a lead for the owner, not a live rule.
- **Look-ahead check:** a fixed clock entry; the expiry test reads the day's listed expiries.
- **Not clean:** the learning Fridays were read by BL-220–223; the rotation's 14:32 / 14:47 / 15:02 Widesl
  Friday results were part of BL-221's late band.
- **Will not run:** other times, settings or weekdays as a test (Mon–Thu is context only). Running one needs
  `override: <reason>` in the Log.
- **Tests counted:** 3.

### Phase 1 — Run and record
- **Tasks:** `research/bl224/late.py`; the table and the outcome in this file; the Widesl entry-time page.
- **Done when:** each time is logged as holds / does not hold.

## Results (2026-11-13)

`research/bl224/late.py`, run once (`out_2026-11-13.txt`, tracked; the first attempt on 2026-11-12 was cut off
before printing anything). ₹ a day, one lot, after 0.5 % slippage and brokerage; non-expiry days.

| Entry | 2025–26 NIFTY Fri | 2025–26 SENSEX Fri | 2025–26 both Fri (p) | NIFTY 2022–24 Fri (p) | Mon–Thu, 2025–26 NIFTY / SENSEX | Mon–Thu, NIFTY 2022–24 |
|---|---|---|---|---|---|---|
| 14:30 | −37 (57 % won) | −211 | −124 (0.967) | −52 (0.768) | −30 / −235 | −107 |
| 14:45 | −53 | −168 | −110 (0.967) | −102 (0.953) | 0 / −116 | −135 |
| 15:00 | −90 | −137 | −114 (0.962) | −39 (0.776) | −21 / −157 | −97 |

**Verdict: none holds.** Every entry time lost on non-expiry Fridays in both periods (totals −₹19,610 to
−₹22,076 over 178 index-Fridays in 2025–26; −₹5,366 to −₹13,978 over 137 NIFTY Fridays in 2022–24), and lost on
Monday–Thursday too. A late Widesl held 13–58 minutes collects too little premium to cover two orders a leg
and the slippage; SENSEX is worse than NIFTY throughout.

## Risks

- A 13- to 58-minute trade has a small range of outcomes; costs (two orders a leg) weigh heavily.

## Open questions

None: the owner gave the times and the days; the trade, periods and costs follow BL-258 / BL-223.

## Log

- 2026-11-13 — created from the owner's request; Phase 0 committed before any run.
- 2026-11-13 — run once: no entry time holds; every one lost on Fridays in both periods, and on Mon–Thu.
