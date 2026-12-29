# BL-199 — Day by day from 2026-01-01: T1, Core, all-Widesl 09:17, all-Dir 09:24, and how fast T1 adapts

| | |
|---|---|
| **Priority** | P1 — the owner sees Widesl working while T1 loses, and asks how fast the ranking follows |
| **Status** | Done |
| **Type** | research (descriptive) |
| **Area** | options |
| **Created** | 2026-11-02 |
| **Depends on** | BL-058 (lists), BL-183 (Dir ×2), BL-122, BL-192, BL-198 (its replay) |
| **TODO.md row** | 3.10.59 |

## Context

Owner, 2026-11-02: a table from 1 January to the latest day with each day's result for T1, Adaptive Core,
"only Widesl at 09:17" (3 lots on an expiry day, 4 otherwise) and "only Directional at 09:24" (the same
lots); then, since on some stretches one kind works and T1 is slow to follow ("last couple of days
Widesl is working very well but we are making losses"), how fast T1 adapts.

## Phase 0 — Registration (2026-11-02, before any run): descriptive, no decision rule

- **Days:** every replay day from 2026-01-01 to the last stored day.
- **Columns, net after brokerage (₹20 + 18% GST per order, 2 orders a trade, per strategy) and 0.5%
  slippage (the results' slippage copies, as the evening message), no book stop:**
  - **T1:** the T1 journal's list C picks from 2026-10-19; before that, list C over Core-298 + T1-223
    reconstructed (`daylog.reconstruction`, `pick._rank`) with today's rules (BL-122 expiry filter,
    BL-192 SL150 cap). Lots by `live_lots.lots_for_day` (the Dir ×2 on a non-expiry day).
  - **Core:** the live journal's list C from 2026-10-12; before that list C over Core-298 reconstructed
    with the expiry filter. Same lots.
  - **Widesl 09:17:** NIFTY Widesl OTM1 09:17 (`N_wide_0917`), 3 lots on an expiry day (NIFTY or SENSEX
    DTE 0), 4 otherwise.
  - **Dir 09:24:** the fixed base's NIFTY Dir ATM 09:24 (`N_dir_atm_0924`), the same lots.
- **Adaptation measures (descriptive):** T1's Dir share of lots each day against the Dir − Widesl
  edge (per lot) of the two fixed columns: the correlation of the share with the edge's trailing mean
  over 1–10 days before, and with the same day's edge; the days from a change of sign in the 5-day edge
  until T1's 5-day Dir share follows; month totals; the last 10 days in detail.
- **Exploratory, labelled so:** "trade whichever fixed column led over the last k days" for k = 1, 2, 3,
  5, 10, every k reported (several looks; nothing is chosen from it).
- **Look-ahead check:** reconstructed picks rank on earlier days only; the trailing edges use days before
  the day; the same-day correlation is reported as such (it is not tradable).
- **Will not run:** any decision or live change from this item.

## Result (2026-11-02)

`research/bl199/daily.py`; output `research/bl199/out/` (git-ignored; `daily.csv` is the table, and the
`dash_*.json` files feed the owner's dashboard "T1 daily results, 2026"). 198 sessions, 2026-01-01 →
2026-11-02 (most of September's data gaps are missing days).

| | T1 | Adaptive Core | Widesl 09:17 only | Dir 09:24 only |
|---|---|---|---|---|
| Total | **+₹2,93,503** | +₹1,67,134 | +₹10,548 | −₹43,464 |
| Months best of the four | Feb, Mar, Apr, Jun | Jan, May (by ₹20) | Jul, Aug, Sep, Nov (1 day) | Oct |

- **The winning kind flips fast:** the better fixed strategy changes every 1.7 days on average (longest
  run 9); the 5-day leader changed 42 times in 198 days.
- **T1 follows slowly and weakly:** its Dir share has no link to the same day's winner (−0.01); its link
  to the trailing edge grows from 0.02 (1 day) to 0.22 (5 days) and 0.25 (10 days). After a change in the
  5-day leader its mix followed within 20 days 18 times of 42, after a median of 6 days. That is the
  ranking's design: recent P&L is ⅔ the last 5 days + ⅓ the 5 before, beside weekday / DTE / VIX fits.
- **Faster following would not have helped** (exploratory, every lookback reported): trading only the
  fixed strategy that led yesterday lost ₹1,153 a day; 3 days +₹451, 5 days −₹662, 10 days +₹641; T1
  +₹1,482.
- **The last 10 sessions:** T1's Dir picks +₹15,231 and Widesl picks −₹10,272; Widesl 09:17
  alone +₹14,878, Dir 09:24 alone +₹53,392. T1's Widesl were other slots and indices, so what lost was the
  slot choice, not the Widesl/Dir mix.

## Log

- 2026-11-02 — created and registered from the owner's request (descriptive), before any run.
- 2026-11-02 — run; result above; dashboard published for the owner. Done.
