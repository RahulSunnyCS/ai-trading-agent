# BL-260 — Exit at 15:29 instead of 15:28 on non-expiry days

| | |
|---|---|
| **Priority** | P2 — the owner asked (2026-11-16); one minute of the live books' exit |
| **Status** | Done — 15:29 passes on paper (not adopted); 15:39 killed (2026-11-16) |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-16 |
| **Depends on** | none |
| **TODO.md row** | — |

## Context

Every rotation strategy, Widesl and Dir alike, closes what is still open at 15:28. The owner asked
(2026-11-16) what changes if the exit is later on non-expiry days ("3:39"; the session ends at 15:30 and the
engine's last allowed time is 15:29, so 15:29 is the latest exit there is). No exit later than 15:28 has been
tested ([Widesl exit time](../research/options/strategies/widesl/exit-time.md),
[Directional exit time](../research/options/strategies/directional/exit-time.md)); earlier exits all lost.

## Goal

The difference in net P&L per pick-day between a 15:29 and a 15:28 exit for T1's and Core's Adaptive picks on
days neither NIFTY nor SENSEX expires, with a 90 % interval and a keep / kill verdict.

## Out of scope

Expiry days (left as they are), exits other than 15:29, other books, changing any live file.

## Plan

### Phase 0 — Pre-register
Committed before any run.

- **Hypothesis:** holding the last open legs one minute longer (15:29) changes net P&L per pick-day on
  non-expiry days by more than the noise; with short premium decaying into the close, a small gain is the
  expected sign.
- **Universe:** T1's and Core's Adaptive picks (list C) per day, from `research/common/adaptive_picks.py`
  (the journal from its first day — T1 2026-10-19, Core 2026-10-12 — and the 09:16 rule re-derived from the
  stored results before each day earlier, as BL-186 / BL-222 did), every stored day after the 63-day warm-up
  through 2026-11-13. Non-expiry day: `dte_n` and `dte_s` both non-zero in the stored day attributes.
- **Arms:** A the pick as it is (exit 15:28); B the same file with `exit_time` 15:29, nothing else changed.
  Both with 0.5 % slippage on every fill and ₹23.6 an order (the order count is the same in both arms).
  Control: arm A at 0 % slippage and no charges must equal the stored result to the rupee.
- **Look-ahead check:** the picks are made before the day from earlier results only; the change is to the
  exit minute alone. The 15:29 exit fills at the close of the 15:28–15:29 bar, the engine's rule for every
  exit (`legwise/engine.py`), so it reads no later bar than 15:29.
- **Measure:** per book, mean of (B − A) net per pick-day (all picks of the day summed, one lot each), with a
  5-day block bootstrap 90 % interval (2,000 draws, seed 20261116); the share of pick-days B − A is positive,
  zero and negative; the books' maximum drawdown under A and B; split by year and the forward days (from the
  book's journal start).
- **Keep / kill:** keep (a candidate for the live files, after checking AlgoTest and Quantiply accept a 15:29
  exit) only if T1's interval lower bound is above zero **and** the point difference exceeds ₹10 per pick-day
  (about one tick of slippage on a lot); otherwise killed — the minute is not worth the live change.
- **Hold-out:** none; every day was seen by earlier work. A pass is a reason to change one minute, read with
  the fill caveat below.
- **Caveats stated now:** the last minute's bars are thin and the engine fills at the bar's close with no
  spread; on the live platforms a 15:29 order may not fill before 15:30. The engine cannot show this cost, so
  a small gain could be eaten by it.
- **Will not run:** 15:29 on expiry days, other exit minutes, a per-family split chosen after the run (a
  Widesl / Dir split is reported only as description). Each needs `override: <reason>` in the Log.

### Phase 1 — Run and verdict
- **Tasks:** `research/bl230/run.py` (the two arms and the control), the verdict here, the two exit-time
  findings pages updated.
- **Done when:** Result written; INDEX moved to Done.

### Phase 0b — Pre-register, exits after 15:30 (2026-11-16, before any run)
Added after Phase 1, at the owner's request ("fill till 15:40 from when the CAS started, I think from Aug 1").
Phase 0's rule stands for 15:29; this block adds the later exits and is fixed before they run.

- **Why now:** from August 2026 the lake's NSE/BSE option bars run to 15:39 with real volume (NIFTY: about
  half the volume of 15:19–15:29 again in 15:30–15:39; before August no bar after 15:29). The index and VIX
  bars still end at 15:29. The engine's grid stops at 15:29 (`legwise/market.py` `N_MINUTES = 375`), so
  these minutes have never been read.
- **Days:** non-expiry days (as Phase 0) from 2026-08-03 through 2026-11-13 whose option file for the
  pick's index has bars after 15:29 (a day without them is left out and counted).
- **Arms:** A exit 15:28 (as stored); B 15:29; C 15:30; D 15:35; E **15:39 (primary, the owner's question)**.
  The same fill rule as every exit: the time T fills at the close of the bar ending at T, so 15:39 fills at
  the 15:38–15:39 bar's close. 0.5 % slippage, ₹23.6 an order.
- **How:** research only. The script loads the day on a 385-minute grid (09:15–15:39; the index and VIX
  padded with their 15:29 close, used only at entry) and lets a strategy name exit times to 15:39. The live
  engine is not changed. Control: arm A on the wide grid equals arm A on the normal grid to the rupee.
- **Measure:** per book (T1, Core), mean (arm − A) net per pick-day, all picks of the day summed, with the
  Phase 0 block bootstrap (5-day blocks, 2,000 draws, seed 20261116); days better / worse; drawdown.
- **Keep / kill (E, T1 only):** a candidate for a live trial only if E − A's 90 % lower bound is above zero and
  the point difference is above ₹10 a day. Otherwise killed. B, C and D are description, not tested.
- **Caveats stated now:** about 45 days, so the interval will be wide. The days overlap T1's forward journal
  (from 2026-10-19). Fills at 15:30–15:39 are bar closes with no spread, in a session whose rules this repo
  has not read. Whether AlgoTest and Quantiply allow an exit after 15:29 is unchecked.
- **Will not run:** expiry days, other exit minutes, days before August. Each needs `override: <reason>`.

## Result

**Passes the registered rule (2026-11-16): T1 +₹65 a day [+37, +98] at 15:29**, above zero and above ₹10.
That makes it a candidate for the live files once AlgoTest and Quantiply are confirmed to accept a 15:29 exit
and fill it before 15:30. It is **not adopted**: the change waits for the owner.

257 non-expiry days, 2025-01-10 → 2026-11-13, one lot per pick, 0.5 % slippage, ₹23.6 an order:

| Book | Pick-days | Net a day, 15:28 | Net a day, 15:29 | Difference [90 %] | Days better / same / worse | Max drawdown 15:28 → 15:29 |
|---|---|---|---|---|---|---|
| T1 | 808 | ₹319 | ₹384 | **+₹65 [+37, +98]** | 151 / 9 / 97 | −₹47,397 → −₹42,994 |
| Core | 815 | −₹158 | −₹118 | +₹40 [+8, +72] | 161 / 16 / 80 | −₹70,195 → −₹65,539 |

- **The same in both years for T1:** +₹66 a day in 2025, +₹63 in 2026. Core: +₹68 in 2025, +₹7 in 2026.
- **Per pick it is about ₹20** (T1 +₹20.5, Core +₹12.6). 668 of T1's 808 picks still had a leg open at 15:28.
  Most of a day's gain is the sum of small gains on the 2–3 picks.
- **The forward days disagree, on too few days to judge:** T1's 10 journal days −₹94 a day, Core's 13 −₹81.
- **By family (descriptive):** every Widesl family gains (T1: wide +₹19, p150 +₹47, p285 +₹21 a pick), ditm1
  +₹17; plain dir (−₹18) and the Buy add-on (−₹12) lose a little. These are small groups.
- **Control:** the unchanged files reproduce the stored results on every pick-day except six on 2026-11-06
  (NIFTY, ₹6–16 apart). Most likely the day's lake files were rewritten after the results were stored.

**Phase 0b, exits after 15:30 (2026-11-16): 15:39 killed.** T1 −₹68 a day [−251, +279] against 15:28 on the 37
non-expiry days from 2026-08-03 to 2026-11-13 with option bars to 15:39 (2026-10-30 NIFTY had none and is left
out). Control: arm A on the wide grid equals the normal grid on every pick-day.

| Exit | T1 net a day | T1 vs 15:28 [90 %] | Better / worse days | Core vs 15:28 [90 %] |
|---|---|---|---|---|
| 15:28 (now) | ₹785 | — | — | — |
| 15:29 | ₹876 | +₹91 [+1, +169] | 21 / 13 | +₹88 [+12, +172] |
| 15:30 | ₹945 | +₹160 [−15, +298] | 18 / 16 | +₹154 [+16, +301] |
| 15:35 | ₹780 | −₹5 [−198, +318] | 14 / 20 | −₹32 [−255, +285] |
| **15:39** | ₹717 | **−₹68 [−251, +279]** | 13 / 21 | −₹79 [−333, +273] |

- **The gain is in the first two minutes after 15:28 and gone by 15:35.** After 15:30 the daily swings grow
  (T1's worst day at 15:39 is −₹3,705 against 15:28) and the average turns negative.
- **15:30 is description only** (not the registered arm): the best point on both books, inside the noise for
  T1. A 15:30 exit fills at the 15:29–15:30 bar's close, the last minute of the normal session.
- **15:29 holds on these days too** (+₹91 for T1), in line with Phase 1's +₹65 over the whole record.
- 37 days is short and overlaps T1's forward journal. The late session's fills are bar closes with no spread.

**Read it with these caveats (both phases):**
- One minute is worth ₹20 a pick only if the engine's price at 15:29 is a real one. The engine fills at the
  close of the 15:28–15:29 bar, with no spread. The last minute's bars are the thinnest of the day, and the
  engine cannot see that cost. On NIFTY, ₹20 a pick is about 0.15 of a point a leg (65 units, two legs), so a
  fill that much worse than the bar's close erases it.
- On the platforms, an exit at 15:29 leaves one minute for the order to fill. A limit order still open at
  15:30 would leave a short option overnight. 15:28 leaves a minute of margin for that.
- Every day was seen by earlier work. There is no hold-out.

**What it leaves:** set one live T1 copy to 15:29 for a few weeks as a forward check, or leave 15:28. The live
capture (BL-141) compares a 15:29 fill against paper. Either way, check first that AlgoTest and Quantiply
accept 15:29.

## Log

- 2026-11-16 — created at the owner's question; Phase 0 committed before any run.
- 2026-11-16 — run (`research/bl230/run.py sim`, 116 s; `analyse`); Result written.
- 2026-11-16 — Phase 0b (exits 15:29–15:39 from August) committed before its run.
- 2026-11-16 — Phase 0b run (`research/bl230/late.py sim`, 30 s; `analyse`); 15:39 killed; Result written.
