# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working in this app.

For deep architecture/gotchas, see the monorepo root's
`.claude/project/technical.md` — this file stays a short, package-local
orientation pointer rather than duplicating that.

## What this app does

`@ata/dashboard` (Next.js + React 19 + Zustand + Tailwind) is the frontend: live
straddle/momentum charts (Lightweight Charts), active signals, per-personality
running P&L, EOD retrospection charts, pricing/payment UI, and an "Options Lab" tab
(`OptionsLabView.tsx` + `components/optionslab/`) — daily leg-wise option
strategies on the Fyers 1-minute data: the Today page (the rotation lists, with the
evening run bar at its top), and an AlgoTest-style strategy builder that validates, backtests
and saves `strategies/legwise/*.yaml`, all via `/api/backtest/legwise/*`. Clicking a day in Today's day log replays it (`DayForensics.tsx`: MTM vs index, markers, per-leg attribution, via `/legwise/day`); stats are ₹ per lot with sample-size guards (`lib/legwiseStats.ts` — keep that maths out of components). A "Market regimes" tab studies whether QUIET/CHOP/TREND periods persist (`RegimesPanel.tsx`; permutation-tested in `lib/regimeStats.ts` — new statistics belong there, seeded and unit-tested, never `Math.random`). The builder diffs an edit against the saved version's stored results rather than re-running it (a re-run costs a credit). Use `lib/plotly.ts` for Plotly. A "Heatmap" tab (BL-094, `HeatmapPanel.tsx`, `hooks/useHeatmap.ts`, `lib/heatmapView.ts`) is an Explore data page: the ATM short-straddle grid (Time vs SL, Date vs Time, Date vs SL) for any index or stock, read through `/legwise/heatmap*` (`heatmap/view.py` does every figure; the view library only picks the tint and the unit words: rupees per lot for an index, points per share for a stock, or % of premium). Its settings live in the URL query. Under the grid one line links to the Matrix's Family × start view for the same day or range (`matrixFamilyStartHref`); the second card that repeated that view was removed (2026-10-28). The "Correlation" tab opens on three strategies (`DEFAULT_NAMES` in `lib/correlationView.ts`) and adds more through `correlation/StrategyMultiSelect.tsx`. Favourites (BL-102): `GET`/`PUT /legwise/favourites` keeps the starred rotation lists and strategies server-side (`favourites.py`); `hooks/useFavourites.ts` (optimistic, saves in order, rolls back with a toast) and `lib/favourites.ts` are the client side, and `StrategiesAndBasketsPanel.tsx` (the `strategies` section) is where stars are set. Correlation opens on the starred items (`list:A` selectors for the rotation lists, built by `rotation/series.py::lists_available`, shown by name through `displayResponse`). A "Correlation" tab (BL-090, `CorrelationPanel.tsx` + `correlation/`) shows how alike strategies are: a heatmap of daily-P&L correlation read through `/legwise/correlation*` (the numbers come from the Python package's `analytics/correlation.py`, the code behind `obt rotation corr`; `lib/correlationView.ts` only builds the selector text, the colour bands and the plain-words summaries). Its filters live in the URL query (`hooks/useCorrelationFilters.ts`), strategies are listed from whatever has saved results (nothing is a fixed list), and a heatmap colour is a band of the correlation, never a profit or loss colour. The tab has a second mode, "A day's basket" (`?mode=basket`, `correlation/CorrelationBasket.tsx`, `lib/rotationBasketView.ts`): one list's picks for a day (or the fixed base) correlated over P1 / P2 / the last 63 / Forward through `/legwise/rotation/basket` (`rotation/basket.py`, which calls the same `analytics/correlation.py`); recorded and reconstructed picks are labelled apart and a thin window is shown muted, never hidden. A "Rotation" tab (BL-058 Phase 4, `RotationPanel.tsx` + `rotation/`) is the forward journal's page: a run bar carrying the read-out's day count and the evening run, data health, the Books table (Adaptive Classic, Adaptive Tuned and the Fixed base as rows with their portfolio stops and the per-lot gap to the picked benchmark, the registered verdict under it; `rotation/RotationBooks.tsx`, `lib/rotationBooks.ts`), the hero chart and both Adaptive books' baskets (each pick's settings and per-account upload chips, then the next session's tentative list: `rotation/RotationPlan.tsx`, `hooks/useRotationPlan.ts`, `lib/rotationPlanView.ts` over `/legwise/rotation/plan`), read through `/legwise/rotation/*` (`rotation/readout.py` and `overview.py` do the maths; `lib/rotationView.ts` only picks the benchmark and shapes series). Gross only; lists are never summed; a day not recorded, late or not scored is named, never a zero. Other rotation widgets mount in the marked slots of `RotationPanel.tsx`. A Shadow scoreboard widget (`RotationShadowScoreboard.tsx` + `RotationShadowChart.tsx`, `hooks/useRotationShadow.ts`, `lib/rotationShadowView.ts`) reads `/legwise/rotation/shadow`: the BL-083 triggers as event minus placebo, the override minus the pick it displaces per forward day (pending is never zero), the research numbers beside them and the two BL-081 candidates in their not-scored state; a figure is never a standalone profit, and it is mounted in the Rotation page's `shadow` slot. "Why this pick?" and "Does rank predict results?" (`RotationExplain.tsx`, `RotationWhyThisPick.tsx`, `RotationRankPredicts.tsx`) are mounted in its `slot:explain` and follow the page's focus list; they read `/legwise/rotation/explain` and `/ic` (`rotation/explain.py` rebuilds the breakdown the journal does not store and checks it against the entry; `rotation/rankic.py` is the daily rank correlation; `lib/rotationExplainView.ts` only shapes it). A broken journal chain is shown, never read as "no entry yet", and a band on fewer than ten days is shown as a number and not read. A "Matrix" tab (`RotationMatrixPanel.tsx`, `RotationMatrix{Controls,Table,Drawer,Parts}.tsx`, `lib/rotationMatrixView.ts`, `hooks/useRotationMatrix*.ts`) is the Strategy Matrix over the rotation variants' stored results and the journal's recorded picks, read through `/legwise/rotation/matrix*` (`rotation/matrix.py` does every figure; the view library only builds the request, picks a colour band and writes the insight lines). Cells are gross per one-lot strategy-day, pooled as means and never summed; a thin cell is muted, a missing one dashed, a real zero a value; P and L use the diverging positive/negative tint, rates one series tint, a difference of rates the two series tints. State lives in the URL query (`hooks/useRotationMatrixFilters.ts`). "Forward days vs research periods" (`RotationRegime.tsx`, `lib/rotationRegimeView.ts`) describes what market the forward window tested: P1 / P2 / forward mixes of opening VIX band, days to expiry and weekday, the VIX open and each index's day range, and the distance from forward to each period, through `/legwise/rotation/regime` (`rotation/regime.py`; the day range is read from the lake when the card loads and stored nowhere; P3 is not in the store and is drawn unavailable, never filled in). A Shadow scoreboard widget (`RotationShadowScoreboard.tsx` + `RotationShadowChart.tsx`, `hooks/useRotationShadow.ts`, `lib/rotationShadowView.ts`) reads `/legwise/rotation/shadow`: the BL-083 triggers as event minus placebo, the override minus the pick it displaces per forward day (pending is never zero), the research numbers beside them and the two BL-081 candidates in their not-scored state; a figure is never a standalone profit, and it is mounted in the Rotation page's `shadow` slot. "Why this pick?" and "Does rank predict results?" (`RotationExplain.tsx`, `RotationWhyThisPick.tsx`, `RotationRankPredicts.tsx`) are mounted in its `slot:explain` and follow the page's focus list; they read `/legwise/rotation/explain` and `/ic` (`rotation/explain.py` rebuilds the breakdown the journal does not store and checks it against the entry; `rotation/rankic.py` is the daily rank correlation; `lib/rotationExplainView.ts` only shapes it). A broken journal chain is shown, never read as "no entry yet", and a band on fewer than ten days is shown as a number and not read. A "Matrix" tab (`RotationMatrixPanel.tsx`, `RotationMatrix{Controls,Table,Drawer,Parts}.tsx`, `lib/rotationMatrixView.ts`, `hooks/useRotationMatrix*.ts`) is the Strategy Matrix over the rotation variants' stored results and the journal's recorded picks, read through `/legwise/rotation/matrix*` (`rotation/matrix.py` does every figure; the view library only builds the request, picks a colour band and writes the insight lines). Cells are gross per one-lot strategy-day, pooled as means and never summed; a thin cell is muted, a missing one dashed, a real zero a value; P and L use the diverging positive/negative tint, rates one series tint, a difference of rates the two series tints. State lives in the URL query (`hooks/useRotationMatrixFilters.ts`). "Drawdown episodes" (`RotationDrawdowns.tsx`, `lib/rotationDrawdownsView.ts`) lists each fall of the focus list of at least a chosen size (default ₹500 per lot below the running peak) against the fixed base over the same days, with the loss split by family x start band, through `/legwise/rotation/drawdowns` (`rotation/drawdowns.py`; per lot-day, gross, recorded and re-scored days counted apart; a late, unscored or missing day is left out and counted, never zero; the drivers describe what was held, not a cause). A Shadow scoreboard widget (`RotationShadowScoreboard.tsx` + `RotationShadowChart.tsx`, `hooks/useRotationShadow.ts`, `lib/rotationShadowView.ts`) reads `/legwise/rotation/shadow`: the BL-083 triggers as event minus placebo, the override minus the pick it displaces per forward day (pending is never zero), the research numbers beside them and the two BL-081 candidates in their not-scored state; a figure is never a standalone profit, and it is mounted in the Rotation page's `shadow` slot. "Why this pick?" and "Does rank predict results?" (`RotationExplain.tsx`, `RotationWhyThisPick.tsx`, `RotationRankPredicts.tsx`) are mounted in its `slot:explain` and follow the page's focus list; they read `/legwise/rotation/explain` and `/ic` (`rotation/explain.py` rebuilds the breakdown the journal does not store and checks it against the entry; `rotation/rankic.py` is the daily rank correlation; `lib/rotationExplainView.ts` only shapes it). A broken journal chain is shown, never read as "no entry yet", and a band on fewer than ten days is shown as a number and not read. A "Matrix" tab (`RotationMatrixPanel.tsx`, `RotationMatrix{Controls,Table,Drawer,Parts}.tsx`, `lib/rotationMatrixView.ts`, `hooks/useRotationMatrix*.ts`) is the Strategy Matrix over the rotation variants' stored results and the journal's recorded picks, read through `/legwise/rotation/matrix*` (`rotation/matrix.py` does every figure; the view library only builds the request, picks a colour band and writes the insight lines). Cells are gross per one-lot strategy-day, pooled as means and never summed; a thin cell is muted, a missing one dashed, a real zero a value; P and L use the diverging positive/negative tint, rates one series tint, a difference of rates the two series tints. State lives in the URL query (`hooks/useRotationMatrixFilters.ts`). "Selection drift" (`RotationDrift.tsx`, `lib/rotationDriftView.ts`) counts the focus list's core picks by family, index, strike method and start band over P1 / the last 63 / the last 21 sessions and flags a last-21 share only when it falls outside that list's own rolling-21-session 10th to 90th percentile in P1 (a band from its own past, never a fixed number of points), through `/legwise/rotation/drift` (`rotation/drift.py`; picks, not P&L; a flag asks for a look and changes nothing). A Shadow scoreboard widget (`RotationShadowScoreboard.tsx` + `RotationShadowChart.tsx`, `hooks/useRotationShadow.ts`, `lib/rotationShadowView.ts`) reads `/legwise/rotation/shadow`: the BL-083 triggers as event minus placebo, the override minus the pick it displaces per forward day (pending is never zero), the research numbers beside them and the two BL-081 candidates in their not-scored state; a figure is never a standalone profit, and it is mounted in the Rotation page's `shadow` slot. "Why this pick?" and "Does rank predict results?" (`RotationExplain.tsx`, `RotationWhyThisPick.tsx`, `RotationRankPredicts.tsx`) are mounted in its `slot:explain` and follow the page's focus list; they read `/legwise/rotation/explain` and `/ic` (`rotation/explain.py` rebuilds the breakdown the journal does not store and checks it against the entry; `rotation/rankic.py` is the daily rank correlation; `lib/rotationExplainView.ts` only shapes it). A broken journal chain is shown, never read as "no entry yet", and a band on fewer than ten days is shown as a number and not read. A "Matrix" tab (`RotationMatrixPanel.tsx`, `RotationMatrix{Controls,Table,Drawer,Parts}.tsx`, `lib/rotationMatrixView.ts`, `hooks/useRotationMatrix*.ts`) is the Strategy Matrix over the rotation variants' stored results and the journal's recorded picks, read through `/legwise/rotation/matrix*` (`rotation/matrix.py` does every figure; the view library only builds the request, picks a colour band and writes the insight lines). Cells are gross per one-lot strategy-day, pooled as means and never summed; a thin cell is muted, a missing one dashed, a real zero a value; P and L use the diverging positive/negative tint, rates one series tint, a difference of rates the two series tints. State lives in the URL query (`hooks/useRotationMatrixFilters.ts`).
A "Lot plans" card (BL-135, `RotationLotPlans.tsx`, `hooks/useRotationLotPlans.ts`, `lib/rotationLotPlansView.ts`) has its own band on the Rotation page: As picked, Dir Boost and Duo for the Core or T1 book (a `SegmentedControl`), a plans table, the cumulative net lines (`shared.tsx`'s `CumulativeLines`) and the daily rows, read through `/legwise/rotation/lot-plans` (`rotation/lot_plans.py` does every figure). Net after estimated brokerage; a waiting, late or unverified day is shown and never counted or zeroed; before the first scored forward day it says tracking starts Mon 19 Oct.
A "Day by day" card (owner 2026-11-04, `RotationCandles.tsx`, `hooks/useRotationCandles.ts` over `useWarmingResource`, `lib/rotationCandlesView.ts`) has its own band before Live vs paper: Lightweight Charts candles (one a day or a week, `toBars`, on the book's running total, the wick the best and worst point, the body the result after the book stop) for Adaptive Tuned / Classic / the fixed base, a period cut (client side) and lots 1–4 (`SegmentedControl`s); live-capture dots (series markers), the base's line started at the first shown candle's open (a second request, `enabled` only off the base), and a drawdown strip on its own price scale with the ladder as price lines; the hover lists each pick with its settings, the stop's minute, each account's live result and the random-basket share (`barLines`); a click pins a day (picks with Replay into `DayForensics`) or a week (its days), read through `/legwise/rotation/candles` (`rotation/candles.py` does every figure). A response is drawn only when its book and lots are the controls'.
The Live board's "Matrix" section (BL-231 Phase 6, `RotationLiveMatrix.tsx` inside `RotationLiveBoard.tsx`, `lib/rotationLiveMatrix.ts`) is a picks × time grid under the day chart: each pick's minute curve from the snapshot (`LivePick.curve`, before slippage) cut into 5 / 15 / 30-minute columns, tinted with the Strategy Matrix's diverging bands (`toneClass`); a cell before entry is empty, an ended pick holds its last value in italics, the newest unfinished column is dashed, and the Total row has its own scale. It makes no request: it follows the board's snapshot and its A lot each / Your lots switch.
A "Live vs paper" card (BL-141 Phase 3, `RotationLiveVsPaper.tsx`, `hooks/useRotationLive.ts`, `lib/rotationLiveView.ts`) has its own band after Lot plans: per platform + list the days compared, live and paper per lot and the signed slippage (+ live did better), the cumulative-slippage lines (`CumulativeLines`), the daily table with its flags (not captured, did not trade, off-slot, legs open, no paper result) and slippage by shape (platform, sell/buy, entry band), read through `/legwise/rotation/live` (`rotation/live_compare.py` `compare_range` does every figure). Quantiply has no fills, so its percentage is a dash, never a zero; a missing capture is a flag, never a zero; discretionary is summed apart and never compared.
The Replay tab (id `live`, path `/live`; BL-117 Phase 3, `LiveView.tsx` + `components/live/`, `hooks/useLiveSession.ts`, `lib/liveSession.ts`, `types/liveSession.ts`) reads `/legwise/live/days|session` (`live/session.py` does every figure; `lib/liveSession.ts` only reads a minute out of the series, the change since 09:15 and the points a chart draws): spot, India VIX, the ATM strike, the rolling and the held 09:15 straddle and the legs for NIFTY or SENSEX. Index and day are in the URL query (`ix`, `d`). Until live capture exists the page replays a collected day (a banner says so; play / pause, 1x / 10x / 60x, a slider); the day's arrays are fetched once and played from memory. Changes since 09:15 use the muted tone, never positive/negative (a straddle moving is not the reader's P&L); a gap in a series stays a gap: `pointsUpTo` sends it to the chart as a whitespace item `{ time }` (Lightweight Charts joins consecutive points however far apart, so leaving a point out does not break the line). A response is drawn only when `isCurrentSession` says it is the index and day the controls ask for (the fetch hook keeps the last response while the next loads), and the day list only when it is this index's. `LiveSessionChart.tsx` keeps the time axis on the whole session with an invisible zero-valued series on its own hidden price scale (a whitespace-only series does not extend Lightweight Charts' time scale), and fits again one frame after setting data. The old tick socket client (`useLiveTicks`, `lib/live.ts`) was deleted with the Overview's Feed card; Live sits in the sidebar's Options Lab section, at `/live`.
The Overview (`OverviewView.tsx`, `lib/overviewView.ts`) is the morning board: six cards (Rotation today, Momentum this week, Trade book, Jobs, Logins, Data), each a link to its page, each reading endpoints those pages already use; `lib/overviewView.ts` turns the responses into lines (a missing figure is a dash with its reason). The sidebar (`components/shell/nav.ts`) has five sections: Today, Review, Momentum, Research, Ops. `NAV_TABS` is every tab and its sub-routes (what a URL opens); `NAV_GROUPS` holds the sidebar entries (`NavEntry`), each a whole tab or some of its `segments`: the Options Lab tab is split into Today's picks and Options Lab, the Momentum tab into Momentum and Momentum Lab. A new sub-tab goes in both, and a test fails if a page has no entry or two. The last section, Archived engine (the frozen engine's tabs, Coverage and Billing), starts hidden; `store/navigation.ts` versions the stored preferences (`NAVIGATION_VERSION`), and an archived screen still opens by its URL.
The Builder (BL-102 Phase 1c, `StrategyBuilder.tsx`) is a leg grid: a header with an auto name and the file name (the id follows it until it is typed), `builder/StrategyTokens.tsx` for the strategy's own settings, `builder/LegGrid.tsx` (cells edited in place through `builder/EditableCell.tsx`; parsing and CE + PE pairing in `lib/legwiseGrid.ts`), `builder/ReadBack.tsx`, a leg's "All settings" drawer that reuses `builder/LegCard.tsx`, and the Run panel with a period, bar size and include-excluded options sent as `bars` / `include_excluded`.
A Family pulse card (`RotationPulse.tsx`, `hooks/useRotationPulse.ts`, `lib/rotationPulseView.ts`) is mounted in the Rotation page's `slot:pulse`: the 12 strategy-kind by start-band cells the ranking's family-band criterion pools, read through `/legwise/rotation/pulse` (`rotation/pulse.py` does every figure; the view library shapes figures, chips, the sparkline and the Matrix link). A row opens the Matrix's pulse view (`family` alias plus a `slot` list, which the Matrix's Start time select shows as a range). Gross, one lot, never summed; a missing window is a dash with its reason; picks are labelled Recorded or Reconstructed.
The Trade book (BL-168 Phase 5, `TradeBookView.tsx` + `components/tradebook/`, `hooks/useTradeBook.ts`, `lib/tradeBookView.ts`, `types/tradeBook.ts`) is an analytics page over `/legwise/contract-notes/*` (`realised/` in the Python package computes every figure the owner's sheet defines; the view library only shapes them, mirrors the algo fee for the inputs dialog's preview, and restarts to-date and drawdown at the picked year's first day). Four views are the path (`/tradebook/<fno|trades|money|momentum>`); year, account, benchmark and the open day are the query (`fy`, `acct`, `bench`, `day`; Trades adds `m`, `src`, `ix`, `dte`). The best and worst points (`extremes`) are read one month at a time (the API refuses more than 31 days). A day with a failed note is open and a day with no note says so; neither is a zero. Account ids are shown masked (`maskAccountId`). The inputs dialog PUTs only what changed (a cleared field is null) and the page refetches. Drawer takes `size="lg"` for a drawer of tables.
The Momentum view is the sole Momentum frontend. Its Saved runs section (BL-052,
`components/momentum/saved/SavedStrategiesView.tsx`) lists one row per saved *strategy* across
every dataset from `/api/momentum/saved-strategies`, sets each favourite's status, makes the
headline and groups, and opens a strategy drawer (`?strategy=<id>`) with why a result moved;
names, differences from the defaults, trust and change wording are in `lib/momentumSaved.ts`,
the findings card's rules in `lib/momentumFindings.ts`.
Every favourite is evaluated each Friday while only the headline's result is delivered. The Python package
serves its API;
its research chart uses a lazy-loaded Plotly basic bundle with optional wheel/
touchpad zoom and the shared CSS theme tokens.

**Commodity Lab** (`CommodityLabView.tsx` + `components/commodity/`, `hooks/useCommodity.ts`, `lib/commodityView.ts`, `types/commodity.ts`): the MCX minis' sidebar section at `/commoditylab/<overview|forward|sweep|data>`, read through `/legwise/mcx/overview|forward` (`api/mcx_routes.py`, read-only; `forward` answers `{rules: [...]}`, one block per `mcx_forward.RULES` entry). Overview and Contracts & data show each root's next expiry and the collected days; Forward tests shows one block per frozen paper test (GOLDM Dir in the expiry week, BL-219; SILVERM Dir in the week before, BL-242; a `SegmentedControl` and `?rule=`) with its journal against its registered pass rule; Sweep verdict is a typed copy of BL-218's recorded verdict (`SWEEP_*` in `lib/commodityView.ts`, not recomputed: update it from the item's Log). A missing figure is a dash, never a zero; a journal chain that does not verify is shown.

**Routing:** the URL is the source of truth for tab and sub-tab (`app/[[...slug]]/page.tsx`
renders the shell; `lib/routes.ts` holds the path grammar, `hooks/useAppRoute.ts` reads/pushes
it). Paths: `/<tab>`, `/optionslab/<rotation|heatmap|matrix|correlation|regimes|strategies|builder>` (three workspaces, BL-102: Today = `rotation`, which `/optionslab` opens; Explore data; Build and test; `regimes` is archived, routed but `hidden` in the sidebar; the retired `/optionslab/results` redirects to Today and `/optionslab/runs` to Strategies, whose History drawer (`?strategy=<id>`) holds a strategy's saved days, through `PATH_ALIASES`),
`/optionslab/builder/yaml` (the YAML engine; `/backtest` redirects there),
`/commoditylab/<overview|forward|sweep|data>` (the Commodity Lab; `/commoditylab` opens Overview),
`/tradebook/<fno|trades|money|momentum>` (the Trade book; `/tradebook` opens F&O), `/coverage/<backfill|replay>` (old `/backfill`, `/replay` redirect), `/jobs` (the scheduler's Jobs page, read from `/api/scheduler/*` — needs `SCHEDULER_DIRECT=1`), `/billing` (`/pricing` redirects),
`/momentum/<backtest|scores|saved|week|journal>` (`/momentum/weekly` and the retired `/momentum/rebalance` redirect to `week`; This week's state is in the query: `?week=`, `?fav=`, `?panel=run`, `?review=`, `?stock=`), `/momentum/backtest/<dataset>`,
`/momentum/scores/<stocks|sectors>`, `/guide/<chapter>/<page>` (`/help` and `/docs` redirect). A new sub-tab = add its ids to `lib/routes.ts` and derive
state from `useAppRoute().rest` — don't add another `useState` for navigation. `useAppRoute`
moves with `window.history.pushState`/`replaceState`, never `router.push`: every path is the same
`[[...slug]]` page, and a router navigation to a different slug re-mounts the whole shell (all
state lost, every view refetches). Next keeps `usePathname` and back/forward in sync with it.

**Guide (BL-041):** the in-app docs for people who know basic options and momentum but not this tool.
Pages are Markdown in `src/guide/content/<chapter>/<page>.md`, imported as strings (`?raw`; the one
Turbopack rule is in `next.config.ts`) and listed in `src/guide/registry.ts`, which also drives the
index, previous/next, search and the "How this works" link in the top bar (`GuideLink`, looked up
by tab and sub-section). Terms live in `src/guide/glossary.ts`. In a page, `[x](app:/path)` opens a
screen, `[x](guide:chapter/page)` another page, `[x](glossary:id)` a hover definition, and
`> [!NOTE]` / `[!TIP]` / `[!WARNING]` make callouts. **Upkeep rule: a change to a screen's controls,
labels, defaults or metrics updates its guide page in the same commit.** A new screen or
sub-section gets a page and a registry entry. `guide/__tests__/registry.test.ts` fails on a broken
link, a screen that no longer exists, or a Momentum / Options Lab sub-screen with no page.

**Alerts (BL-051 Phase 5):** the bell (`components/shell/AlertsBell.tsx`, in the `Topbar`) and the
once-a-day pop-up (`AlertsPopup.tsx`, mounted once in `App.tsx` so it shows on every tab) both read
`useMomentumAlerts()` (`/api/momentum/alerts`, polled every 3 minutes). An alert's `link` is an
in-app path with its query; open it with `navigateToLink` (`hooks/useQueryState.ts`), never a plain
`<a>` (a page load) or `useAppRoute().navigate` (drops the query). A new alert kind is added in
`packages/momentum-backtesting/src/momentum_backtesting/alerts.py`; the dashboard needs no change.

**Remote hosting:** `src/middleware.ts` (logic in `lib/accessGate.ts`, cookie signing in
`lib/session.ts`) puts a login in front of everything (a `/login` page and session cookie for
people, HTTP Basic for `/api/*` and curl) and adds the Cloudflare Access service token to forwarded `/api/*`
calls, so the dashboard can run off the laptop that serves the APIs. The password is
mandatory (fails closed) in production builds; plain `next dev` stays open. With `ACCESS_TEAM_DOMAIN` + `ACCESS_AUD` set,
Cloudflare Access signs people in instead and the middleware only verifies its signed token
(`lib/cfAccess.ts`). Runbook:
`docs/remote-dashboard.md`.

**Next.js 16 (BL-157; the bundler is in technical.md's Frontend row):** a webpack-only option
(a `webpack()` hook in `next.config.ts`) makes Turbopack refuse to build, so a loader goes under
`turbopack.rules`. `agentRules: false` stops `next dev` appending its documentation rules to
`AGENTS.md`; the short upgrade-reminder block there is `next dev`'s too (`experimental.agentUpgrade:
'security'`), so leave it. OpenNext patches Next's internals: upgrade `next` and
`@opennextjs/cloudflare` together, and load a page on `cf:preview` (with 16.5.2, OpenNext 1.20.13
built cleanly and then answered 500 on every page). `next dev`
builds into `.next/dev` and rewrites the tracked `next-env.d.ts` to import `./.next/dev/types/*`;
dev-stack puts it back only after a `start:prod` build, so after `bun run start` restore it
(`git checkout -- next-env.d.ts`) rather than committing it. Because `next build` leaves
`.next/dev` alone, `cf:build` runs beside a running `next dev`. `middleware.ts` stays (the build
warns that `proxy` replaces it): `proxy.ts` runs on Node.js only, and OpenNext's Cloudflare
adapter runs a Node proxy only on an experimental path its maintainers do not support (BL-157
Log, 2026-10-28). React 19: `useRef<T>(null)` is a `RefObject<T | null>`, so a hook or
component that takes a ref types it `RefObject<T | null>`.

## Analytics page pattern

First built on Momentum › Backtest (owner-approved from mockups, 2026-10-07; the mockups are
`backlog/assets/BL-049/` for Scores). Use it for any page that shows the result of a run:
backtests, Options Lab runs, P&L, journals, the Scores page (BL-049). Words used in prompts
and code comments are in *italics*.

1. **One sidebar.** On an analytics page (`isAnalyticsPage` in `lib/routes.ts`) the app
   navigation is an icon rail and the page uses the full width. It never adds a second
   permanent side column.
2. **Run bar.** One line at the top: the current inputs as chips (a chip opens that section of
   the settings), then reload, share, **Settings** and **Run**. Settings open in a *settings
   drawer*, `components/ui/Drawer.tsx`, from the right. Run closes it once the run has started.
3. **Headline strip.** The 4–5 numbers that decide whether the result is good, large, each with
   the benchmark's figure and the gap as a badge (`+6.5pp`, `1.78×`). Secondary metrics go on
   one line that never wraps and fades out at the edge, with "All metrics" for the rest.
4. **Benchmarks are first-class.** Every headline number is shown against a benchmark; the
   *benchmark picker* on the strip switches every comparison on the page at once without a
   re-run. The server sends all choices with the result (`result.benchmarks`);
   `lib/momentumBenchmark.ts` resolves the pick. A pick with no usable data for the run falls
   back to the run's own benchmark and says so (`view.replaced`), never silently.
5. **Hero chart.** Full width, as tall as the first screen allows (aim for two-thirds), main
   series and benchmark only; other series are added by the reader. Secondary panes (drawdown)
   are off by default behind a toggle.
6. **First-screen rule.** In a 1600×1000 window the run bar, headline strip and hero chart
   answer "is this good?" without scrolling.
7. **Follow tooltip.** A short tooltip centred about 1 cm (40 px) *below* the cursor; flips
   above near the bottom edge, clamps at the sides, and ignores the mouse (`pointer-events:
   none`) so the next point is always reachable. Click pins the full-detail card (Esc or a second
   click closes it); ← → step between events such as rebalances. The placement maths is
   `tooltipPlacement` in `lib/momentumResult.ts`; place the tooltip once per animation frame.
8. **Widgets, not tabs, below the first screen.** A scrolling grid of cards (`Widget` in
   `components/momentum/MomentumResultWidgets.tsx`): title, one-line description, actions on the
   right. A widget that does not apply to the current mode is left out, not disabled.
9. **Progressive loading.** The first screen renders from the core response alone. Widgets
   wait for the hero chart's first paint (`onPainted`), then load in the background in order,
   or at once when scrolled near (`hooks/useWidgetActivation.ts`). An expensive widget (a second
   engine run) loads only when scrolled to, with a short margin. Every widget shows a placeholder
   while loading and an error with Retry on failure (`useRunSection` and `Loaded`).
10. **Dense one-line tables.** 32 px rows that never wrap: long text is cut with an ellipsis and
    the full text is in the tooltip; figures in the mono face, right-aligned; an inline bar or a
    badge instead of a second line; "Show all" for long lists.
11. **Charts must not redraw on unrelated renders.** Anything derived from the picked benchmark
    is memoised, so a ticking timer or a settings keystroke does not redraw Plotly.

The repo-wide rules still apply: token colours only, `lib/format.ts` for display formatting,
controls from `components/ui/`, fetching through `usePolledResource` / `useRunSection`, and
the guide page updated in the same commit.

## Cross-package links

This app has **no internal package dependencies** (`package.json` declares
none) — it talks to `apps/server` exclusively over HTTP (`/api/*`, `/ws/ticks`),
never imports `@ata/server` or any `@trading/*` package directly, and never
talks to the Python `option-backtesting` service directly either (always
through `apps/server`'s Fastify proxy — see that app's `CLAUDE.md`). If a type
needs to be shared with the server, it is currently hand-duplicated in
`src/types/`, not imported from `@ata/server`.

## Utility functions worth knowing before you duplicate one

- **`src/hooks/usePolledResource.ts`** — the shared data-fetching hook. Every
  other data hook (`usePersonalities`, `usePaperTrades`, `useRegimeTags`, …)
  is built on this rather than hand-rolling another AbortController +
  in-flight-guard fetch loop; see root `technical.md`'s Key Patterns section
  for the exact bug this fixed (two hooks got stuck on "loading" forever from
  duplicated logic before the extraction). Pass `{ intervalMs }` for polling,
  omit it for fetch-once-with-manual-refresh; `{ cache: true }` is in root
  `technical.md`; `{ enabled: false }` fetches nothing (data null, loading false) for a
  resource that only exists under some setting.
- The portfolio stop (BL-095): `lib/portfolioStop.ts` is the setting (drafts stay strings; empty,
  0 or below is none; Trail SL / Lock profit / Lock and trail), `hooks/usePortfolioStop.ts` keeps it
  in the URL query (`pfstop`, `pftrail`; a copied link shows the same figures; one key set per book (a row of the Today page's Books table, `rotation/RotationBooks.tsx` over `lib/rotationBooks.ts`): `CORE_STOP_KEYS` for Adaptive Classic, ₹8,000, which the other widgets follow, and `T1_STOP_KEYS` for Adaptive Tuned, ₹9,000, `pfstop_t1` / `pftrail_t1`, and `BASE_STOP_KEYS` for the Fixed base row, ₹8,000, `pfstop_base` / `pftrail_base`, replayed through `book=base` and laid over its row only by `overlayBase`; each row's "Without the portfolio stop" block (opened from its stop cell) is `stopEffect` / `stopEffectRows` in `lib/rotationPortfolioView.ts`) with this browser's last choice
  (localStorage, read after mount) as the fallback, `hooks/useRotationPortfolio.ts` reads `/rotation/portfolio/days|day` through `hooks/useWarmingResource.ts`
  (a cold replay answers 202 "warming" or `with_stop_pending`; the hook asks again every few seconds), and
  `lib/rotationPortfolioView.ts::overlayBook` lays the stopped figures over the log rows so the
  table and calendar need no second code path. The button and its `ui/Modal` pop-up live in
  `components/optionslab/PortfolioStop*.tsx`; the Rotation page holds the one setting and passes it
  down. Only an answer matching the current source and setting (`sameTrail` compares numbers, not strings) is laid over the log;
  a list-day whose replay no longer matches the log (`matches_log` false) keeps the log's own figure and is counted (`unmatched`). The Drawdowns
  widget passes the setting to `/rotation/drawdowns` (`with_stop`, a second line and three figures);
  the page's headline and hero chart use `overlaySummary` over the forward read-out's days. The
  verdict, the intervals and "beats random baskets" always stay on the registered basis.
- `src/lib/rotationListNames.ts` — display helpers and registered weights for rotation lists;
  names come from `packages/option-backtesting/src/option_backtesting/rotation/list_names.json`,
  shared with Telegram. Keys never change
  (journal, results, API, URL); render a key as text only through `listName` / `listLabel`
  ("Adaptive (C)", for entry and journal views) / `listShort` (a corner mark), never a raw key.
  `VISIBLE_LIST_KEYS` there is the one switch for which lists any screen shows (`['C']`, Adaptive,
  since 2026-10-16; the journal, API and Telegram still carry A / B / C / REF): enumerate lists from
  it (or `isVisibleList`), never a literal list of keys, and pick a list with
  `components/optionslab/rotation/ListPicker.tsx`, which renders no control for a single list.
  The ranked pool is named `UNIVERSE_LABEL` ("Core (298 variants)"); "base" means the fixed base.
  `ADAPTIVE_CARD` titles the Rotation page's two cards only (Adaptive Classic = live list C, Adaptive Tuned
  = the T1 track's list C, `lib/rotationListCards.ts::tunedCard`); the shared JSON and Telegram keep "Adaptive".
- `src/hooks/useNow.ts` — the one ticking clock (`Date | null`, null until mounted). Every caller
  re-renders on each tick, so call a fast one in a small leaf (`components/live/LiveClock.tsx`),
  not at the top of a view.
- `src/hooks/useRunSection.ts` — a Momentum background run's result holds the core only; the
  heavy parts (trades, instruments, timeline, this week's signals, the Broad circuit card) are
  fetched when the widget showing them activates (`hooks/useWidgetActivation.ts`: near the screen,
  or in the background after the chart, in `MomentumResultWidgets.tsx`'s order): `useRunSection(runId, 'trades')` returns
  `{data, loading, error, retry}`, backed by `loadSection` in `store/momentumRuns.ts`. Render with
  `Loaded` in `MomentumResultDetails.tsx` (skeleton, error with retry, content) rather than reading
  `result.trades` directly: it is `undefined` until fetched.
- `src/lib/api.ts` — the one HTTP client wrapper; route new API calls through
  this rather than a fresh `fetch()` call site.
- `src/lib/pnl.ts` / `src/lib/format.ts` — shared P&L and number/currency
  formatting helpers (keep display formatting here, not per-component).
- `src/lib/chartTheme.ts` — the one Lightweight Charts theme config; every
  chart component should reuse this rather than defining its own colors. It
  returns `rgb()`/`rgba()` on purpose: Lightweight Charts 4.x cannot parse
  `hsl()` and throws, blanking the chart (fixed 2026-09-30).
- `src/lib/cn.ts` — the `clsx`/Tailwind class-merge helper used throughout
  `components/`.

## Source layout

- `src/components/` — one file per dashboard view/dialog (`LiveView.tsx`,
  `PersonalitiesView.tsx`, `OptionsLabView.tsx`, `PnlView.tsx`, …), plus
  `shell/` (layout chrome) and `ui/` (generic primitives)
- `src/pages/` — top-level routed pages
- `src/hooks/` — one hook per data resource, all built on `usePolledResource`
- `src/store/settings.ts` — density, defaults, notifications and the developer flag
  (Settings tab); `src/store/theme.ts` — Zustand theme store; `src/store/navigation.ts` owns the
  locally persisted tab visibility/order preferences; `src/store/momentumScores.ts` and
  `src/store/momentumScoresViews.ts` what the reader keeps on Momentum › Scores (hidden columns, the map's
  minimum stocks; saved views of the Stocks list and the strip card's open state); `src/store/momentumAlerts.ts` which alerts have popped up today (per browser; the "at most once a day" rule is `lib/momentumAlerts.ts`); `src/store/momentumSaved.ts` whether Saved runs' findings card is hidden; `src/store/momentumView.ts` the Momentum
  result layout (the headline benchmark pick, the chart's drawdown pane and week list, the full metric set). Personality/live state is
  fetched via hooks, not centralized in a store.
- `src/guide/` — the Guide's registry, glossary and Markdown pages; `components/guide/` renders them
- `src/types/` — `backtest.ts` etc. — hand-kept in sync with `apps/server`'s
  API response shapes (see Cross-package links above)
- `e2e/` — Playwright specs

## Commands

Run from the repo root unless noted:
```bash
bun run start                               # research stack: APIs + `next dev` on 127.0.0.1:5190 (UI editing)
bun run start:prod                          # same with a production build (.next-prod, BL-004): ~1 s pages;
                                            # needs DASHBOARD_PASSWORD in apps/dashboard/.env.local; rebuilds only on change
bun run --filter @ata/dashboard dev         # Next dev server (:5173), rewrites /api to :3000
# Options Lab without Postgres/Redis/apps/server: start `bun run py:api`, then
# OBT_DIRECT=1 routes /api/backtest/legwise/* and the YAML engine's presets, validate,
# coverage, runs and health straight to it (dev-only,
# off by default — the Fastify proxy stays the only production path)
(cd apps/dashboard && OBT_DIRECT=1 bun run dev)
bun run --filter @ata/dashboard typecheck   # NOT part of the root `bun run typecheck` — run explicitly (CI runs it in the dashboard job)
bun run test:e2e                            # Playwright suite — start the Next dev server first
```

                                            # needs DASHBOARD_PASSWORD in apps/dashboard/.env.local; rebuilds only on change
bun run --filter @ata/dashboard dev         # Next dev server (:5173), rewrites /api to :3000
# Options Lab without Postgres/Redis/apps/server: start `bun run py:api`, then
# OBT_DIRECT=1 routes /api/backtest/legwise/* and the YAML engine's presets, validate,
# coverage, runs and health straight to it (dev-only,
# off by default — the Fastify proxy stays the only production path)
(cd apps/dashboard && OBT_DIRECT=1 bun run dev)
bun run --filter @ata/dashboard typecheck   # NOT part of the root `bun run typecheck` — run explicitly (CI runs it in the dashboard job)
bun run test:e2e                            # Playwright suite — start the Next dev server first
```
