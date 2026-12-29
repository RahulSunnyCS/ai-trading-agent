# Rotation

The Rotation page shows how the **Adaptive** list is doing on days nobody had seen. Each morning
at 08:45 the forward journal records the strategies the list trades that day (last evening's list,
since 9 November 2026), before anything is known. Each evening the day is scored from the collected data. This page reads that journal; it
never changes a list, a weight or an entry.

## Adaptive and what it ranks

Adaptive ranks the **Core** pool: the 298 rotation strategies (Widesl OTM and closest-premium,
Dir ATM, Dir ITM1 and Buy at each start time, on NIFTY and SENSEX). The top of the page names both: "Adaptive · Core (298
variants)". It mixes five criteria; the numbers are the weights in percent. From Monday 19 October
2026, on a day when exactly one of NIFTY and SENSEX expires, Adaptive takes only that index's
strategies: the same ranking with the other index left out, and a Buy add-on kept only when it is
on the expiring index (the expiry rule; the 16:00 message says so in one line for the next session).
The 16:00 Telegram message is about **Tuned Adaptive** (the T1 track) only, since 16 December 2026: its day's result and the next session's strategies in full, with their settings. Adaptive Classic is still ranked, scored and traded by any account whose list is Adaptive; the message just no longer lists it. That list is what the next session
records and trades: since 9 November 2026 there is no 09:16 re-pick and no morning message, and the list is no
longer labelled tentative. From 9 November every card on this page reads a day's Adaptive picks as that
evening list, including 9 November itself, which was still picked at 09:16; the journal keeps what was recorded
beside it, and *Why this pick?* says the picks differ from the ranking rather than explain a list it did not pick. The friends' group gets the same message. Your 16:00 copy (never the group's) also says how the real trades did against paper, per platform and list, per lot: "AlgoTest ·
Shoonya T1  +₹910 vs +₹790 · slip +₹120 (+0.6%)" means live made ₹120 a lot more than paper, 0.6% of the
premium at entry ([slippage](glossary:slippage)). A copy deployed at another time than its entry minute is listed
as off-slot, and strategies you added by hand as [discretionary](glossary:discretionary-trade). A copy that did not trade, or whose legs were still open when read, is
named on its own line and left out, as is a copy of the tool's whose name the capture could not read (❓). "1x
assumed" means the platform no longer showed its multiplier (a day read late). "Live · not captured" means the 15:40 read did not happen; the next evening reads
that day, and `obt rotation live-compare --day` shows it (the 16:00 message is not sent again). When the accounts trading Tuned Adaptive have **Dir ×2 on non-expiry days** on, the next session adds its lots (`🔢 4 lots · Dir ×2`, or `3 lots · expiry day` / `no Dir picked`) and marks the doubled Dir `· 2 lots`, and the result adds an "As traded" line beside the 1-lot paper figure. The message's paper figures include 0.5% [slippage](glossary:slippage) on every entry and exit, so they sit nearer what live fills get; this page's figures do too while its Slippage switch is on (the default). After tomorrow's list comes **Paper profit**, one lot per strategy, each figure also as a share of the list's capital: the month so far (from November 2026), and the average a day over the last 10 and the last 30 market days, with the days won (a day still being scored is left out, never counted as zero). Then two lines on the drawdown now. Your copy (never the group's) ends with **Only for you**: live against paper, and one line per account saying whether tomorrow's lots fit its margin. The account's real profit from the contract notes is on the Trade book, not in the message.

| Name | Key | Own recent results | Weekday | Days to expiry | VIX | Family band |
|---|---|---|---|---|---|---|
| Adaptive | C | 15 | 30 | 30 | 20 | 5 |

The name is what this page shows; the **key** is what the journal, the stored results and the API
use, so it is what you will see in a saved link or an exported file. Where a screen records a
decision (the Daily log, a saved placement) the key is shown beside the name, as "Adaptive (C)", so
an entry can be matched to the journal.

> [!NOTE]
> The journal registered four lists before the first entry, and it still records all four every
> morning: Steady (A), Calendar (B), Adaptive (C) and Baseline (REF, the old live rotation). Since
> 16 October 2026 only Adaptive is followed, so the dashboard shows only Adaptive. Steady, Calendar
> and Baseline are still recorded in the journal and scored, but no longer shown. The fixed base is
> not a list and is still shown wherever it was.

The screen is one page, in the order you read it:

- **The run bar** — at the top: *Show* (which book the page leads with, below), the list followed
  (in the Adaptive Classic view), *Compare with*, the read-out's day count
  ("Day 10 of 60 · 12 Oct → 27 Oct") and the evening run. The evening run shows how the last run
  went (the scheduled 15:45 run, or one started here) and a *Run* button; *Evening run* opens the
  Fyers token state, the days collected, the Day field, *Collect data first*, *Send summary to
  Telegram* and the log. The scheduler runs it at 15:45 on trading days; this is for running it by
  hand.
- **Live board** — today's picks for both Adaptive books run through the backtest on Angel One's
  prices so far, refreshed every 5 minutes and on Refresh, a lot each or at your lots. See
  [Rotation: live board](guide:optionslab/rotation-live-board).
- **The books** — the data health line, the Books table (Adaptive Classic, Adaptive Tuned and the
  Fixed base, one row each) with the registered verdict under it, the cumulative chart, and the
  latest baskets of both Adaptive books. Before the first scored day it shows a short note instead
  of reserving a large empty chart area.
- **What happened** — the recorded or reconstructed day log, with what the live book made against
  paper on each recorded day. Below it, *Drawdowns and selection
  drift* opens the risk review for the list.
- **Day by day** — candles for Adaptive Tuned, Adaptive Classic or the fixed base, one a day or one
  a week (**Daily** / **Weekly**), laid on the running total of the stored history (it starts in
  October 2024, and the ranking's first pick in January 2025). A candle opens at the total before it;
  its wick runs to the best and worst points of the minute-by-minute P&L; its body closes at the
  result, cut where the book's own stop would have cut it (₹9,000 for Tuned, ₹8,000 for Classic and
  the base, per lot of the book). On the chart:
  - a **dot** above each day your accounts traded the list live, green or red by their live result
    per lot (the 15:40 capture);
  - a **thin line**: the fixed base, started from the same point as the first candle shown, so you
    see the two books over the same days;
  - a small **▲ forward** mark under the first day with recorded picks (19 Oct 2026 for Tuned):
    everything before it is re-derived on the history the strategies were tuned on, and only the
    days from the mark are a forward test;
  - a **drawdown strip** underneath, with dashed lines at the depth a quarter, a tenth and a
    twentieth of the days reached (*25% / 10% / 5% of days*).

  Hover a candle for the day's result, best and worst point, drawdown, when the book stop fired, each
  strategy with its entry time and settings (a day can hold two entry times of one strategy), each
  account's live result against paper, and the share of 2,000
  random baskets of the same number of strategies from the book's pool that the day beat (the
  baskets are cut at the same stop when they ended below it). A week's hover sums its days and
  gives the best and worst day. Click a day to pin it under the chart, then **Replay** a strategy to
  see its day minute by minute; click a week to pin its days and pick one. Switch the period (1 month
  to All) and the lots per strategy (1 to 4; the stop widens with the lots). Paper figures, at the
  page's slippage, before charges; picks before the journal began are re-derived by the ranking.
  The first time it opens it replays every day, which takes a few minutes.
- **Live vs paper** — what AlgoTest and Quantiply actually made on each captured day against the
  backtest for the same picks, the gap running day by day, and by shape. See
  [Rotation: live vs paper](guide:optionslab/rotation-live).
- **Is the rule still working?** — optional diagnostics, each closed until you open it: why a pick
  was selected, the family pulse, rank correlation, and what market the forward days tested.
- **Experiments** — *Lot plans · from 19 Oct*: the same morning picks traded three ways (As
  picked, Dir Boost, Duo) for Core and T1, judged at 60 forward days (see
  [Rotation: lot plans](guide:optionslab/rotation-lot-plans)); and *Ideas being watched*: the
  unregistered candidates and trigger studies, each against what it replaced. Each loads when
  opened.

A link with the old `?rotationView=` in it still opens this page; the setting no longer does
anything.

## What you see

**Show.** The first control on the bar picks the book the page leads with: **Adaptive Tuned** (the
default, since the owner is moving to it as the primary book, 30 Oct 2026), **Adaptive Classic** or
the **Fixed base**. This browser remembers the choice. It moves:

- the **cumulative chart**: Adaptive Tuned's line from the T1 track's own read-out (from its first
  day, 19 Oct 2026) with the fixed base over the same days; Adaptive Classic as before, with the
  *Focus* picker; or the fixed base's line alone, over Adaptive Classic's scored sessions;
- the **Books table**: the chosen book's row comes first and is marked *focus*;
- the **Daily log and calendar**: Adaptive Tuned reads the T1 track's journal (recorded days only;
  a track has no reconstructed history) under Adaptive Tuned's portfolio stop; Adaptive Classic
  reads the live journal as before; the fixed base has no daily picks to log, so it shows a short
  note with a button back to Adaptive Tuned;
- **Today's baskets**: the chosen book's basket comes first (Adaptive Tuned first in the Fixed base
  view too).

The diagnostics that only exist for Adaptive Classic (Drawdowns and selection drift, the family
pulse, Why this pick and Does rank predict results, the forward-days market mix and the Shadow
scoreboard) stay on Adaptive Classic, and say so in one line when another book is shown. Lot plans
already shows both Adaptive books, and Live vs paper is unaffected.

**Data health.** One line of checks: the latest session stored, how many of the 298 strategies have
that day's result, whether today's entry was recorded on time, which source gave the 09:15 VIX open,
and whether the journal's hash chain is intact. A problem names its fix underneath.

**One lot a strategy.** The owner trades one lot of each pick, so every rupee figure on this page
(the Books table, the cumulative gross, the chart, the Daily log, the portfolio stop replays) is at
**1 lot per strategy**. This is display only: the journal records 2 lots a strategy and keeps that
fact; ₹ per lot-day, beats random baskets, the verdict and the 60-day read-out are the same at any
number of lots, so none of them moves.

**Slippage 0.5%.** The switch on the top bar (on by default) shows every paper figure on the page
after 0.5% [slippage](glossary:slippage): each entry and exit is filled 0.5% against the trade, a
sell lower and a buy higher. It covers the Books table, the chart, the Daily log and its replays, the
drawdowns, the family pulse, Lot plans and the Shadow scoreboard; the Overview's rotation card, the
Matrix and the Correlation page follow the same switch, and the chip beside it says
`0.5% slippage` while it is on. Choose **Off** for the figures without it. It changes only what is
shown: the 09:16 picks are ranked without slippage, so *Why this pick?*, *Does rank predict
results?* and *Live vs paper* (whose live side has its own fills) always show figures without it and
say so. This browser remembers the choice.

**The Books table.** It comes first on the page, one row a book. All three rows (and the chart) run
over the same sessions, from Adaptive Tuned's first scored day (19 Oct 2026), so the books compare
like for like. Adaptive Classic's registered read-out (the verdict under the table, and the *Day N of
60* chip) keeps its own first day, 12 Oct 2026: that test was registered before it started, so it
does not move.

- **Adaptive Classic** — Adaptive as the journal records it: the 298 tested variants (Core), list C
  of the live journal. In its view (Show › Adaptive Classic) it is the *focus*: the chart and every
  widget below follow it.
- **Adaptive Tuned** — the same picker with the 223 tuned-settings variants of the T1 track added,
  read from the T1 track's own journal (recorded at 09:16 like the live list, from 19 Oct 2026). Its
  figures start on its own first day, which the row says.
- **Fixed base** — the registered base, unchanged: 2 × NIFTY Widesl OTM1 09:17 + 1 × NIFTY Dir ATM
  09:24 every day, no ranking, over the same scored sessions as Adaptive Classic, at 1 lot per
  strategy (3 lots a day). Its gap column says "the base". Its own stop changes only its row; every
  comparison with the base uses the base without a stop.

| Column | What it is |
|---|---|
| Latest day | The book's gross on the latest scored day (hover for the day) |
| Since … | The total since Adaptive Tuned's first scored forward day, 1 lot per strategy |
| ₹ / lot-day | Average gross per lot per day. The fair way to compare books, because a list holds 3 strategies, or 4 on a day its Buy add-on fires |
| Max DD / lot | The largest fall of the running total per lot from its peak, the peak starting at zero: the unit the registered rule compares (hover for the basket's drawdown in rupees) |
| vs base / lot-day | The book's ₹ per lot-day minus the benchmark's, over the same days. Follows *Compare with* |
| History window | The picker above the table (60 sessions, 6 months, 1 year, 2 years; 6 months to start). It sets the two history columns and the cards under the table. The live columns before it do not move |
| 6 months vs base / lot-day | The book's ₹ per lot-day minus the fixed base's over the picked window, on the days all three books have, with a 90% block-bootstrap range under it. A range that includes 0 says *includes 0*: not distinguishable from the base. Most of these days are stored results replayed through the 09:16 rule, not live picks; Adaptive Tuned's settings were tuned on that history |
| Edge over random | The book's total over the window minus the average of 1,000 random same-shape baskets, in units of how much those baskets vary (σ). 0 is luck, about 1 beats 84% of random baskets, about 2 beats 98%. Unlike a percentage it has no ceiling at 100%, so a long window can still rank the books. It says how much better than luck, not how likely the edge is to continue |
| Portfolio stop | The book's own stop (below) and, once its replay is in, how often it fired |

Under the table two cards follow the picked window. **Against the fixed base** puts Tuned minus base and
Classic minus base side by side with their ranges and the share of days each was ahead, and says how
many of the window's sessions were recorded live. **Drift alarm** watches the 60-session gap to the base
against a rule set in advance: two sessions in a row below −₹500 per lot-day opens a review (the states
are *quiet*, *watch* for one session below, *review* for two). It is evaluated on this page from the
latest stored data; nothing is sent to Telegram yet. The registered verdict stays under them, and it is the
live test. A 60-session read-out catches a bad loss or a large edge, not a moderate one: the daily gap
swings about ₹2,300, so a 60-session average is uncertain by about ±₹300.

The Adaptive names are the table's only: the 16:00 Telegram message and the rest of the page
still say Adaptive and T1. Forward days only: a late entry or a day not yet scored is left out.
Before a day is scored every figure is a dash, not a zero, and Adaptive Tuned says why it is
waiting.

**The registered comparisons.** Under the table, in words: Adaptive minus the fixed base per
lot-day with its 90% interval, whether its drawdown per lot is worse, and whether it beats the base
on the registered rule. It is never moved by a portfolio stop.

**Read-out chip.** "Day 10 of 60" on the run bar counts scored forward sessions. The review is at
60. Until then every figure is descriptive and changes nothing.

**Compare with.** The page opens on the fixed base: 2 × Widesl OTM1 at 09:17 plus 1 × Dir ATM at
09:24 every day with no ranking. Does rotating beat the simple rule at all? Random median is what
luck gives. The picker switches the table's gap column; the registered comparison is always the
one against the base.

**Hero chart.** Cumulative gross of the book chosen under *Show* and of the fixed base (a toggle),
with a shaded band of the random baskets (10th to 90th percentile); in the Fixed base view, the
base's line alone. Hover for a day, click to pin it, ← → to step, Esc to
close.

**Today's baskets.** The latest entry of each Adaptive book side by side, the one chosen under
*Show* first: start
time, the strategy and its composite score. "Widesl min" marks a day where the rule that needs at least two Widesl strategies replaced a
higher-ranked Dir pick. The line under the basket says what changed since the entry before, which
is the work list for re-setting AlgoTest by hand.

Under each pick, its settings in words (stop loss, trail, re-entry, overall stop, as the 16:00
message gives them) and one chip per account that Settings › Automation has uploading that book:
*on* (*was on* for a past session: switched on, by the tool or by hand), *uploaded* (uploaded,
not switched on), *not uploaded* (the uploader's ledger has no upload of it for that session),
or *no ledger* when the account's ledger cannot be read. The chips come from the uploaders' own
ledgers; nothing here asks AlgoTest or Quantiply.

**Next session.** Under the baskets: the next session's list as the 16:00 message sent it (worked
out from the evening's VIX close; the next morning's entry records exactly this list), each pick
with its settings and the same chips, so the evening upload can be checked here. A line names any
algo an account holds for that weekday that nobody picked (it trades only if switched on), and a
pause set in Settings › Automation is said.

**Family pulse.** Under *Is the rule still working?* › *Why these picks…*: the twelve strategy-kind by start-band cells
the ranking pools, with their recent gross per lot-day, the rank the ranking gives each, and where
Adaptive's picks fall. See [the Family pulse](guide:optionslab/rotation-pulse).

## The portfolio stop

Each row of the Books table has its own **Portfolio stop** button, showing its level. It applies
one stop to the combined P&L of that book's basket at 1 lot per strategy (empty or 0 is none; optional trailing: Trail SL, Lock profit,
Lock and trail):

| Book | Default stop | Kept in the link as |
|---|---|---|
| Adaptive Classic | **8,000 rupees** | `pfstop`, `pftrail` |
| Adaptive Tuned | **9,000 rupees** | `pfstop_t1`, `pftrail_t1` |
| Fixed base | **8,000 rupees** | `pfstop_base`, `pftrail_base` |

Adaptive Classic's stop also drives its **Daily log** (Show › Adaptive Classic), **Drawdown
episodes** and, once there are forward sessions, its **row of the Books table and the cumulative
chart**. Adaptive Tuned's drives its row, its chart and its Daily log (Show › Adaptive Tuned); the
Fixed base's changes its row and its chart. The basket is replayed minute by minute and closed the first minute the stop is
reached. See the [Daily log](guide:optionslab/rotation-daily-log) page for how the stop works. Your
last setting is kept in this browser for each book separately (a stop kept from before 19 Oct 2026,
when the default was 10,000 at 2 lots, is not carried over).

The registered read-out does not move with it. The random baskets, the history columns, the **verdict** and its
intervals always stay on the registered basis, without a portfolio stop, because the pre-registered
test must not change after the fact. While a replay is running the row says *replaying…* and shows
the registered figures; what the stop does is also explained in its pop-up.

**Without the portfolio stop.** Once a book's replay is in, its stop cell says how often the stop
fired ("fired 1 of 10 days", and the change in rupees when there was one). Click it to open what
the stop changed under the row, over that book's own scored days:

| Line | What it says |
|---|---|
| Latest day | The latest scored day's gross with the stop and without it |
| That day | "stop reached at 11:14" and what that changed in rupees, or "stop not reached" |
| Since the first day | The total with the stop, without it, and the difference |
| Max drawdown | The largest fall of the running total, with and without the stop |
| Stop fired | On how many of the days the stop closed the basket, and its net effect on those days (with minus without) |
| Not counted | Days whose replay no longer matches the stored result (bars repaired since), left out |

Some traders call this stop an MTM SL; it is the same thing.

## How to read it

- **Gross only.** The stored costs are zero. Net figures need the charge model applied first.
  With Slippage on, each entry and exit is also filled 0.5% against the trade.
- **Missing is never zero.** A day not recorded, recorded late, or not yet scored is named, and
  left out of every figure.
- **The rule that decides.** The list beats the base when the 5-day block-bootstrap 90% interval of
  its difference per lot-day is above zero and its drawdown per lot is no worse. Sixty days is
  short: the interval is wide, so only a clear edge passes. A "no" at day 60 mostly means "not
  enough days".
- **Research reference.** On 2025-01 to 2026-10 the lists were level with the base per lot-day, with
  a smaller drawdown. That is the range the forward days are measured against, not a promise.
