# BL-217 — Two simple books: Widesl ×3, and Widesl ×2 + Dir ITM1, on SENSEX at 0–1 DTE and NIFTY otherwise

| | |
|---|---|
| **Priority** | P2 — a rule-based alternative to the ranking, asked for by the owner; descriptive numbers first, nothing trades from it |
| **Status** | Done — descriptive: both books positive in both years; after 0.5 % slippage A +₹573k (drawdown −₹148k, 53.9 % wins), B +₹573k (drawdown −₹86k, 58.7 %); the SENSEX-on-0–1-DTE rule roughly doubled each book against NIFTY alone; see Log |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-11 |
| **Depends on** | BL-058 (the stored 298 results and the fixed base), BL-211 (day type), BL-181 (ITM1 Directional) |
| **TODO.md row** | — (descriptive run, nothing open after it) |

## Context

Owner, 2026-11-11: two strategies with a general index rule, "SENSEX for 1 and 0 DTE and NIFTY for all
other days":

1. **Book A** — 09:17 Widesl ×3.
2. **Book B** — 09:17 Widesl ×2 + 09:24 Dir ITM1 ×1.

Asked for the last two years' return, win rate and drawdown, plus a copyable text for WhatsApp. It is
the fixed base's shape (2 × Widesl + 1 × Dir), with the Dir moved from ATM to ITM1 and the index chosen
by day type instead of always NIFTY.

## Goal

For the last two years of stored days: total net, win rate, maximum drawdown (₹, with its dates), worst
day and longest losing run of each book, beside the fixed base and the same books on NIFTY alone.

## Out of scope

No parameter search, no other times, strikes or stops, no ranking. Nothing is uploaded or deployed.

## Plan

### Phase 0 — Pre-register
Written and committed before any run of the new numbers.
- **Hypothesis:** none to test. The owner's two books are described as specified. The one thing read
  across is whether moving to SENSEX on 0–1 DTE changed the picture against NIFTY alone.
- **Universe:** the strategy files the repo already holds, unchanged. Widesl: rotation variants
  `N_wide_0917` (NIFTY OTM1, SL 115 %, trail 15/10, MTM SL ₹2,500) and `S_wide_0917` (SENSEX OTM2, SL
  114 %). Dir ITM1: `nifty_dir_924_itm1_sl21_recost.yaml` (ITM1 CE + PE at 09:24, SL 21 %, re-cost ×1, MTM SL
  ₹3,000) with only the underlying changed to SENSEX for that index. Exit 15:28. "×N" = N one-lot copies
  of the strategy, so a book's day = N × the one-lot net. Lot size is today's on every day
  (`execution.lot_sizing: current`), as in every stored result.
- **Index rule:** SENSEX when SENSEX has 0 or 1 weekdays to expiry that day, NIFTY otherwise; the label
  is `dte_s` in the rotation `days.csv`, from the listed contracts (BL-109 weekday basis), a calendar
  fact known before the open.
- **Window:** the last two years of stored days, 2024-11-11 to the last stored day. Days with a missing
  leg for the index the rule picks are listed and left out, never zero-filled.
- **Look-ahead check:** the index choice reads only the day's expiry calendar; entries are at fixed times
  and every fill comes from bars at or after the entry; stored Widesl results are the nightly ones
  (unchanged since written). The Dir ITM1 is simulated by the same engine with the same lot sizing.
- **Costs:** two readings, both reported: as stored (net of the engine's brokerage) and after 0.5 %
  slippage on every fill (the project's convention since 2026-10-30; the 0.5 % reading is the headline).
- **Measures:** total net ₹; mean ₹ per day; win rate = share of traded days with net > 0; maximum
  drawdown = largest fall of the cumulative daily net from a previous high, in ₹, with the peak and
  trough days; worst day; longest run of losing days; the same for the last 12 months and the 12 before.
- **Comparators:** (a) the fixed base (2 × `N_wide_0917` + 1 × `N_dir_atm_0924`, NIFTY always); (b) each
  book on NIFTY alone, to show what the index rule adds.
- **Pass / kill rule:** none; this is a description, not a verdict. Nothing is adopted from it. Putting
  either book on real money would need its own item with a hold-out.
- **Hold-out:** none kept. The window is in-sample for the Widesl and Dir designs (chosen by the owner
  from earlier data), so the figures flatter them; the 12-month split shows only whether the two halves
  agree.
- **Will not run:** any variation of the rule (other DTE cut-offs, other Dir strikes or times) or a
  ranking against the 298; running one needs `override: <reason>` in the Log.

### Phase 1 — Run and report
- **Tasks:** `packages/option-backtesting/research/bl217/run.py` builds each book's daily series from the
  stored results and the simulated Dir ITM1, and prints the measures.
- **Deliverables:** the table in the Log and a plain-text version for the owner.
- **Done when:** both books and both comparators have all measures at 0 % and 0.5 % slippage.

## Risks

- Different lot sizes: one NIFTY lot and one SENSEX lot are different notionals, so a book that switches
  index changes its size with the day; the ₹ figures are per the lots as specified.
- Few 0–1 DTE days of SENSEX before the exchange's expiry-day changes: the DTE label follows the real
  expiry calendar, so the share of SENSEX days changes through the window.
- Dir ITM1 on SENSEX was never run before; its numbers rest on the same engine with the underlying swapped.

## Open questions

- Whether "×3" means three one-lot copies (assumed here) or one strategy at three lots; the figures are the
  same except for the per-strategy MTM stop, which scales per lot.

## Log

- 2026-11-11 — created from the owner's message; Phase 0 written before any run.
- 2026-11-11 — run (`research/bl217/run.py`, 484 days 2024-11-11 → 2026-11-09, 199 SENSEX and 285 NIFTY, none left out). Net ₹ for the book as specified (3 lots), after 0.5 % slippage / as stored:

  | Book | Total | Mean/day | Wins | Max drawdown | Last 12 m | Prior 12 m |
  |---|---|---|---|---|---|---|
  | A  Widesl ×3 | 572,987 / 690,717 | 1,184 | 53.9 % / 55.2 % | −148,135 (12 Feb → 6 May 2026) / −128,026 | 184,721 | 388,265 |
  | B  Widesl ×2 + Dir ITM1 | 573,068 / 770,309 | 1,184 | 58.7 % / 62.4 % | −85,548 (25 Feb → 7 May 2026) / −57,051 | 176,598 | 396,469 |
  | A on NIFTY alone | 340,886 / 491,792 | 704 | 52.9 % | −158,360 | 84,252 | 256,634 |
  | B on NIFTY alone | 315,362 / 525,437 | 652 | 54.8 % | −150,719 | 63,716 | 251,646 |
  | Fixed base (2 Widesl + Dir ATM, NIFTY) | 332,174 / 525,226 | 686 | 55.6 % | −139,138 | 61,643 | 270,531 |

  Worst day −16,803 (A) / −14,487 (B); longest losing run 6 / 7 days. Read: both halves agree in sign, the last 12 months earn less than the 12 before for every book, and the gap between each book and its NIFTY-only twin comes from the SENSEX days (one SENSEX lot is not the same size as a NIFTY lot). In-sample for the designs, no hold-out, nothing adopted. Closed as a description.
- 2026-11-11 — override: owner asked for Book B with the Dir at 09:47 instead of 09:24 ("Let's do book b with dir timing 9:47"), after seeing the first result. Amendment 1 (supersedes nothing; the 09:24 result stands): same rules, window, index rule, measures and comparators; the Dir ITM1 leg is the stored rotation variants `N_ditm1_0947` / `S_ditm1_0947` (ITM1 CE + PE, SL 21 %, re-cost ×1, MTM SL ₹3,000, same as the 09:24 file but entered 09:47), read with `--dir-time 0947`. One variation only, chosen by the owner, not searched; it is the second look at the same data, so it is in-sample like the first and the two Dir times must not be read as a pick of the better one.
- 2026-11-11 — Amendment 1 run (`run.py --dir-time 0947`, same 484 days, none left out). Book B with the Dir at 09:47, after 0.5 % slippage / as stored: total 527,158 / 681,932; mean/day 1,089; wins 56.6 % / 58.5 %; max drawdown −54,444 (11 Mar → 7 May 2026) / −44,614; worst day −12,538; longest losing run 7; last 12 m 199,115, prior 12 m 328,043. On NIFTY alone: 317,197, drawdown −104,768, wins 53.1 %. Against the 09:24 Dir (573,068; −85,548; 58.7 %): about ₹46k less return and win rate 2 points lower, with a drawdown about ₹31k shallower; the last 12 months earn more (199k against 177k) and the 12 before less (328k against 396k). Neither Dir time is picked: one look at the same data each, in-sample. Nothing adopted.
- 2026-11-11 — T1 beside the books, on T1's own days (2025-01-10 → 2026-11-09, 443 days; T1's candle history starts 2025-01-10; one lot per pick, from the Rotation candles at 0.5 % slippage, no book stop, no Dir ×2; before 2026-10-19 re-derived from settings fitted on that data). Net ₹ / wins / max drawdown / worst day: T1 582,263 / 63.7 % / −41,092 (26 Oct → 9 Nov 2026) / −14,123; A 510,599 / 54.9 % / −148,135 / −16,803; B (Dir 09:24) 519,399 / 59.6 % / −85,548 / −14,487; B (Dir 09:47) 485,446 / 58.0 % / −54,444 / −12,538; fixed base 267,375 / 55.5 % / −139,138 / −11,261. T1 since going live (19 Oct, 15 days): −28,676, 40 % wins; its deepest drawdown is that live stretch. Descriptive, in-sample; `run.py --series` now also dumps each book's daily series.
