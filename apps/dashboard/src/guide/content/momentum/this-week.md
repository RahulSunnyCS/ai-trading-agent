## What it is for

Friday's signal for every favourite, on one page: what each one buys and sells this week, the
steps of the day, your live-money rules, and anything that needs a person. The headline
favourite (the one sent to Telegram) comes first.

## Before you start

Nothing. The scheduled jobs do the work: 09:35 your orders (a Broad headline, from last Friday's
ranks), 14:40 preview (ETF favourites, and a Broad headline on live Fyers prices), 16:45 ETF final, 19:30 stock data and the stock-based final (Broad, Stock,
Custom Index), 21:00 journal check, 21:30 rules check, 22:15 next Friday's orders planned and saved.
Open this page to read the week, to run something by hand, or to classify a possible split.

## The page, top to bottom

| Part | What it shows |
|---|---|
| Friday timeline | Each scheduled step (the 14:40 ETF preview and 16:45 ETF final appear only while a favourite is an ETF favourite): done (with the time it ran), done late (the laptop was asleep), still to come with a countdown, due now, or missed. **Run by hand** opens a drawer with the manual run, the data status (and **Refresh stock data**) and the schedule. **Week before** / **Week after** step through the weeks the journal holds. |
| Needs attention | Only shown when something needs you: a [possible split](glossary:corporate-action) to classify, a dataset not ready when it should be, or a journal entry still missing after the 21:00 check. The same items also reach you from any screen as [alerts](guide:start/alerts). |
| Live-money rules | The last [rules check](guide:momentum/journal): weeks of paper tracking against the money gate, drawdown against your cut and exit lines, paper against the backtest, and the benchmark. **Check now** re-runs it here without sending anything. |
| Favourites | Every favourite with its [status](glossary:favourite-status). The [headline](glossary:headline) is a card at the top: this week's sleeve, how many names it holds, which sleeve trades next and, for a Paper or Invested one, its return and worst fall since your start. The Paper and Invested ones are a table under it, one row each, and the Watching ones sit behind **Show N watching favourites** (they show anyway while one of them is the favourite picked below): name, the sleeve that trades this week, **Return since** your start and its **Worst fall** (the deepest drop from a running peak), and how many of its names the headline holds too (**K of N**, with a bar). Those two figures are the favourite's lots put in the way yours were: lot 1 from the start Friday (`stage.paper_start` in the rules file, 23 Oct 2026), the next lot a Friday later, each as the sleeve that trades its Friday and each its sleeve's backtest started that Friday, after the backtest's costs. A new lot adds money, not return. They are model figures, not your fills, and are refreshed by the Friday 21:30 rules job (`mbt since-start refresh`), so they are as of the last Friday. A Watching favourite shows a dash: only Paper and Invested ones are measured. A dash also means there is nothing to count, never zero. The full backtest figures (CAGR and drawdown since 2017) are on [Saved runs](app:/momentum/saved). Click the card or a row to pick that favourite: Names at the edge below follows it. The page no longer lists a favourite's Sell / Buy / Hold table: it is the model portfolio's signal, which carries its own history and so differs from what your lots hold. What you place is in Your lots and Your orders. |
| Names at the edge | Folded to one line; click it to open. The weakest names held and the strongest not held, by rank: next rebalance's likely trades. For a group, in the sleeve that trades next. |
| Telegram message | Folded to one line: whether the headline's message was sent, when, and which run (*sent 16 Oct 20:01 · final*). Click it for the message word for word and **Re-send…**, which opens Run by hand, where a final run can be sent again after you confirm. |
| Your lots | Only when lots are recorded for the headline (followed lot by lot on Kite): one row per lot with the shares booked to it, their value, its last and next rebalance, which lot is due this Friday and what the last Friday orders said for it; under it, what Kite holds that no lot has booked yet. See below. |
| Your orders | The headline's trades in whole shares, against your paper portfolio (until money goes in) or your holdings read from Kite or Fyers. From the Friday evening before, the block shows the planned orders **tentatively** until the 09:35 run makes them. **Preview for…** shows another favourite's orders against the same holdings. See below. |

## Your orders

At **09:35** on Friday (on the last trading day before it when Friday is a holiday) a job reads
Kite, works out the headline's orders and sends them in **one Telegram**, the only routine Momentum
message of the week. If something is wrong it tries again every five minutes, and by **10:00** sends
what is wrong instead, with the plan saved the Friday before. The message also says what changed
since that plan, and names a live-money rule that is hit. The only other Momentum message is on
Friday evening, sent only when next week's orders could not be planned or a live-money rule needs
you. **Make orders now** makes the orders at any time. Nothing here places an order: you place them in your broker yourself.

- **Exact before the close.** A strategy with a one-week signal delay (the Phase 6 sleeves)
  decides this Friday's trades from last Friday's ranks, which are already stored. Which
  names are bought and sold is therefore exact; only the share counts and a few checks that read
  Friday's own prices (the price ceiling, circuit limits, cap trims) use the latest prices.
- **Buy it on Kite.** With the holdings from Kite, the orders block has **Open in Kite basket**: it
  opens Zerodha's own basket page in a new tab with these orders filled in (one per stock, sells
  first, delivery, **limit** orders priced within 0.5% of the plan's price, which Kite's basket page
  accepts where it takes no market protection), and **you** review and place them there, signed in
  to Kite. Nothing is sent from this app and it places no order. Edit a quantity or a price on
  Kite's page before you place it; an order whose limit the price has left stays open or unfilled. Place during market hours: these are
  regular orders, so outside them Kite refuses them (switch to an after-market order on its page). A
  tentative plan's counts follow the prices when it was made; the order day's plan is the one to place.
- **ETF above NAV.** An ETF whose price is over its limit above NAV (5% for Nasdaq 100 and Hang
  Seng, 2% for the Indian ones; the premium of the last NAV published before that Friday) is **not
  bought as a new buy** in these orders: a new lot spreads its equal weights over the other picks, a
  rebalancing lot leaves the name out, and one the lot already holds is never sold for its premium.
  The block and the Telegram say *Not bought, ETF above NAV* with the premium and its date. This is
  the same rule the ETF Rotation favourites follow.
- **Leftover cash (new lots).** A new lot first buys its picks in equal weights in whole shares. Cash
  that is left then goes to the picks that cost more than an equal slice, best rank first, **one
  share each** while the cash covers it; the first one it cannot cover ends this, so a lower-ranked
  name is never bought ahead of a better one. Those orders say *leftover cash* in the Telegram.
- **Planned a week ahead.** Because of that, the Friday 22:15 job plans the next Friday's orders as
  soon as the evening's data is in (lot by lot, against the last holdings snapshot) and saves them in
  the database; This week shows them here, marked **Tentative**, until the real orders exist. It
  makes no orders and changes no lot, so **Plan Friday's orders** can be pressed on any day of the
  week; the order day's run is the one to place.
- **Paper portfolio** (the default until money goes in): the model's portfolio at your paper
  capital (₹1,00,000, changeable in **Settings**). **Holdings from Kite** or **from Fyers**: what
  your account holds, read-only, on the order day or when you press **Sync**; any holding can be left out
  or counted as cash, and holdings can be pasted when the broker cannot be read.
- **Kite** (where the Momentum money is, from 19 Oct 2026) is read with its **free cash**, and
  the orders use all of it. **LIQUIDBEES** and every **sovereign gold bond** (symbols starting
  `SGB`) are options margin: they are always left out, marked *options margin*, and no rule
  changes that. Free cash is Kite's cash after margins, without the margin your pledged holdings
  give, so the orders never spend the options margin. Kite needs a login each day it is read: log in on [Broker logins](app:/brokerLogins)
  before 10:00 on Friday when the 08:02 morning login did not do it.
- **Lot by lot** (a strategy with a sleeve for every Friday, followed with your Kite money: you buy
  about ₹50,000 a week, one **lot** per sleeve, each rebalanced on its own calendar). Your orders
  then plans every lot on its own, and the table adds a *Lot* tag to each order. **Lot 1** is the
  sleeve that traded on your paper start Friday, **Lot 2** the next, and so on. On a Friday:
  - A lot that is **due** trades. A **new lot** (one that holds nothing yet) is funded with the
    weekly lot size (Settings, ₹50,000) or all your free Kite cash when that is more, and the page
    says how much to **add to Kite** before you buy. It buys the sleeve's **current picks in equal
    weights**, what the model would buy starting from cash this week (the row says *fresh picks,
    equal weights*), never the weights a model running for years has drifted to. A lot that
    **rebalances** trades what the strategy's backtest trades that week (the row says *what the
    strategy trades this week, split equally*), not the difference to the strategy's end
    weights: it **sells** every name it holds that the strategy's book no longer keeps (a name
    ranked inside the exit rank stays), **trims** a name past the position cap, and splits the
    proceeds plus its share of the free cash **equally** over the names the strategy buys or
    tops up that week (the top category's pick at its extra weight), in whole shares and with no
    minimum on a slice. A slice worth less than one share is skipped, and the cash left buys one
    share of those names in rank order. A name you already hold is topped up, never trimmed
    toward a drifted weight, so a lot that began off the model stays off it until the
    strategy's own exits sell what it holds. (Since 20 Nov 2026; set `MOMENTUM_LOT_RULE=target`
    in `.env` and restart the Momentum API for the older rule, an order to the strategy's running
    target weights.)
  - A lot that is **not due** trades nothing, even if what you hold differs from the model (a swap
    for a name blocked by the premium rule, whole shares). It sells only a name its sleeve marks
    SELL that week.
  - **One order per stock**: the orders table, the Kite basket and the Telegram message add the lots
    together, so a stock one lot sells and another buys is a single order for the difference (the
    row lists what each lot did). The totals and charges are those of the netted orders.
  - Shares you buy or sell in Kite between Fridays are booked first to the lots the last orders
    named, then to the lot whose orders were made last (the message lists what was booked, and
    marks anything not in the last orders). If Kite was not read that day, the message says so:
    log in and press Sync. A change no lot can take (a stock that lot does not hold) is shown as *Not in any lot*:
    book it with `mbt lots assign SYMBOL --lot N`. Stocks outside the strategy (such as a stock you
    hold for another reason) and LIQUIDBEES / gold bonds are never part of a lot.
  - `mbt lots show` lists every lot's shares; `mbt lots seed` records the first lot from your Kite
    holdings once, when you start.
- **What is traded.** A name the model drops is sold in full and a new name is bought, whatever
  the amount. Top-ups and trims smaller than the **minimum trade** (₹10,000 by default) are shown
  as SKIP with what they would have cost. Whole shares, rounded down; sells first. A name with a
  possible split still to classify is held, never traded.
- **Charges** are estimated with the backtest's rates: STT, stamp duty, exchange fees and the DP
  charge per sale. Neither Kite nor Fyers charges brokerage on delivery.
- **Preview for…** (the picker beside Settings) plans any other favourite against the same
  holdings and cash, as **one portfolio** (never lot by lot), and is marked *Preview · nothing
  saved*. On the paper portfolio (which is the headline's model) it plans from your paper capital in
  cash instead. It writes nothing: no orders are kept, no lot is booked, the headline's orders and
  the scheduled job are unchanged. It takes up to a minute when the ranking is not warm; picking another
  favourite meanwhile drops the one waiting, and **Try again** restarts one that failed. Choose
  *Headline: the orders made* to go back. Like the orders, it covers Broad favourites only for now.

## Your lots

Shown above Your orders when the headline is a strategy with a sleeve for every Friday that you
follow with your Kite money, one **lot** per sleeve (see *Lot by lot* above), once its first lot
is recorded (`mbt lots seed`). It reads the same ledger as `mbt lots show` and never changes it:
opening the page or pressing **Refresh** does not read Kite, ask for a price or book a share. Only
the Friday orders run and `mbt lots seed` / `mbt lots assign` write the ledger. It reads the ledger
again by itself when Your orders makes orders, syncs or changes its settings.

It is always about now and the coming Friday (on a Friday, that day), even when **Week before**
shows an earlier week: it then says so. The badge says when Kite was last read: green when read
today, amber when the snapshot is older (log in on Broker logins and press Sync).

| Column | What it shows |
|---|---|
| Lot | Lot 1 is the sleeve that traded on your paper start Friday, Lot 2 the next, and so on. Hover for the sleeve's saved name. |
| The Friday (*Fri 30 Oct*) | **Due** (with the date) for the lot that rebalances on that Friday, which is highlighted; **Not due** for the others; **Not started** for a lot whose first Friday has not come yet. *last orders were for it* marks the lot whose orders were made last: a change in Kite that the orders did not name is booked to it when it may hold the name. |
| Holds | The shares the ledger has booked to the lot. A new lot shows *nothing booked yet* until the Friday after you buy it: its Monday buys are booked by that Friday's orders run. |
| Value | Shares at the last stored daily close (the date, or the range when names' closes differ, is above the table), not a live price. A name with no close is left out of the value and counted as *unpriced* (on the lot and on the *In the lots* total), never as zero. |
| Last / Next rebalance | The lot's last Friday on its calendar since your paper start, and its next one. |
| Last orders | What the last orders made on a Friday said for the lot, as that day's Telegram did (orders made by hand earlier in the week plan the coming Friday and are not shown here): *New lot: buy* or *Rebalance* with the money it was given, *Sell only*, or *Not due*. |

**Kite minus the lots** lists every share Kite's last snapshot holds beyond what the lots have
booked, per stock, with its value and what the last orders told each lot to buy or sell in it.
After a Monday buy this is the new lot's shares, waiting for Friday. A stock the orders named that
Kite does not show yet is listed at **0**, *not traded in Kite yet* (a buy you skipped, or one still
to place). A difference from the orders
is marked (*1 more than the orders said*): the Friday run books it to the lot whose orders were
made last when that lot may hold the name, and anything it cannot place stays here as *Not in any
lot* until you run `mbt lots assign SYMBOL --lot N`. A stock you hold outside the strategy is
listed too and is never part of a lot; LIQUIDBEES and gold bonds never appear.

## Reading a group

A group's sleeves trade on their own weeks, so most Fridays only some of them rebalance. A week
when no sleeve rebalances says so.

A group that follows [all Fridays](glossary:all-fridays) has one sleeve per Friday, so exactly one
trades each week: its card in Favourites says which (*Friday 2 of 4 trades*), and Your lots shows which lot is due.

### Your first week

When your portfolio starts from nothing, set its first Friday once (`mbt paper-start set
2026-10-16`). On that Friday the page shows **First week**: nothing is held going into it, so every
name a strategy holds is a **Buy** and nothing is sold, and Your orders plans the same. From then on
a group's sleeves are numbered from that Friday: the one that trades on it is *Friday 1 of K*, the
next *Friday 2 of K*. The saved runs, the backtests and the journal are not changed; only what this
page shows and the orders it plans. `mbt paper-start clear` removes it.

## Classifying a possible split or bonus

A stock that halves overnight has usually split, not crashed. When the automatic check cannot
match the drop to a filing, it appears under **Needs attention** and as an [alert](guide:start/alerts)
(its **Review ›** button opens this drawer); **Classify…** opens a drawer:

| Classification | When to choose it | What else to enter |
|---|---|---|
| Split | The company split its shares. | The **new shares per old share** (2 for a 2-for-1 split). |
| Bonus | The company issued bonus shares. | The **new shares per old share** (2 for a 1:1 bonus). |
| Genuine price fall | The price really fell. | No factor. |

Give an **evidence URL or note** (the exchange announcement) and save.

> [!WARNING]
> Getting this wrong corrupts every backtest that includes the stock. If unsure, leave it and
> check the NSE announcement first.

## Common questions

**The ensemble shows "Not recorded yet" on a Friday afternoon.** Stock-based strategies get
their signal at 19:30, after the day's stock data is in.

**A step shows "did not run".** The laptop was off or asleep at that time; see
[Jobs](app:/jobs), or use **Run by hand**.

## What it does not tell you

Tax on what you sell, or whether a price has moved since the orders were made. For a favourite
that is not the headline, **Preview for…** under Your orders compares your holdings with its
target.
