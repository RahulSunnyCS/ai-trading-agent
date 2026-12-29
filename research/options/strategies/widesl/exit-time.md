# Widesl: exit time

**Status:** Tested · **Last updated:** 2026-12-29

## What it is

The minute any leg still open is bought back. Set by `exit_time` (HH:MM); it must be after `entry_time`.

## Live value

15:28 on NIFTY OTM1, SENSEX OTM2 and every rotation Widesl file. The live NIFTY closest-₹65 file exits at
15:25.

## Tested

| Item | Values tried | Data / period | Verdict | Evidence |
|---|---|---|---|---|
| BL-098 Phase 2 | 14:50, 15:00, 15:10, 15:20, 15:28 (baseline) | holdout 2025-10-09 → 2026-10-09, **after charges** | Descriptive; no earlier exit reached any top-four list | [BL-098][bl098], [report][bl098q] |
| [BL-182][bl182] | A 12:00 exit, as the morning half of a two-set day (a fresh set 13:00–15:28 follows) | 2024-10-09 → 2026-10-27, 501 days, after charges, seen data | A 09:17–12:00 set alone earns +141 (NIFTY) / +266 (SENSEX) net a day against +239 / +260 for the whole day; with the afternoon set added the pair beats the whole day on point but not on the registered interval. Killed | [Session split](session-split.md) |
| BL-218 (MCX minis) | 22:00 / 15 min before the close | CRUDEOILM, NATGASMINI, GOLDM, SILVERM; fit Nov 2024–Oct 2025, test Nov 2025–Oct 2026; **after charges, 1% slippage** | No pass | [MCX page](mcx-commodities.md) |
| [BL-260][bl260] | 15:29 vs 15:28 (one minute later), all else unchanged, on the T1 and Core Adaptive picks | 257 non-expiry days 2025-01-10 → 2026-11-13, **after charges, 0.5% slippage**, seen data | Passes on paper: T1 +₹65 a day [+37, +98], Core +₹40 [+8, +72]; Widesl picks +₹8 to +₹55 a pick. Not adopted: last-minute fills unmeasured | [BL-260][bl260] |
| [BL-260][bl260] Phase 0b | 15:29, 15:30, 15:35, 15:39 vs 15:28, on option bars to 15:39 (in the lake from August 2026) | 37 non-expiry days 2026-08-03 → 2026-11-13, after charges, 0.5% slippage | **15:39 killed** (T1 −₹68 a day [−251, +279]); 15:29 / 15:30 ahead on point, 15:35 and later behind | [BL-260][bl260] |
| [BL-263][bl263] | Close one Widesl (widest leg stop first) at a 5-minute check before 12:00 once 60% / 75% of the expected straddle decay (from the last two same-DTE sessions) has happened; profit condition none / ₹500 / ₹2,000 | T1's Adaptive picks; learning 2025-01-10 → 2025-10-08 (184 days), test 2025-10-09 → 2026-12-24 (290 days), **after charges, 0.5% slippage** | **Killed**: 75% / no condition +₹4 a day [−45, +58] on test (32 fired days), +₹350 a fired day against the same close on other days [−32, +760], drawdown 5% deeper | [BL-263][bl263] |

## What we know

- **Most of the day's decay being gone by mid-morning is not a reason to close a Widesl** (BL-263). It fires on 11% of
  test days, saves nothing on the worst days, and a condition of being ₹2,000 up lost money against holding at both
  thresholds on the learning half. The trigger did pick better moments than the clock alone on point, not clearly.
- Since August 2026 options trade to 15:40 (the index bars still end at 15:29). Holding past 15:30 does not pay
  on paper: by 15:35 the gain of 15:29–15:30 is gone and the swings grow (BL-260 Phase 0b).
- **15:29 beats 15:28 on paper** (BL-260): about ₹20 a Widesl pick, steady across 2025 and 2026 for T1.
  It rests on the close of the day's thinnest bar; 0.15 of a point a leg of worse fill erases it.
- No exit earlier than 15:28 ranks in the top four of any index × band list after charges. The item
  prints no exit-time table, so the size of the difference is not known from the record.
- The Directional sweep, which does print it, found 15:28 clearly best for Dir (see
  [Directional exit time](../directional/exit-time.md)). A short strangle earns its decay into the close,
  so the same direction is plausible here; it is not shown.
- Late-session prices are the weakest part of the engine (1-minute bars, no spread; [BL-059][bl059]).
  Exits at 15:28 are filled at the 15:28 bar.

## Not yet tested

- An exit-time table for Widesl: the rows exist in the raw sweep file and only need summarising.
- A midday exit on its own (without the afternoon re-entry) as a rule: BL-182 reports the morning half only as a
  component.
- Exit × MTM stop interaction (BL-098 Phase 3, now BL-104).
- 15:25 (the ₹65 file) against 15:28.

## Related

- Raw rows: `research/bl097/results/widesl_sweep_postcharge.csv` (git-ignored; regenerate with
  `research/bl097/run_family_sweep.py --family widesl`).

[bl059]: ../../../../backlog/BL-059-whole-day-start-time-curve.md
[bl098]: ../../../../backlog/BL-098-widesl-parameter-sweep.md
[bl098q]: ../../../../backlog/BL-098-widesl-qualified-list-post-charge.md
[bl182]: ../../../../backlog/BL-182-widesl-split-session.md
[bl260]: ../../../../backlog/BL-260-exit-1529-non-expiry.md
[bl263]: ../../../../backlog/BL-263-close-one-widesl-on-early-decay.md
