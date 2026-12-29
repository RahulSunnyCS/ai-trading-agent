# BL-252 — At least one 115% Widesl in each day's Adaptive picks

| | |
|---|---|
| **Priority** | P3 — a risk idea; the evidence so far gives no reason to expect a gain |
| **Status** | Done — killed |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-12-09 |
| **Depends on** | BL-191 (the replay this reuses), BL-248 (slippage and brokerage outcome) |
| **TODO.md row** | — |

## Context

Owner, 2026-12-09, after the 9 Dec lists (three Widesl at 115% in Adaptive, none in Tuned Adaptive): is there
research that a Widesl with the 115% leg stop should always be among the picks? The Widesl leg-stop page
(`research/options/strategies/widesl/leg-sl.md`) has no test of such a floor. Nearest evidence: BL-191
Amendment 1 put a 115% Widesl (₹3,000 overall stop) in place of T1's SL150% Widesl on non-expiry days:
+₹24 a day, interval includes zero, no difference. BL-127 / BL-128: tighter stops (60 to 80%) beat 115%
standalone but added nothing in Adaptive. Today's T1 list holds no 115% Widesl (its Widesl are SL40%).

## Goal

Say, on the rule below, whether forcing at least one 115% Widesl into list C's three core picks makes T1
(and Core Adaptive) safer without costing return.

## Out of scope

- Any other stop level, a different floor size, per-index floors, or a floor on the Buy add-on.
- Changing what is traded. A pass is reported to the owner as an option, then tracked forward.

## Plan

### Phase 0 — Pre-register (2026-12-09, before any run)

- **Hypothesis:** on days when the ranking's three core picks hold no 115% Widesl, replacing the
  lowest-ranked Widesl with the highest-ranked 115% Widesl leaves the return unchanged and shrinks the tail.
  Null: no difference after costs.
- **The 115% set:** every Widesl variant (`variants.is_wide`) whose two legs both carry a leg stop of 114%
  or 115% in its strategy file (SENSEX's call is 114%), read from `strategies/rotation/` and
  `strategies/rotation_t1/`. The set is listed in the script's output before any result is read.
- **Arms** (list C, `pick.score_history`, 3 core picks a day, Buy add-on left out, as BL-191 / BL-248):
  - **T1 base** — Core-298 + T1-223 as live (BL-122 expiring-index rule and BL-192 cap where their own dates apply).
  - **T1 floor** — the same, then: if no core pick is in the 115% set, the core pick with the lowest
    composite that is a Widesl is replaced by the highest-composite member of the set not already picked
    (composite from the same ranking; Dir picks and the "at least two Widesl" rule untouched).
  - **Core base / Core floor** — the same on Core-298 only. Secondary: Core's Widesl are nearly all 115%,
    so the floor rarely binds there.
- **Universe / survivorship:** fixed variant lists, defined before this window; index options only; every
  collected day, both arms alike.
- **Look-ahead check:** the script asserts each ranking reads only days before the day ranked; the floor
  uses only that day's composite; the 115% set is read from strategy files fixed before the window.
- **Outcome:** rupees at 1 lot a pick, gross after 0.5% slippage on every fill, less brokerage
  (`lot_plans.brokerage`); the ranking reads unslipped stored results (as BL-248). Days 2025-01-10 → the last
  scored day (2026-12-08 at the time of writing).
- **Primary metric:** mean daily difference (floor − base) on T1, 90% circular block-bootstrap interval
  (5-day blocks, 2,000 resamples, seed 20261209).
- **Pass / kill rule** (T1, as BL-191): *return* holds if mean difference ≥ −₹50 a day and the interval's upper
  bound ≥ 0; *risk* holds if max drawdown is at least 10% shallower or the 5th-percentile day at least 10%
  less negative. Both → **pass**; return fails → **kill**; return holds, risk fails → **no difference**.
  Reported, not deciding: the same by calendar year, without slippage, on days the floor binds, how often it
  binds, what it replaces, and the five worst base days.
- **Data-snooping, stated now:** the history has been read many times; T1's settings and the ranking weights
  were chosen on it; the question followed the owner's reading of one day's list. This is an in-sample
  comparison. One configuration is run; no other floor is tried after reading.
- **Hold-out:** none unseen. The days since 2026-10-12 are forward and reported separately; too few to decide.
- **Will not run:** other stop levels, floor sizes, or per-index floors. Running one needs `override: <reason>`
  in the Log.

### Phase 1 — Run and report
- **Tasks:** `packages/option-backtesting/research/bl252/study.py`; findings in this Log and
  `research/options/strategies/widesl/leg-sl.md`.
- **Done when:** every number above is in the Log, whatever it shows.

## Risks

- The floor may bind rarely on Core and often on T1 (its Widesl settings are mostly not 115%), so T1's answer
  is what matters.
- In-sample only; a pass would not be evidence of an edge.

## Open questions

None: the owner said to run it on these defaults (2026-12-09).

## Log

- 2026-12-09 — created, pre-registered (commit 405b4c2f).
- 2026-12-09 — **run, killed on T1.** `research/bl252/study.py`, 461 sessions 2025-01-10 → 2026-12-08, outcome as
  registered (gross after 0.5% slippage less brokerage). The 115% set is 150 Widesl variants (all Core-298's;
  none of T1's own Widesl settings: SL150%, 60%, 40%).
  - **T1:** the floor binds on 229 of 461 days. Mean −₹222 a day [−349, −98] against the base (₹1,064 → ₹842);
    total ₹490.6k → ₹388.3k; maximum drawdown ₹40.5k → ₹44.1k (deeper); 5th-percentile day ₹−8,783 → ₹−8,746
    (no change); worst day ₹−14.5k → ₹−15.0k. Return rule fails → **kill**.
  - By year: 2025 −₹261 [−431, −103]; 2026 −₹180 [−375, +21]. Without slippage −₹240 [−367, −118].
  - Forward (12 Oct → 8 Dec, 39 days, floor binds 18): +₹299 [−113, +777]; reported only, too few days.
  - What it replaces: mostly T1's own Widesl (`S_p285-t1s22` 40% and `N_p150-t1s11` 60%), the settings T1 was built on.
  - **Core Adaptive:** the floor never binds (0 of 461 days): Core's picks already hold a 115% Widesl every day.
  - Five worst base days: the floor changes two of them (4 Dec 2026 −₹11.2k → −₹5.7k; 7 Apr 2025 −₹14.0k →
    −₹13.2k) and leaves three untouched (all hold 115% or SL150% Widesl already).
  - Read: a 115% floor is not safe cover, it removes T1's tighter-stop Widesl on half the days and costs about
    ₹220 a day with a deeper drawdown. T1 is unchanged.
