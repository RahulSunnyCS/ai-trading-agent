# Shared: one book on two brokers

**Status:** Tested · **Last updated:** 2026-11-03

## What it is

How a doubled T1 book is spread over two broker accounts on AlgoTest. **Mirrored**: each broker holds
every pick at 1 lot (6 deployments). **Clubbed**: one pick at 1 lot on both brokers, each of the other
two at 2 lots on one broker (4 deployments); with a Dir picked, the Dir is the shared one, so each
broker holds 1 Dir lot and 2 Widesl lots. Brokerage is charged per order, not per lot, and a pick's own
MTM SL scales with its lots on AlgoTest, so only the per-broker book stop can make the two behave
differently.

## Live value

Mirrored (2026-11-03: T1 on Angel One and Finvasia, 1 lot each). Clubbing is not built into the
deployer yet.

## Tested

| Item | Values tried | Data / period | Verdict | Evidence |
|---|---|---|---|---|
| [BL-201][bl201] | Mirrored vs clubbed, ₹9k stop per broker book (3 lots each), ₹20 + GST an order | T1 picks 2025-01-10 → 2026-11-02 (438 days), in-sample | Passed: clubbed +₹226 a day (90% interval +₹184 to +₹272), drawdown −₹47.8k vs −₹50.0k | `research/bl201/out/summary.json` (git-ignored; regenerate with `uv run python research/bl201/clubbed.py`) |

## What we know

- The gain is the brokerage: 6 → 4 deployments, ₹723 → ₹515 a day at one rate; with no stop the gross
  is identical. Finvasia's real rate (about ₹5 an order) makes it nearer ₹130 a day, plus ₹25 of
  AlgoTest fees.
- With a ₹9k stop on each broker, clubbed books stop one broker alone on 37 days of 438 (mirrored: never
  alone); those days added +₹7.6k in total, so the split stops did not cost.
- In-sample for T1's variants, shared by both arms.

## Not yet tested

- Other stop levels; putting the 2-lot picks on the cheaper broker; Dir ×2 days (8 lots).

## Related

- [Portfolio stop](portfolio-stop.md), [Charges](charges.md).

[bl201]: ../../../backlog/BL-201-clubbed-two-broker-deploy.md
