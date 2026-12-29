# BL-263 — Close one Widesl early once most of the day's expected straddle decay has happened before 12:00

| | |
|---|---|
| **Priority** | P2 — the owner's idea (2026-12-28); research only, on the book real money trades |
| **Status** | Done 2026-12-29 — killed: 75% / no gate reads +₹4 a day [−45, +58] on T1's test half with a slightly deeper drawdown |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-12-28 |
| **Depends on** | BL-058 / BL-113 (the lists and the T1 track), BL-095 (minute paths and book stop), `research/common/straddle_series.py` |
| **TODO.md row** | — (filled in when started) |

## Context

The owner (2026-12-28): a short straddle day has a rough amount of premium to lose. If most of it is
already gone before noon, the rest of the day offers little more to earn and the same risk, so close one
Widesl and keep the rest.

- **Expected close** = 75% × the ATM straddle's close on the last session with the same days to expiry
  (DTE) + 25% × its close on the one before.
- **Expected decay** = today's starting straddle − expected close. Start 200, expected close 150: 50 points.
- **Check every 5 minutes before 12:00.** Once a set share of that decay (60%: 30 points; 75%: 37.5) has
  happened, close ONE open Widesl: the one with the largest leg stop (150% before 115% before 60%), and on
  a tie the one with more profit at that moment.
- **Added the same day:** close it only if it is in profit by at least ₹500, or ₹2,000, with other levels
  allowed as variations.

The day that prompted it (Mon 28 Dec 2026, NIFTY 1 DTE: live closed at 10:15 for +₹6,656, paper ran on to
−₹6,986) is one anecdote. It is outside the window and set none of the numbers below.

### What earlier work already answers

| Item | What it says about this idea |
|---|---|
| [BL-182](BL-182-widesl-split-session.md) | Closing **every** Widesl at 12:00 earns less than holding on NIFTY (+₹141 against +₹239 a day) and about the same on SENSEX (+₹266 against +₹260). Profit targets of ₹500–4,000 on a morning Widesl hurt at every level. No condition on decay was tested |
| [BL-098](BL-098-widesl-parameter-sweep.md) | No Widesl exit earlier than 15:28 reached a top-four list (14:50 to 15:20 tried) |
| [BL-105](BL-105-dir-trade-management-tests.md), [BL-147](BL-147-directional-early-exit.md) | The same answer for Dir: profit targets and a 14:55 exit cost money |
| [BL-208](BL-208-t1-book-trail-and-lock.md), [BL-241](BL-241-portfolio-stop-variants.md) | Book-level profit locks close days that recover; a stepped trail cuts drawdown at about no cost on the 3-lot book |
| [BL-083](BL-083-event-triggered-intraday-entries.md), [BL-091](BL-091-straddle-premium-exhaustion-study.md) | Straddle triggers for **entries**, with event-against-placebo scoring. No exit was tested |
| [BL-206](BL-206-dir-exits-scale-out.md) | Dir scale-out, still open; its hold-out was not read for this item |
| [BL-210](BL-210-rotation-absolute-confidence.md), [BL-212](BL-212-dir-second-lot-gate.md) | Gates decided the evening before; both killed. Not intraday |

**New here:** an exit conditioned on how much of a DTE-matched expected decay has already happened, and
closing one position instead of all. **The honest prior is negative:** every unconditional early exit and
profit target tested so far gave up decay that the trade was there to earn.

## Goal

A verdict, under a rule written first, on whether the early close improves T1's daily book in return or
drawdown, after costs, and whether the decay trigger does better than closing the same kind of Widesl at
the same time on other days.

## Out of scope

Any live change, setting, upload or platform login; re-ranking the picks; closing Dir or Buy; closing more
than one Widesl a day; replacing the closed Widesl with another trade.

## Plan

### Phase 0 — Pre-register (registered 2026-12-29 with the owner's answers, before any run; frozen)

- **Hypothesis:** on days when a set share of the expected ATM straddle decay has happened before 12:00,
  closing one Widesl then raises the book's net P&L, or cuts its drawdown at little cost, compared with
  holding it.
- **Universe:** T1's Adaptive picks per day (primary), Core's (secondary, reported, never decides), from
  `research/common/adaptive_picks.py`: the journal's picks where they exist, else re-derived from results
  before the day. One lot a pick. Every stored day from 2025-01-10 to 2026-12-24.
- **Straddle:** each index's rolling ATM CE + PE on its nearest expiry, from 1-minute bars
  (`straddle_series.py`: a leg counts only with a real trade in the last 5 minutes).
  Start = 09:17 close. Day close = 15:28 close. Each Widesl is judged on its own index's straddle.
- **Expected close:** the two most recent earlier sessions of that index with the same DTE label (weekday
  basis), 75 / 25. Both must be within 21 calendar days, else the rule does nothing that day.
- **No usable decay:** if expected decay is below 5% of the starting straddle, zero or negative, the rule
  does nothing that day.
- **Trigger:** at 09:20, 09:25 … 11:55, decay so far ÷ expected decay ≥ the threshold, and an eligible
  Widesl of that index is open. The first check that meets both acts; at most one close a day.
- **Profit condition:** an eligible Widesl has open plus booked P&L, per lot, at or above the gate. If none
  has, checking continues until 11:55.
- **Which one:** the largest leg stop %, then the higher P&L at that minute, then the name.
- **After the close:** that Widesl is finished for the day (no re-entry), and any Widesl pick, on either index,
  that has not entered by the fill minute is skipped. Widesl picks already in the market, Dir and Buy run as
  planned, their own re-entries included.
- **Arms, K = 6:** threshold {60%, 75%} × profit gate {none, ₹500, ₹2,000}.
- **Fills and costs:** decided on the check minute's close, filled at the **next** minute's close with 0.5%
  slippage on each leg bought back. Every other fill carries 0.5% slippage and brokerage per order, as in the
  unchanged book. Both books run under T1's ₹9,000 book stop (Core ₹8,000).
- **Placebos, under the same profit gate:**
  - **P1, other days (decides):** a Widesl chosen the same way, closed at the same minute, on days with the
    same index and DTE group (0, 1, 2 or more) where the trigger had **not** fired by that minute, in the same
    half, with usable expected decay. Later Widesl are skipped there too. Each fired day is compared with the
    mean change of its matched days; with fewer than 5 matches the DTE group is dropped, and with fewer than 5
    still, the fired day is left out of this comparison and counted. Does the decay matter, or only the clock?
  - **P2, random time:** on the days the rule fired, the same Widesl closed at a random check from its entry
    to 11:55, 1,000 draws. Descriptive: it is conditioned on a day that fired.
- **Look-ahead check:** the start and the two past closes are known before the first check; each check reads
  bars stamped at or before it; the fill is a minute later. The script recomputes the triggers with every bar
  after the check removed and must get the same ones. Picks use only earlier results.
- **Survivorship / selection:** T1's settings were chosen on 2024-10-09 → 2025-10-08, so the learning half is
  in-sample for the pool. Both arms hold the same picks, which limits the bias to the size of the gain.
- **Hold-out:** learning = 2025-01-10 → 2025-10-08; test = 2025-10-09 → 2026-12-24, read once. These days
  have been read by many book studies, never for this rule, so the test half is unread, not pristine.
- **Selection on learning:** an arm qualifies if it fires on at least 20 days, its mean change is above zero
  and it beats P1. The qualifying arm with the highest mean change goes to the test half, alone. If none
  qualifies the idea is **killed** and the test half stays closed.
- **Pass on test (T1), either:**
  - **Return:** the mean change per day has a 90% interval (5-day block bootstrap) above zero, and the change
    on fired days beats P1 with a 90% interval above zero; or
  - **Protection:** the mean change is at least −₹75 a book-day (₹25 a lot), the deepest drawdown is at least
    15% shallower, and the mean of the worst 5% of days is no worse.
  - Fewer than 20 fired days on test is **inconclusive**, whatever the figures.
- **Also reported, never deciding:** all 6 arms, days fired, change per fired day, share of losing days, and
  every figure by DTE and by index with its count. A DTE cell under 20 fired days is labelled too small to read.
- **Checks before any result is read:** the unchanged paths equal the stored results to the rupee at 0%
  slippage; a hand-worked trigger day matches the script.
- **Red-team:**
  - *Early fills look easy.* Widesl legs are liquid, but a 0.5% cost is an assumption; the result is also
    read at 1%.
  - *A profit gate selects winners.* A gated close always books a profit, so the figure that counts is the
    change against holding, never the profit booked.
  - *Six arms.* One goes forward, and the best of six on learning is flattered; the test half corrects it.
  - *Correlated days.* Two picks on one index share a trigger; inference is by day, not by position.
- **Will not run:** other thresholds, weights, gates, cut-off times or check intervals; closing two; a subset
  of DTEs picked after seeing the split; a re-fit on the test half. Each needs `override: <reason>` in the Log.

### Phase 1 — Learning half
- **Tasks:** `packages/option-backtesting/research/bl263/`: trigger series, replay, placebos, the checks above.
- **Deliverables:** the learning table for 6 arms and the one arm that goes forward, or a kill.
- **Done when:** the checks pass and the learning result is in this file.

### Phase 2 — Test half and verdict
- **Tasks:** one read of the test half for the chosen arm.
- **Deliverables:** the verdict here; `research/options/strategies/widesl/exit-time.md` updated in the same commit.
- **Done when:** the owner has the verdict in plain English.

### Eligible days (counted 2026-12-28, before any result was read)

T1 days holding a Widesl that enters before 11:55, by that index's DTE label: the most the rule could fire on.

| Half | Days | With an early Widesl | With two or more | NIFTY DTE 0 / 1 / 2 / 3 / 4 | SENSEX DTE 0 / 1 / 2 / 3 / 4 |
|---|---|---|---|---|---|
| Learning, 2025-01-10 → 2025-10-08 | 184 | 168 | 148 | 35 / 26 / 13 / 17 / 24 | 28 / 22 / 16 / 1 / 9 |
| Test, 2025-10-09 → 2026-12-24 | 290 | 251 | 207 | 53 / 47 / 42 / 11 / 19 | 50 / 34 / 11 / 10 / 8 |

Core: 154 of 184 and 203 of 290.

## Result (2026-12-29)

**Killed.** The variant chosen on the learning half, 75% with no profit condition, fails both pass marks on the
test half: the gain is +₹4 a day with an interval across zero, and the drawdown is slightly
deeper. One lot a pick, after 0.5% slippage and charges (`ruletest/charges.py`), under the book stop.

### Learning half, 2025-01-10 → 2025-10-08 (184 days), T1

The unchanged book made +₹791 a day.

| Variant | Days fired | Better than holding | Change a day [90%] | Change per fired day | Against P1, per fired day [90%] | Deepest drawdown | Losing days |
|---|---|---|---|---|---|---|---|
| 60% / no gate | 65 | 24 | −₹79 [−234, +82] | −₹225 | +₹137 [−290, +630] | ₹34,469 → ₹42,242 | 84 → 81 |
| 60% / ₹500 | 48 | 16 | −₹90 [−232, +60] | −₹345 | +₹734 [+213, +1,324] | ₹34,469 → ₹38,338 | 84 → 82 |
| 60% / ₹2000 | 21 | 4 | −₹81 [−190, +40] | −₹710 | +₹152 [−318, +615] | ₹34,469 → ₹33,334 | 84 → 83 |
| 75% / no gate | 48 | 20 | +₹40 [−92, +178] | +₹152 | +₹440 [−93, +989] | ₹34,469 → ₹40,092 | 84 → 78 |
| 75% / ₹500 | 33 | 12 | +₹7 [−101, +127] | +₹40 | +₹1,038 [+367, +1,682] | ₹34,469 → ₹39,286 | 84 → 82 |
| 75% / ₹2000 | 12 | 2 | −₹26 [−117, +75] | −₹391 | +₹249 [−150, +630] | ₹34,469 → ₹35,086 | 84 → 83 |

Only 75% / no gate and 75% / ₹500 were above zero with 20 or more fired days and ahead of P1; the first was higher
and went forward. The ₹2,000 gate loses at both thresholds and fires on 12 to 21 days.

### Test half, 2025-10-09 → 2026-12-24 (290 days), 75% / no gate, read once

The unchanged T1 book made +₹995 a day.

| Variant | Days fired | Better than holding | Change a day [90%] | Change per fired day | Against P1, per fired day [90%] | Deepest drawdown | Losing days |
|---|---|---|---|---|---|---|---|
| **T1 (decides)** | 32 | 13 | +₹4 [−45, +58] | +₹35 | +₹350 [−32, +760] | ₹41,060 → ₹43,237 | 110 → 109 |
| Core (shown) | 20 | 12 | +₹92 [+29, +162] | +₹1,338 | +₹486 [−182, +1,206] | ₹70,059 → ₹62,559 | 126 → 121 |

- **Return mark: fails.** Both intervals include zero.
- **Protection mark: fails.** The drawdown had to be at least 15% shallower; it is 5% deeper. The
  worst 5% of days are unchanged (−₹9,862): the rule does nothing for the days that hurt.
- **Random time (P2).** Closing the same Widesl at a random check on the fired days changes the day by −₹89;
  the rule's average beats 87% of 1,000 random draws.
- **Core** is up +₹92 [+29, +162] a day on 20 fired days, but does not clear P1 and its drawdown is 11%
  shallower, short of 15%. It fails the same marks, and it was registered as not deciding.
- At 1% slippage T1 reads +₹10 [−40, +64]: the verdict does not depend on the fill assumption.
- Median firing time 10:47 (learning 10:45). 14 later Widesl were skipped on the test half.

### By days to expiry: change per fired day (days fired), 75% / no gate, T1

| Index and DTE | Learning | Test |
|---|---|---|
| NIFTY 0 | −₹457 (9) | none |
| NIFTY 1 | +₹545 (12) | −₹569 (10) |
| NIFTY 2 | −₹63 (3) | −₹590 (6) |
| NIFTY 3 | none | +₹1,250 (2) |
| NIFTY 4 | +₹226 (7) | +₹1,186 (3) |
| SENSEX 0 | −₹1,416 (5) | none |
| SENSEX 1 | +₹1,678 (8) | +₹756 (9) |
| SENSEX 2 | −₹1,124 (1) | −₹1,265 (2) |
| SENSEX 3 | +₹413 (1) | none |
| SENSEX 4 | −₹1,089 (2) | none |

Every cell is under 20 fired days, so none can be read on its own. **NIFTY 1 DTE, the case that prompted the idea,
changed sign**: up on 12 learning days, down on 10 test days.

The rule did nothing on many days because expected decay was under 5% of the start price: NIFTY 47 and SENSEX 54
of 184 learning days, 77 and 80 of 290 test days.

### Checks and caveats

- **Look-ahead:** `check.py` copies each day's option, index and VIX bars only up to the firing minute (and up to
  11:55), then runs the same loaders, straddle and engine on them. Learning: 184 days, 321 cuts, all 439 triggers of
  both books and six variants found again. Test, 75% / no gate: 290 days, 332 cuts, all 52 found again. No straddle
  value, pick P&L or trigger differs. A one-minute leak planted in the straddle, and one in the P&L, were both caught.
- Learning: 939 of 939 pick-days equal the stored gross. Test: 25 of 1,554 differ, by at most ₹78, all on six days
  (2026-11-06, 11-18, 11-25, 11-30, 12-02, 12-11). The first two were scored on Angel One bars and later repaired
  from Fyers (BL-238); the same cause is likely for the other four, not checked. Both sides use the same bars.
- 32 fired days on test is a small sample. It shows no clear gain; a small one, or a small loss, stays possible.
- A profit gate looks good at the moment it acts (the ₹2,000 gate booked about ₹2,600 a close on learning) and still
  lost money against holding.

## Risks

- Few events per DTE. The table is a ceiling; days that actually fire will be fewer, and most DTE cells will not
  support a conclusion on their own.
- A ₹2,000 gate may almost never be met by one lot before noon; that arm may fail the 20-day minimum.

## Open questions

Put to the owner on 2026-12-28, all answered (2026-12-29).

1. Thresholds: 60%, 75% or both. **Both.**
2. Starting price: 09:15, 09:17 or the entry minute. **09:17.**
3. ATM strike: rolls with spot or fixed from the start. **Rolls.**
4. The "close": 15:28 or 15:29. **15:28.**
5. Expected decay zero, negative or tiny, or a holiday week. **Do nothing that day; match on DTE, within 21 days, 5% floor.**
6. DTE: all or only 1. **All, reported by DTE.**
7. Index: NIFTY only or SENSEX too. **Both, each on its own straddle.**
8. Book: T1, Core or both. **T1 decides, Core reported.**
9. After the close: re-entry and later entries. **No re-entry, and no new Widesl after it** (the recommendation was to let later picks enter).
10. Profit condition: whose profit, and which levels. **That Widesl's own, per lot; none, ₹500, ₹2,000** (₹1,000 was offered and left out).

## Log

- 2026-12-28 — created from the owner's idea, with the profit condition added the same day. Phase 0 drafted;
  no comparison run and no result read. Only counts of eligible picks per DTE were taken for the design.
- 2026-12-29 — the owner answered all ten questions (above); two differ from the draft: a Widesl not yet entered
  is skipped after the close, and the ₹1,000 gate is dropped (K = 6, not 8). P1's matching rule written out.
  Phase 0 frozen and committed before any script or run. No `TODO.md` row: the item opens and closes on one branch.
- 2026-12-29 — learning half run once. Checks first: 939 of 939 pick-days equal the stored gross, a cut pick
  equals the engine's MTM on 10,645 checks, 229 triggers found again from the bars up to their minute, one day
  worked by hand. (The 229-trigger check proved nothing: corrected below.) By the registered selection **75% / no gate** goes to the test half (fired 48 of 184 days,
  +₹40 a day [−92, +178], +₹440 against P1 [−93, +989]). The test half was not simulated before this commit.
- 2026-12-29 — test half read once for 75% / no gate: **fails both marks, killed**. Nothing live was changed.
- 2026-12-29 — correction from the review of PR 499: the look-ahead check reported on the learning half could not
  fail (it blanked values the trigger never reads), so Phase 0's check had not been done when the results were read.
  Rewritten to rebuild everything from bars that stop at the firing minute and run on both halves: no difference, so
  no result changes. No comparison was re-run.
