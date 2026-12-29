A one-paragraph tour of every screen in the sidebar. Each heading links to the screen; each
"Guide" link opens its full page.

## The top bar

Every screen has the same top bar: a link to that screen's Guide page, the live system status,
and the **bell**, which lists anything that needs you (a stock to classify, data not ready, a
missing journal entry, a saved result that moved, a live-money rule) and pops up once a day.
[Guide](guide:start/alerts)

The sidebar has five sections that follow the day: **Today**, **Review**, **Momentum**, **Research**
and **Ops**. On a phone they are the buttons along the bottom.

## Today

### Overview

The landing screen, a morning board: today's rotation entry and the last session's paper and live
result, this week's Momentum trade and rules, the trade book so far, jobs that failed in the last
24 hours, the broker logins and the data's health. Each card links to the screen with the detail.
[Open](app:/overview) · [Guide](guide:operations/overview)

### Today's picks

[Today's picks](app:/optionslab/rotation) (the Options Lab's Today page) shows how the rotation lists
are doing on days nobody had seen, today's picks and the Live board. The evening run's status and its
**Run** button are at the top. [Guide](guide:optionslab/rotation)

## Review

- [Trade book](app:/tradebook) — your real profit and loss from the brokers' contract notes: the sheet's
  figures and ratios, every trade by source, money in and out, and the Zerodha notes behind Momentum.
  [Guide](guide:operations/trade-book)

## Momentum

The weekly work. The research behind it is in Research › Momentum Lab.

| Screen | What it is for |
|---|---|
| [This week](app:/momentum/week) | Friday's buy and sell list, your orders against what you hold, and whether the data is ready for it. [Guide](guide:momentum/this-week) |
| [Journal](app:/momentum/journal) | The permanent record of every weekly signal as it was produced. [Guide](guide:momentum/journal) |

## Research

Nothing here is needed to trade today.

### Options Lab

| Workspace | Screen | What it is for |
|---|---|---|
| Explore data | [Heatmap](app:/optionslab/heatmap) | What an ATM short straddle made at each entry time and stop loss. [Guide](guide:optionslab/heatmap) |
| Explore data | [Matrix](app:/optionslab/matrix) | Where the strategy variants make or lose money, by start time, date and condition. [Guide](guide:optionslab/rotation-matrix) |
| Explore data | [Correlation](app:/optionslab/correlation) | Which strategies lose on the same days. [Guide](guide:optionslab/correlation) |
| Build and test | [Strategies and baskets](app:/optionslab/strategies) | The rotation baskets and the saved strategies the evening run tests every trading day, each with its latest result and its day-by-day history; star your favourites. [Guide](guide:optionslab/strategies) |
| Build and test | [Builder](app:/optionslab/builder) | Build a strategy leg by leg, backtest it over a date range, save it. The advanced YAML engine writes strategies as text instead. [Guide](guide:optionslab/builder-form) |
| Archived | [Regimes](app:/optionslab/regimes) | Not in the sidebar any more; open it by its address. Labels each day Quiet, Chop, Trend up or Trend down, and tests whether those labels last. [Guide](guide:optionslab/regimes) |

### Momentum Lab

The other pages of the Momentum tab.

| Screen | What it is for |
|---|---|
| [Backtest](app:/momentum/backtest) | Choose a dataset (ETF Rotation or Broad Momentum), set the rules, run a ten-year backtest and read the result. [Guide](guide:momentum/backtest-settings) |
| [Scores](app:/momentum/scores) | Today's momentum score of every stock and sector. [Guide](guide:momentum/scores) |
| [Options overlay](app:/momentum/options) | The same picks held as bought stock options. [Guide](guide:momentum/options-overlay) |
| [Saved runs](app:/momentum/saved) | Every backtest you have run; mark favourites, choose which one Telegram follows. [Guide](guide:momentum/saved-runs) |

### Commodity Lab

Options on MCX gold, silver, crude oil and natural gas minis. Read-only research: no order is sent.

| Workspace | Screen | What it is for |
|---|---|---|
| Today | [Overview](app:/commoditylab/overview) | Each mini's next expiry, how fresh its data is, and each forward test's headline. [Guide](guide:commodity/overview) |
| Today | [Forward tests](app:/commoditylab/forward) | The paper tests of gold Dir (expiry week) and silver Dir (the week before), scored every night. [Guide](guide:commodity/forward-tests) |
| Research | [Sweep verdict](app:/commoditylab/sweep) | Which commodity strategies worked in the two-year sweep. [Guide](guide:commodity/sweep-verdict) |
| Explore data | [Contracts & data](app:/commoditylab/data) | The collected option bars and the expiry calendar. [Guide](guide:commodity/overview) |

### Replay

[Replay](app:/live) shows spot, VIX and two straddles minute by minute for a day already collected. It
is not a live feed; today's picks while the market is open are on the Live board of Today's picks.
[Guide](guide:operations/live)

## Ops

- [Jobs](app:/jobs) — every scheduled job, when it runs, how its last run went.
  [Guide](guide:operations/jobs)
- [Broker logins](app:/brokerLogins) — the daily Fyers market-data login, the Angel One connection check and the Kite login.
  [Guide](guide:operations/broker-logins)
- [Settings](app:/settings) — appearance, defaults, which tabs show, the daily automation, Telegram alerts.
  [Guide](guide:operations/settings)
- The Guide — these pages.

## Archived engine

Hidden by default ([Settings](app:/settings) › Navigation shows it): Trades, P&L, Personalities,
Regimes and Billing belong to the paused paper-trading engine, and
[Coverage](guide:operations/coverage) fetches candles for it. They need that engine's server and
are not covered in this Guide beyond Coverage.
