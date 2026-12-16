# BL-196 — The MTM stop checked inside the minute, as Quantiply does, and the stop raised by ₹500

| | |
|---|---|
| **Priority** | P1 — paper ranks and reports every strategy with a check the live platforms do not use |
| **Status** | Done |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-02 |
| **Depends on** | BL-193 (its runner, engine parity and Adaptive replay, reused), BL-191 |
| **TODO.md row** | 3.10.57 |

## Context

2026-11-02: T1's `N_p80_1032` lost about ₹2,550 live on both accounts (Quantiply · Shoonya −₹2,568, the
owner's manual Angel One copy −₹2,542): its ₹2,500 overall stop fired. Paper made +₹2,022. The legwise
engine checks the overall stop on each minute's close only (`legwise/engine.py`, `_DaySim.run`:
`mtm = self._mtm(minute)` reads `close`); Quantiply and AlgoTest check every tick. Paper's worst close
was −₹2,278 (13:14); with one leg at its minute high and the other at its close the loss reached
−₹2,629 at 13:09 and −₹2,961 at 13:13. Owner: "measure how often the minute-close MTM check missed
intrabar MTM SL hits over 2 years for the picked strategies, and what it does to the rankings", then
"also check if this can be eradicated if SL increased by 500".

Every one of the 521 ranked variants (Core-298, T1's 223) has an overall stop (₹1,000–4,000) and none
has an overall target, so the check touches all of them. BL-193 tested ₹3,000 on Core Widesl with the
close check (killed); nothing has measured the intrabar check.

## Goal

Say (1) how often the close check misses a stop the live platforms would have fired, and how much paper
overstates each strategy and Adaptive by it; (2) whether ranking on intrabar-checked results picks
better; (3) whether raising every overall stop by ₹500 removes those misses and earns more, all under
the intrabar check.

## Out of scope

Other stop levels or per-family levels, leg stop-losses (already checked against the minute's high /
low), the live engine or any live change (the owner decides after the result), tick data (none is
collected).

## Plan

### Phase 0 — Pre-register (2026-11-02, before any run)

- **The intrabar model (fixed now).** Each minute, besides the close MTM the engine already computes,
  an adverse MTM: realised + every open leg at its close, except ONE leg at its adverse extreme (a
  short at the minute's high, a long at its low), the worst such single substitution. The stop fires
  when the close MTM or the adverse MTM is at or below −stop. When only the adverse MTM crossed, the day
  closes at exactly −stop (every leg out that minute; gross = −stop, orders and costs as the engine
  counts them); when the close crossed, the engine's own exit (at the close) stands. The bound "every
  leg at its extreme at once" is NOT used: a CE's and a PE's highs are rarely in the same second.
  Implemented as a subclass of `_DaySim` in `research/bl196/`, never in the engine.
- **Variants** (`research/bl196/`, BL-193's runner: same engine settings as `obt rotation update`,
  lot sizing `current` at 2026-10-12, 2024-10-09 → the last collected day, NIFTY and SENSEX), for all
  521 variants:
  - `-c_`: unchanged, close check (engine parity: equals the stored rotation result, every day);
  - `-ib_`: unchanged, intrabar check;
  - `-ib5_`: `stop_loss_inr` + 500, intrabar check.
- **Engine parity first:** every `-c_` copy equals the stored result (net, every stored day), else
  stop.
- **Arms** (list C, `pick.score_history` with the SL150 cap off as BL-193, 3 core picks, 1 lot each,
  net after brokerage, the Buy add-on not counted). The P&L of a day is always the intrabar P&L of its
  picks (`-ib_`, or `-ib5_` in A2), the estimate of what live pays; the ranking history differs:
  - **A0:** ranked on the stored (close-check) results — today's practice;
  - **A1:** ranked on the `-ib_` results;
  - **A2:** ranked on the `-ib5_` results, P&L `-ib5_`.
  - Each in two universes: **Core** (Core-298) and **T1** (Core-298 + T1-223), as BL-193.
  - Also reported: A0 with the stored (close-check) P&L, i.e. what paper shows; the gap to A0 is
    paper's overstatement.
- **Periods:** as BL-193 (63-session warm-up from 2024-10-09). **P2** 2025-10-09 → 2026-10-09 decides;
  P1, forward (from 2026-10-12) and all days reported.
- **Rules** (P2, each universe, 5-day block bootstrap, 2,000 resamples, seed 20261102, 90% interval):
  - **Q2, A1 − A0 (rank on intrabar results):** adopt if the mean difference ≥ +₹50 a day **and** the
    lower bound > 0 **and** A1's max drawdown at most 10% deeper than A0's; kill if the mean < 0; else
    no clear gain.
  - **Q3, A2 − A1 (stops + ₹500, both intrabar):** the same three outcomes and thresholds.
  - Q1 is descriptive (no rule): the share of strategy-days the intrabar check fires and the close
    check does not, per family and over all; the mean change a strategy-day; A0-paper − A0.
  - "Eradicated" (the owner's word) is read as: with + ₹500, the share of strategy-days where the
    intrabar check fires at the raised stop while the close check would not have fired at the original
    stop. Reported, not decided.
  - Two questions × two universes, not adjusted; read separately.
- **Reported, not deciding:** per family (index × kind) the misses, mean net close / intrabar /
  intrabar + 500, 5th-percentile day, how often each stop fires; A0, A1, A2 drawdowns and p5 days.
- **Live check (descriptive):** every captured live strategy-day since 2026-10-19
  (`rotation/live/*.jsonl`, tool copies at 1 lot): live P&L beside the close and intrabar paper P&L;
  how many live stops (a live loss within ₹300 below −stop) each model shows.
- **Look-ahead check:** each day ranks on earlier days only (as BL-191 / BL-193); the intrabar model
  reads only the minute's own bar; the variants differ by a check and a number fixed before the run.
- **Known weaknesses:** a 1-minute high is not a tick path (the model can miss a spike inside a bar
  that a 1-second check would see, and can count one when the high came before the leg's entry in its
  first minute); vendor bars before the Fyers collection may have noisier highs; P2 has been read by
  many items (no clean hold-out); the forward rows ignore BL-122's expiry-only rule.
- **Will not run:** other levels, per-family levels, the all-legs-at-extreme bound in the ranking.
  `override: <reason>` in the Log for any.

### Phase 0 — Amendment 1 (2026-11-02, after the registered run, before this one): BL-156's tick model

Post hoc, so reported as a sensitivity, never deciding. The registered run's live check (53 one-lot
live copies since 2026-10-19, 17 live stops) found the Phase 0 model too pessimistic: it showed one
stop live never had (22 Oct `S_p250_1302`, +₹1,338 live) and its mean error a copy was ₹386, against
₹308 for BL-156's model (two index-driven scenarios a minute, calls high with puts low and the
reverse, the day at −stop × 1.02, a gap at the open's MTM), which also catches all 17 live stops
(today's included). Phase 0 never named BL-156; it should have.

- **Copies added:** `__t` (BL-156's `rules.simulate`, rule `tick`, 2% overshoot, leg stops on tick)
  and `__t5` (the same with `stop_loss_inr` + 500), all 521 variants, the same runner and days.
- **Arms added:** B1 (ranked on `__t`, P&L `__t`), B2 (ranked on `__t5`, P&L `__t5`), B0 (ranked on
  the stored results, P&L `__t`), B0paper. Read with Q2 / Q3's thresholds as B1 − B0 and B2 − B1,
  labelled "sensitivity (post hoc)"; the registered verdicts stand as recorded.

### Phase 1 — Simulate, replay, read out

- **Deliverables:** `research/bl196/` (make_variants.py, run_batch.py, study.py; output git-ignored),
  the result here, the findings pages (`widesl/mtm-sl.md`, `directional/mtm-sl.md`,
  `common/` for the engine check), TODO and INDEX.
- **Done when:** both rules are applied and recorded.

## Result (2026-11-02)

`research/bl196/` (intrabar.py, make_variants.py, run_batch.py, study.py); output `results/`
(git-ignored). 521 variants × 5 copies × 505 days (2024-10-09 → 2026-11-02); the Adaptive replay runs
2025-01-10 → 2026-11-02 (437 days). **Engine parity:** every `__c` copy equals the stored rotation
result on all 262,659 stored strategy-days (0 differ). **Today's case:** `N_p80_1032` on 2026-11-02
stops at 13:09 for −₹2,500 under the Phase 0 model and at 13:13 for −₹2,550 under BL-156's (live
−₹2,568), +₹2,022 on the close check; at + ₹500 (₹3,000) it survives under both.

**Which model fits live** (53 one-lot live copies since 2026-10-19, 17 live stops):

| Model | Live stops shown | Stops live did not have | Mean error a copy |
|---|---|---|---|
| Minute close (paper today) | 15 of 17 | 3 | ₹465 |
| Phase 0: one leg at its extreme | 17 of 17 | 5 | ₹386 |
| BL-156: index-driven, 2% overshoot (Amendment 1) | 17 of 17 | 4 | **₹308** |

The Phase 0 model is the more pessimistic one, so the registered figures are the upper end; BL-156's
model is the better estimate of live.

**Q1: how often the close check misses a stop** (a stop the model fires and the close check never
does):

| | Phase 0 model | BL-156 model |
|---|---|---|
| All 521 variants, every strategy-day | 2.3% | 1.1% |
| Core's Adaptive picks (1,311 pick-days) | 38 (2.9%), on 36 of 437 days | 19 (1.4%), on 19 days (about once a month) |
| T1's Adaptive picks | 28 (2.1%), on 26 days | 14 (1.1%), on 14 days |
| Paper − live-like, Adaptive, ₹ a day, all days | Core +203 [+103, +315], T1 +214 [+69, +400] | Core +59 [−21, +150], T1 +64 [−10, +160] |
| The same, P2 | Core +241 [+102, +423], T1 +270 [+56, +598] | Core +124 [+1, +290], T1 +86 [−20, +247] |

Per strategy-day (all 521, mean net): close ₹214, Phase 0 ₹171, BL-156 ₹199. Each hidden stop on a
picked day cost about ₹3,500 (Core) / ₹4,400 (T1) against paper. BL-156's model reproduces BL-156's own
T1 figure (+₹56) on a longer window.

**Q2: rank on the intrabar results (A1 − A0; P&L intrabar in both), P2 decides:**

| | Phase 0 (registered) | BL-156 (sensitivity, post hoc) |
|---|---|---|
| Core | −₹134 a day [−385, +108], drawdown 37,650 → 49,812: **kill** | −₹78 [−260, +91]: kill |
| T1 | −₹228 [−397, −82]: **kill** | −₹103 [−263, +46]: kill |

Ranking on the stored (close-check) results picks better, even when what is paid is the intrabar
result.

**Q3: every stop + ₹500, both intrabar (A2 − A1), P2 decides:**

| | Phase 0 (registered) | BL-156 (sensitivity) |
|---|---|---|
| Core | +₹108 [−118, +363]: **no clear gain** | −₹68 [−261, +126]: kill |
| T1 | +₹148 [−56, +367]: **no clear gain** | −₹106 [−272, +82]: kill |
| Against today's practice (A2 − A0 / B2 − B0), P2 | Core −₹26 [−219, +193], T1 −₹79 [−291, +157] | Core −₹146 [−330, +45], T1 **−₹210 [−343, −71]** |

**"Eradicated":** + ₹500 removes most hidden stops: strategy-days stopped at the raised level where the
close check never stopped fall from 2.3% to 0.5% (Phase 0) and from 1.1% to 0.1% (BL-156). Each
strategy alone gains a little (BL-156: ₹199 → ₹206 a strategy-day) but its 5th-percentile day deepens
(about −₹2,550 → −₹3,060 on ₹2,500 Widesl), and Adaptive does no better under the registered model and
worse under the better one (T1 −₹210 a day against today's practice). As BL-193 found for ₹3,000
Widesl: keep the stops.

**Verdict:** keep the stops and keep ranking on the stored results. The close check overstates
live by about ₹60 a day for each book (BL-156's model; up to ₹200 under the pessimistic one); a day
like 2 Nov comes about once a month on a book's picks.

## Log

- 2026-11-02 — created and pre-registered from the owner's request (Phase 0 committed before any run).
- 2026-11-02 — registered run done (result below); its live check shows BL-156's model fits live better. Amendment 1 (BL-156's model as a post-hoc sensitivity) committed before running it. `override: the registered model proved less faithful to live than BL-156's; the sensitivity is labelled post hoc and decides nothing`.
- 2026-11-02 — Amendment 1 run. Q2 kill (both models, both books); Q3 no clear gain (registered) / kill (sensitivity); + ₹500 removes ~80–90% of hidden stops but earns less in Adaptive. Paper overstates by ~₹60 a day a book (BL-156 model). Done.
