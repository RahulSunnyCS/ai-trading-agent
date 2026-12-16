# Options: rotation ranking (DRB and lists A / B / C / REF)

**Status:** Tested · **Last updated:** 2026-12-01

## What it is

Each morning before 09:17, score every rotation variant (strategy family × index × start time) and
trade the top few. **DRB, the Daily Ranked Basket** ([BL-064][bl064]): a composite of percentile ranks
of (1) **own recent P&L** (⅔ last 5 days + ⅓ the 5 before), (2) **weekday fit**, (3) **days-to-expiry
fit** (weekdays to the nearest expiry since 2026-10-16, [BL-109][bl109]), (4) **VIX-band fit** (09:15 open), and since BL-074 (5) **family-band recent** (recent P&L pooled
over strategy type × start-time band). A *fit* is the variant's average P&L on past days that match
today, over several lookbacks (5 / 21 / 63, later 5 / 21 / 63 / 126 days). Core = top Widesl / Dir picks
with at least 2 Widesl; Buy is added only when a Buy variant is in the overall top 10.

## Live value (the forward journal, [BL-058][bl058] Phase 0b)

298 variants (248 + 50 Dir ITM1), DRB-6W3L2 shape: 3 strategies × 2 lots, at least 2 Widesl, the Buy
add-on as one 2-lot strategy. Picks recorded at 09:16 in a hash-chained journal from Mon 2026-10-12.

| List | Own recent | Weekday | DTE | VIX | Family-band | Lookbacks |
|---|---|---|---|---|---|---|
| A (Steady) | 5 | 34 | 33 | 23 | 5 | 5:30, 21:25, 63:25, 126:20 |
| B (Calendar) | 0 | 36 | 35 | 24 | 5 | same |
| C (Adaptive) | 15 | 30 | 30 | 20 | 5 | same |
| REF (Baseline) | 33 | 25 | 25 | 17 | 0 | 5:40, 21:30, 63:30 |

Primary yardstick: the **fixed base** (2 × NIFTY Widesl OTM1 09:17 + 1 × Dir ATM 09:24, 2 lots each).
A list beats it at the 60-day read-out if the 5-day block-bootstrap 90% interval of (list − base) in ₹
per lot-day is above zero and its drawdown per lot is no worse.

## Tested (gross unless stated; comparators: R = random picks of the same shape, E = equal weight)

| Item | Question | Verdict | Evidence |
|---|---|---|---|
| BL-054 | Weekly: top 5 by 2-week P&L, 33 NIFTY variants | **Killed**: 79th percentile of random; rank persistence +0.025 | [BL-054][bl054] |
| BL-057 | Daily four criteria, 66 variants (09:17–11:47) | **Inconclusive**: beats 98% of random, drawdown ₹1,058 worse than E | [BL-057][bl057] |
| BL-062 | Same rule, whole day, 248 variants | **Pass** (exploratory): ₹3,36,113, beats 100% of random; 31% of lots start 12:02+ and make 45% of core P&L | [BL-062][bl062] |
| BL-064 / 065 | 6 lots; 3 strategies × 2 lots | 6W2 / 6W3 pass; 6W3L2 inconclusive (E drawdown) | [BL-064][bl064], [BL-065][bl065] |
| BL-067 | 16-row weight map | Recent return carries the edge; nothing beats the baseline beyond noise | [BL-067][bl067] |
| BL-068 | Lag, reverse, label placebo | Recent is short-term momentum, stable in P1; weekday / DTE / VIX fits not shown real (1 of 20 label shuffles beats the true labels); PBO 0.42–0.49 | [BL-068][bl068] |
| BL-069 / 070 | New ingredients; no per-strategy stops | None beats the baseline; edge survives without stops, smaller margin | [BL-069][bl069], [BL-070][bl070] |
| BL-071 A | P2 (Jan–Aug 2025) | **Not confirmed**: baseline − no-recent −₹1,26,882; baseline below the random median | [BL-071][bl071] |
| BL-071 B | **Hold-out** P3, NIFTY 2022-04 → 2024-10, 618 days | Recent edge **fails** (−₹2,47,680, interval wholly negative); no-recent best each year; rows keeping the fits beat random P90 | [BL-071][bl071] |
| BL-072 / 073 / 074 | Blends, recency grid, family-band recent | Blend candidate killed by hold-out; recent 10% + 126-day lookback and own 0 / family 10 are above chance in all three periods | [BL-072][bl072], [BL-073][bl073], [BL-074][bl074] |
| BL-075 | 100-cell map × 3 periods; switches; shuffles | 19 of 100 cells above chance everywhere, none robust; no switch adopted (Buy off: 0 of 19 improve, 6 fall below chance); 3 of top 10 real, list A among them; no cell reaches 0.85 | [BL-075][bl075] |
| BL-180 | Evening prediction (previous VIX close) against the 09:16 pick (real open), list C | The open adds nothing: +₹1 a day, 90% interval −₹45 to +₹50; the picks differ on 12 of 431 days | [BL-180][bl180] |
| BL-080 | Wider closest-premium families; Dir ITM1 | Extra premiums harmful; Dir ITM1 useful → 298 universe; 58 of 100 cells above chance in all periods | [BL-080][bl080] |
| BL-100 | Pools restricted to the BL-099 families, on P3 | **Planned, not run** | [BL-100][bl100] |
| BL-106 | The lists over a first-year-selected candidate pool (New-536, registered; New-556 with NIFTY ITM sets, exploratory) vs the 298, test year 2025-10-09 → 2026-10-09, gross | **No list won** on New-536: every interval straddles zero (about ±₹200 a day). Adaptive ₹393 on Core-298 vs ₹292 on New-536 and ₹324 on New-556; New-556's drawdown was shallower (−8.6k vs −10.1k) in one path, descriptive only. The lists were fitted inside the test year, which favours Core-298 | [BL-106][bl106] |
| BL-109 | Days to expiry counted in weekdays (Sat and Sun skipped) instead of calendar days | Adopted as **no worse**, not better: over 238 days (2025-10-16 → 2026-10-15) Adaptive +₹406 → +₹430 per lot-day, newer minus older +₹25 [-₹6, +₹63]; Steady +₹395 → +₹406, +₹11 [-₹16, +₹46]; Adaptive drawdown 6% deeper (limit 20%); in-sample, lists fitted on calendar labels | [BL-109][bl109] |
| BL-129 | Order inside Adaptive's picks: Widesl rank 1 (higher composite) vs rank 2; rank 1 at two lots instead of both | **Not positive**: rank 1 earned less than rank 2 over 2025-01 → 2026-10 (Core-298 −₹183 [−339, −36], T1 −₹200 [−388, −1] per lot-day); rank 2 is usually the Widesl the minimum swapped in, so this says the forced-in Widesl earned at least as much as the one picked on merit. The doubled book is not better (intervals include zero) even after ~₹100/day saved brokerage | [BL-129][bl129] |
| BL-130 | Merge two same-index Widesl picks within 30 minutes into one two-lot entry at the earlier time | Core-298: no effect beyond the brokerage (intervals include zero). T1: the earlier entry earned more, merge +₹107 [+30, +186] (identical strategies) / +₹290 [+141, +437] (any Widesl, deeper drawdown) per one-lot day over two years; last year +90 / +217, the first inconclusive. Partly in T1's selection year | [BL-130][bl130] |
| BL-133 | A fourth lot on non-expiry days (3 on expiry days): Core's Dir at two lots or an added Dir; T1's top / lowest Widesl at two lots, an added Widesl, or (owner override) its Dir at two lots; against the same size spread evenly | Core Dir ×2 beat the even spread (after brokerage +₹149 [+14, +279] two years, +₹230 [+90, +379] last year) but the top 10 days carry 68 % of it; no T1 Widesl placement beat it (lowest Widesl ×2 −₹95 / −₹105, an added Widesl −₹129 / −₹194); T1's Dir ×2 (owner override) +₹98 [−20, +215] / +₹150 [+27, +270], two-thirds of it from 5 days. Amendment 2, under the book stop (₹8k / ₹9k + the extra lot's MTM SL) and the expiry rule: always the Dir ×2 (Core +₹149 [+20, +283] over the even spread, T1 +₹96 [−20, +218]; last year +₹224 / +₹127) is at least as good as the top-score pick ×2 (the Dir on ~3 days in 4; clearly worse than the Dir only in Core's last year, −₹103 [−195, −17]) and the top Widesl ×2; both accounts with the Dir doubled +₹577 [+323, +840] a day over 6 lots, drawdown −₹58.8k vs −₹56.9k; cutting the overlap does not help. Amendment 3: on a one-index expiry day 3 lots of the expiring index beat 4 lots of the other index (Core −₹1,174 [−2,051, −277] per expiry day, T1 −₹1,394 [−2,348, −463]; drawdown deeper). In-sample | [BL-133][bl133] |
| BL-134 | Two strategies a day: top Widesl ×2 + Dir (×2 normal days, ×1 expiry) vs three picks with the Dir doubled | T1 worse (−₹254 [−486, −30] / −₹330 [−621, −55] net per day); Core inconclusive (−₹152 [−392, +62] / +₹128 [−87, +337]); its −70k drawdown is one early stretch (2025-01 → 2025-05), outside which P is slightly ahead. The ~₹100/day brokerage saved does not pay for the dropped Widesl | [BL-134][bl134] |
| BL-204 | T1's fifth and sixth lot on normal days (Dir ×3 / ×4, a Widesl doubled, a Dir / Widesl / next-best pick added) and a fourth and fifth on one-index expiry days (Dir ×2, W1 ×2, a Dir / Widesl / other-index pick added), under the book stop (₹9k + each extra lot's MTM SL), against the live lots (Dir ×2 / 3 expiring) and the even spread | Normal days: the Dir takes every extra lot: Dir ×3 +₹405 [+3, +818] a day over the even spread (last year +₹608 [+175, +1,056]), Dir ×4 +₹617 [+18, +1,234] / +₹915 [+265, +1,589]; no Widesl placement or added strategy clears zero; the edge is 10 days (94 %) and the worst day grows −₹13.9k → −₹18.0k (×3) / −₹22.0k (×4). Expiry days: a fourth lot earns +₹770 a day but no placement beats the even spread; Dir ×2 and top Widesl ×2 equal (+₹18 [−502, +521]); adding a strategy clearly below it (−₹580 to −₹664); a fifth lot likewise (Dir ×2 + W1 ×2 = Dir ×3). In-sample | [BL-204][bl204] |
| BL-207 | The doubled Dir's second lot taken later on T1's normal days (the same Dir 30 / 60 min on, the best-ranked Dir at least 30 / 60 min later, the best other Dir at any slot as control; amendments: the best-ranked other Dir at a different slot, and at least 30 / 60 minutes away on either side) against Dir ×2 at the pick's minute, under the book stop | **No evidence**: every arm below Dir ×2, −₹259 to −₹593 a day over 219 days (last year −₹440 to −₹821), 38–43 % of days won; drawdown not smaller by the registered 20 % (rank+30 / +60 about 15 % shallower), worst day not reliably smaller; Dir ×2 at the pick's slot stays. In-sample | [BL-207][bl207] |
| BL-214 | Core Adaptive and Adaptive Tuned (T1) re-derived over 2021-11 → 2024-10-08, NIFTY variants only (322 run over 785 days in a separate store; 722 scored), against the fixed base and random baskets, before T1's settings were chosen | **Lead not reproduced**: T1 − base −₹114 [−222, −10] per lot-day after 0.5 % slippage (−₹68 [−176, +36] without), Core − base −₹115, T1 − Core +₹1 [−73, +73] (+₹109 [+34, +187] in 2024-10 → 2026-11 on the same NIFTY-only books); T1's deepest drawdown −₹66k (Jun–Sep 2024, 77 sessions, not recovered by 8 Oct), today's −₹29.5k is as deep or deeper on 5 % of days; all three books beat random baskets over the whole window. Registered reading: no evidence either way (range wholly below zero, a case the rule did not name). In-sample, NIFTY only | [BL-214][bl214] |
| BL-215 | Re-tuning T1's settings every period (T1's own selection method, BL-104 rule R1, on the year / half-year before, then trading the next), NIFTY only, 4 twelve-month and 9 six-month folds 2022-04 → 2026-11, against the first set frozen, Core NIFTY Adaptive and the fixed base | **No evidence either way**: re-tune − Core +₹4 [−41, +49] per lot-day after 0.5 % slippage (12-month, 2 of 4 folds won) and +₹32 [−23, +90] (6-month, 6 of 9); it lost 5 of 7 test periods before 2024-10 and won all 6 after; re-tune − base −₹79 [−173, +16] / −₹68 [−167, +27]; deepest drawdown −₹62k / −₹81k against Core's −₹50k; 0–29 % of settings survive a re-tune. Registered, out of sample for the selection (the test days were read before by BL-214) | [BL-215][bl215] |
| BL-216 | A sixth criterion: the last-5-day range band (calm / mid / wide by the trailing 250 sessions, each variant's own index) fitted like the VIX band, at 20 % (others × 0.8) and 10 %, list C replayed on T1 and Core 2025-01 → 2026-11 | **Killed**: R20 − base T1 −₹257 [−460, −43] a day (2 years), −₹296 (1 year); Core −₹150 [−353, +44] and a drawdown −₹48k against −₹39k; R10 worse too; picks changed on ~2 days in 3. Registered, in-sample (the period was read by range on 2026-11-07) | [BL-216][bl216] |
| BL-232 | Family-band weight 15 % (list C's 5 %) with three stop-loss families (Dir, Widesl ≤ 100 % stop, Widesl > 100 %) in place of type × start band, over the T1 pool; fit window 2025-01-10 → 2025-10-08, controls for the weight alone, the key alone and key × band | **Killed** on the fit window: −₹68 [−462, +377] per lot-day against list C (−₹58 [−454, +396] at 0.5 % slippage), drawdown 14 % deeper; the weight alone −₹332 [−632, −35]; confirmation window left unread | [BL-232][bl232] |
| BL-198 | T1 at double size: two copies of today's T1 (Dir ×4 on a non-expiry day) vs by type (the 2 Widesl ×2, the Dir ×2 and the next-best Dir ×2; expiry day both Dirs ×1), book stop ₹18k (+ 2 × the Dir's MTM SL on 8-lot days), 438 days | **Killed** by type: −₹640 a day [−1,006, −292] on 2025-11 → 2026-11, −₹410 [−714, −107] over all days, same drawdown; the next-best Dir earns less than the picked Dir's extra lots. Amendment 1: Dir ×3 + next Dir ×1 −₹268 [−441, −110], Dir ×3 + top Widesl ×3 −₹194 [−385, −2], both killed, no tail gain on the last year. A second copy's own orders cost ~₹360 a day, so double by multiplier. In-sample | [BL-198][bl198] |
| BL-243 | On the day before one index expires, at least 1 / 2 / 3 of the three picks from that index (a filter of list C), T1 and Core, 163 days 2025-01 → 2026-10, net after 0.5 % slippage | **At least 2 passes narrowly** (T1 +₹257 [+125, +382] per lot-day on 39 changed days; +₹123 [−34, +256] without the 3 best; Core +₹172 [−19, +355]); 3 no difference (+₹105 [−41, +256]); 1 too few changed days. Carried by NIFTY; SENSEX alone weak. Registered, in-sample, not live | [BL-243][bl243] |
| BL-154 | Adaptive's weekday / DTE / VIX fits shrunk toward the variant's own window mean by n/(n+10); plus opening-gap and previous-day-range bands (÷ ATR, terciles) at weight 10 from weekday; P1 decides, 20 label shuffles | **Killed**: on P1 shrinkage −₹24 per lot-day [−116, +75], 1 of 20 shuffles above it, drawdown 21% deeper; labels −₹20 [−91, +48]. Out of P1 shrinkage is wholly negative (P2 −₹172 [−321, −38], whole span −₹71 [−146, −1]); the more weight on the plain mean, the worse. Today's fits beat all 20 label shuffles on P2 and the whole span (17 of 20 on P1). Gross, 431 days 2025-01 → 2026-10 | [BL-154][bl154] |
| BL-090 | A cap in `select`: no two core picks above trailing 63-day Pearson 0.5 / 0.6 / 0.7, lists A / B / C / REF, on BL-075's P1 / P2 / P3 (248 variants, P3 NIFTY only); pass = drawdown 10% shallower with net at most 5% lower in 2 of 3 periods | **Killed** for all 12 cells (best: 1 period). Drawdown is often shallower but net falls; in P2 every cap loses 28%–105% of net. Before charges, lists in-sample | [BL-090][bl090] |
| BL-167 | ITM2 Dir added to the Adaptive universe (Core-298; Core-298 + T1), in-sample, 431 days | **No gain**: Core −₹57 a day (interval −235 to +118), T1 −₹74 (−258 to +108); Core drawdown 25% shallower, T1's 11% deeper; 75–78% of Core's ITM1 picks and 51–58% of its ATM picks are dropped (ITM2 enters in their place) | [BL-167][bl167] |
| BL-248 | ITM2 **Widesl** (50 variants) added to T1's pool, live expiry rule applied, after 0.5% slippage and brokerage, in-sample, 455 days | **No gain**: −₹121 a day (interval −216 to −31); drawdown 6% deeper; ITM2 took 8.5% of picks, mostly other Widesl's places | [BL-248][bl248] |
| BL-244 | Does the order predict: top 10 Widesl / 5 Dir against bottom, pool and same-index same-time peers; ranks 1–5; who fills the bottom (T1 and Core, 2025-01 → 2026-10; NIFTY 2021-11 → 2024-10-08) | **Top − bottom not shown** on T1 (Widesl +₹137 [−16, +288], Dir +₹98 [−81, +277] per lot-day net after 0.5 % slippage; positive in all 8 cells, passes only Core Widesl 2021-24); top − pool +₹191 / +₹175 clears zero on T1 2025-26 (+₹84 / +₹62 in 2021-24), top Widesl − peers +₹59 [−22, +134]; ranks 1–2 minus 4–5: passes for T1 Widesl 2025-26 (+₹189 [+11, +364], one half +₹4), not for Dir, and not for Widesl in 2021-24. In-sample | [BL-244][bl244] |
| BL-245 | A 15 / 30 minute start gap between picks of the same kind, either index (T1 primary and Core, 2025-01 → 2026-10; NIFTY 2021-11 → 2024-10-08) | **Killed**: T1 −₹175 [−333, −8] and −₹174 [−304, −46] per lot-day on changed days, worst drawdown 15 % / 25 % deeper; Core earns 18–22 % less with a drawdown 17 % / 15 % shallower; no better than swapping the same picks at random. In-sample | [BL-245][bl245] |
| BL-189 | `select`'s Widesl minimum: exactly two Widesl + one Dir every day (the best Dir forced in on three-Widesl days) vs at least two | **Keep as it is**: T1 2025-26 −₹55 [−97, −18] net per margin lot-day for the strict rule (68 of 434 days differ); NIFTY 2022-24 T1-N +₹4 [−19, +29], Core-N +₹66 [+36, +100] | [BL-189][bl189] |
| BL-190 | A pick finished by 12:15 (stopped, no entry left) replaced by the strongest later Widesl or Dir by the morning composite | **Killed**: T1 2025-26 Widesl −₹9 [−56, +38], Dir −₹10 [−55, +35] (95 %), drawdown deeper; NIFTY 2022-24 +₹9 / +₹7; no better than a random replacement | [BL-190][bl190] |
| BL-256 | Rank by only three results, a third each: the previous two sessions and last week's same weekday (raw ₹), same selection and expiry rule as Adaptive, Core-298 and T1 | **Killed** on both: three-day minus Adaptive Core −₹214 [−632, +208], T1 −₹853 [−1,324, −376] net per day (3 picks, 1 lot); drawdown about twice Adaptive's (−69k vs −36k Core, −43k vs −26k T1). Last year (2025-10-28 → 2026-10-27), largely Adaptive's weight-selection period, which favours it | [BL-256][bl256] |
| BL-257 | Two Wide SL a day by Adaptive's own ranking: the best entering 09:30–12:00 plus the best entering 13:00–15:30 (or 12:00–15:30), Core-298 and T1 | **Killed** (all four): per strategy-lot Core −₹231 [−357, −112] / −₹184 [−320, −53], T1 −₹248 [−388, −114] / −₹314 [−454, −177] a day vs Adaptive, net. Adaptive's Dir picks (35–39% of its money) and 09:17 Wide SL (12%) are what the rule drops; a window's best Wide SL taken every day earns far less than Adaptive's Wide SL from that window taken only when it ranks near the top Block (b), Adaptive's Directional kept and its Wide SL replaced by the best morning and best afternoon one (three-Wide-SL days: the next best from either window as the third): **killed** on all four, Core −₹333 [−624, −69] / −₹244 [−551, +31], T1 −₹356 [−724, −17] / −₹496 [−851, −169] net a day; descriptive only, Core was ahead on non-expiry days and behind on expiry days Block (c), (b) on non-expiry days and Adaptive on expiry days, tested on the earlier 2025-01-10 → 2025-10-27: **inconclusive** on Core, +₹119 [−156, +412] / +₹98 [−166, +377] a day, shallower drawdown (−33.6k vs −42.3k); +₹170–205 per non-expiry day, the same direction as the year it came from; T1 not (behind in the idea year) | [BL-257][bl257] |

## What we know

- With the weekday / days-to-expiry / VIX fits in it, the ranking beat random picks of the same shape
  on the 2022–24 hold-out (baseline beats 100%, P90 ₹8,65,554). That is the most solid result here.
- The fits' small samples are not noise to be smoothed away (BL-154): shrinking them toward each
  variant's own mean (k = 10) lowered Adaptive in every period, most out of the period its weights
  came from.
  Today's Adaptive beat all 20 label shuffles on Jan–Aug 2025 and on 2025-01 → 2026-10 (17 of 20 on
  P1), so the fits look more real out of period than BL-068's P1-only shuffle suggested.
- Own recent return is momentum that worked in 2025-12 → 2026-10 and **subtracted** in Jan–Aug 2025 and
  in 2022–24. Lists A, B and C keep it small (0–15%) for that reason; REF keeps the old 33%.
- The rule is fragile: few weight cells are above chance in every period, and which one is best is not
  knowable from one year (PBO near 0.5). Adding Dir ITM1 made it much less fragile (58% of cells).
- The book's shape (BL-189, BL-190): on three-Widesl days the third Widesl that outranks every Dir is worth keeping on T1 (+₹1,168 a lot against the best Dir's +₹119 over 68 days, 2025-26); forcing a Dir in helped only Core-N in 2022-24. Re-using a stopped pick's lot the same morning adds nothing and deepens the worst run. Registered, after charges.
- Lots beyond three (BL-133, BL-204, BL-207, in-sample): on normal days every extra lot goes on the Dir (×2, ×3, ×4 each earn
  their lot against an even spread, on a handful of days), entered with the first lot at the pick's minute: a second
  lot taken 30 / 60 minutes later, or a later-ranked Dir or a different-slot Dir, earns less (BL-207); on a one-index expiry day the expiring index's three picks
  are the book, an extra lot earns but no placement beats spreading it, and an added strategy is worst.
- The day before expiry (BL-243, in-sample): holding at least two of three picks on the index expiring tomorrow helped on T1, mostly on NIFTY's days; all three did not add to it. A lead to watch forward, not a rule.
- Before T1's settings were chosen (BL-214, NIFTY-only, 2021-11 → 2024-10-08, 722 sessions): T1 did not beat the fixed base (−₹114 [−222, −10] per lot-day after 0.5 % slippage) and did not beat Core (+₹1 [−73, +73]); its lead over Core appears only from 2024-10 (+₹109 [+34, +187]), the period it was tuned on. Its drawdowns of ₹15k+ were frequent (16 in the window, most recovered in 7–56 sessions, the worst ₹66k and still open after 77), and each of its three deepest began after a strong run (it beat 80–100 % of random baskets in the ten sessions before the high) and ran at 1–3 % of random baskets down to the trough, the pattern of the 2026 drawdown. SENSEX picks, in the live book, are not tested here (no usable SENSEX days before 2025).
- Re-running T1's sweep every year or half-year (BL-215, NIFTY only, 2022-04 → 2026-11, registered) did not reliably beat leaving Core Adaptive alone (+₹4 [−41, +49] and +₹32 [−23, +90] per lot-day after 0.5 % slippage): it lost before 2024-10 and won after, swapped most settings each time and drew down deeper. So T1 is not re-tuned on a schedule; a new set would run as a paper track beside it with a pass rule registered first. Over the same NIFTY span Core Adaptive was below the fixed base on the 6-month folds (−₹101 [−189, −18]).
- The day's range known at 09:17 (the mean of the last five sessions) does not help the ranking (BL-216): fitted like the VIX band it changed most days' picks and lowered T1 by ₹257 a day and Core by ₹150 a day over two years. The range that matters is the day's own, which is not known when the picks are made (BL-111 Log, 2026-11-07).
- A 15 % family weight hurts and the stop-loss family key adds nothing over type × start band (BL-232, T1 pool, fit
  window 2025-01-10 → 2025-10-08, 184 days, killed, confirmation window unread): the weight alone −₹332 [−632, −35] per
  lot-day, the key alone −₹34 [−372, +316], both −₹68 [−462, +377] with the drawdown 14 % deeper, key × start band
  +₹1 [−219, +227]; the start band carries what the three-family key loses. The 14 % is worked out from the item's two
  drawdown figures (24,403 / 21,340); the item's Result now states it too.
- The composite separates the top from the average strategy better than it separates ranks (BL-244): on T1 2025-26 the top 10 Widesl / 5 Dir made ₹262 / ₹290 a lot-day against pool averages of ₹72 / ₹114, but the bottom made ₹125 / ₹192, so a low rank is not a warning; much of the Widesl lead is its preference for 09:17–10:02 starts; ranks 1–5 are not a dependable preference order. No strategy owns the bottom of the ranking.
- Spacing picks of the same kind apart in start time does not help: a 15 or 30 minute gap earns less than today's book and the drawdown goes either way (BL-245; BL-069 B4's 90 minutes had no effect on the older universe).
- Charges: lists A / B / C / REF pay ₹80–81k each in P1 at ₹13 an order ([charges](charges.md)).
- In-sample comparison only, not BL-100's test: over 2025-10-09 → 2026-10-09 the full pool earned more
  per lot-day than both restricted pools for every list (A ₹383.6 full vs ₹309.1 / ₹268.6), gross
  (`research/bl100/replay_lastyear.csv`, committed).
- **Sizing up (BL-133, BL-134, BL-198):** more lots on what the ranking picks beats spreading them over
  more strategies. Doubling T1 by type (the next-best Dir at 2 lots beside the picked one) lost ₹640 a day
  against two copies of T1, and capping the Dir at 3 lots lost ₹194–268; dropping to two strategies (BL-134) also lost.

## Not yet tested

- The forward read-out after 60 trading days from 2026-10-12 (the only unseen test).
- BL-100 on P3.
- Whether a plain "morning starts" preference does as well as the ranking (a lead from BL-244's peers
  comparison), and whether T1's NIFTY ₹150 Widesl (`N_p150-t1s11`, SL 60 %), often among the day's worst, loses money in the book.
- An absolute 0–100 confidence beside the rank was tested and killed on one definition
  ([rotation confidence](rotation-confidence.md), BL-210); a rescaled version is untested.

## Related

- [Intraday state](intraday-state.md) (re-timing picks after 09:16), [portfolio stop](portfolio-stop.md),
  [rotation confidence](rotation-confidence.md) (an absolute figure beside the rank, killed),
  [Buy](../strategies/buy-breakout/README.md) (the add-on).
- Code: `src/option_backtesting/rotation/` (`score.py`, `lists.py`, `pick.py`), `research/bl057/rotate.py`.
  Picks and per-day outputs are git-ignored; regenerate with `rotate.py --basket …`.

[bl243]: ../../../backlog/BL-243-dt1-index-floor.md
[bl054]: ../../../backlog/BL-054-weekly-strategy-slot-rotation.md
[bl057]: ../../../backlog/BL-057-daily-four-criteria-rotation.md
[bl058]: ../../../backlog/BL-058-options-rotation-forward-journal-and-ui.md
[bl062]: ../../../backlog/BL-062-whole-day-rotation.md
[bl064]: ../../../backlog/BL-064-drb-daily-ranked-basket.md
[bl065]: ../../../backlog/BL-065-drb-two-lots-per-strategy.md
[bl067]: ../../../backlog/BL-067-drb-weight-map.md
[bl068]: ../../../backlog/BL-068-drb-recent-controls-and-label-placebo.md
[bl069]: ../../../backlog/BL-069-drb-new-ingredients.md
[bl070]: ../../../backlog/BL-070-drb-without-per-strategy-stops.md
[bl071]: ../../../backlog/BL-071-drb-out-of-period-and-2022-import.md
[bl072]: ../../../backlog/BL-072-drb-blend-long-fit-lookbacks.md
[bl073]: ../../../backlog/BL-073-drb-recency-weight-grid.md
[bl074]: ../../../backlog/BL-074-drb-family-by-type-and-start-band.md
[bl075]: ../../../backlog/BL-075-drb-final-map-and-structural-switches.md
[bl080]: ../../../backlog/BL-080-drb-wider-closest-premium-families.md
[bl109]: ../../../backlog/BL-109-rotation-weekday-dte.md
[bl100]: ../../../backlog/BL-100-restricted-rotation-lists-p3.md
[bl106]: ../../../backlog/BL-106-pool-picker-poc.md
[bl129]: ../../../backlog/BL-129-widesl-rank-one-doubled.md
[bl130]: ../../../backlog/BL-130-merge-close-widesl-picks.md
[bl133]: ../../../backlog/BL-133-fourth-lot-on-normal-days.md
[bl198]: ../../../backlog/BL-198-t1-double-size-two-ways.md
[bl134]: ../../../backlog/BL-134-two-strategy-book.md
[bl204]: ../../../backlog/BL-204-t1-lot-ladder.md
[bl207]: ../../../backlog/BL-207-dir-second-lot-later.md
[bl154]: ../../../backlog/BL-154-adaptive-fit-shrinkage.md
[bl180]: ../../../backlog/BL-180-evening-prediction-vs-0916-pick.md
[bl090]: ../../../backlog/BL-090-strategy-correlation-and-diverse-baskets.md
[bl167]: ../../../backlog/BL-167-itm2-in-adaptive-and-t1.md
[bl189]: ../../../backlog/BL-189-strict-two-widesl-one-dir.md
[bl244]: ../../../backlog/BL-244-does-rank-order-predict.md
[bl245]: ../../../backlog/BL-245-same-kind-start-gap.md
[bl190]: ../../../backlog/BL-190-replace-early-stopped-pick.md
[bl214]: ../../../backlog/BL-214-t1-five-year-out-of-sample.md
[bl215]: ../../../backlog/BL-215-annual-retune-walk-forward.md
[bl216]: ../../../backlog/BL-216-range-band-fit-poc.md
[bl232]: ../../../backlog/BL-232-family-band-by-stoploss.md
[bl248]: ../../../backlog/BL-248-itm2-widesl-in-t1-pool.md
[bl256]: ../../../backlog/BL-256-three-day-ranker-vs-adaptive.md
[bl257]: ../../../backlog/BL-257-two-widesl-morning-afternoon.md
