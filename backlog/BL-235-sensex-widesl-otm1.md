# BL-235 — SENSEX Widesl: move from OTM2 to OTM1

| | |
|---|---|
| **Priority** | P2 — the owner's own question, and the one untested SENSEX Widesl strike that is listed as "not yet tested" |
| **Status** | Done — killed on the registered rule: OTM1 is worse than OTM2 in the test year and its drawdown deeper; Phase 2 not run |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-19 |
| **Depends on** | BL-060 / BL-128 (the SENSEX Widesl family and its scripts), BL-098 (the post-charge screen that listed SENSEX OTM1 as a follow-up), BL-058 (lists, results store) |
| **TODO.md row** | see TODO.md (BL-235) |

## Context

Owner (2026-11-19, 09:43 IST, an expiry day): "What if I could have put OTM1 Widesl for Sensex today as per now", then
"Do a research on shifting OTM1 from OTM2 on Sensex". Today, as a one-off read on Fyers 1-minute bars to 09:50 (not
a test): the live `S_wide_0917` (OTM2: sold the 82300 CE and 81900 PE) lost about ₹2,500 to ₹3,000 and was closed by
its overall stop, while an OTM1 copy (82200 CE, 82000 PE) was open and roughly flat (+₹7 gross, worst −₹2,034). One
day says nothing; this item asks whether the strike matters over the whole record.

What is known (`research/options/strategies/widesl/strike-premium.md`): the live SENSEX Widesl is OTM2 (`S_wide`,
25 start times); SENSEX closest-premium ₹250 beat OTM2 before charges (BL-060) and leads every SENSEX band after
charges (BL-098), but ₹250 / ₹320 were not adopted. SENSEX **OTM1** is listed under "Not yet tested". At 09:17 OTM2
sold a ₹277 call and a ₹228 put on average, so OTM1 sells noticeably more premium and takes more risk per lot.

## Goal

Say, on the registered rule below, whether swapping the SENSEX Widesl family from OTM2 to OTM1 earns more per lot-day
after charges and slippage, without a deeper drawdown, in both a fit year and a test year; and, only if so, whether
Adaptive with OTM1 in place of OTM2 beats Adaptive on Core-298. Nothing live changes.

## Out of scope

Other strikes (OTM3, closest premium), other stops or trails, NIFTY, a per-slot choice of strike, Dir and Buy.

## Plan

### Phase 0 — Pre-register (committed before any run)

- **Hypothesis:** the SENSEX Widesl family at OTM1 earns more per lot-day after charges and 0.5% slippage than at
  OTM2 (richer premium), and does not draw down deeper.
- **Arms** (all 25 rotation entry times each, SENSEX, weekly expiry, 1 lot a leg, exit 15:28, partial square-off,
  current lot sizing, both legs sold, re-entry none, trail 15 %/10 %, leg SL 114 % on the call and 115 % on the
  put): **A0** = Core `S_wide_<slot>` (OTM2, overall stop ₹2,500), the comparator; **A1** = the same file with
  `strike_type: OTM1`, nothing else changed (the primary); **A2** = A1 with the overall stop ₹3,000 (the one
  registered variant, because a stop in rupees bites sooner on larger premiums; BL-193 used ₹3,000 on Core). Two
  trials in all (A1 and A2 against A0); each is judged on its own against the rule, no correction beyond saying so.
- **Universe and days:** every day 2024-10-09 → the last collected session at the run, SENSEX, minus the days
  `data_quality` excludes for SENSEX (as the live store); all three arms on the same days. Point-in-time: the lake's
  own weekly expiry list and lot sizes (`lot_sizing: current`, as Core).
- **Simulation:** the production path (`legwise.market.load_day`, `legwise.engine.simulate_day`, the same reference
  data and sizing date as `obt rotation update`), each arm simulated by this item's script, A0 included, with and
  without `slippage_pct` 0.5; a parity check that A0's un-slipped net equals the live store's stored `S_wide_<slot>`
  rows on every day (any mismatch stops the run). Results only under `research/bl235/results/`; the live store,
  journal and `strategies/` are never written.
- **Primary statistic:** per day, the mean over the 25 slots of net per lot (after charges, at 0.5% slippage) for each
  arm; d = A1 − A0 (and A2 − A0). Per window: mean of d with a two-sided 90% circular block bootstrap (5-day blocks,
  2,000 resamples, **seed 20261119**), and max drawdown of each arm's cumulative family-mean series (peak starting at
  zero, `readout.max_drawdown`).
- **Windows:** fit year 2024-10-09 → 2025-10-08; test year 2025-10-09 → the last collected day. Nothing is chosen or
  tuned from the fit year (no parameter is fitted); it is read as the first of two independent-in-time looks.
- **Pass / kill rule (per arm, against A0):** **pass** only if the interval's lower bound is above zero in BOTH
  windows and the max drawdown is no deeper than A0's in both; anything else is **killed**. A pass only allows Phase 2.
- **Descriptive only, never a rule:** by band (morning 09:17–11:47, midday 12:02–13:47, afternoon 14:02–15:17), by days
  to expiry, by weekday, share of days the overall stop fired, mean premium sold, per-lot margin note; each with its
  interval or its n.
- **Look-ahead check:** the strike is chosen by the engine from the spot at the entry minute and the stops read only
  later bars, as in every legwise run; no input uses a later day; the same days and the same code for every arm; the
  parity check ties A0 to what the live store holds. The two windows are cut by date and neither arm is fitted.
- **Known weaknesses:** the test year is not unseen: BL-098 and BL-128 read it for other SENSEX questions, and the
  owner asked after seeing today's loss (an expiry day, one morning); SENSEX history is two years in one expiry
  regime; the ₹2,500 stop is in rupees and OTM1 sells more premium, so the stop bites sooner (A2 asks it, with one
  extra trial); fills are the engine's bar-level fills with 0.5% slippage, not the owner's own fills. The days from
  today on are the only unseen data: this item can state a rule for them, not read them.
- **Will not run:** other strikes or stops, a per-slot or per-band choice, a second look at the test year after
  seeing it, NIFTY, any Adaptive replay before a pass.

### Phase 0 amendment 1 — 2026-11-19, before any arm was compared (supersedes two lines above)
Found by the parity check on the first full run, which stopped as registered. Only A0's parity was read; no A1 or A2
figure has been looked at.
- **Parity (supersedes "any mismatch stops the run"):** A0's un-slipped net must equal the live store's on every day
  and slot; a day on which it does not is left out of ALL arms, listed here, and the run goes on, but only for days
  named in `ALLOWED_PARITY_GAPS` in `run.py` (an unnamed mismatch still stops it). Found: **2026-11-06**, 22 of 25
  slots differ by −₹58 to +₹453 (e.g. `S_wide_0917`: stored −₹2,732, re-simulated −₹2,713); that day's lake file was
  rewritten on 9 Nov, after its results were stored. The other 515 days (12,878 of 12,900 A0 rows) reproduce to the
  paisa. Window days: fit year 2024-10-09 → 2025-10-08, test year 2025-10-09 → 2026-11-18, 2026-11-06 left out.
- **Charges (fills in "after charges"):** the engine's `costs` are 0 in the stored rows, so "after charges" is the
  rotation's own convention (`lot_plans.py`): ₹20 per order plus 18% GST, 2 orders a trade (entry and exit), the trade
  count of the slipped run: net = slipped gross − 47.2 × trades.

### Phase 1 — Run
- **Tasks:** generate the 50 strategy files (A1, A2 for the 25 slots) under `research/bl235/variants/`; simulate the
  three arms; parity check; read-out per the rules above; fill the Log.
- **Done when:** the Log has both windows' table (mean, interval, drawdown, per arm), the verdict per arm, the
  descriptive cuts, and the strike findings page (`research/options/strategies/widesl/strike-premium.md`) has a
  BL-235 row.

### Phase 2 — Adaptive (only if an arm passes Phase 1)
- **Tasks:** Adaptive list C (registered weights and lookbacks, no expiry rule) over Core-298 with the 25 `S_wide`
  files replaced by the passing arm, against Core-298, on the test year, BL-128's `adaptive.py` as the template; the
  paired difference with the same bootstrap (seed 20261119), max drawdown, pick counts. Pre-register it as its own
  dated block before running.
- **Done when:** the Log has the read-out; positive means interval above zero and drawdown no deeper, and only allows
  proposing a forward-only track.

## Experiments

### 2026-11-19 — OTM1 added beside OTM2 in Adaptive's universe
Owner (2026-11-19, after the kill above): "What if we add OTM1 version also into the adaptive list. How the total
equation changes. What would have been the picks for today." This is not Phase 2 (which replaced OTM2 and was gated on
a pass); it adds the 25 OTM1 files (arm A1) to the 298-variant universe and keeps OTM2. It is a new test and counts as a
third trial on this question (A1 and A2 standalone were the first two).
- **Hypothesis:** Adaptive list C over Core-298 + the 25 SENSEX OTM1 variants earns more per lot-day than Adaptive over
  Core-298, without a deeper drawdown.
- **Universe:** Core-298 (the live store's results) and, for the added arm, the 25 A1 files simulated by `research/bl235/run.py`
  (all 516 days, 2026-11-06 included: that day's amendment concerned A0's parity with the store, and an added arm needs
  a result on every day the ranking reads). Named `S_p9001_<HHMM>` so the ranking treats them as SENSEX Widesl (a
  `p`-and-digits family); the number is a label, not a premium. Second universe, descriptive only: T1's universe (Core-298
  + the 223 T1 variants) with and without the same 25.
- **Method:** BL-128's replay (`research/bl128/adaptive.py`, copied into this item's folder): list C, the registered weights
  and lookbacks, no expiry rule, over a temporary data root of symlinks to the live result files plus this item's A1
  files; reconstructed picks per day (`daylog.reconstruction`); gross per lot-day of the day's picks (core + Buy), the
  read-out's definition. Charges equal by construction (the same number of orders a day: three picks, two trades each
  side); slippage not applied, as in BL-127/128. Paired difference (with − without) per window with the 90% circular
  block bootstrap (5-day blocks, 2,000 resamples, **seed 20261119**), max drawdown, how often an added variant is picked
  (by start time), the days the picks changed.
- **Windows:** part 1 = 2025-01-10 (after the 63-day warm-up) → 2025-10-08; part 2 = 2025-10-09 → 2026-11-18. Nothing is
  chosen or tuned in either.
- **Pass / kill rule:** pass only if the paired interval's lower bound is above zero in BOTH parts and the max drawdown
  is no deeper than Core-298's in both. Anything else: killed. A pass allows proposing a forward-only track, nothing else.
- **Today's picks (descriptive):** for the session of 2026-11-19, `tomorrow.expected_picks`' own ranking (`pick.load_history`,
  `pick.score_history` with the evening VIX stand-in of 2026-11-18, the listed days to expiry and that day's expiry rule)
  for Core and T1, over the universe with and without the 25, beside what the evening list recorded. Not a test.
- **Look-ahead check:** `load_history` reads results only through the day before; the replay reads each day's picks from
  earlier days only (the production reconstruction); the A1 files are the same engine and days; the parity of A0 with the
  store is already established (amendment 1).
- **Known weaknesses:** the question came after standalone OTM1 lost in the test year, and a ranking can pick a
  loser-on-average family on the days it wins; the parts are not unseen (BL-098 / BL-128 read part 2); gross only; the
  reconstruction applies today's rules to old days, not what Adaptive then ran; one third trial on one question.
- **Will not run:** A2, other strikes, a per-slot subset of the 25, a re-run after reading the result, the T1 universe as a
  rule (it is descriptive).
- **Result (read once, 2026-11-19): KILLED.** Adaptive list C, gross per lot-day, Core-298 -> Core-298 + the 25 OTM1 files:
  part 1 (2025-01-10 → 2025-10-08, 184 days) +₹300.8 -> +₹248.0, difference **−₹52.7 [−111.7, +3.8]**, max drawdown −₹11,819
  -> −₹11,949; part 2 (2025-10-09 → 2026-11-18, 265 days) +₹361.6 -> +₹356.3, difference −₹5.3 [−31.2, +20.7], max drawdown
  −₹14,305 -> **−₹16,536**. An OTM1 variant was picked on 64 of 184 days (78 picks, 32 at 09:17) and 57 of 265 days (72
  picks, spread over the day; 09:17 only 8), and the day's picks changed on 72 and 75 days. Neither part has the interval above
  zero and part 2's drawdown is deeper: killed on the registered rule. T1's universe (descriptive): part 1 +₹517.2 -> +₹436.6,
  difference −₹80.6 [−137.1, −32.0]; part 2 +₹622.0 -> +₹583.0, difference −₹39.0 [−72.4, −9.1], drawdown unchanged
  (−₹7,767); an OTM1 variant picked on 42 and 22 days.
  **Today's picks (2026-11-19, descriptive; ranked on 2026-11-18's close, VIX 15.53, SENSEX expiry rule):** Core without the 25 =
  `S_dir_0917`, `S_wide_0917`, `S_p320_0917` (what the evening list recorded); with them = `S_dir_0917`, **`S_p9001_0917`
  (OTM1 09:17)**, `S_wide_0917`: OTM1 would have replaced the ₹320 closest-premium file (composites 0.9930 vs 0.9878; OTM2
  kept). T1 without = `S_p285-t1s22_0917`, `S_dir_0917`, `S_wide_0917`; with = `S_p285-t1s22_0917`, `S_dir_0917`,
  **`S_p9001_0917`**: OTM1 would have replaced the OTM2 Widesl in T1 (0.9940 vs 0.9898). Today's one-lot result at 10:28-10:32
  (live board nets, Angel One bars; the OTM1 file from Fyers bars, so the sum mixes sources and minutes): OTM1 −₹619 (its call
  stopped at 10:00 for −₹2,053, its put +₹1,434 open). Core book as held −₹2,657, with OTM1 in place of the ₹320 file −₹3,583
  (worse by about ₹900); T1 book as held −₹4,909, with OTM1 in place of the stopped OTM2 −₹2,981 (better by about ₹1,900). One
  morning, both signs, not evidence.

## Risks

- A pass in both years can still be one regime; the day-level cuts say whether it is a few expiry days.
- OTM1 on an expiry day is a different position (more gamma): the descriptive cut by days to expiry matters more than
  the family mean.

## Open questions

None open: scope, split, pass rule and the one stop variant were set by the owner on 2026-11-19.

## Log

- 2026-11-19 — created from the owner's question after today's morning; one-off read on Fyers bars (not a test):
  OTM2 −₹2,987 gross and stopped at 09:40 (Fyers bars; −₹2,547 at 09:37 on the live board's Angel One bars), OTM1
  +₹7 open at 09:50. Phase 0 pre-registered with the owner's answers: whole S_wide family then Adaptive, fit year then
  test year, pass = interval above zero in both years with a drawdown no deeper, strike-only plus a ₹3,000 variant.
- 2026-11-19 — first full run (516 days, 3 arms x 25 slots, with and without slippage) stopped at the parity check:
  A0 differs from the store on 2026-11-06 only (22 of 25 slots). Recorded as Phase 0 amendment 1 (that day left out of
  every arm; charges defined); no arm comparison read before it.
- 2026-11-19 — **Phase 1 read once, killed.** 515 days (fit 248, test 267; 2026-11-06 left out, amendment 1), 3 arms x 25
  start times x 2 (with and without slippage). Parity: A0 matched the live store on 12,878 of 12,900 rows; the 22 that
  did not are all 2026-11-06. Mean per lot-day over the 25 start times, after charges (₹47.2 a trade) and 0.5% slippage,
  A1 (OTM1) minus A0 (OTM2), 90% block-bootstrap interval:
  | Window | A1 − A0 | A0 mean / total / max drawdown | A1 mean / total / max drawdown | Rule |
  |---|---|---|---|---|
  | Fit, 2024-10-09 → 2025-10-08 | +₹10.9 [−12.8, +33.5] | −₹77.4 / −₹19,193 / −₹21,350 | −₹66.5 / −₹16,498 / −₹19,683 | interval includes zero |
  | Test, 2025-10-09 → 2026-11-18 | **−₹20.5 [−35.3, −4.7]** | −₹105.7 / −₹28,220 / −₹42,170 | −₹126.2 / −₹33,701 / −₹46,410 | below zero, drawdown deeper |
  A2 (OTM1, overall stop ₹3,000) minus A0: fit +₹22.8 [−7.3, +51.6], test **−₹25.7 [−47.3, −3.6]**, drawdown deeper in
  the test year (−₹49,863). **Both arms KILLED** (lower bound above zero in both windows was the rule; neither reached it
  in the fit year, and both are significantly negative in the test year). Phase 2 (Adaptive) not run.
  Descriptive only, no rule, nothing to select from: by start band (A1 − A0) the morning start times (09:17–11:47) lose
  −₹58.1 [−81.3, −35.5] in the test year (+₹9.1 [−24.8, +42.2] in the fit year), midday is flat, and the afternoon
  (14:02–15:17) is positive in both windows (+₹26.2 [−0.3, +60.4], +₹17.7 [+1.6, +36.6]); by days to expiry the expiry day
  (0) is +₹19.6 [−29.5, +69.6] while 1 and 2 days out are negative (−₹31.1, −₹17.7); by weekday Wednesday is −₹35.2
  [−54.2, −17.3]. OTM1 sells 14% more premium (₹12,830 vs ₹11,303 a lot-day, fit year) and the overall stop fires on 16.1%
  of slot-days against 14.8% (test: 16.3% vs 14.1%; with ₹3,000, 12.6%). The whole SENSEX Widesl family loses on average
  after charges and slippage in both years (A0 −₹77 and −₹106 a lot-day): the rotation earns by picking, not by the
  family mean, so these are family averages, not what Adaptive holds.
  The stop alone (A2 − A1, descriptive): fit +₹11.9 [−1.8, +25.9], test −₹5.1 [−20.2, +10.0].
  What this does not say: the afternoon band's sign is one of 18 descriptive cuts and is not a lead; an afternoon-only
  OTM1 would be a new pre-registered item (a per-band choice was on the "will not run" list).
- 2026-11-19 — experiment block "OTM1 added beside OTM2 in Adaptive" read once: killed on the registered rule (Core list C
  difference −₹52.7 [−111.7, +3.8] and −₹5.3 [−31.2, +20.7] a lot-day, drawdown deeper in part 2; T1 universe −₹80.6 and
  −₹39.0, both intervals below zero). Today's picks with the 25 added: OTM1 09:17 replaces the ₹320 file in Core and OTM2 in T1.

