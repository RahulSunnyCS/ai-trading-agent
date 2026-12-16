# BL-251 — Daily realised P&L leaves out positions still open

| | |
|---|---|
| **Priority** | P1 — the daily figures, the 16:00 "real month" line and the Trade book all read it |
| **Status** | In progress |
| **Type** | bug |
| **Area** | options (`realised/`) |
| **Created** | 2026-12-08 |
| **Depends on** | BL-168 |
| **TODO.md row** | — |

## Context

A contract note pays in the cash of every fill, so a short sold at 15:29 and held overnight showed
as profit on the day it was sold. On 7 Dec 2026 Shoonya's note read +₹20,228; its 8 closed trips
lost ₹3,285, and the rest was the premium of 130 × 25850 CE and 130 × 25850 PE sold at 15:29 into
the 8 Dec expiry. `ratios.daily` used the note's final net as the day's profit; `trips.py` already
paired fills flat-to-flat.

## Goal

A day's profit counts a position only once it is flat or its contract has expired. Over the whole
store the figures add up to the notes' total less the cash of what is still open.

## Out of scope

Marking open positions to market (an "unrealised" figure); the owner's Google Sheet; booking a
closed trip on its entry day instead of its closing day.

## Plan

### Phase 1 — Hold back the premium of open positions
- **Tasks:** `trips.carry` (premium sitting in positions open at each day's end, released on the
  day they close or expire); `ratios.daily` takes it off `net`, keeps `note_net` and `held_back`.
- **Deliverables:** tests in `test_realised.py`; the research-wide recompute of the last 10 days.
- **Done when:** 7 Dec reads ≈ −₹3.3k, and the sum of `net` over the store equals the sum of
  `note_net` less the cash of the still-open trips.

### Phase 2 — Show it
- **Tasks:** an "open positions" line on the Trade book day and the day's page; a check against
  a note whose settlement is printed as a fill.
- **Done when:** the page names the open positions and their premium.

## Risks

- A position expiring in the money is "settled at nothing" unless the note prints the settlement
  (`trips.py` docstring); the day it expires will not reconcile to the note if it does not.
- A partial close is not realised until the position is flat.
- Past days move: 32 of 417 days differ (e.g. 19–20 Feb and 9–12 Mar 2026), so history
  drawdowns and the 50 / 100-day averages change.

## Open questions

- Show an unrealised mark for open positions (lake price)?

## Log

- 2026-12-08 — created from the 7 Dec case; Phase 1 built.
