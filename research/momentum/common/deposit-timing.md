# Momentum: when to add new money

**Status:** Tested · **Last updated:** 2026-12-30

## What it is

Money arrives every week. Put it in at once, or hold it until the strategy's own value gives a signal.
No engine setting: it is a rule for the owner's deposits.

## Live value

No rule. The live lots are funded by their own plan ([BL-142](../../../backlog/BL-142-momentum-kite-weekly-lots.md)).

## Tested

| Item | Values tried | Data / period | Verdict | Evidence |
|---|---|---|---|---|
| [BL-266](../../../backlog/BL-266-momentum-deposit-timing.md) | ₹10,000 a week added only at an all-time high; only after a positive 2 or 3 weeks; (report only) only 5%+ below the high | the headline's four Broad sleeves, 28 rolling 3-year plans, 2017-01 to 2026-12 | **Killed**, all three | Median final wealth against every week: -5.7% (high), -0.3% (2 weeks), -0.6% (3 weeks), -3.6% (dip). Worst fall at most 1 point shallower. [`bl266_result.json`](../../../packages/momentum-backtesting/search_spaces/bl266_result.json) |

## What we know

- Waiting for a high costs the most: the money goes in after the recovery, at a higher price. One wait
  lasted 108 weeks.
- The 2- and 3-week rules are nearly harmless and nearly useless: they delay a deposit by a few weeks.
- The headline's past return is in-sample, which makes waiting look costlier than it may be. On Nifty 50,
  waiting for a high still lost (-2.5%); buying only 5%+ below the high was about level (+0.3%, descriptive).

## Not yet tested

- Other look-backs or drawdown levels; taking money out on a signal.

## Related

- [Sizing and exposure overlays](sizing.md), [cadence](cadence.md).
