# BL-250 — Fixed base as a list in Settings › Automation

| | |
|---|---|
| **Priority** | P2 — real-money automation change; the base is the benchmark Adaptive is measured against |
| **Status** | Planned — analysed 2026-12-02; waits for the owner's answers below before any code |
| **Type** | feature |
| **Area** | options / scheduler / dashboard |
| **Created** | 2026-12-02 |
| **Depends on** | BL-140 (Settings › Automation), BL-211 (day-type list rules), BL-183 (Dir ×2) |
| **TODO.md row** | 3.10.81 |

## Context

Settings › Automation gives each AlgoTest / Quantiply account row one list: None, Adaptive
Classic (`core`) or Adaptive Tuned (`t1`) (`rotation/automation_settings.py`, `LISTS`). The
owner's fixed base (`rotation/base.py`: 2 × `N_wide_0917` + 1 × `N_dir_atm_0924`, every day, no
ranking) is only a benchmark today. The owner wants an account to be able to trade it.

## Goal

Owner's answers (2026-12-02): the base is selectable on **AlgoTest and Quantiply** rows; the
existing **Dir ×2 and add-on options** and day-type rules apply to it; it can trade **in addition**
to a row's list. The list choice becomes a **dropdown** (owner, 2026-12-02; the list picker only, no combined total view) instead of the None / Classic / Tuned segmented control.

## Out of scope

Changing the base's registered strategy (its YAML hash is pinned). Any new ranking.

## Plan

### Phase 1 — Settings model and page
- **Tasks:** list choice as a dropdown; "Fixed base" as an option; an "also trade base" per row;
  settings version bump; validation; day-type rules may name it.
- **Done when:** settings save, round-trip and the "What trades" preview shows the base.

### Phase 2 — Exports and uploads
- **Tasks:** AlgoTest `.algtst` and Quantiply `POST /algos` exports of the base's three
  strategies (Widesl at 2 lots or two copies; Dir with Dir ×2 and MTM SL rules); uploader,
  morning activation, 09:25 check, live capture and the margin block read the same export.
- **Done when:** a dry-run evening export lists the base for a row that picks it.

### Phase 3 — Safety and first live day
- **Tasks:** margin check for list + base together; book stop; first day at 1 lot, watched.
- **Done when:** one full day traded and reconciled against the contract notes.

## Risks

Real money on both platforms; a row with list + base doubles margin and the book stop must cover
both. Dir ×2 on the base changes the benchmark if it is the benchmark's own results that are
re-used. Quantiply needs a captured form for the base's strategies (`legwise/quantiply.py`
refuses unknown settings by name).

## Analysis (2026-12-02, read from the code; nothing built)

A "list" is a *book* (`core`, `t1`) that runs through the whole chain by name. Adding `base` as a
third book touches:
- **Settings:** `automation_settings.py` (`LISTS`, `read`, `upload_books`, `book_capital`),
  `apps/scheduler/src/automation.ts` (validation, `defaultMtmSl`: T1 9,000 / Core 8,000, none for
  base), `packages/broker-login/src/automation-settings.ts` (`Book`, `uploadBooks`), the dashboard
  `AutomationSettingsCard.tsx` and `AutomationRulesSection.tsx` (a day-type rule may name a list).
- **Export:** `algtst_export.py` (`BOOKS`, `DayPicks`: picks come from a journal entry or the
  evening list, the base has neither; its two strategies live in `strategies/rotation_base/` and
  `N_wide_0917`), `quantiply_export.py`, `live_lots.py` (`dir_pick` finds the Dir by name for ×2).
- **Jobs that read a book by name:** `strategy-upload`/`strategy-deploy.ts` (`latest-<book>.json`),
  `quantiply-plan.ts`/`quantiply-deploy.ts`, `broker-stop.ts` (the clientwise MTM SL), `trade-monitor.ts`
  (09:25 holdings check, `BOOK_NAME`), `live-capture-plan.ts` (what counts as the tool's strategies),
  `margin_lines.py` / the margin plan, the 16:00 message lines and the Rotation page's cards.
- The 09:17 / 09:24 entries and the 08:11 activation work unchanged: the base is a fixed list.

Nothing can be tested against AlgoTest or Quantiply offline (logins, real orders), so Phase 2
needs a watched first day.

## Open questions

- ~~"Total as a dropdown"~~ Answered 2026-12-02: the list picker only is a dropdown; no combined
  total view.
- Base at what multiplier on each row, and does the 08:10 Quantiply book stop include it?
- Does the base's own paper record (`rotation/base/`) stay the unmodified benchmark?
- What MTM SL / book stop does a base row carry (T1 is ₹9,000 a book, Core ₹8,000, per lot)?
- "Base plus Dir ×2": the base's Dir is already 1 lot beside 2 Widesl. Does ×2 mean the Dir at
  2 lots on a non-expiry day, as for a list, or the whole base doubled?
- "In addition": a row with a list **and** the base needs one more margin check. Is the 50:50
  margin rule's headroom to be shown for the sum?
- Which account first, and for how many days at 1 lot before anything larger?

## Log

- 2026-12-02 — created from the owner's request and answers; no code written.
- 2026-12-02 — owner: the dropdown is the list picker only; no total view.
- 2026-12-02 — started: analysed the code (above); stopped at the owner's questions because the owner was asleep and the stop, margin and ×2 rules decide real orders. Docs only; no code.
