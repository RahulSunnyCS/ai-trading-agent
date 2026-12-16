# BL-201 — T1 on two brokers: clubbed lots vs mirrored copies, under a ₹9k stop per broker

| | |
|---|---|
| **Priority** | P2 — saves orders and AlgoTest fees on every T1 day if the per-broker stops do not cost more |
| **Status** | Done |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-03 |
| **Depends on** | BL-197 (AlgoTest broker sheet), BL-198 (T1 at double size) |
| **TODO.md row** | 3.10.60 |

## Context

From 2026-11-03 T1 runs on AlgoTest on two brokers (Angel One, Finvasia), each pick at 1 lot on each, so
6 deployments a day. Brokerage is charged per order, not per lot, and AlgoTest charges per algo
deployed. The owner (2026-11-03) proposed "clubbing": one pick at 1 lot on both brokers, each of the
other two at 2 lots on one broker only, so 4 deployments; and, with a Dir in the picks, the same Dir /
Widesl mix on each broker. The owner asked how this changes the MTM stop with a ₹9k stop per broker.

A strategy's own MTM SL scales with its lots on AlgoTest, so a pick's P&L is the same either way. What
can differ is each broker's account-wide stop (AlgoTest's per-broker SL/Tgt): mirrored books are
identical, so both stops fire together; clubbed books differ, so one can fire without the other.

## Goal

The daily net of clubbed vs mirrored T1 on two brokers, each broker stopped at ₹9k, after brokerage.

## Out of scope

Choosing which broker is Angel One and which Finvasia (their brokerage differs; one rate is used), the
Buy add-on, Dir ×2, margin, live fills. No change to any pick, job or setting.

## Plan

### Phase 0 — Pre-register (committed before any run)

- **Hypothesis:** clubbing saves brokerage without a worse daily net or a deeper drawdown than mirrored,
  under a ₹9k stop on each broker's book.
- **Universe:** T1's Adaptive picks (list C, Core-298 + the T1 track's variants) per session, as the
  09:16 ranking makes them from the stored results of earlier sessions only (`pick._rank` on the
  history before the day, BL-122's expiry filter and BL-192's SL150% cap applied, as in BL-198's
  script); one lot per pick, no Buy add-on, no Dir ×2. 2025-01-10 to the latest stored day.
- **Arms** (per day, two broker books, each pick's one-lot path from `rotation/portfolio.py`):
  - **M, mirrored:** each broker holds every pick at 1 lot. Total = the two books.
  - **C, clubbed:** P1 at 1 lot on both brokers; P2 at 2 lots on broker 1; P3 at 2 lots on broker 2.
    P1 is the picked Dir when there is one (so each broker holds 1 Dir lot and 2 Widesl lots), else
    the highest-composite pick; P2 and P3 are the rest in composite order.
  - Each broker's book: `portfolio.apply_book(members, 9000)` (3 lots a broker in both arms); also
    with no stop, for reference.
  - Brokerage: ₹20 × 1.18 per order, orders = 2 × the pick's stored `n_trades` per deployment
    (one per pick per broker, whatever its lots), as BL-198. AlgoTest's ₹12.50 per algo above 3
    reported beside it, not inside.
- **Look-ahead check:** picks from `pick._rank` on the history strictly before the day (asserted);
  paths are the day's own replay, as the evening store. The T1 track's variants were chosen on data
  through 2026-10 (BL-113), so every figure is in-sample for T1's universe; the arms share it, so the
  comparison C − M is not biased by it.
- **Pass / kill rule:** C is the better way to run T1 on two brokers if its net per day minus M's has a
  90% block-bootstrap interval (5-day blocks, 2,000 resamples, seed 20261103) whose lower end is above
  −₹50 a day, and its max drawdown (summed over both brokers) is no more than 10% deeper than M's.
  Otherwise it is not adopted for the stop's sake. Reported over the whole window and the last year
  (2025-11-03 on).
- **Hold-out:** none (a descriptive comparison of two ways to hold one set of picks; no parameter is
  chosen from it).
- **Will not run:** other stop levels, other P1 rules, other mixes.

### Phase 1 — Run and report

- **Tasks:** `research/bl201/clubbed.py`; summary and daily rows beside it.
- **Deliverables:** per arm and window: net per day, total, max drawdown, worst day, stop fires (both
  brokers / one only), brokerage saved; the interval of C − M.
- **Done when:** the rule above is answered and the findings page cites it.

## Result (2026-11-03)

Passed on the registered rule in both windows: **clubbing is the better way to run T1 on two brokers.**
438 sessions (2025-01-10 → 2026-11-02; 368 with a Dir, 185 expiry days), every day replayed, none
skipped. Net after brokerage at ₹20 + GST an order, both brokers together:

| Window | Arm | Net / day | Total | Max drawdown | Worst day | Days a stop fired |
|---|---|---|---|---|---|---|
| All | M mirrored | ₹3,304 | ₹14,47,235 | −₹50,027 | −₹24,272 | 17 (both brokers) |
| All | C clubbed | ₹3,530 | ₹15,46,248 | −₹47,835 | −₹21,457 | 11 both, 37 one broker only |
| Last year | M mirrored | ₹3,453 | ₹8,25,317 | −₹50,027 | −₹24,272 | 7 (both) |
| Last year | C clubbed | ₹3,683 | ₹8,80,191 | −₹46,405 | −₹21,457 | 5 both, 19 one only |

- **C − M: +₹226 a day** (90% interval +₹184 to +₹272) over the whole window, +₹230 (+₹169 to +₹294)
  over the last year; lower ends far above −₹50, drawdown shallower. Adopted on the rule.
- **Where it comes from:** brokerage, ₹723 → ₹515 a day (6 → 4 deployments). With no stop the two arms
  earn the same gross, and C − M is +₹207 a day, the brokerage alone.
- **The ₹9k stops:** clubbed books differ, so a broker's stop fired alone on 37 days (mirrored never:
  both or neither, 17 days). On the 37 days the stops behaved differently, clubbing made +₹7,649 in
  all (about +₹17 a day over the window): one broker stopping while the other runs did not cost.
- Not in the figure: AlgoTest's fee for 2 fewer algos (₹25 a day); Finvasia's real brokerage is about
  ₹5 an order, so the real saving is nearer ₹130 a day from brokerage plus ₹25 from AlgoTest.
- In-sample for T1's variants (shared by both arms). Files: `research/bl201/out/summary.json`,
  `daily.csv` (git-ignored; regenerate with `uv run python research/bl201/clubbed.py`).

## Risks

- Two brokers fill differently; one rate stands in for both. Finvasia's brokerage is about ₹5 an order.

## Log

- 2026-11-03 — created from the owner's idea and question; Phase 0 committed before the run.
- 2026-11-03 — run: passed (C − M +₹226 a day, interval +₹184 to +₹272; drawdown shallower). Done.
