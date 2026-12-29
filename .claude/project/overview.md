# Project Overview

**AI Trading Agent** (`ai-trading-agent`) is a personal research workbench for Indian markets
(NSE/BSE): weekly momentum rotation, and intraday index-options strategies backtested on
collected 1-minute data. It does not place orders. Real trades are placed by hand or by the
owner's own strategies on AlgoTest. This repo logs the brokers into AlgoTest, records realised
P&L from contract notes, and measures strategies against it.

## Who uses it

The owner, plus two or three friends who see the Momentum results. There are no paying users,
and none are planned for now (`business.md`).

- **This month (from 2026-10-06):** finish the Momentum strategy to a standard the owner will
  put real money behind (BL-010, BL-001, BL-024, BL-025).
- **Next 2–3 months:** the options and momentum research workbench, used by the same few
  people, to learn what to improve (BL-028 decides whether it goes further).
- **Later, undecided:** personalities running over the backtest data (BL-023).

## Active

| Area | Where | What it is |
|---|---|---|
| Momentum | `packages/momentum-backtesting` | Weekly rotation across indices, ETFs and survivorship-free Nifty 50 stocks; Custom Index and Broad Momentum; Friday Telegram signal; forward-signal journal. Detail: the package's `CLAUDE.md` |
| Options research | `packages/option-backtesting` | YAML strategy DSL and bar-by-bar engine (golden-verified to the rupee); leg-wise AlgoTest-style backtests over daily-collected Fyers 1-minute data (`obt daily`); walk-forward, sweeps, overfitting guard; FastAPI + MCP server |
| Research database | `packages/trading-data` | DuckDB catalog + Parquet lake under `TRADING_DATA_ROOT`, shared by both research packages |
| Dashboard | `apps/dashboard` | Next.js, in five sidebar sections: Today (Overview, the morning board, and Today's picks, the rotation page), Review (Trade book, the real P&L from the contract notes: F&O, trades, money, Momentum's fills), Momentum (This week, Journal), Research (Options Lab, Momentum Lab, Commodity Lab and Replay: spot, VIX and two straddles for a collected day until live capture exists) and Ops (Jobs, Broker logins, Settings and a Guide: plain-English docs for every screen, a glossary and walkthroughs); the frozen engine's screens, Coverage and Billing sit in a hidden Archived engine section; behind `/login` when hosted remotely. Talks to the research APIs through Fastify proxies or direct rewrites |
| Broker login | `packages/broker-login` | The morning login of what Settings › Automation asks for (AlgoTest's Angel One / Finvasia, the latter on shoonya.algotest.in from 2026-12-29, Quantiply through Angel One and Shoonya), run on the Mac from 08:00 IST with GitHub Actions as the backup (BL-172), as the scheduler's `morning-open` chain (BL-234 Phase 4): each Quantiply account's clientwise MTM SL is kept and its algos switched on after its own login, then last evening's list is activated on AlgoTest. The Fyers token is refreshed by hand (no unattended login: its page has a human check and the refresh-token grant is off), from a phone after the 08:05 Telegram reminder; Kite logs in by itself with the morning logins. The always-on Momentum API and Cloudflare tunnel (launchd) carry those logins back to the Mac |
| Contract notes | `packages/contract-notes` (BL-168) | The brokers' contract notes read from Gmail each night into `TRADING_DATA_ROOT/contract-notes/` (realised F&O figures per account and session, the PDFs); the Trade book page and its analytics follow in later phases. The owner's Google Sheet is still filled by the separate `trade-analytics` repo, which this repo never touches |
| Scheduler | `apps/scheduler` (BL-012; installed, running under launchd as `com.ai-trading-agent.scheduler`) | Runs 29 recurring jobs (some of them chains, BL-234: ordered steps that fail, retry, alert and resume one by one) from one launchd-kept process — the 08:00 `morning-open` chain (the Angel One check, the logins, the Quantiply switch-on and the AlgoTest activation; BL-234 Phase 4), the 08:05 / 15:30 Fyers login reminders with a phone-login link, the 09:00 morning summary, the 15:45 `evening` chain (`obt daily`, the rotation results, the 16:00 result message and the AlgoTest and Quantiply evening uploads, BL-234), the 15:30 `close-out` chain (the Fyers re-check, the AlgoTest deploy check, the 15:40 live-results capture (BL-141), the Quantiply switch-off, the capital reading and the capture's retry), the 23:31 MCX option collection (BL-148: nearest two expiries of ten commodity roots from Fyers' /data/history, waiting for the exchange close), the gold and silver Dir forward paper tests (BL-219, BL-242: an 18:00 (gold) and 17:05 (silver) read-only spread quote on window weekdays and the 01:30 scoring of the evening just held into one hash-chained journal a rule; no orders), the contract-notes run at 00:00, 07:30, 10:30 and 15:30 (one job) (BL-168), Friday momentum (with its 20:30 forward-journal score, BL-024, and 22:00 restated-history check, BL-001; 22:15 plans and saves next Friday's orders, and 09:35 on the order day sends the one Momentum message of the week), the monthly backup, alert-only data checks (two suites, the 08:30 `morning-checks` and 17:00 `evening-checks`, BL-234) and upkeep reminders, a Saturday digest, the AlgoTest evening upload and Setup Execution of tomorrow's T1 list and its activation right after the AlgoTest login, which first sets each AlgoTest account's stop from Settings › Automation where switched on (BL-137 / BL-197; the evening list is what trades and, since 2026-11-09, what the 08:45 rotation entry records (no 09:16 re-pick, no morning message); off until `ALGOTEST_UPLOAD=on` / `ALGOTEST_DEPLOY=on`) the Quantiply algo upload, enable (the 09:19 top-up and its enable are the `morning-topup` chain) and disable (a `close-out` step; BL-139, off until `QUANTIPLY_UPLOAD=on` / `QUANTIPLY_DEPLOY=on`) and the read-only trade monitor (BL-143: margin, deploy and loss checks, off until `MARGIN_CHECK` / `DEPLOY_CHECK` / `LOSS_ALERTS=on`), and the Rotation page's Live board (BL-203: today's Adaptive picks on Angel One's bars every 5 minutes, 09:18 to 15:31) — with run history, catch-up after sleep, Telegram alerts, a loopback API and dashboard Jobs / Telegram-alerts pages; replaced the per-job launchd plists in `deploy/launchd/` |

`apps/server` stays active only as the host of the Fastify proxies (`/api/backtest/*`,
`/api/momentum/*`) and the Fyers OAuth routes; its trading engine is frozen (below).

## Frozen

Kept, type-checked and tested in CI (Razorpay included), bug fixes only, **not extended**. Unfreeze
only when a research result gives a validated edge to build on, and record that decision in
`TODO.md`.

- **Personality engine** — `apps/server/src/trading/`: the 10 personalities, 5-stage filter,
  peak detection, paper-trade execution, Clockwork benchmark.
- **Retrospection and evolution** — `apps/server/src/retrospection/`,
  `jobs/eod-retrospection-job.ts`; T-51 replay in `src/backtesting/`. Built, but only their
  presence is recorded, not an audit of their completeness (TODO 3.3.0).
- **Payments** — Razorpay orders, webhook, credits and the access gate (`business.md`).
- **The AlgoTest execution loop built on the personalities** — Telegram approval gate,
  strategy activation, signal measurement and live execution (TODO §3.1–3.4), and the later
  personality milestones (§3.7).

Delivery history for these parts: `docs/epics.md`. Task catalogue: `docs/roadmap.md`.

## Start here

| Document | What it holds |
|---|---|
| **`TODO.md`** | The single source of truth for every open work item |
| `backlog/INDEX.md` | Ideas and plans not yet committed to |
| `docs/algotest-execution.md` | Reference: the verified AlgoTest API contract, decision log, contract-notes cutover runbook |
| `docs/roadmap.md` | Reference: the T-number task catalogue and the case for and against each uncommitted idea |
| `docs/epics.md` | Permanent delivery record |

Nothing trades live from this repo. Probability scores in the frozen engine are not calibrated;
Momentum and options results count only once their validation (BL-010, BL-001) passes.

## Project File Maintenance

Update the relevant `.claude/project/` file in the same commit as the code change that affects it:

- **`overview.md` (this file):** when the product, its users, or the active/frozen split changes.
- **`business.md`:** when users, pricing, payment processors or compliance obligations change.
- **`technical.md`:** when the tech stack, commands, repository structure, conventions or
  environment variables change.

One fact lives in one file. Never duplicate across the three files.
