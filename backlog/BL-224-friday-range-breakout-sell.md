# BL-224 — Friday range-breakout sell: sell the opposite ATM option when the index breaks its 09:30–10:00 range

| | |
|---|---|
| **Priority** | P2 — a use for the money left idle if Fridays are skipped (BL-220); a sell-side cousin of the Buy breakout |
| **Status** | Done — killed: variant B +₹221 a trade in 2025–26 (p 0.197), −₹220 on NIFTY 2022–24 (135 trades) |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-12 |
| **Depends on** | BL-220 (skip Friday), BL-152 (its `sellopp` trade type) |
| **TODO.md row** | 3.10.72 |

## Context

The owner, 2026-11-12: if Fridays are not traded (BL-220), the margin is idle; can a sell-only range
breakout use it? Take the index's 09:30–10:00 range; when it breaks, sell ATM, ₹2,000 stop, NIFTY and SENSEX,
non-expiry Fridays only. The Buy range breakout (`research/options/strategies/buy-breakout/`) buys on an
option-premium breakout and loses after charges. BL-152 (killed) tested 5-minute-candle breakouts of NIFTY
levels on all days: of its trade types only "sell the opposite side" had a positive average after charges
(best +₹156 a trade, t 1.65, not significant). This item is a different breakout (an opening range), on
Fridays only, judged against doing nothing, since the alternative is idle money.

## Goal

A yes / no on whether, on non-expiry Fridays, selling the opposite ATM option after the index closes beyond
its 09:30–10:00 range makes money after slippage and brokerage.

## Out of scope

Other range windows, other weekdays, buying, straddles, more than one trade a day. A pass ends in a proposal
to the owner, nothing deployed.

## Plan

### Phase 0 — Pre-register (owner's answers 2026-11-12; committed before any run)
- **Days:** Fridays that are not their index's expiry day (the nearest listed weekly expiry of that index is
  not that day) and that `data_quality` does not exclude. Learning: **2025-01-10 → 2026-11-12, NIFTY and
  SENSEX**. Confirmation (once): **NIFTY 2022-01-03 → 2024-10-08** (Thursday expiry; no SENSEX in the lake).
- **Range:** the index's 1-minute high and low over the bars 09:30 … 09:59 (minutes 15–44, 09:15 = 0).
- **Break:** from the 10:00 bar on, the first 1-minute **close** above the range high (up) or below the range
  low (down). Enter the next minute; no entry after 15:00; **one trade a day** (a later break the other way
  is ignored).
- **Trade:** sell **1 lot of the opposite ATM option** at the entry minute: break up → ATM PE, break down →
  ATM CE (ATM from that minute's index price, nearest weekly expiry), the legwise engine with `SIZING_DATE`,
  **0.5 % slippage**, brokerage ₹20 × 1.18 × 2 per trade. Exit **15:15**. Three exit variants, all with a
  **₹2,000 overall stop** (SENSEX too):
  - **A** — the ₹2,000 stop only.
  - **B** — plus a 30 % stop on the sold option.
  - **C** — plus a 30 % stop trailed 15 / 10 % (the Widesl's trail).
  Days before 2024-10 use BL-214's reference fallback for lot sizes (the sizing date's lot).
- **Comparator:** doing nothing on those Fridays (₹0): the money is otherwise idle. Reported beside it,
  not judged: the same sale at 10:00 on every Friday regardless of a break, to see what the break adds.
- **Look-ahead check:** the break at minute m reads only bars stamped ≤ m; the trade enters at m + 1; the
  expiry test reads the listed expiries, known before the open.
- **Read and pass rule:**
  - *Learning (exploratory):* per variant and index and pooled: trades, mean net, win rate, total, max
    drawdown, and a one-sided bootstrap p of mean ≤ 0 (2,000 resamples of Fridays, seed 20261112; a Friday
    where both indices trade counts as one resample unit with both trades). **The variant with the highest
    pooled mean net goes to the confirmation, if that mean is above 0; otherwise the idea is killed.**
  - *Confirmation (registered, once, that one variant):* NIFTY 2022–24 **passes** if its mean net per trade
    is above 0 with one-sided p ≤ 0.05. Otherwise **killed**.
- **Will not run:** other ranges, break rules, strikes, stops, exits, weekdays; a second variant on 2022–24.
  Running one needs `override: <reason>` in the Log.
- **Tests counted:** 3 variants read on the learning days (spent: BL-220 / BL-221 / BL-222 / BL-223 read
  them), 1 confirmation. NIFTY 2022–24 Fridays were read by BL-220 (by weekday) and BL-222 / BL-223 (spike
  triggers), never with this trade.

### Phase 1 — Learning read
- **Tasks:** `research/bl224/breakout.py learn`; the table here.
- **Done when:** the learning read is logged and the variant to confirm (or the kill) is recorded.

### Phase 2 — Confirmation (only if Phase 1 allows)
- **Tasks:** `research/bl224/breakout.py confirm <variant>`, once.
- **Done when:** pass or kill is logged and the research pages cite it.

## Results (2026-11-12)

₹ per trade, one lot, after 0.5 % slippage and brokerage; outputs `research/bl224/out_*_2026-11-12.txt`
(tracked), trade rows `out/*.csv` (git-ignored, regenerate with `breakout.py`). Every non-expiry Friday broke
its range by 15:00 (89 of 89 per index in 2025–26; 135 of 137 on NIFTY 2022–24).

| Read | Trades | Mean (± SE) | Total | Won | Max drawdown | One-sided p |
|---|---|---|---|---|---|---|
| Learning A, both indices | 177 | 205 ± 192 | 36,347 | 94 | 34,459 | 0.220 |
| **Learning B, both indices (chosen)** | 177 | **221 ± 189** | 39,059 | 93 | 32,575 | 0.197 |
| Learning B, NIFTY / SENSEX | 89 / 88 | 87 / 356 | 7,712 / 31,347 | 45 / 48 | 19,963 / 13,018 | 0.368 / 0.093 |
| Learning C, both indices | 177 | 142 ± 184 | 25,136 | 84 | 35,648 | 0.288 |
| **Confirmation B, NIFTY 2022–24** | 135 | **−220 ± 215** | **−29,707** | 53 | **77,810** | **0.853** |

**Verdict: killed.** The best learning variant (B) lost on the unseen NIFTY years. The learning read itself
was weak (p 0.197) and carried by SENSEX; NIFTY alone was about zero in 2025–26 too.

**A flawed comparison, set aside.** The "same side sold at 10:00" figures (+₹946 to +₹1,084 in learning,
+₹475 in confirmation) are look-ahead: the side comes from the break that happens later, so at 10:00 the
direction would not be known. They say only that the break's direction persists through the day; they are
not a strategy and are not read further. The clarification that defined it (Log) was a design error.

### Override read: the break on a 2- and a 5-minute close, variant B (descriptive, 2026-11-12)

Outputs `out_*_B_{2,5}min_2026-11-12.txt` (tracked). ₹ per trade, one lot, after 0.5 % slippage and brokerage.

| Break on | 2025–26 both (trades) | NIFTY / SENSEX | p | NIFTY 2022–24 (trades) | p |
|---|---|---|---|---|---|
| 1-minute close (registered) | +221 (177) | +87 / +356 | 0.197 | −220 (135) | 0.853 |
| 2-minute close | +240 (176) | +101 / +379 | 0.171 | −267 (135) | 0.894 |
| 5-minute close | +28 (177) | −145 / +202 | 0.460 | −173 (135) | 0.802 |

A slower candle does not change the picture: about zero to +₹240 a trade in 2025–26, carried by SENSEX, and a
loss of ₹170–270 a trade on NIFTY 2022–24. (The 10:00 look-ahead lines in the outputs are set aside, as above.)

### Override read: the pre-break filter, variant B (descriptive, 2026-11-12)

Trade the first 1-minute break only when at least X % of the N one-minute closes just before it are in the
breaking half of the range. Outputs `out_*_B_filters_2026-11-12.txt` (tracked). ₹ per trade, one lot, after
0.5 % slippage and brokerage; "days" = index-Fridays traded (of 178 in 2025–26, 137 on NIFTY 2022–24).

| Last N candles, ≥ X % | 2025–26 days | 2025–26 both | NIFTY / SENSEX | p (both) | NIFTY 2022–24 days | NIFTY 2022–24 | p |
|---|---|---|---|---|---|---|---|
| No filter (registered) | 177 | +221 | +87 / +356 | 0.197 | 135 | −220 | 0.853 |
| 20, 60 % | 145 (81 %) | +195 | +52 / +343 | 0.229 | 104 (76 %) | −167 | 0.747 |
| 20, 70 % | 128 (72 %) | +291 | +215 / +369 | 0.158 | 83 (61 %) | −344 | 0.898 |
| 20, 80 % | 98 (55 %) | +538 | +376 / +702 | 0.041 | 73 (53 %) | −282 | 0.848 |
| 30, 60 % | 121 (68 %) | +377 | +243 / +506 | 0.115 | 86 (63 %) | −446 | 0.959 |
| 30, 70 % | 89 (50 %) | +169 | −110 / +424 | 0.285 | 57 (42 %) | −299 | 0.829 |
| 30, 80 % | 63 (35 %) | +395 | +304 / +486 | 0.121 | 38 (28 %) | −47 | 0.565 |
| 40, 60 % | 92 (52 %) | +432 | +363 / +500 | 0.072 | 65 (47 %) | −393 | 0.910 |
| 40, 70 % | 63 (35 %) | +609 | +225 / +1,018 | 0.040 | 43 (31 %) | −487 | 0.926 |
| 40, 80 % | 43 (24 %) | +427 | +53 / +767 | 0.108 | 25 (18 %) | −384 | 0.821 |

The filter raises the 2025–26 average (most of it SENSEX), but on NIFTY 2022–24 every one of the nine
settings loses (−₹47 to −₹487 a trade). Comparing like with like, NIFTY alone: 2025–26 −₹110 to +₹376,
2022–24 all negative. Nine settings on seen days; the two below p 0.05 in 2025–26 (20 / 80 %, 40 / 70 %) both
lose on NIFTY 2022–24. No change to the kill.

## Risks

- A single sold ATM option is a directional position; a ₹2,000 stop on 1 lot of NIFTY (65) is about 30
  points of premium, so variant A may often stop out on noise.
- The 2022–24 vendor chains hold traded minutes only (BL-071's caveat): a missing strike at the entry
  minute means no trade, counted.

## Open questions

Answered 2026-11-12 (owner): sell the opposite side; the first 1-minute close beyond the range, any time
(entry by 15:00); exits A, B and a trailed C; learn on 2025–26, confirm once on NIFTY 2022–24.

## Log

- 2026-11-12 — created from the owner's idea; Phase 0 written from the owner's answers and committed before
  any run. (Numbered BL-224: BL-223 was taken by another session the same day.)
- 2026-11-12 — clarified before any run: the reported-beside comparison is, on each break Friday, the same
  side sold at 10:00 (minute 45) instead of at the break, same exits; a Friday with no break has no side
  and is not in it. A Friday whose ATM strike has no bar at the entry minute (no trade) is counted, not
  scored.
- 2026-11-12 — learning read once: A +₹205, B +₹221, C +₹142 a trade (all p ≥ 0.197); B chosen by the rule.
  Confirmation B run once on NIFTY 2022–24: −₹220 a trade, p 0.853: **killed**. The 10:00 comparison was found
  to be look-ahead (the side is the later break's) and is set aside.
- 2026-11-12 — override: owner 2026-11-12, the break judged on a 2-minute and a 5-minute candle close,
  variant B only, both periods, descriptive only, days already seen. Candles start at 09:15 (a k-minute
  candle closes at minute m when (m + 1) is a multiple of k); the range (09:30–09:59 1-minute highs and lows)
  is unchanged; the first k-minute close beyond it from the first candle wholly after 09:59 (2-minute: 10:01–10:02;
  5-minute: 10:00–10:04), entry the next
  minute, no entry after 15:00; everything else as Phase 0. Run once per period; no pass or fail; it does
  not reopen BL-224.
- 2026-11-12 — the override's 2- and 5-minute reads run once per period: 2-minute +₹240 / −₹267, 5-minute
  +₹28 / −₹173 (2025–26 / NIFTY 2022–24); no change to the kill.
- 2026-11-12 — override: owner 2026-11-12 ("take the previous 20 … 30 … 40 one-minute candles … if 60% or
  above of those candles close on the breaking half of that range … test with 60, 70 and 80%, and how many
  days it will trigger"), descriptive only, days already seen. Variant B, the registered 1-minute break; on
  that first break only, trade when at least X % of the N one-minute closes just before the breakout candle
  (minutes m − N … m − 1, each read before the break) are in the breaking half of the 09:30–09:59 range (at
  or above its midpoint for a break up, at or below it for a break down), N ∈ {20, 30, 40}, X ∈ {60, 70,
  80} %; otherwise no trade that day. 9 settings, both periods, read once; no pass or fail.
- 2026-11-12 — the override's pre-break filter read once per period: 2025–26 +₹169 to +₹609 a trade across
  the nine settings (SENSEX-led); NIFTY 2022–24 −₹47 to −₹487 for all nine. No change to the kill.
