## What it is for

Personal preferences for this browser, what the daily automation does on AlgoTest and Quantiply, and which Telegram messages are sent.

## The sections

| Section | What you can set |
|---|---|
| Appearance | Light or dark theme, and density (how compact tables and cards are). |
| Defaults | The landing tab, the Momentum dataset that opens first, and the default backtest period. |
| Navigation | Show, hide and reorder sidebar tabs, section by section. Today's picks and Options Lab are two entries, as are Momentum and Momentum Lab, so the research can be hidden and the daily pages kept. The hidden half's pages still open from a link. Settings and this Guide cannot be hidden. The last section, **Archived engine** (Trades, P&L, Personalities, Regimes, Coverage, Billing), starts hidden; show any of them here. **Reset** puts the default back, archive hidden. |
| Browser alerts | A warning in the dashboard before the Fyers token expires. |
| Automation | What the daily jobs do (below). |
| Telegram alerts | One level per message type: **On**, **Failures only** (its problems are sent, its routine "it worked" reports are not) or **Off**. Every message has a line here: broker logins, Quantiply, the 09:16 pick, the 16:00 result, the momentum messages, the options evening summary, the morning summary, the trade monitor, scheduler failures, missed runs and recoveries, the digest and the backup. The Friday Momentum jobs send nothing by themselves: one orders message on the order day, and one on Friday evening only when something needs you. Defaults: the momentum preview and "recovered" off; the momentum journal check, live-rules status, options evening summary and the 15:40 Quantiply switch-off failures only; the rest on. The -₹8,000 loss alert and a live-money rule that is hit always send. |
| Account | The dashboard is protected by a single shared password when it runs on your own computer in production mode (`bun run start:prod`); when it is hosted behind Cloudflare Access, signing in is a Google sign-in or an emailed code instead. In local dev mode there is no sign-in. **Log out** ends your session. |
| About | What the dashboard is connected to. **Developer mode** shows each screen's list of unfinished work next to its title. |

> [!TIP]
> The Archived engine holds the paused paper-trading engine's screens and the two that read its
> server (Coverage, Billing). They are kept, not developed, and fail with an error while that
> server is not running. A hidden archived screen still opens by its link (for example `/trades`),
> and the sidebar then shows it while you are on it. The sidebar's other sections are Today (Overview
> and Today's picks), Review (Trade book), Momentum (This week and Journal), Research (Options Lab,
> Momentum Lab, Commodity Lab and Replay) and Ops (Jobs, Broker logins, Settings and this Guide).

## Automation

Three master switches, then one block per platform and broker.

**Master switches.** Turning one off stops that kind of automation everywhere, whatever the blocks below say:

- **Automated logins:** the 08:00 broker logins and their 08:15 GitHub backstop.
- **Automated uploads:** the evening and 09:16 top-up uploads.
- **Automated deployment:** deploying the uploaded strategies. Deploying also stays off until its `.env` switch is on.

**Blocks.** There are four: AlgoTest · Shoonya, AlgoTest · Angel One, Quantiply · Angel One and Quantiply · Shoonya.

From the session of 29 December 2026, **AlgoTest · Shoonya** uses its own site, [shoonya.algotest.in](https://shoonya.algotest.in), with its own strategies and deploys. **AlgoTest · Angel One** stays on algotest.in. The stop button and the trade monitor do not reach the Shoonya site: square off there by hand.

Each block has:

- **Log in at 08:00:** this broker is logged in on this platform.
- **List:** which picks this platform gets, if any:
  - **Adaptive Classic** is the live Core list;
  - **Adaptive Tuned** is the T1 list.
- **Upload the list's picks:** the evening job puts tomorrow's picks there, and the 09:16 top-up adds any that changed. It needs a list.
- **Multiplier:** a whole number from 1 to 10 (1 unless you set it): the platform multiplier, so each strategy runs at that many times its lots.
  - **Quantiply:** the uploader sets it on each algo it creates and reads it back; a different saved value is reported and nothing is enabled. A changed multiplier replaces the algo at the next evening upload.
  - **AlgoTest:** the deployer never sets the sheet's multiplier. With a row above 1 it deploys nothing and says so; you deploy by hand at that multiplier.
  - The 09:25 deploy check expects the row's multiplier instead of 1, and the 09:05 margin check counts it. **Raising it above 1 has not been tried live yet: watch the first upload.**
- **Keep the clientwise MTM SL (Quantiply blocks):** the account's whole-day stop-loss, the "Clientwise P&L" SL in Quantiply, over every algo on that account, your own included. Each trading day at 08:00, after the login, the tool reads it and sets it to this figure only when it differs, then reads it back; the morning message says which. The default is the list's portfolio stop: ₹9,000 for Adaptive Tuned, ₹8,000 for Adaptive Classic. Off leaves whatever you set in Quantiply. A target or trailing option set there by hand is kept.
- **Set the account stop loss (AlgoTest blocks)** (off by default): AlgoTest's "Broker Settings" stop for that broker, over everything on it, your own strategies included. In the morning chain, before anything is activated, the tool reads it and sets it to this figure only when it differs, then reads it back and tells you. Only the stop loss changes: a target or trail in force is sent back as it is. After 09:15 nothing is written, only reported. Switching it on fills in ₹9,000 for Adaptive Tuned and ₹8,000 for Adaptive Classic; the figure does not follow a day-type rule that switches the list.
- **Include the Buy add-on:** whether the Buy add-on picks go with the list. Off leaves them out of the export, so they are not uploaded, deployed or checked, and an add-on already uploaded counts as no longer picked: the evening run deletes it unless it is deployed on /live (then it is kept and reported). On AlgoTest and Quantiply an export serves every account that uploads that list, so the add-on stays in while any of them has it on.
- **Dir ×2 on non-expiry days** (off by default): on a day neither NIFTY nor SENSEX expires, the picked Dir is uploaded at **2 lots** with its MTM SL doubled (₹3,000 → ₹6,000 on Quantiply, which takes the rupee figure as written; AlgoTest doubles it itself), so the list trades 4 lots. On an expiry day, and on a day no Dir is picked, every pick stays at 1 lot. The research behind it: the Dir was the best home for a 4th lot, and on expiry days 3 lots of the expiring index did better than any 4-lot mix.
  - **Quantiply:** on those days the morning switch-on raises the clientwise MTM SL above by the Dir's own stop (₹8,000 → ₹11,000 for Adaptive Classic, ₹9,000 → ₹12,000 for Adaptive Tuned), and sets it back on other days. The 09:21 top-up only ever raises it, for a Dir the 09:16 pick brought.
  - **AlgoTest:** the saved strategy carries the 2 lots and keeps the 1-lot overall MTM SL (₹3,000), because AlgoTest scales the overall stop by the leg lots itself (so it applies ₹6,000). The uploader reads it back. With the account stop loss on, the morning run raises it by the Dir's own stop on those days (not for a split T1 list).
  - One export serves every account that uploads a list on a platform, so the Dir is doubled only while **every** such account has this on; when they disagree it stays at 1 lot and the export says so. The T1 split below is the exception: there each AlgoTest account gets its own copies, so a Dir ×2 on one account only works.
  - The 09:16 and evening messages say the day's lots (`🔢 4 lots · Dir ×2`) and the 16:00 result adds what those lots made. Margin: 4 lots is about ₹8.1–8.3 lakh on a normal day (Angel One, 28 Oct); the 09:05 margin check still uses its older ₹1.4 lakh figure.

A warning badge on a block means its master switch holds it back.

**Split T1 across the AlgoTest accounts** (off by default). With both AlgoTest rows uploading Adaptive Tuned, the accounts no longer each trade every pick. On a day of one Dir and two Widesl the Dir trades on each account, and the two Widesl go one per account at **2 lots**. On a three-Widesl day the third trades on each and the other two go one per account. A 2-lot leg is one order, so the pair costs half the brokerage (about ₹130 a day in the replay). Every pick trades the same lots across the two accounts, and each account the same number of lots, as without the split.

- Shoonya takes the Widesl with a re-entry, since a re-entry is more orders and Shoonya's are cheaper; with none or both, the higher-ranked one. The Buy add-on, when on, goes to Shoonya. A Dir ×2 extra lot stays on the account whose row has Dir ×2 on.
- The evening export uploads every copy either way needs: the split copies (a 2-lot copy is named `T1 · <strategy> · ×2`) and the 1-lot copies an account needs to trade all of T1 alone when the other is not logged in. Its manifest says which account trades which.
- **Not yet:** the morning AlgoTest activation and the 15:35 check stop on a split list and say so on Telegram, with each account's copies; activate them by hand, each on its own account only. The 09:25 deploy check and the 09:05 margin check do not read the split yet, nor do the 16:00 message's margin block and its lots line: with Dir ×2 on for one account only, they count that account's lots without the split (3 where the split export uploads 4), so read them with that in mind, or leave the switch off, until a later phase moves them onto the split.
- On but with only one AlgoTest row uploading T1, it changes nothing.

**Advanced rules.** Below the blocks, a collapsed section for the days a block should trade a different list from its own. A rule says: for **this account**, when **this condition** holds, trade **this list**. The condition is either **days to expiry** of one index (NIFTY or SENSEX, 0 to 6 or 7+, counted in weekdays as in the 09:16 message) or a **weekday**. Press **Add a rule**; the first one it makes is "AlgoTest · Shoonya, when SENSEX has 0 days to expiry, trade Adaptive Classic". A sentence under each rule says what it does in words, and an optional note keeps your reason.

- Rules are tried **from the top**, and the first rule that matches a block decides its list for that day. A block no rule matches trades its own list. Use the arrows to reorder.
- A rule that repeats an earlier rule's account and condition could never apply: the page says so and **Save** stays off until you remove or change it.
- A rule can give a block a list it has none of (its own list is None). The block then uploads that list on those days, so its **Log in at 08:00** must be on. A rule giving **None** stops the block uploading that day.
- **What trades** shows what each block trades **today** and **tomorrow** under the rules in the draft, with the days to expiry it read and the rule that decided each block, so you can check a rule before you save it.
- The jobs read the rules for the session they work on: the **next** session for the evening exports and uploads, the 16:00 message's margin block and the evening deploy; **today** for the morning AlgoTest activation, the morning checks, the live board and the 15:35 check. The Today page's plan card shows the next session's lists. If a rule needs a days-to-expiry figure that cannot be read, the job stops and says so; it does not trade the block's own list by guess.
- Rules do not change the multiplier, Dir ×2, the Buy add-on or the MTM SL: those stay the block's own.

**Capital.** Below the blocks, the money in each broker account: **Angel One** and **Shoonya**, in whole rupees (₹8.5 lakh each until you change them). The page shows their total. They feed the month-so-far lines of the 16:00 result message on Telegram, from November 2026:

- Each list's paper month (Adaptive and Tuned Adaptive) also reads as a share of that list's capital (`🎯 Adaptive   +₹23,400 (+2.8% of ₹8.5 L) · won 9 of 13 days`). A list's capital is the capital of the accounts whose rows upload it, each counted once.
- In your own chat only, the account's real month from the contract notes reads as a share of the total of both accounts (`💰 Your account to Mon 2 Nov   +₹25,000 (+1.5% of ₹17 L)`).
- The friends' group sees the per-list lines, never the real money.

**Margin check.** Below the capital, two numbers for the margin block at the end of your copy of the 16:00 result message (never the group's): the **buffer** (10% until you change it) and how many **days of each type** it looks back over (6). For every account whose row uploads a list, the block says whether tomorrow's lots fit:

- **Needs**: the most a lot needed on the last days of tomorrow's type (NIFTY expiry, SENSEX expiry, both, or non-expiry), from Angel One's daily margin statements and the lots open together that day, times tomorrow's lots (the Dir ×2 and multiplier of that row's export), plus the buffer. A Buy add-on pick is bought, so it needs only its premium and is named, not counted. Your own strategies on the account come on top.
- **Free**: Angel One's free margin as the evening run read it after the close; for Shoonya, its newest margin statement plus today's profit or loss.
- **50:50**: the exchange wants half the margin in cash (cash, pledged Liquid BeES and other liquid funds, pledged SGBs). Shoonya is held to it strictly: it can use at most twice its cash. For Angel One a line says how much cash would clear the shortfall and what the collateral interest on it costs a day (`cash ₹1.1 L of the ₹3.2 L 50:50 wants: add ₹2 L to clear about ₹58 a day of interest`).
- The verdict is `✅ fits, ₹2.9 L spare` or `⚠️ short ₹1 L · 2 lots fit`. Nothing is changed for you: the lots stay as the settings say.

**Pause uploads and deploys.** Below the blocks, pick a day, or press **Skip next session**, to stop every upload, top-up and deploy for each session up to and including that day. **Clear pause** removes it.

- The evening jobs prepare the next trading session; the morning AlgoTest activation and the 09:16–09:21 Quantiply top-ups are for today. A pause through Monday therefore also holds Friday's evening jobs.
- Logins, the picks, the results, the live capture and the checks carry on, and the 09:00 morning message says a pause is on.
- A pause removes nothing already uploaded or enabled. The Telegram stop button squares off, and the 15:40 Quantiply switch-off still runs.
- If the saved settings cannot be read, the upload and deploy jobs hold and say so, rather than assume there is no pause.

**Saving.** Your edits are a draft until **Save**. The changes are listed above the button, and **Discard changes** puts the saved settings back. Each save:

- becomes a new version, listed under **History**;
- updates the GitHub variables that the 08:15 backstop reads. If that update fails, the page says so in red; the saved version still stands.

**When a change takes effect.** From each job's next run. The evening uploads are steps of the `evening` chain, which runs from 15:45 and uploads after the 16:00 message (about 16:40 on a normal day, later after a retry), so a change saved later than that reaches tomorrow's picks only at the next evening run, or at once with **Apply now**.

**Apply now.** **Apply now: AlgoTest** and **Apply now: Quantiply** run that platform's evening upload steps straight away (only those, not the data steps), with the saved settings. Use them after a change saved later than the evening run. They are disabled while there are unsaved changes.

**What follows these settings:**

- **The morning login (on this Mac, the `morning-open` chain from 08:00):** Quantiply · Angel One is logged in and switched on first, about 08:06; then AlgoTest's logins from 08:16, Quantiply · Shoonya's login and switch-on, and AlgoTest's activation.
  - With logins off, or no block logging in, nothing logs in, and GitHub's 08:15 backup does nothing.
  - With neither AlgoTest block on, AlgoTest is left out: no wait for AlgoTest's 08:15 window, Quantiply logs in at once, and the Telegram report names only Quantiply.
  - Quantiply · Shoonya logs in after the AlgoTest logins, when its block is on. Its result counts in the report's verdict.
  - A part that fails for a reason another machine could fix is tried again on GitHub, that part only; a refused password or PIN never is. GitHub keeps its own copy of the passwords: when you change one in `.env`, change GitHub's too.
- **The evening upload (the `evening` chain, after the 16:00 message):** AlgoTest gets every list its blocks choose. Each Quantiply account (Angel One, Shoonya) gets its own block's list. A block with upload off is left untouched. On Quantiply the evening also deletes every finished, switched-off algo on the account, **your own included**; never one that is switched on or may still run. On Shoonya (a paid plan) it then sets the Subscription's algos a day to what the next session needs (3, or 4 with an add-on): it previews the change, raises it only when your credits cover it, and reads it back. Lowering returns the unused credits. Two algos a day come with the plan, so asking for 2 or fewer is left to you.
- **Deploying:** it also needs Automated deployment on.
  - AlgoTest: right after its morning login (about 08:20), last evening's T1 list is activated on /live (each strategy the evening run uploaded and set up, one instance per AlgoTest block that uploads T1), only while an AlgoTest block uploads the T1 list (and Automated uploads is on: with uploads off nothing new is in AlgoTest to activate). The evening list is what trades on AlgoTest: the 09:16 pick changes nothing there. The Buy add-on is left out when no AlgoTest block has it on at the morning activation, even if it was on when the evening uploaded it. A block uploading Core is not deployed by any job; a Telegram message says so. With none, the activation and its 15:35 check do not log in to AlgoTest (the check still runs on a day the tool deployed something).
  - Quantiply: after its login (Angel One about 08:06, Shoonya about 08:20), each account whose block uploads a list has its MTM SL kept (above) and last evening's algos for today switched on. One message for both accounts says so every morning.
  - At 09:16 the real pick is recorded. It changes only what starts after 09:17: last evening's 09:17 strategy keeps running and a new 09:17 pick is not made; the rest is chosen again by the 09:16 score (2 Widesl and 1 directional, the highest scorers). At 09:19 the new strategy is created and at 09:21 it is switched on and the one it replaced switched off. You get messages only on a day something changed.
  - At 15:40 the tool's Quantiply algos are switched off again; otherwise they would run on the same weekday next week. This always runs, even with Automated deployment or `QUANTIPLY_DEPLOY` off.
  - Switching an algo off by hand after the tool switched it on is final for that day: the 09:21 run does not switch it back on.

**The `.env` switches still have the last word.** `ALGOTEST_UPLOAD`, `QUANTIPLY_UPLOAD`, `ALGOTEST_DEPLOY` and `QUANTIPLY_DEPLOY` must also be on for the tool to change a platform. The one exception is switching the tool's Quantiply algos off at 15:40, which always runs.

## The stop button (Telegram)

One Telegram button that stops everything the tool trades, and keeps it stopped until you say so. It is not on this page: it lives in your private Telegram chat with the bot, so it works from your phone.

**Where it appears.** Under the 09:00 morning message, and whenever you send `/stop` to the bot.

**Two taps, nothing on the first.**

1. **🛑 Stop everything** only shows what a stop would do now, platform by platform, read from the tool's own records. Nothing changes. Tapping it twice shows the same confirm button again.
2. **Yes, stop and square off** does it. This button works once, and only for 2 minutes. After that, send `/stop` again.

**What the second tap does:**

- **Holds the tool, until you lift it.** From then on the tool uploads, deploys and switches on nothing, on AlgoTest or Quantiply, on any day. The jobs that would do so are refused, including **Apply now** on this page. The 15:40 Quantiply switch-off still runs. If the hold cannot be saved (the data disk unplugged, say), the stop still squares off and switches off, but says **HOLD NOT SAVED** first: the tool could then upload or switch on again after the laptop's scheduler restarts, so stop the scheduler or fix the disk.
- **Quantiply (each account):** the tool's algos with a trade open are squared off and terminated by Quantiply itself. Every enabled algo of the tool's is switched off, whatever its weekday. An algo that enters while this happens is squared off on a second pass.
- **AlgoTest:** every running deploy of the tool's (a strategy it uploaded, or one named `T1 · …` or `Core · …`) is squared off with AlgoTest's own Square Off, whoever deployed it. A deploy that went live meanwhile is squared off on a second pass.
- **Reports back** in the same chat, one section per platform, once each platform shows the result. If the report cannot be sent, a short message says so.

Your own algos and deploys are never touched; the report names any that are still running.

> [!WARNING]
> The square-off sends real exit orders through the platforms. If a platform offers no square-off for something (a paused AlgoTest deploy, for example), the report says **square off by hand**: do that in the platform or your broker's app straight away. If it says **square-off sent, still closing**, or names a square-off **already sent**, do **not** exit at the broker: the platform's own exit orders are going out, and a second exit would open a reverse position. Open the platform and look first. **Square-off may have been sent (no answer)** means the platform did not answer the call: it may have acted anyway. Open it first, and exit at the broker only if it shows no exit pending. A second stop never sends a square-off again that an earlier stop that day already sent, and a stop cannot start while another is still running. A deploy someone switched to manual is reported **check**: its legs may still be open at the broker. The tool never places an order with a broker itself.

**While the hold is on.** The 09:00 message says so every day, with a **Resume** button. Send `/resume` at any time for the same.

**Lifting it.** Tap **Resume**, then **Yes, lift the hold** (again once, for 2 minutes). Uploads, enables and deploys run again from each job's next run. A job the hold refused does not run again by itself: run any you need by hand. Algos the stop switched off stay off; switch on by hand any you want back.

**When it does not answer.** The button is answered by the laptop's scheduler. While the laptop sleeps or is off, nothing happens: stop by hand in Quantiply and on algotest.in/live. It is also off until `STOP_BUTTON=on` is in the `.env` at the top of the repository on the laptop.

## Common questions

**Are these settings shared?** Appearance, defaults and navigation are stored in this browser
only. Telegram alert switches and the Automation settings are stored on the laptop and apply to everyone.
