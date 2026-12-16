# BL-195 — S_ditm1-t1s44_0932 as one leg sold after the first stop, instead of both legs at 09:32

| | |
|---|---|
| **Priority** | P1 — the owner trades this T1 strategy (at 2 lots, Dir ×2) with real money |
| **Status** | Done — killed: no better than the current strategy (after slippage: −₹370 a day in the selection year, +₹31 [−197, +279] after it; gross: clearly worse in both), with a deeper drawdown |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-02 |
| **Depends on** | BL-113 (T1 track, setting #44), BL-194 (same day) |
| **TODO.md row** | — (research only) |

## Context

Owner (2026-11-02), after seeing that S_ditm1-t1s44_0932 (SENSEX, sell CE + PE ITM1 at 09:32, SL 15 %, trail
10/5, RE COST 2 a leg, overall ₹4,000) hits at least one leg stop on 495 of 502 days (99 %) from 2024-10-09 to
2026-10-30: "When first sl hits, some money is lost at that time. Instead of that, let's assume first ce sl hits,
then only we will take pe entry and vice versa. Also now we can reduce recost to 1"; "I meant this strategy as whole
replaced with suggested"; 1 lot with the ₹4,000 stop; no entry after 14:30; same management with RE COST 1.

## Goal

The new rule's result, day by day, against the current strategy on the same days, standalone. Nothing live changes.

## Plan

### Phase 0 — Pre-register (committed before any run)

- **Current (C):** `strategies/rotation_t1/S_ditm1-t1s44_0932.yaml` as frozen, 1 lot a leg, replayed with the
  nightly update's own call (`legwise.engine.simulate_day`, `rotation.lists.SIZING_DATE`); each day's replayed gross
  must equal the stored result (checked; a day that does not is listed and left out).
- **New (N):** the trigger is the minute of C's first leg exit with reason `SL` on that day (the stop as C manages
  it, trail included; ties at the same minute: the CE). From the next minute (`entry_time` = that minute + 1, filled at
  the close of the trigger bar, as a fixed-time entry), sell the OTHER side only: SENSEX weekly ITM1 chosen at that
  entry time, 1 lot, SL 15 %, trail 10/5, re-entry at cost 1, exit 15:28, overall stop ₹4,000, square-off as C. No
  entry when the entry time is after 14:30, or on a day C has no SL exit: N is flat (0, no orders) that day.
- **Money:** gross from the engine; brokerage = 2 orders × trades × ₹20 × 1.18. Main reading: net of brokerage with
  0.5 % slippage on every fill (`execution.slippage_pct`, both C and N; N's trigger always from C without slippage).
  Also reported: gross with no slippage.
- **Windows:** all days 2024-10-09 → 2026-10-30; T1's selection year 2024-10-09 → 2025-10-08 (where C was chosen, so
  C is favoured there); and after it, 2025-10-09 → 2026-10-30.
- **Measures per window:** per day, total, days traded, days won, worst day, 5th-percentile day, max drawdown
  (`readout.max_drawdown`); N − C per day with a 90 % circular block bootstrap (5-day blocks, 2,000 resamples, seed
  20261103); N's triggers by side and by hour; days where C lost and N was flat.
- **Reading:** N "beats" C if N − C (main reading) has its 90 % interval above zero in BOTH the selection year and the
  year after; "loses" if below zero in both; otherwise no difference. One variant, so no multiple-test allowance; but
  the rule was proposed after looking at these days' stop counts (descriptive in-sample), and it is standalone: how N
  would rank inside Adaptive (it would change the ranking's inputs) is not tested here.
- **Look-ahead check:** the trigger uses bars up to the trigger minute only; the entry fills at that bar's close; the
  strike is chosen at the entry time.
- **Will not run:** other strikes, lots, cut-offs or re-entry counts; Adaptive replay; Core-298's S_ditm1 variants.

### Phase 1 — Run

- **Tasks:** `packages/option-backtesting/research/bl195/one_leg_after_sl.py`; results JSON; Log entry.
- **Done when:** the Log has every window's read-out.

## Log

- 2026-11-02 — Created; Phase 0 registered before any run (owner's rule and answers above).
- 2026-11-02 — **Run as registered** (`research/bl195/one_leg_after_sl.py`; `one_leg_after_sl_2026-11-02.json`).
  502 days replayed, every one equal to the stored result (none left out). N traded 491 days; 7 had no stop in C
  and 4 triggered after 14:30. Sides: PE 232, CE 259. The first stop comes early: 09:xx on 378 days, 10:xx on 91.
  Per lot, per day; N − C with its 90 % interval.

  | Window | C net (0.5 % slip, brokerage) | N net | N − C | C gross | N gross | N − C gross | Max drawdown net C / N |
  |---|---|---|---|---|---|---|---|
  | All 502 days | +75 | −92 | −167 [−367, +16] | +635 | +166 | −470 [−656, −290] | −60,908 / −87,146 |
  | Selection year (248) | +162 | −207 | **−370 [−668, −70]** | +718 | +58 | **−660 [−941, −383]** | −34,602 / −76,269 |
  | After it (254) | −9 | +21 | +31 [−197, +279] | +554 | +270 | **−284 [−518, −34]** | −37,588 / −46,379 |

  **Read under the rule:** main reading (net, 0.5 % slippage) below zero in the selection year and including zero
  after it: **no difference**, not a beat; on gross figures N loses in both years. N's drawdown is deeper in every
  window and its days won fall (163 vs 267 of 502, net). Waiting for the first stop gives up the leg that would have
  decayed and sells the other side late, usually within the first hour, and that side is stopped often too.
  **Not adopted.**

  **Seen in passing (not registered, descriptive):** C itself earns +₹635 a day gross but +₹75 after 0.5 % slippage
  on every fill and brokerage (−₹9 a day in the year after its selection). With about 3–4 stop exits and re-entries
  a day, its result depends heavily on fill quality; live fills on 30 Oct were about 0.3 % worse than paper.
