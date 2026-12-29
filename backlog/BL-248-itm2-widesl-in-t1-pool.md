# BL-248 — ITM2 Widesl added to the T1 ranking pool

| | |
|---|---|
| **Priority** | P2 — decides whether ITM2 Widesl joins T1, the list that carries real money |
| **Status** | Done 2026-12-01: **no gain** (−₹121 a day [−216, −31], in-sample, after 0.5% slippage and brokerage) |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-12-01 |
| **Depends on** | BL-058 (rotation), BL-113 (T1 track), BL-167 (the same method for ITM2 Dir) |
| **TODO.md row** | — |

## Context

Owner, 2026-12-01: "what if we add ITM2 widesl in our T1 setup", then "In the pool" (Adaptive picks it
only when it ranks), not a fixed extra lot. No ITM Widesl is in Core-298 or T1. BL-185's sweep froze some
ITM Widesl cells, with other stops; BL-167 found no gain from ITM2 **Directional** in the same pool.

## Goal

Say with numbers how T1's picks, net result and drawdown change when ITM2 Widesl variants join its pool.

## Out of scope

ITM1 / ITM3, other stops or trails, a fixed extra lot, Adaptive Classic, changing a list weight or the
Widesl minimum, any live change.

## Plan

### Phase 0 — Pre-register
Written and committed **before any ITM2 Widesl result is simulated or read**.

- **Hypothesis:** with ITM2 Widesl in the pool, T1's three core picks earn more per day with no deeper
  drawdown. Null: no difference after costs.
- **Universe:** Core-298 + T1 (base); the same plus 50 variants `<N|S>_witm2_<HHMM>`: each
  `strategies/rotation/<N|S>_wide_<HHMM>.yaml` with only the strike type changed to ITM2 (NIFTY from OTM1,
  SENSEX from OTM2; leg stops, trail, ₹2,500 overall stop and 15:28 exit unchanged), 25 start times each.
- **Method:** BL-167's: stored results from `daylog.reconstruction` with the new columns appended; list C's
  three core picks by `pick.score_history` for every session with 63 earlier sessions, from 2025-01-10 to
  **2026-11-30**. ITM2 Widesl is classed as Widesl (`is_wide` widened inside the script, as production
  would). Today's live pick rules are applied to every replayed day in both arms: the expiring-index rule
  (BL-122) and the SL150% cap where its own date applies. The ranking reads unslipped stored results.
- **Outcome:** rupees at 1 lot a pick, three core picks (Buy left out): gross after 0.5% slippage on every
  fill, less brokerage (`lot_plans.brokerage`). Statutory charges are not modelled.
- **Primary metric:** mean daily difference (with minus base), 90% circular block-bootstrap interval
  (5-day blocks, 2,000 resamples, seed 20261201).
- **Pass / kill rule:** *adds value* if the interval is wholly above zero AND 2025 and 2026 each have a
  positive mean difference AND maximum drawdown is no more than 25% deeper than base. *No gain* if the mean
  difference is zero or below. Otherwise *inconclusive*. Only *adds value* leads to a proposal, and that
  proposal is forward tracking, not real money.
- **Secondary, descriptive only:** total, win share, worst day, maximum drawdown, the same without slippage,
  the year from 2025-12-01, days the picks change, how often ITM2 Widesl is picked (by index, and on expiry
  days), what it displaces, and each ITM2 Widesl slot's standalone mean beside the same slot's Core Widesl.
- **Look-ahead check:** the script asserts every ranking reads only days before the day ranked; ITM2 is
  simulated by the same engine on the same day's bars as every stored variant. Today (2026-12-01), whose
  gain prompted the question, is outside the window.
- **Survivorship:** index options only; every collected day in the window, both arms alike.
- **Data-snooping, stated now:** this history has been read many times; T1's own variants and the list
  weights were chosen on it (favouring the base); the owner asked after a good ITM2 morning. So this is an
  in-sample comparison, not a test. One configuration is run; no other depth or stop is tried after reading.
- **Fill bias:** the engine has no spread, forward-fills minutes with no trade, and ITM options trade less
  than OTM ones; this favours ITM2.
- **Hold-out:** none unseen; forward days are the only clean check.
- **Will not run:** other depths, stops, trails or pools; Classic; a fixed-lot arm; removing the live pick
  rules. Running one needs `override: <reason>` in the Log.

### Phase 1 — Run and report
- **Tasks:** `packages/option-backtesting/research/bl248/study.py`; findings in this Log,
  `research/options/common/rotation-ranking.md` and `research/options/strategies/widesl/strike-premium.md`.
- **Done when:** every number above is in the Log, whatever it shows.

## Risks

- ITM2 Widesl behaves much like an OTM Widesl, so it may only swap one pick for a similar one.

## Open questions

None: the owner chose "In the pool".

## Log

- 2026-12-01 — created; Phase 0 committed before the run.
- 2026-12-01 — before any ITM2 result was simulated: "after 0.5% slippage on every fill" means 0.5% of each
  entry and exit on the path actually traded (commit `8c4c3d29`'s method), computed in the script for both
  arms. The stored slippage copy is not read: `8c4c3d29` is not on `main`, and the copy's rows from
  mid-November use the older two-simulation method. A parity run before this note re-simulated 36 Core
  Widesl rows: unslipped gross matched the store on all of them.
- 2026-12-01 — **run** (`research/bl248/study.py`; output `results/`, git-ignored). The first `study` run ended with
  no output, probably out of memory (it held every day's bars); the script now loads one day at a time. Method
  unchanged. Parity: 36 Core Widesl rows re-simulated, 0 differ from the store (unslipped).
  Window 2025-01-10 → 2026-11-30, 455 sessions. **Verdict: no gain.**

  | T1, 3 core picks, 1 lot each | Base | With ITM2 Widesl |
  |---|---|---|
  | Total, after slippage and brokerage | ₹511,237 | ₹456,241 |
  | Mean a day | ₹1,124 | ₹1,003 |
  | Maximum drawdown | ₹34,068 | ₹36,208 |
  | Worst day | −₹14,474 | −₹16,837 |
  | Days won | 60.9% | 60.9% |
  | Total without slippage | ₹737,849 | ₹689,137 |

  Mean daily difference **−₹121 [−216, −31]**; 2025 −183 [−337, −33]; 2026 −52 [−155, +53]. Year from
  2025-12-01: −61 [−161, +41], drawdown ₹30,455 against ₹34,068. Picks changed on 139 days. ITM2 Widesl was
  116 of 1,365 core picks (8.5%; NIFTY 43, SENSEX 73; 36 on the 193 expiry-rule days); 151 base picks were
  dropped (133 Widesl, 18 Dir). Standalone, per slot-day: NIFTY ITM2 −₹112 against Core Widesl +₹8; SENSEX −₹175
  against −₹111; ITM2 higher at 2 of 50 slots. Caveats as registered: in-sample, no spread, statutory charges not
  modelled. Nothing live changes.
- 2026-12-01 — **post-hoc cuts**, asked by the owner after the result ("what about last 2 months, also what about
  in expiry"); not registered, descriptive, the verdict stands. `study.py` now also writes `daily.csv` and
  `slot_daily.csv`; the re-run reproduced the verdict and the mean difference. Mean daily difference, T1 with minus
  without: 2026-10-01 → 11-30 (39 sessions) −₹26 [−314, +294] (October +56, November −111; 8 of 117 picks ITM2);
  expiry-rule days (193) −₹78 [−230, +66], drawdown ₹28,678 against ₹33,527; other days (262) −₹152 [−284, −30];
  expiry-rule days in the last two months (17) +₹238 [−234, +735]. Standalone per slot-day on the index's own
  expiry day: SENSEX ITM2 +₹250 against Core Widesl +₹232 (13 of 25 slots higher), NIFTY +₹76 against +₹247 (2 of 25).
