# Technical Context

## Tech Stack

| Area | Choice |
|---|---|
| Language | TypeScript 5.x — strict mode |
| Runtime | Bun (latest) — used for all execution, including migrations and scripts |
| Web Framework | Fastify 4.x — schema-validated routes, ~2ms p99 latency target |
| Primary DB | PostgreSQL 16 + TimescaleDB 2.x extension (required, not optional) |
| ORM / DB Access | Raw SQL via `pg` pool — no ORM. Custom migration runner in `apps/server/src/db/migrate.ts` |
| Message Queue / Event Bus | Redis 7 Streams — topics: `market.ticks`, `straddle.values`, `signals.generated` |
| Background Jobs | BullMQ (Redis-backed) — EOD retrospection batch |
| Cache | Redis 7 — sub-ms reads for price cache and personality state |
| Frontend | Next.js 16 on Turbopack, for `next dev`, `next build` and the OpenNext Worker build alike (BL-157) + React 19 (BL-157 Phase 3) + Zustand (state) + Tailwind CSS 3.x + Lightweight Charts. The in-app Guide renders Markdown with `react-markdown` + `remark-gfm` (pages in `apps/dashboard/src/guide/content`, imported `?raw`) |
| Testing | Vitest (unit + integration) + Playwright (E2E) |
| Market Data | Fyers WebSocket via `fyers-api-v3` SDK (untyped — TypeScript shim in `apps/server/src/types/`) |
| Paper Trading | Quantiply API (paper trade execution tracking) |
| VIX Data | NSE public API endpoint (polling fallback) + Fyers tick (`NSE:INDIAVIX-INDEX`) |
| Deployment | Docker Compose (dev) → Railway / Fly.io (prod) |
| Options Backtesting | Python 3.12 + `uv`, in `packages/option-backtesting` — Parquet + DuckDB cache, pydantic-validated YAML strategy DSL, bar-by-bar event engine (golden-fixture-verified to the rupee), FastAPI service + MCP server, fronted by a Fastify proxy and a React dashboard tab; walk-forward, parameter sweeps, a CSCV/PBO + deflated-Sharpe overfitting guard, a margin model, regime bucketing, and personality export are all built (M-5) — the epic is feature-complete |
| Momentum Backtesting | Python 3.12 + `uv` research engine and private FastAPI service (`mbt serve`) in `packages/momentum-backtesting`; the shared Next.js dashboard owns the Momentum frontend. Weekly index, stock, Custom Index and Broad Momentum rotation use Fyers/public-source prices and the shared local research database (`packages/trading-data`). The CLI supports fetching, backtesting, weekly signals and rebalance previews. A new Broad run defaults to the point-in-time `turnover_rank` universe (BL-036 Phase 1) and carries an extended-tags companion figure. |

## Package Manager & Runtime

- **Monorepo:** Bun workspaces — `workspaces: ["apps/*", "packages/*"]`. One `bun.lock` at the repo root covers every JS workspace. Root scripts fan out via `bun run --filter <pkg> <script>` or `bun run --workspaces <script>`; run them from the repo root unless you deliberately want to scope to one package
- **Package manager:** Bun — single lockfile (`bun.lock`) at the repo root. Do not use `npm` or `yarn`; they will create a second lockfile and conflict
- **Runtime:** Bun for `apps/*`. Four exceptions: **`packages/contract-notes` runs on Node 20** (CommonJS; its scripts shell out to `node`), and **`packages/option-backtesting`, `packages/momentum-backtesting` and `packages/trading-data` are Python/uv**, not Bun workspace members
- **CI pins bun `1.2.x`**, which *hoists*; bun 1.3+ uses an *isolated* layout for workspaces. Both read the same lockfile — verified — but they produce different `node_modules` trees. See the hoisting gotcha below
- **TypeScript:** Compiled and executed natively by Bun — no `tsc` build step for running. `tsc --noEmit` is used only for type-checking

## Essential Commands

All commands below are run from the **repo root** and fan out to the relevant workspace package(s).

```bash
# Install dependencies (single lockfile for the whole monorepo)
bun install

# Start infrastructure (PostgreSQL + Redis via Docker)
docker compose up -d
docker compose ps          # verify both show (healthy)

# Run database migrations (idempotent — safe to re-run)
bun run migrate

# Development — simulation mode (no broker credentials needed)
bun run sim                 # equivalent to SIMULATE=true bun run dev

# Development — live mode (Fyers credentials required)
bun run dev                 # watch mode with auto-reload (apps/server)
bun run start:server         # production-style start (apps/server)

# Standalone research stack (no Docker): both Python APIs + one dashboard
bun run start                # restart Momentum :8765, Options :8000, dashboard :5190 (next dev, for UI editing); the launchd-kept APIs (com.ai-trading-agent.momentum-api, com.ai-trading-agent.options-api) are restarted through launchctl kickstart, and Ctrl+C leaves them running
bun run start:backend        # restart the two Python APIs only
bun run start:frontend       # restart the dashboard only
bun run stop:research        # stop this checkout's research processes, except the launchd-kept APIs
# Same, with a production build of the dashboard (BL-004: pages ready in ~1 s, not 6-10 s).
# Builds into apps/dashboard/.next-prod, skipped when nothing changed; refuses to start without
# DASHBOARD_PASSWORD (env or apps/dashboard/.env.local). Both modes bind 127.0.0.1 only.
bun run start:prod           # APIs + `next start` on :5190; sign in at /login
bun run start:frontend:prod  # the production dashboard only; add `-- --rebuild` / `-- --port 5191`

# Hosted dashboard on Cloudflare Workers at dashboard.codifie.dev (docs/remote-dashboard.md); run from apps/dashboard, Node 22+.
# Always through these scripts: cf-build hides the repo-root .env, which OpenNext would otherwise bundle into the Worker
bun run cf:build            # OpenNext build with the root .env hidden + a check that no env was bundled
bun run cf:deploy           # cf:build, then wrangler deploy
bun run cf:preview          # cf:build, then wrangler dev on :8787
# Auto-deploy: a push to the `release` branch runs .github/workflows/deploy-dashboard.yml (needs the CLOUDFLARE_API_TOKEN secret)
bun run start:tunnel        # cloudflared tunnel run, by hand; the launchd agent com.ai-trading-agent.tunnel keeps it up (deploy/launchd/README.md)

# Dashboard dev server (Next.js on :5173; rewrites /api to the server on :3000)
bun run --filter @ata/dashboard dev

# Type-check the server (root script is scoped to @ata/server only; the
# dashboard has its own check, which CI runs in the dashboard job — run it
# explicitly if you touch apps/dashboard)
bun run typecheck
bun run --filter @ata/dashboard typecheck

# Workspace-wide
bun run --filter '*' typecheck     # packages only — NOT the root app
(cd packages/broker-login   && bun run typecheck)
(cd packages/contract-notes && bun run test)   # Jest; needs Node 20 on PATH
(cd packages/contract-notes && node run.js [--dry-run] [--day D | --from D --to D | --reparse --from D --to D [--accept-figures]] [--sessions N] [--margin-only])   # BL-168: each account's new mail since its bookmark -> TRADING_DATA_ROOT/contract-notes/ (notes, the ledger e-mails: deposits, payouts, collateral interest, margin warnings, settlements, and BL-205's daily margin statements in margin/<day>.jsonl; `--margin-only` reads just those, e.g. a backfill) (scheduler `contract-notes`, one job at 00:00, 07:30, 10:30 and 15:30); needs qpdf; never writes the Google Sheet. `node reconcile.js <sheet.csv> [--import-manual]` compares the owner's sheet with the notes (report under `contract-notes/reconcile/`)
uv run obt realised summary|days|months|trips [--extremes]|day D|margin [--days N] [--from D --to D --account broker/id --json]   # BL-168 Phase 4 (run from packages/option-backtesting): the contract-notes store as the owner's sheet (algo fees by its ROUNDUP formula, 50/100-day averages, charge/profit, profit/capital bps, drawdown, monthly and FY), round trips with their source (the live capture's fills: t1 / adaptive-core / own-algo / manual / unattributed / unknown) and MAE/MFE from the lake, day context, turnover; read-only. `obt realised margin` (BL-205, `realised/margin.py`) is each F&O account's margin per day from the stored margin statements: available, cash (funds + the collateral `realised/cash_collateral.csv` counts as cash: SGBs, G-secs, liquid ETFs) and what that supports under the 50:50 rule, the day's peak requirement (Angel One's upfront or its largest shortfall warning), the lots open together (the live capture) and the per-lot figure by day type (NIFTY / SENSEX / both expiry, normal), last N days a type, plus the collateral-interest rate. `obt realised capital` (scheduler `contract-notes-capital`, trading days 15:50) reads Angel One's free margin after the close (one guarded SmartAPI login) as the day's `closing_funds` and the next session's `capital` in `manual/<day>.json`; Finvasia's capital is typed on the page. The Trade book reads GET /legwise/contract-notes/summary|days|months|trips|day/{day}|money|momentum|margin and PUT /legwise/contract-notes/inputs/{day} (api/contract_notes_routes.py over realised/views.py; proxied at /api/backtest/legwise/contract-notes/*)

# Scheduler service (BL-012) — apps/scheduler; see its CLAUDE.md
bun run --filter @ata/scheduler jobs status    # every job: schedule, last run, next run
bun run --filter @ata/scheduler jobs run <id>  # run one job now; a chain (BL-234: `close-out`, `morning-topup`) also takes --resume (today's earlier run: steps that passed are not run again; a step cut off while running is never repeated unasked, unless it is marked `repeatAfterCut`: a data pull, scoring, an export) | --from <step-id> | --fresh
bun run --filter @ata/scheduler jobs settings [show | set <file.json>]  # BL-140: the automation settings (versioned in scheduler.db; a set also syncs the workflow's GitHub variables)
(cd packages/broker-login && node_modules/.bin/tsx src/trade-monitor.ts [--parts margin,deploy,loss] [--now] [--print])  # BL-143, read-only: the scheduler's `trade-monitor` (09:04); `--now --print` = one look by hand after 09:25, nothing sent and no once-only flag set, but its logins count toward the day's caps; it refuses to log in 09:10-09:25

# Laptop scheduler (launchd keeps apps/scheduler alive) — see deploy/launchd/README.md
deploy/launchd/install.sh    # (re)install the scheduler agent; retires the old per-job plists
deploy/launchd/uninstall.sh

# Git hooks (lefthook, installed by `bun install`). pre-push runs Biome on the changed files,
# Ruff, and the unit tests of each package the branch changes (BL-014); pytest stays in CI
node_modules/.bin/lefthook run pre-push   # run the pre-push checks without pushing

# Tests
bun run test                # unit tests in every workspace package
bun run test:unit           # server unit tests only
bun run test:integration    # server integration tests (requires Docker services running)
bun run test:e2e            # dashboard Playwright suite (start the Next dev server first)

# option-backtesting (Python) — run from packages/option-backtesting/
cd packages/option-backtesting
uv sync
./scripts/build-cache.sh   # REQUIRED on a fresh clone before pytest — see note below
uv run pytest
uv run obt ingest plan --date YYYY-MM-DD --to YYYY-MM-DD --underlying NIFTY
uv run obt ingest --date YYYY-MM-DD --underlying NIFTY
uv run obt validate strategies/B_pyramid.yaml
uv run obt run strategies/B_pyramid.yaml --from YYYY-MM-DD --to YYYY-MM-DD
uv run obt registry
uv run obt walkforward strategies/B_pyramid.yaml --is-from YYYY-MM-DD --is-to YYYY-MM-DD --oos-from YYYY-MM-DD --oos-to YYYY-MM-DD
uv run obt sweep strategies/B_pyramid.yaml --changes changes.json --from YYYY-MM-DD --to YYYY-MM-DD [--overfit --n-blocks 4]
uv run obt export-personality <run_id>
uv run obt fyers fetch [--date YYYY-MM-DD]   # daily 1m Fyers collector — same evening, expiring contracts vanish
uv run obt angel fetch [--date YYYY-MM-DD] [--underlyings NIFTY,...]   # BL-079: the same collection from Angel One (REST login, no human check); runs recorded with source angelone and the day's gaps under details.flags
uv run obt angel funds [--json]      # BL-143: the Angel One account's free margin (SmartAPI getRMS `net`), read-only, after ONE login under the same guard (source `margin`); the 09:05 margin check runs it
uv run obt angel test [--scheduled]   # ONE Angel One SmartAPI login, nothing fetched, under the guard every Angel One login shares (Test connection, this, the collector): one at a time, 60 s cool-down from the attempt's end, a refused login held 15 min unless the .env's ANGELONE_* values change (re-read from .env on every check); result in TRADING_DATA_ROOT/angelone/last_check.json; exit 0 ok, 1 failed or held, 3 refused by the guard; `--scheduled` (scheduler `morning-open`'s `angel-check` step, trading days 08:00) waits for the lock and out the cool-down
# the Broker logins page's Angel One card reads GET /legwise/angel/status and POSTs /legwise/angel/test (202 at once, the login runs in the background; api/angel_routes.py over angelone/check.py; proxied at /api/backtest/legwise/angel/*)
uv run obt fyers mcx-inventory --to D [--from 2024-10-21] [--roots A,B|all] [--refresh] | mcx-pull --roots A|all [--expiries N | --only-expiry D] [--max-requests N] [--retry-refused] | mcx-import --roots A|all [--expiries N | --only-expiry D] [--keep-staging] | mcx-audit [--roots ..] [--sample N] | mcx-report [--roots ..]   # BL-148 (MCX commodity options from Fyers' expired-F&O API, Prime; `fyers/mcx.py`, `mcx_lake.py`, `mcx_audit.py`): `mcx-inventory --refresh` asks the expiry and contract APIs (metadata only), freezes the manifest under TRADING_DATA_ROOT/raw/fyers-expired/mcx/ and prints requests, hours and free disk (no flag = show the last manifest); `mcx-pull` caches one raw response per contract with 20 threads sharing one paced client (8/s, 450 in any 60 s; one request takes ~1.3 s, so a serial loop reaches only a tenth of the limit), resumable, stops cleanly on a rate limit, a refusal run or the budget; `mcx-import` stages each fully cached expiry (`TRADING_DATA_ROOT/staging/mcx/`, not backed up) and writes a lake day only when every expiry that could hold rows of it is staged (asset=option, existing rows win; instruments exchange MCX, underlying `MCX:CMD:<root>`, vendor alias the Fyers symbol, no lot size; symbol masters under vendor `fyers-mcx`; one ingest run per root) and judges the days with the MCX session; `mcx-audit` (read-only; exit 1 on failure) = duplicate or out-of-order minutes, negative values, bars after expiry, a seeded raw-to-lake comparison and per-contract coverage CSVs beside the manifest, with the vendor's own impossible bars listed, never repaired; `mcx-report` = cache states, rows, bytes per expiry and a size projection
uv run obt fyers mcx-futures --roots A,B [--pull-only]   # BL-218: the future each MCX option expiry settles on (the first futures expiry on or after the option's; GOLDM's options sit on the next month's future, SILVERM's futures are two-monthly), one request per option expiry over the 100 days ending 10 days after it, from the expired API (Prime), or the history endpoint for a future not expired yet once its window has ended; raw under raw/fyers-expired/mcx-futures/, bars to lake/bars_1m/asset=future/underlying=<ROOT> (rerun rewrites only its own futures' rows), and the contract calendar TRADING_DATA_ROOT/mcx/calendar-<ROOT>.json (each manifest option expiry and its future). The legwise engine runs CRUDEOILM / NATGASMINI / GOLDM / SILVERM on a 09:00-23:54 grid, the nearest expiry and its future (as spot) read from that calendar (legwise/market.py `session`, `mcx_calendar`); their lot sizes and strike steps are in reference data
uv run obt mcx-forward score [--session D] [--dry-run] [--no-telegram] [--rule R] | spread [--day D] [--rule R] | status [--rule R]   # BL-219 (`mcx_forward.py`): the forward paper test of GOLDM Dir in the expiry week; `score` extends the gold contract calendar from the live MCX master, then journals every window session (the last 5 before an option expiry from 2026-11-27) that has collected option bars, simulating the frozen BL-218 rule (fetching the settling future's day through /data/history) into the hash-chained TRADING_DATA_ROOT/mcx-forward/goldm-dir/journal.jsonl with one private Telegram line each (exit 2 = no Fyers token); `spread` reads the live bid/ask at 18:00 into mcx-forward/goldm-dir/spread/<day>.json (Fyers quotes; with no usable Fyers token one guarded Angel One login reads them instead, `--no-angel` to refuse that, the file's `source` says which; outside a window it logs in nowhere and exits 0); `status` prints the totals by expiry against the registered pass rule and verifies the chain; scheduler `mcx-forward-spread` (weekdays 18:00) and `mcx-forward-score` (Tue-Sat 01:30, group catalog); places no order. BL-242 (`Rule` in `mcx_forward.py`): a second frozen rule, `silverm-dir-before` (SILVERM Dir `dir|entry=17:05|strike=ATM|sl=21|reentry=none|exit=close`, the week before the expiry week E-9..E-5 counted in sessions, so a window is scored on the expiry night, from the 28 Dec 2026 expiry; same pass rule), with its own journal under `mcx-forward/silverm-dir-before/`; a bare `score` and `status` run every rule, a bare `spread` reads gold's only (each rule has its own entry minute); scheduler `mcx-forward-spread-silver` (weekdays 17:05)
# the dashboard's Commodity Lab reads GET /legwise/mcx/overview (each mini's next expiry from the contract calendar and the lake's collected days) and /legwise/mcx/forward (one block per forward rule, BL-219 gold and BL-242 silver: the journal, its chain check, totals vs the pass rule, the coming window, the spread snapshots); api/mcx_routes.py, read-only; proxied at /api/backtest/legwise/mcx/*
uv run obt fyers mcx-daily [--session D] [--roots A,B|all] [--expiries 2] [--no-wait] [--dry-run]   # BL-148 Phase 4 (`fyers/mcx_daily.py`; scheduler `mcx-collect`, weekdays 23:31): the nightly MCX collection from Fyers' /data/history (any plan, no Prime): every strike of each root's nearest two expiries (the expiring ones first), one request a contract from its last stored day (else 99 days back, so the first run fills each live contract's whole life), 1-minute bars with OI; waits for the close, read from the data not a calendar (it looks at 23:31 IST at the nearest future's last bar: before 23:30 the session closed at 23:30, else it waits on to 23:56; MCX's switch between the two closes was 10 Mar / 3 Nov in 2025 but 18 Mar / 30 Oct in 2026, so no US-clock rule holds); a day file keeps every row of the instruments it did not fetch and replaces the fetched ones' (idempotent), never touches an expired contract, repairs or fills nothing; raw responses to raw/fyers/date=<session>/mcx-<root>-<expiry>.jsonl.gz; one ingest run per root (dataset `mcx_options_daily`) and the days judged; status ok / partial (a few requests refused, none expiring by the session) / no_session (no option bar and no future bar: the exchange was shut) / failed (an expiring contract refused, over 5% of requests refused, most contracts unmatched at Angel One, or no option answered on a day the futures traded); with no usable Fyers token (or `--source angelone`) it collects from Angel One instead (`angelone/mcx.py`: one guarded login, OI divided by the lot size, starts the day after the last stored day and looks back 3 days at most, so it never replaces a Fyers day; the next Fyers run overwrites its days for live contracts); `--dry-run` asks and logs in to nothing; exit 0 done, 1 failed, 2 no source could log in
uv run obt fyers mcx-compare [--roots ..] (--expiry D ... | --from-expiry D) [--since D]   # BL-148 Phase 5 (`fyers/mcx_compare.py`): for expired expiries whose expired-API answers are cached by `mcx-pull` and NOT imported, the lake's bars from the nightly `/data/history` collector against that raw answer, minute by minute and field by field (rows on both sides, only in History, only expired, differing fields with counts, largest gaps and examples, share identical; days the Angel One fallback stored are left out; compared from the collector's first night); writes raw/fyers-expired/mcx/compare-<root>-<expiry>.json/.csv, never the lake; run while Prime lasts: `mcx-inventory --refresh --to <today>`, `mcx-pull --roots R --only-expiry D`, then this
uv run obt fyers history [--underlying NIFTY] [--from D] # backfill index + India VIX 1m history (resumable; any time — indexes never expire)
uv run obt fyers history --symbol NSE:RELIANCE-EQ --name RELIANCE --asset stock [--from D --to D --force]  # BL-153: ONE Fyers symbol's 1m history instead (another index, or a share as asset=stock) into bars_1m/asset=<asset>/symbol=<name>/; the name is a folder name (capitals, digits, & - _); --force rewrites the days in the range (a truncated file); not with --underlying
uv run obt fyers expired-options --from D --to D --underlyings NIFTY,SENSEX [--plan] [--max-requests N] [--only-expiry D] [--all-days] [--retry-refused] [--allow-short]   # fill option days with no file from Fyers' expired-F&O API (Prime: 10 candle requests a day on Standard); --plan lists metadata and request counts, downloads no candles; resumable from raw/fyers-expired/ (a day is merged only with every expiry it needs, and held while one it may need has not expired unless --allow-short; a contract refused for itself is listed and skipped, --retry-refused asks again; a rate limit, no access to the API, refusals that a contract which answered before confirms are about the account, or a rejected token stops cleanly, exit 2 / 1); afterwards `obt legwise rerun` (and `obt rotation update --day D` for the repaired days)

# trading-data (Python) — the shared local database; run from any package that depends on it
uv run tdata init           # create TRADING_DATA_ROOT (~/TradingData) + catalog, load reference data
uv run tdata status         # where it lives, rows/days per view, ingest runs, reference-CSV drift
uv run tdata reference sql "INSERT INTO ref_lot_sizes VALUES ('NIFTY', 75, DATE '2027-01-01')"  # edit + re-export CSVs
uv run tdata backup --to /Volumes/<disk>/TradingData   # monthly (scheduler `backup`); lake/, raw/, contract-notes/ (no decrypted PDFs), rotation/ and the catalog; a file goes when its size or mtime changed (rules: packages/trading-data/CLAUDE.md)
uv run tdata mount          # attach TRADING_DATA_IMAGE if the root's volume is not mounted (idempotent)
uv run tdata vendor import --from "/Volumes/RAHUL'S SSD/Stock Market Data/parquet/options" --unit nifty  # BL-034: vendor options history -> lake (resumable; Fyers days never overwritten); import-index <csv> --symbol NIFTY for spot / INDIAVIX
uv run tdata derived rebuild [--day D] [--force] [--check]  # 5-minute chain snapshots, straddle series, IV tables from the lake (BL-034 Phase 3; NIFTY+SENSEX)
uv run tdata reference derive-expiries  # rebuild the real expiry list per index from the lake (prints gaps) + re-export CSVs
uv run tdata quality rebuild  # re-judge every lake day -> data_quality (usable / excluded + why); `quality status` summarises; `quality export` rewrites the lock-free verdict file the engine reads
uv run obt legwise run strategies/legwise/*.yaml [--trades] [--include-excluded] [--bars 5m]   # AlgoTest-style leg-wise backtests over that data; skips (and counts) days data_quality excludes
uv run obt legwise rerun    # re-run every strategy over every collected day and save (after editing a strategy)
uv run obt rotation update [--day D]   # BL-058: run the 298 rotation variants over a collected day, store results (idempotent; default day = the newest collected day not yet stored; scheduler 19:45)
uv run obt rotation pick [--dry-run] [--with-t1] [--no-telegram]  # record lists A / B / C / REF before 09:17, hash-chained, from LAST EVENING'S LIST (owner, 2026-11-09: the evening is the source of truth; no 09:16 re-pick and no morning Telegram message, only a private alert when it fails): it ranks with the evening's VIX stand-in (`pick.evening_vix`: the previous session's India VIX close in the lake, else its stored open; the entry's `vix_source` says `close D` / `open D`), the same input `tomorrow.expected_picks` used, and when the list the evening message saved for the day (`rotation/result-notifications/<day>.tentative.json`, `result.read_tentative`) still differs (results changed overnight) the saved list is recorded in list C with the re-score kept under `rescored`; the entry carries `picks_from: evening` and `evening_list: {status: matched | replaced | not saved, sent_on}`; every reader of a day's picks reads the journal through `rotation/entries.py`, which from 2026-11-09 lays the saved evening list over list C of an entry recorded before this rule (in practice 2026-11-09 itself, picked at 09:16; an entry with `picks_from: evening` is read as recorded, and `result.save_tentative` never rewrites the list of a session that already has an entry, so a `result --force` resend cannot move a recorded day; the file and its hashes unchanged); the AlgoTest and Quantiply evening exports (`algotest-export` / `quantiply-export --next`, `algtst_export.preview_picks`) take that saved list and nothing else: with none saved they exit 2 and are retried, never ranking on their own (2026-12-16); `algotest-export --only-missing` exports again when the export differs from the saved list, and `strategy-deploy.ts --morning` activates nothing for a list whose export differs from it, has none saved, or whose AlgoTest copy was uploaded with other content (`broker-login/src/saved-list.ts`); the evening chain tries a missing T1 day and its message once more before the uploads; `--with-t1` records the T1 track's entry after the live one (storing T1's missing results first when that is why it cannot be ranked); `--dry-run` writes nothing, not even the T1 catch-up; the 09:15 live VIX read (Fyers, Angel One fallback) was removed; days to expiry are weekdays, not calendar days (BL-109), from the listed contracts (scheduler `options-rotation-pick` 08:45, caught up to 09:15; never late-recorded silently); from 2026-10-19 on a day exactly one index expires Adaptive (C, live and `--track t1`) takes only that index's strategies (BL-122, `rotation/expiry.py`; `ROTATION_EXPIRY_ONLY_FROM=YYYY-MM-DD|off` moves or disables it); from 2026-10-30 on a day NIFTY does not expire, T1's Adaptive holds at most one SL150% Widesl `N_wide-t1s4` (BL-192, `rotation/sl150_cap.py`; `ROTATION_SL150_CAP_FROM=YYYY-MM-DD|off`)
uv run obt rotation result [--no-tomorrow] [--wait-until HH:MM] [--not-before HH:MM] [--soft-fail] [--force]  # BL-125: ONE short Telegram message after the evening run: Tuned Adaptive only (T1; owner, 2026-12-16: Adaptive Classic is still scored, saved and traded, not listed): the day's net paper gain (one lot per strategy, after costs and, from 2026-10-30, 0.5% slippage on every fill, read from the results' slippage copy (`rotation slippage-fill` below; `rotation/slippage.py`); the ranking never reads it; a day whose pick cannot be copied goes out unslipped and leaves the label off) and tomorrow's strategies in full under `➡️ <day>` (no longer called tentative: it is the list that session records and trades, 2026-11-09; saved with its DTE and expiry rule for the next morning's entry and the live board), the session's DTE under it (settings in words; `rotation/messages.py`). Needs both lists' results: before `--wait-until` (IST) T1 results still missing = nothing sent, exit 2 (retry); after it the message goes with `Tuned Adaptive (In Testing phase) · result not ready` and a later run sends T1 on its own, to both chats. Per-destination sent markers (`.sent`, `.group.sent`, `.t1.sent`, `.group-t1-owed.sent`, `.group-t1.sent` under `rotation/result-notifications/`; a pre-BL-125 `.sent` still covers owner + group) and a per-day `flock` around decide-send-mark make retries and overlapping runs safe; a T1 that cannot be read at all is `result not ready`, never a failed Adaptive result; the owner's message goes first and a failing group copy is retried on its own, never holding back the owner's T1 follow-up; a T1 that cannot be read alerts the owner; `--not-before` sends nothing earlier than that time (the evening run's last step, so a late retry still sends), `--soft-fail` alerts and exits 0; the group gets the owner's message without the live-vs-paper lines, T1 included (2026-10-28); both copies then carry `📅 Paper profit` (T1, one lot per strategy, `rotation/month.py`): the month so far from 2026-11-01 and the average a day over the last 10 and 30 market days with days won (owner, 2026-12-16; the account's real month is no longer in the message); after it, both copies carry T1's drawdown now against the last two years in two lines (`rotation/standing.py`: rupees below its running high and from which day, and the share of the last two years' days that were as bad or worse, saying when the stored data covers less; the series it read is rewritten to `rotation/track_t1/standing.csv` (day, net, running total and high, drawdown, picks), and `obt rotation standing [--day D] [--no-save]` prints them any time with the detail (share under water, deepest, the depth 25 / 10 / 5 % of the days reached, the basis); the message's own paper basis, picks before the T1 journal re-derived; owner, 2026-11-04; left out when T1's day is not in or on any failure); each figure also as a % of its capital from Settings › Automation (a list: the accounts that upload it; the account: every account's capital; owner, 2026-10-29); the owner's copy ends under `🔒 Only for you` with the live lines and (BL-205, `rotation/margin_lines.py`) one margin line per account a row uploads to, fits or short: tomorrow's lots × the most a lot needed on the last N days of tomorrow's type (`realised/margin.py`) + the buffer (Settings › Automation `margin`, 10% and 6 days), against the free margin (Angel One's 15:50 reading, else the newest statement plus today's capture P&L), Shoonya capped at twice its cash under 50:50, plus the cash an account lacks for the 50:50 half; never holds the message (scheduler `options-rotation-result` 16:00, retried to 16:35; also the last step of `options-evening` and the first and last steps of the 21:00 job)
uv run obt rotation slippage-fill [--day D]   # owner 2026-10-30: copy every stored result (Core-298, each track's, the base's Dir) not yet in its 0.5% slippage copy, `<results folder>/slip-0.5/<variant>.csv` (`rotation/slip_store.py`: each day simulated once as stored and every fill moved 0.5% against the trade, `qty x 0.5% x (entry + exit)` per trade taken off the stored row (never simulated again with slipped prices: a trail step or re-entry level that a fill 0.5% away moves can fall on the other side of a bar and the whole day diverges, which until 2026-11-17 turned a -3,595 pick into +2,476 in the 16:00 message); never rewrites a stored result or a copied day); `rotation update` and the base's scoring copy their new day themselves; exit 1 when a day or file could not be copied. Read by the evening message and, with `?slippage=0.5` (else `0`, anything else a 422), by every GET under /legwise/rotation and /legwise/correlation (`api/slippage_middleware.py` sets `store.slipped` for the request) except /explain, /ic and /live, which always read the stored figures; the ranking (`pick`, the lot plans' and Daily log's re-derivations) always reads with `store.slipped(0)`. The dashboard's Rotation pages send it while their Slippage switch is on (the default)
uv run obt rotation verify [--track t1] | show        # re-compute the chain (the live journal, or the T1 track's) | recent entries with each list's P&L once scored
uv run obt rotation triggers [--day D]  # BL-083: score the day's intraday triggers (event vs placebo simulations); also run by `rotation update`, isolated
uv run obt rotation triggers-show        # event minus placebo per trigger and template over every scored day (forward, unseen days only)
uv run obt rotation readout [--from D --to D] [--json]  # BL-058: the registered 60-day read-out: per list gross, ₹ per lot-day, drawdown, share of random baskets beaten, and list minus REF / minus the fixed base with a 5-day block-bootstrap 90% interval; forward entries only, read-only
uv run obt rotation update --track t1 [--backfill] [--soft-fail] | pick --track t1 | track-readout --track t1  # BL-113: the T1 parallel track (Core-298 + strategies/rotation_t1/, Adaptive only): its results and journal under TRADING_DATA_ROOT/rotation/track_t1/, private Telegram labelled T1 TRACK, the 60-day read-out vs the live Adaptive; scheduler: last step of options-evening (15:45, `--soft-fail`: a failure alerts and exits 0), `options-rotation-t1-update` 21:00 as the catch-up (a soft `result` first, then a strict update, retried at 22:00 / 23:00, then `result`), and inside `pick --with-t1` when its missing results are why T1 cannot be ranked
uv run obt rotation base [--backfill]    # BL-058: the owner's fixed base (2 x Widesl OTM1 09:17 + 1 x Dir ATM 09:24): score its Dir leg (also run by `rotation update`, isolated) or show its series
uv run obt rule validate rule.yaml      # BL-120: check a rule strategy and read it back in plain words (runs nothing)
uv run obt rule test rule.yaml [--period learning|confirmation|both] [--open-all] [--tries K]   # events vs placebo vs random time, after charges; every test is counted in the ledger; confirmation is locked until `obt rule reveal <hash>` (or --open-all: exploratory)
uv run obt rule ledger                  # every rule test run, with the running count
# the Options Lab › Rotation page reads GET /legwise/rotation/overview and /summary (api/rotation_routes.py; proxied at /api/backtest/legwise/rotation/*), the same code as `rotation readout`; `/summary` takes `lots=1..10` (rupee totals at that many lots a strategy, display only: per-lot figures and the verdict unchanged; the page asks for 1, as do `/log`, `/day/{day}`, `/portfolio/*` and `/drawdowns`) and `track=t1` (the T1 journal, list C, plus its latest `baskets`; vs REF omitted); anything else is a 422
uv run obt rotation corr [slot:0917 | N_*_0917 | family:dir kind:legwise | all]  # BL-090: correlation of the strategies' daily P&L, loss-day overlap, basket drawdown, rolling drift; any strategy with results is found, no list to edit (--json/--csv, --from/--to)
uv run obt heatmap build [-u NIFTY | --stocks] [--from D --to D] [--force]  # BL-094: ATM short-straddle grid (entry time x exit x SL) per day, stored under TRADING_DATA_ROOT/heatmap/; `show NIFTY --view time_sl --day D [--exit 15:15]` prints a view, `list` what is stored; the Options Lab Heatmap page (Explore data) reads GET /legwise/heatmap* (proxied at /api/backtest/legwise/heatmap*)
uv run obt rotation portfolio-warm [--from D --to D]  # BL-095: replay every list-day's baskets once so the Rotation page's portfolio stop is fast the first time; fills the disposable path cache (ATA_PORTFOLIO_CACHE_DIR), read-only, not scheduled
# the portfolio stop (BL-095) reads GET /legwise/rotation/portfolio/day|days (api/rotation_portfolio_routes.py over rotation/portfolio.py; proxied at /api/backtest/legwise/rotation/portfolio/*) and /legwise/rotation/drawdowns?stop=&trail=&lots=; `/portfolio/day|days` also take `track=t1`, `lots` and `book=base` (the fixed base booked like a list, rows keyed `BASE`, from the registered first day; `matches_log` against its stored results); /days answers 202 {"status":"warming"} past 20 s of a cold replay (the work carries on; the dashboard asks again)
uv run obt rotation lot-plans [--book core|t1] [--json] [--last N]  # BL-135: As picked / Dir Boost / Duo for one book's Adaptive picks, forward from 2026-10-19 (net after brokerage, day status, the 60-day read-out); read-only. The Rotation page's "Lot plans" card reads GET /legwise/rotation/lot-plans?book= (api/rotation_lot_plans_routes.py; proxied at /api/backtest/legwise/rotation/lot-plans)
uv run obt rotation algotest-export [--book t1|core | --from-settings] [--day D] [--preview | --next] [--only-missing] [--wait SECONDS] [--variants a,b] [--dir-boost/--no-dir-boost] [--out DIR]  # BL-137: the day's Adaptive picks (journal entry; --preview = the evening's expected picks) as AlgoTest .algtst files + a zip, named `T1 · <variant>` (Buy add-on `· add-on`); default folder TRADING_DATA_ROOT/rotation/algotest/<day>/<book>/; uploads nothing; a setting with no AlgoTest-verified form is refused by name (`legwise/algtst.py`); under `--from-settings` the Buy add-on picks are left out of a list's export when no row that uploads it has the add-on on (BL-140 Phase 4: the uploaders, deployers and checks all read the export; one export serves every account of a platform, so mixed settings keep it and say so); BL-183: the picked Dir at 2 lots with its MTM SL doubled on a non-expiry day (on AlgoTest the export keeps the 1-lot figure: AlgoTest scales it by the leg lots itself) when every row uploading the list has Dir ×2 on (`rotation/live_lots.py`; the manifest records `lots` and `dir_boost`; the `morning-open` chain's Quantiply switch-on raises the clientwise MTM SL by the Dir's stop); BL-209: with Settings › Automation's `splitT1` on and both AlgoTest rows uploading T1, the T1 export is split across the two accounts (`rotation/account_split.py`: the odd pick on each, the like pair one per account at 2 lots, the re-entry one and the add-on on Shoonya), every copy either layout needs, a copy above 1 lot named `T1 · <variant> · ×2`, the manifest's `accounts` / `alone` saying which account trades which; `strategy-deploy.ts --morning` activates a split list per account (BL-209 Phase 3, 2026-11-06): the one-lot strategy on each account with that account's Quantity Multiplier set on the Activate sheet, not the `· ×N` copies; every export made `--from-settings` records the Settings › Automation version it was made under (`settings_version` in the manifest), `--only-missing` exports again when what the export reads has changed (`settings_layout`: the split, an AlgoTest row's list, Dir ×2 or add-on, the day-type rules) and only restamps the version after any other save, and the morning activation refuses an export of another version
uv run obt rotation quantiply-export [--book core|t1 | --from-settings] [--day D] [--preview | --next] [--wait SECONDS] [--variants a,b] [--dir-boost/--no-dir-boost] [--out DIR]  # BL-139: the day's Adaptive picks as Quantiply `POST /algos` bodies, one per pick, for the session's weekday only, named `Core · <variant>` / `T1 · <variant>` (Buy add-on `· add-on`), with the owner's execution settings (limit orders, product D); default folder TRADING_DATA_ROOT/rotation/quantiply/<day>/<book>/ plus `latest-<book>.json`; `--from-settings` (BL-140) exports every list the dashboard's Settings › Automation gives Quantiply; uploads nothing; a setting with no captured Quantiply form is refused by name (`legwise/quantiply.py`); `packages/broker-login`'s `src/quantiply-upload.ts [--broker angelone|finvasia] --from-settings --mode evening|topup [--apply]` creates them over that account's API; under `--from-settings` the Buy add-on picks are left out of a list's export when no row that uploads it has the add-on on (BL-140 Phase 4: the uploaders, deployers and checks all read the export; one export serves every account of a platform, so mixed settings keep it and say so)
uv run obt rotation live-compare [--day D] [--json]  # BL-141: the day's live results (TRADING_DATA_ROOT/rotation/live/<day>.jsonl, written by packages/broker-login's `src/live-capture.ts [--day D] [--only algotest|quantiply] [--force] [--no-backfill] [--soft-fail] [--dry-run] [--out FILE]`: scheduler `live-capture` 15:40, one attempt, also back-filling the last 5 trading days that miss a section, and `live-capture-retry` 15:55, which reads only the sections not yet read and alerts once when the day is still not captured; every strategy that ran on each platform + broker row the automation settings have on, the tool's or discretionary, GET calls only; both platforms keep a day's results after its strategies are deleted, so `--day D` reads any past day) beside paper per lot: slippage = live/lot − paper/lot after the same costs, signed (+ live did better), % of the premium at the first entry where fills are known; copies are lots, Core and T1 copies of one variant apart; a copy that did not trade, one with open legs and an off-slot one (first fill away from the entry minute) are listed apart, as are discretionary rows; exit 2 when the day was not captured. The owner's 16:00 result message carries its lines (never the group's copy) once `rotation/live/` exists; it is a snapshot (a later capture is in this command, not resent); the Rotation page's Live vs paper card reads GET /legwise/rotation/live?from=&to= (api/rotation_live_routes.py over live_compare.compare_range: every captured day, running totals per platform + list, slippage by shape; proxied at /api/backtest/legwise/rotation/live)
uv run obt rotation live-board run [--every 300] [--until 15:31] | refresh [--lots] [--json] | show [--day D] [--lots]  # BL-203: today's Adaptive picks (Classic and Tuned: last evening's list for the day, `result.read_tentative`, else list C of each journal; owner 2026-11-09; the book's `picks_from` says which) run through the legwise engine on Angel One's 1-minute bars so far (`rotation/live_board.py`): per index its bars and VIX, only the contracts each pick asks for, plus, once, the strike band of a closest-premium pick (BAND strikes beyond the range up to its entry), kept in memory so a refused strike is asked for again on its own; a pick still missing one is `unconfirmed` and shows no figure (2026-12-29); a refusal slows the day's later requests to at most 1.2 s; open legs marked at the last complete bar; a lot each and at the lots each Settings › Automation row trades; a 0.5% slippage copy. Writes only `TRADING_DATA_ROOT/rotation/live-board/<day>.json` (+ state, loop heartbeat, the button's request), never the lake. `run` is the scheduler's `rotation-live-board` (trading days 09:18, one Angel One login a day held in memory, the guard's lock taken only while reading via `angelone.check.held`; exit 3 = refused login); `refresh` asks a running loop, else one guarded login. The Rotation page's Live board card reads GET /legwise/rotation/live-board and POSTs /legwise/rotation/live-board/refresh (202; the guard's 409 / 429 pass through; api/rotation_live_board_routes.py; proxied at /api/backtest/legwise/rotation/live-board*)
# the Books table's history columns, its window picker and the two cards under it read GET /legwise/rotation/beats/compare (api/rotation_beats_routes.py over rotation/beats.py `compare`; proxied at /api/backtest/legwise/rotation/beats/compare): Adaptive Classic and Tuned against the fixed base on the days all three have, per window (60 sessions, 6 months, 1 year, 2 years, all): the gap in ₹ per lot-day with a 90% block-bootstrap range (the read-out's), the share of days ahead, each book's edge over random in standard deviations (total minus the random baskets' mean over their spread), and the drift alarm (`ALARM_WINDOW` 60 sessions, `ALARM_BELOW` −₹500, two sessions in a row; evaluated on request, nothing is sent); the same module's `windows(book)` behind GET /legwise/rotation/beats?book=core|t1|base gives the share of random same-shape baskets (the registered read-out's draws, `readout.random_day`) a book's cumulative gross is above for the last 60 sessions, 6 months, 1 year, 2 years, the whole record and the journal-recorded days; picks are the journal's (late entries left out, as the read-out does) and, before it, the 09:16 rule re-derived (`candles.picks_by_day`, no BL-122 rule); a cold request answers 202 warming (rotation/warm.py), then is cached on the journals' and day list's modified times
# the Rotation page's "Day by day" card reads GET /legwise/rotation/candles?book=t1|core|base&from=&to=&lots=1..10&stop= (api/rotation_candles_routes.py over rotation/candles.py; proxied at /api/backtest/legwise/rotation/candles): one candle a day on the book's running total from the replayed minute path under its book stop (T1 ₹9k, Classic and base ₹8k, per lot of the book; `stop=` empty = none), each pick's result and label, the share of 2,000 random same-size baskets from the book's pool it beat (cut at the same stop when they ended below it), each day's drawdown and the accounts' live results per lot from the 15:40 capture, and the depth 25 / 10 / 5 % of the days reached; last two years by default; a cold request answers 202 warming (rotation/warm.py)
uv run obt rotation daytype [--day D | --next] [--write] [--json]  # BL-211: a session's day type, its weekday and each index's weekdays to expiry (the labels of the day's rotation entry, `rotation/day_type.py`); `--write` keeps `TRADING_DATA_ROOT/rotation/day-type/<day>.json`, which the TypeScript jobs read (`broker-login/src/day-type.ts`, asking this command when the file is missing, from the calendar, or has an unknown label). Settings › Automation's day-type rules (`rules` in the settings: an account row trades another list when one index has so many weekdays to expiry, or on a weekday; first match wins) are resolved per session by `automation_settings.read_for_session(day)` / `automationForSession(session)`: the next session for the evening exports, uploads, margin block and evening deploy, today for the morning activation, checks and live board; a rule on an unknown label stops the job (`DayTypeUnknown`). The page's "What trades" preview reads GET /legwise/rotation/day-type (api/rotation_day_type_routes.py; proxied at /api/backtest/legwise/rotation/day-type)
uv run obt rotation corr-list | corr-pick slot:0917 --k 3 --max-corr 0.6 [--require N_wide_0917]  # what has results | a basket none of whose members are alike (diagnostic, in-sample)
uv run python scripts/rotation-daylog-demo.py [--root DIR --port 8123 --no-serve]  # BL-058 Phase 4: a SYNTHETIC rotation store (298 variants, genuine hash-chained entries, every day state) served on :8123, to look at the Daily log before the journal has entries; pin dashboard to it with OBT_DIRECT=1 OBT_DIRECT_API_URL=http://127.0.0.1:8123
# the rotation page's "Why this pick?" and "Does rank predict results?" read GET /legwise/rotation/explain?day=&list=&top= and /legwise/rotation/ic?from=&to=&list=&mode=forward|research (api/rotation_explain_routes.py over rotation/explain.py and rankic.py; proxied at /api/backtest/legwise/rotation/*); read-only: the breakdown is rebuilt from the stored results and checked against the journal entry
uv run obt nse fo-fetch [--from 2019-01-01 --to D] [--weekends] [--interval 1.0] | fno-build | fno-report [--full]   # BL-226 (`nse/fo_bhavcopy.py`, `nse/fno_universe.py`; the reader BL-107's daily job will share): NSE's daily F&O bhavcopy (old format to 2024-07-05, UDiFF from 2024-07-08, one schema) and ban list from NSE's public archive into raw/nse/fo-bhavcopy|fo-secban/ and lake/eod/fo_bhavcopy/date=D/ (resumable from a manifest; a 404 older than 5 days = no session); `fno-build` derives lake/eod/fno_universe/{members,spells,lots,bans}.parquet (a stock is on the F&O list on a day its futures are listed; lots stated in UDiFF, derived before it, 99.1 % equal to NSE's stated lots); Momentum's Broad engine reads members as `broad_universe="fno"` (research only, `categories/fno.py`)
uv run obt daily            # the evening routine (Fyers when its token works, else Angel One, BL-079; a Fyers login later repairs Angel One days): fetch the last closed session (+ nearest/next futures), judge it (data_quality), build its derived tables, run every strategies/legwise/*.yaml, save, summarise + Telegram with verdicts and IV percentile (--no-telegram)
uv run pytest tests/golden/test_legwise_scenarios.py  # 30 frozen-input exact-output scenarios
uv run python scripts/update-legwise-goldens.py       # check-only; --accept-results after reviewing an intentional correction

# option-backtesting FastAPI service (loopback-only, port 8000) — from repo root
bun run py:api               # equivalent to: cd packages/option-backtesting && uv run obt-api
# The Fastify proxy (BACKTEST_API_URL, default http://127.0.0.1:8000) is the only
# public-facing surface in front of it — see apps/server/src/server/routes/backtest.ts.

# momentum-backtesting (Python) — run from packages/momentum-backtesting/
cd packages/momentum-backtesting
uv sync
uv run pytest
uv run mbt login            # browser login; caches today's Fyers token in data/ (never printed)
uv run mbt token-status [--probe]  # where the token would come from and when it expires; --probe also asks Fyers (read-only profile call) and is "not ready" for a rejected token or a .env one with no known expiry (the 09:00 morning summary's Fyers line, BL-143)
uv run mbt fetch            # daily history from 2016 -> data/weekly_closes.csv + .xlsx
uv run mbt fetch --no-fyers # only the public sources (cash NAV, silver); every series not fetched keeps its stored history
uv run mbt compare         # rank-and-rotate backtest, off/ranked/filter modes -> data/backtests/
uv run mbt serve           # private Momentum API on 127.0.0.1:8765
# BL-227: Momentum › Options overlay reads GET /api/options-overlay/strategies and POST /api/options-overlay/jobs (202; poll GET /jobs/{id}) and, for its Fresh starts card (the settings started afresh every 1/3/6 months for 1-3 years, `options_overlay.starts`), POST /api/options-overlay/starts/jobs (poll GET /starts/jobs/{id}) on it (options_overlay.py: calls on a Broad favourite re-run with broad_universe=fno, puts on the weakest down-trending F&O stocks, the mirror pool, market switch, both sides; one lot / premium per stock / share of capital; reads the F&O lake that `obt nse fo-fetch` writes); proxied at /api/momentum/options-overlay/*; BL-229: `mbt overlay-sweep <grid.json> [--workers N] [--dry-run]` runs a grid of those settings, resumable (a failed run is asked again), results under <data>/overlay-sweeps/<name>/ (`overlay_sweep.py`); the page's Sweeps table reads GET /api/options-overlay/sweeps and /sweeps/{name} (one row a run; the test window is opened on purpose)
uv run mbt journal show    # forward-signal journal (BL-024): every weekly signal as recorded
uv run mbt journal verify  # check no journal entry was changed, removed or reordered
uv run mbt saved merge [--apply]  # BL-052: fold saved runs with the same normalised settings into one strategy each (dry run by default; deletes nothing)
uv run mbt saved split-fridays [--apply]  # BL-087: move every every-2+-weeks favourite from one Friday to a group of sleeves, one per Friday (dry run by default; keeps the old run)
uv run mbt journal check [--send]  # did this week's runs record every favourite? (Fri 21:00 scheduler job)
uv run mbt since-start refresh   # each Paper / Invested favourite's return and worst fall since the paper start (`since_start.py`; stored as since_start.json in the state dir, read by This week's favourites table; stored by the Friday rules job)
uv run mbt journal score [--no-rerun] [--no-save] [--json]  # BL-024 Phases 2-3: each journalled signal against the week after it (live at Friday close and Monday open after the backtest's costs, beside the backtest as recorded and on today's code), groups weighted by sleeve value, and the Kite contract-note fills reconciled per lot rebalance (lot ledger / the week's orders); writes only forward_scores.json in the state dir, sends nothing (the headline's line rides in its 19:30 message); scheduler `momentum-journal-score` Fri 20:30. The Journal page reads GET /api/journal/forward (fills computed live)
uv run mbt verify history [--accept --reason "..."] [--send] [--no-bars]  # BL-001 Phase 4: fingerprint every price series, stock bar and corporate action up to a fixed anchor Friday (the last Friday 14+ days back) and name each instrument whose history differs from the stored baseline (`history_baseline.json` in the state dir; first run records it; read-only on the database, ~3 s; exit 1 on a change; a change stays until `--accept --reason`; not scheduled yet; says what changed, not whether a result moved)
uv run mbt audit lookahead-requests --favourite "<name or group>" [--frozen <file> --first N] --cut D [--cut D ...]  # BL-010 step 4 on whole requests: each saved favourite/group posted to the real API on the live database stopped at D and on a copy holding nothing after D (turnover_rank and the followed strategy, which `audit lookahead` and the golden fixture do not reach); exit 1 if any result differs; ~16 min for 8 sleeves x 3 cuts; first run 2026-10-24 found BL-001 F6
uv run mbt orders run [--send] [--until HH:MM] [--fresh] [--favourite NAME]  # BL-051: the headline's orders (scheduler `momentum-orders`, 09:35 on the week's order day: Friday, or the last trading day before a holiday Friday; with `--until 10:00` it keeps trying and sends ONE message, the orders or what is wrong; refused when the week's stock data is incomplete); --fresh plans from nothing held (paper source: every target name is a buy, the first week of a new portfolio), --fresh needs the paper holdings source, --favourite plans for that favourite without making it the headline (an id, an exact name, or a name that matches one group; two groups is refused); never trades
uv run mbt orders next [--send]  # owner 2026-12-25: plan next Friday's orders and save them in the catalog (`momentum_planned_orders`; scheduler `momentum-next-orders` Fri 22:15): last week's ranks fix them, the order-day run re-sizes them on that morning's prices and Kite cash; a message only when they cannot be planned or a live-money rule was hit; never trades
uv run mbt kite auto-login [--headed] [--json-out FILE]  # owner 2026-10-28, off until KITE_AUTO_LOGIN=on: log in to Kite unattended on its own page (KITE_USER_ID, KITE_PASSWORD, a code from KITE_TOTP_SECRET), the request_token read off Kite's redirect as the browser follows it (never intercepted: Playwright does not route a redirected request) and exchanged as a manual login is; run by the `morning-open` chain's `quantiply-login` step (`local-login.ts --part quantiply`) on every trading day, its line in the chain's one morning message and the 09:00 summary; a refused password is never retried and holds later runs until the credentials change (data/.kite_login_hold.json); stops at a captcha; exit 0 logged in / already / off, 1 failed
uv run mbt kite status | login | sync | remind [--send] [--when friday|monday]  # BL-142: Zerodha Kite, read-only: today's login and the last snapshot | open the login (needs `mbt serve`; Kite returns to the hosted dashboard's /api/momentum/kite/callback, forwarded to it) | read holdings + free cash now | a reminder by hand, no job since 2026-12-25 (Telegram only when Kite is the holdings source and today has no valid login, with a link to the hosted Broker logins page)
uv run mbt token-remind [--send] [--when morning|evening]  # the trading-day 08:05 `fyers-login-reminder` job and the 15:30 `fyers-login-recheck` step of `close-out`: when Fyers does not accept today's token (the `token-status --probe` check), one Telegram with a link to the hosted Broker logins page (DASHBOARD_PUBLIC_URL) for a phone login, and a warning when the Momentum API or the tunnel is down; silent otherwise; always exits 0
uv run mbt lots seed | show | assign SYMBOL --lot N  # BL-142 Phase 2-3: which Kite shares belong to which weekly lot (one lot per sleeve of the followed group; trading-data migration 014): `seed [--week D] [--note ..] [--replace]` books the latest Kite snapshot to that Friday's sleeve once; `show` each lot's shares and what no lot has; `assign` books a change the ledger could not explain. Your orders (Kite source, group headline) then plans every lot on its own: only a due lot trades, a new lot is funded with `lot_size_rs` (default ₹50,000) or all free cash, a lot not due sells only what its sleeve marks SELL; never trades. Momentum › This week's Lots panel (Phase 4) reads the same ledger through GET /api/lots (proxied at /api/momentum/lots; `api.lots_view`): each lot valued at the last stored close, its last / next rebalance, the due lot, the last orders' line for it, and Kite minus the lots beside what those orders said; read-only (no Kite read, no quote, no booking)
uv run mbt paper-start [show | set YYYY-MM-DD | clear]  # the Friday your portfolio starts from nothing (data/paper_start.json): that week This week shows every held name as a buy and Your orders plans from cash; groups' sleeves are numbered from it on the page only
uv run mbt live-rules check [--send] [--simulate drawdown-cut|drawdown-exit|trailing|gate-ready]  # BL-025: the owner's live-money rules vs the followed money (Fri 21:30 scheduler job); never trades
uv run mbt verify history [--send] [--accept --reason "..."]  # BL-001 Phase 4: did stored history up to a fixed anchor Friday change? Names each price series, stock's bars or corporate action restated since the baseline (`data/history_baseline.json`; the first run records it); read-only on the catalog; a change exits 0 once its Telegram is delivered (the message is the alert), 1 = a change that reached nobody (no --send, Telegram off or failed) or could not run; a missing baseline whose log shows an earlier one is refused, not silently re-recorded; nothing accepted without --accept --reason (Fri 22:00 scheduler job `momentum-history`)
uv run python scripts/update-goldens.py   # check frozen results; --accept-results --reason "..." after an intended change
MOMENTUM_GOLDEN_FULL=1 uv run pytest tests/golden   # + the nightly slow checks (reverse-order re-run, every setting wired); CI sets it on the schedule
uv run python scripts/bench-backtest.py [--scenario broad_default] [--live] [--profile out.prof]   # time one backtest cold/warm/cached/via jobs, with the seconds per stage; golden-fixture data by default
uv run python scripts/result-baseline.py capture --data-dir <data> --out <dir>   # snapshot every result on LIVE data; `compare --baseline <dir>` after a change meant to keep them
uv run mbt stocks fetch --skip-download  # rebuild the Nifty 50 stock data layer from the raw cache, no network
uv run mbt stocks pin-manifest           # commit the raw cache + events as the new reproducibility baseline

# option-backtesting MCP server (stdio) — registered in root .mcp.json as "option-backtesting";
# a Claude Code session picks it up automatically, no manual start needed.
# BL-120 Phase 2: validate_rule (read-back + spec_hash) -> test_rule(spec_text, spec_hash, period, tries) -> list_rule_tests;
# the same ruletest/ functions as `obt rule`, every test in the ledger, the confirmation period locked (only `obt rule reveal` opens it)

# Teardown
docker compose down         # stop services, keep data volumes
docker compose down -v      # stop + destroy data volumes (full reset)
```

## Package Index — cross-package links & shared utilities

Every app/package below now has its own `CLAUDE.md` (deep, package-local context — commands,
source layout, gotchas) and a thin `AGENTS.md` that just points at it, so any coding agent
lands in the right file regardless of which convention it reads by default. This table is the
one place that shows the **whole** dependency graph at a glance; each package's own `CLAUDE.md`
only documents its own edges (what it imports, what imports it) per the "one fact, one file"
rule below.

| Package/App | Purpose | Exports other code uses | Used by |
|---|---|---|---|
| `packages/notify` (`@trading/notify`) | Outbound Telegram notifications + the never-emit secret registry | `send`, `sendText`, `istTimestamp`, `registerSecret`, `redact` | `packages/broker-identity`, `packages/broker-login` (Node/Bun only — Python callers reimplement the `Notification` shape rather than importing an ESM package) |
| `packages/market-reference` (`@trading/market-reference`) | Effective-dated NSE/BSE lot-size / strike-step lookups | `lotSize`, `strikeStep` | `apps/server` (`trading/paper-trade-executor.ts`, `trading/portfolio-risk.ts`) |
| `packages/broker-identity` (`@trading/broker-identity`) | Canonical `BrokerId` type + the one RFC 6238 TOTP generator + the Fyers 06:00 IST token-expiry rule | `BrokerId`, `generateTotp`, `freshTotp`, `waitForNextWindow`, `fyersTokenExpiry` | `apps/server` (`ingestion/brokers/angelone.ts`, `services/fyers-auth.ts`), `packages/broker-login` |
| `packages/broker-login` | Daily Playwright jobs — logs Angel One/Finvasia into AlgoTest via TOTP, and (when `QUANTIPLY_LOGIN` is on) Quantiply through Angel One; its Fyers headless login (`src/fyers.ts`, manual headed runs only; no scheduled job since 2026-10-10 — Fyers' login page has a human check) | — (leaf; nothing in-repo imports it) | depends on `broker-identity` + `notify` |
| `packages/contract-notes` | Daily Gmail → PDF → `TRADING_DATA_ROOT/contract-notes/` realised F&O figures per account and session (BL-168) | — (leaf; Node 20/CommonJS; sends no Telegram itself: the scheduler alerts on its exit code) | none |
| `packages/momentum-backtesting` | Python weekly momentum-rotation research tool (`mbt` CLI) | private FastAPI service (`mbt serve`) | `apps/dashboard` through Fastify's `/api/momentum/*` proxy; still no code imports from `option-backtesting` |
| `packages/option-backtesting` | Python options-strategy backtesting engine (`obt` CLI, FastAPI, MCP) | its `data/reference/*.csv` files are read directly off disk — not imported as code — by `market-reference`'s loader (see below); since 2026-09-30 those CSVs are EXPORTED from `trading-data`'s catalog (`tdata reference export`), which is the master | `apps/server`, via the Fastify proxy over HTTP only — never imported as a package |
| `packages/trading-data` | Python/uv: the local research database — DuckDB catalog (instruments, reference data, ingest runs, strategies, backtest results, companies/corporate actions/index+category membership, momentum's cross-instrument price series) + Parquet lake (`bars_1m_*`, `bars_1d_stock`) + raw vendor copies under `TRADING_DATA_ROOT`; `tdata init/status/backup/reference` | `db.connect`, `lake.*` paths/writers and the bars_1m schemas, `instruments.register`, `ingest.start_run/finish_run`, `quality.rebuild/verdict/excluded_days`, `derived.rebuild/build_day`, `reference.export_csvs/check` | `packages/option-backtesting` and `packages/momentum-backtesting` (both editable path dependencies) |
| `apps/server` (`@ata/server`) | Fastify/Bun trading backend | — | `apps/dashboard` (HTTP only) |
| `apps/scheduler` (`@ata/scheduler`) | Runs every recurring job (BL-012): registry, IST schedules, runner, SQLite run history | — | none — leaf; runs the other packages' CLIs as child processes |
| `apps/dashboard` (`@ata/dashboard`) | Next.js/React frontend | — | none — leaf; talks to `apps/server` over HTTP only, imports no internal package |

**The one filesystem-level (non-import) cross-package link, easy to miss:**
`packages/market-reference/src/loader.ts` does not carry its own copy of the NSE lot-size/
strike-step CSVs — it reads them straight out of
`packages/option-backtesting/src/option_backtesting/data/reference/` by relative path at
runtime, specifically so the TypeScript live engine and the Python backtest engine can never
disagree about a lot size the way they did for months (`apps/server` once hard-coded NIFTY at
50 while these CSVs said 65 — see the NIFTY lot-size gotcha below). Because of this, changing
`option-backtesting`'s reference CSVs changes what `market-reference` returns with no code
change or version bump on either side — always check both packages' tests together when editing
those CSVs.

## Repository Structure

A Bun-workspaces monorepo: three apps — `apps/server` (Fastify/Bun backend), `apps/dashboard` (Next.js/React frontend) and `apps/scheduler` (recurring jobs, BL-012) — and eight packages. Five are Bun/TypeScript workspace members: `packages/notify`, `packages/market-reference`, and `packages/broker-identity` (small, dependency-thin shared libraries imported by the apps and/or the other packages), plus `packages/broker-login` and `packages/contract-notes` (both Node 20, each with its own CI workflow — see below). The other three, `packages/option-backtesting`, `packages/momentum-backtesting` and `packages/trading-data` (the shared local research database both backtesting packages use), are Python/uv and not Bun workspace members. Shared config (biome, lefthook, docker-compose, CI) stays at the repo root.

```
ai-trading-agent/
├── package.json                     # workspace root: "workspaces": ["apps/*", "packages/*"]
├── bun.lock                         # single lockfile for the whole monorepo
├── tsconfig.base.json               # shared strict compilerOptions, extended by each package's tsconfig.json
├── docker-compose.yml               # TimescaleDB (timescale/timescaledb:latest-pg16) + Redis 7
├── .env.example                     # single shared .env at repo root; both apps read it
├── biome.json · lefthook.yml        # repo-wide lint/format + pre-commit hooks
├── .mcp.json                        # registers the "option-backtesting" MCP server (obt-mcp, stdio)
├── scripts/install-biome.sh         # root-level tooling (downloads the Biome binary), not app code
├── deploy/cloudflared/              # tunnel config template for serving the research APIs from a laptop (docs/remote-dashboard.md)
├── deploy/launchd/                  # LaunchAgents: apps/scheduler kept running (BL-012) and its stall watchdog, + install/uninstall
├── research/                        # findings notes only, one page per strategy × variable: options/strategies/<family>/,
│                                     # options/common/, momentum/ (rules: research/README.md). Not the research CODE,
│                                     # which lives in packages/option-backtesting/research/blNNN/ and momentum's search_spaces/
├── apps/
│   ├── server/                      # @ata/server — the Fastify/Bun backend
│   │   ├── package.json · tsconfig.json · vitest.config.ts · vitest.workspace.ts
│   │   ├── scripts/                 # replay.ts, backtest.ts, backfill-legs.ts, reconstruct.ts
│   │   └── src/
│   │       ├── db/
│   │       │   ├── client.ts               # PostgreSQL pool + query helpers
│   │       │   ├── migrate.ts              # Custom migration runner with retry logic
│   │       │   ├── schema.ts               # TypeScript types for every DB table
│   │       │   └── migrations/             # Sequential SQL migration files (001_*.sql, etc.)
│   │       ├── redis/
│   │       │   └── client.ts               # Redis client + streamPublish / streamRead helpers
│   │       ├── ingestion/
│   │       │   ├── straddle-calc.ts        # ATM strike calculation, 15s snapshots, ROC/acceleration
│   │       │   ├── vix-feed.ts             # VIX poller (NSE public API fallback)
│   │       │   ├── market-data-sim.ts      # Random-walk simulator for dev (no broker needed)
│   │       │   └── brokers/
│   │       │       ├── types.ts            # BrokerFeed interface + BrokerTick type
│   │       │       ├── broker-factory.ts   # createBroker() factory — selects adapter by BROKER / SIMULATE env
│   │       │       ├── fyers.ts            # Fyers fyersDataSocket adapter (socketFactory DI, reconnect circuit breaker, AUTH_FAILURE detection)
│   │       │       ├── angelone.ts         # Angel One (SmartAPI) adapter
│   │       │       └── instrument-registry.ts  # Weekly/monthly symbol builder + expiry helpers
│   │       ├── jobs/
│   │       │   └── token-validity-check.ts # Pre-market Fyers token expiry check + BullMQ scheduler
│   │       ├── state/
│   │       │   └── broker-status.ts        # Runtime broker auth degradation flag (AUTH_FAILURE detection)
│   │       ├── trading/                    # Personalities, signal detection, paper execution
│   │       ├── types/
│   │       │   └── fyers-api-v3.d.ts       # TypeScript declaration shim for untyped Fyers SDK
│   │       └── index.ts                    # Main entry point (branches on SIMULATE env var)
│   └── dashboard/                   # @ata/dashboard — the Next.js/React frontend
│       ├── package.json · tsconfig.json · next.config.ts · vitest.config.ts · playwright.config.ts
│       ├── tailwind.config.ts · postcss.config.js
│       ├── e2e/                     # Playwright specs
│       └── src/                     # App.tsx, components/, hooks/, lib/, store/, types/
│                                     # components/optionslab/ + hooks/useBacktest*.ts, useLegwise*.ts — Options
│                                     # Lab (Strategies, Builder with Form | YAML modes, Runs,
│                                     # Regimes); the YAML engine's tab (M-4) is now the Builder's YAML mode.
│                                     # Fed entirely through /api/backtest/* (never the Python service directly)
└── packages/
    ├── notify/                      # @trading/notify — outbound notifications plus the
    │                                 # never-emit secret registry. Imported by the Node/Bun
    │                                 # workspaces; Python mirrors the Notification shape
    │                                 # rather than importing (see Notifications below).
    ├── market-reference/            # @trading/market-reference — effective-dated NSE/BSE lot
    │                                 # size / strike step lookups, read from the same CSVs as
    │                                 # the Python engine (packages/option-backtesting). apps/server
    │                                 # imports this rather than hard-coding a lot size — see the
    │                                 # NIFTY lot-size gotcha under Gotchas below.
    ├── broker-identity/              # @trading/broker-identity — the canonical `BrokerId` type
    │                                 # ('angelone' | 'finvasia') and the one RFC 6238 TOTP
    │                                 # generator (generateTotp/freshTotp/waitForNextWindow) used
    │                                 # by every broker login path: apps/server's live Angel One
    │                                 # WebSocket auth and packages/broker-login's Playwright
    │                                 # AlgoTest automation both depend on this instead of each
    │                                 # carrying (or, formerly, apps/server depending on otplib
    │                                 # for) its own generator. See the TOTP convention under Key
    │                                 # Patterns & Conventions below.
    ├── broker-login/                # Node 20 + Playwright. Was the algo-automation repo, merged via
    │                                 # git subtree (history preserved). Logs Angel One and
    │                                 # Finvasia into AlgoTest each morning via TOTP; the broker
    │                                 # OAuth handshake happens on the broker's own domain, so it cannot
    │                                 # be done over HTTP. Every locator lives in src/selectors.ts.
    │                                 # Daily workflow's schedule is currently disabled — see
    │                                 # docs/algotest-execution.md
    ├── contract-notes/              # Node 20 + CommonJS + Jest. Was the trade-analytics repo, merged via
    │                                 # git subtree. Gmail IMAP → qpdf decrypt → PDF parse → the store
    │                                 # under TRADING_DATA_ROOT/contract-notes/ (BL-168), run by the
    │                                 # scheduler. Needs the qpdf system binary. Has its own CLAUDE.md.
    │                                 # The owner's Google Sheet stays with the trade-analytics repo.
    │                                 # All money math (brokers/*.js, record.js) uses decimal.js —
    │                                 # see the decimal.js convention under Key Patterns & Conventions.
    ├── momentum-backtesting/        # Python 3.12 / uv — weekly momentum rotation across ~21 NSE sector/
    │                                 # broad indices plus gold, silver, Nasdaq 100, Hang Seng and a
    │                                 # defensive cash/gilt pair. Own pyproject.toml/uv.lock; `mbt` CLI.
    │                                 # Fyers token: valid broker_tokens via DATABASE_URL > env >
    │                                 # FYERS_TOKEN_FILE > `mbt login` cache (0600). Direct-mode UI
    │                                 # previews prefer the local cache over stale env fallbacks. Instrument
    │                                 # list + trade ETFs in src/momentum_backtesting/universe.csv.
    │                                 # data/ is gitignored and regenerated by `mbt fetch`.
    │                                 # stocks/ — a separate, from-scratch survivorship-free Nifty 50
    │                                 # daily/weekly stock data layer (`mbt stocks fetch`/`pin-manifest`/
    │                                 # `validate`); curated/ (company identity, membership, manual
    │                                 # corporate actions, guard exceptions) is committed, data/stocks/
    │                                 # is gitignored. Wired into the ranking engine and the UI (stock
    │                                 # mode in the shared dashboard, incl. gold/silver/debt ranked alongside
    │                                 # stocks) — see the package README's "Stocks data" section.
    │                                 # categories/ — a separate "category momentum" layer: the existing
    │                                 # sector/thematic ETF engine (unmodified) ranks categories as
    │                                 # today, and when one is investable an inner backtest substitutes
    │                                 # the top-K individual stocks currently tagged to it instead of the
    │                                 # ETF (`mbt categories fetch|resolve|backtest`). Wired into the UI
    │                                 # as the Custom Index tab (compose.py) and the Broad Momentum tab
    │                                 # plus Momentum Scores page (broad.py) — TODO.md §3.9, §3.11.8.
    └── option-backtesting/          # Python 3.12 / uv — strategy-research workbench over AlgoTest option
                                      # bars, answering "is this strategy worth becoming a personality?"
                                      # (a different question from apps/server's `bun run backtest`, which
                                      # replays the live personalities historically). Not a Bun workspace
                                      # member — has its own pyproject.toml/uv.lock. Feature-complete
                                      # end to end (M-0 through M-5): data layer, strategy DSL, and the
                                      # bar-by-bar engine (golden-fixture-verified to the rupee, M-1/M-2/
                                      # M-3); FastAPI service, MCP server, Fastify proxy, dashboard tab
                                      # (M-4); walk-forward, sweeps, a CSCV/PBO + deflated-Sharpe
                                      # overfitting guard, a margin model, regime bucketing, personality
                                      # export, and a nightly ingest Routine (M-5).
        ├── pyproject.toml · uv.lock · .python-version · DECISIONS.md
        ├── src/option_backtesting/
        │   ├── config.py                 # BACKTEST_DATA_DIR-derived Parquet bar cache path resolution —
        │   │                              # shared by api/app.py and mcp/server.py (the run registry has
        │   │                              # no path to resolve any more — see engine/registry.py)
        │   ├── presets.py                # preset_names()/STRATEGIES_DIR — the allow-list both the API and
        │   │                              # the MCP server check BEFORE building a filesystem path (no traversal)
        │   ├── data/
        │   │   ├── providers/{base,algotest}.py   # MarketDataProvider Protocol, canonical Bar/InstrumentKey, AlgoTest plan_requests
        │   │   ├── resolver.py         # ATM/OTMn/ITMn/EXACT -> concrete strike, independent of any vendor
        │   │   ├── reference/          # effective-dated CSVs: expiry_calendar, holidays, lot_sizes, strike_step, margin
        │   │   ├── quality.py          # ingest-time gates: identical_series, bar_gaps, zero_volume, etc.
        │   │   ├── raw.py              # raw AlgoTest JSON manifest read/write (data/raw/algotest/, tracked)
        │   │   ├── ingest.py           # raw JSON -> quality-gated Parquet (data/cache/, gitignored)
        │   │   └── cache.py            # DuckDB façade the engine reads (never a provider directly)
        │   ├── features/                # named, cached, point-in-time feature evaluation (leg_sum, raw, gap,
        │   │   │                         # greek, days_to_expiry, max_runup, session_high/low, rolling_mean/
        │   │   │                         # ewma/rolling_pctile) — registry.py (M-2) is the declarative schema,
        │   │   │                         # the rest (M-3) is the runtime evaluator
        │   │   ├── registry.py · store.py · evaluator.py
        │   │   ├── leg.py · greeks.py · calendar.py · path.py · rolling.py
        │   │   └── regime.py           # M-5, R2: post-hoc regime bucketing only, NOT a DSL condition
        │   │                           # feature — see DECISIONS.md for why
        │   ├── strategy/                 # schema.py (M-2 pydantic AST) · loader.py (line-numbered YAML errors)
        │   │   │                         # · mutate.py (M-5: deep_merge, shared by propose_strategy + sweep)
        │   ├── engine/                   # bar-by-bar event engine (M-3), pinned to reproduce the design
        │   │   │                         # handoff's reference implementation to the rupee — see
        │   │   │                         # engine/loop.py's module docstring before changing any formula
        │   │   ├── loop.py             # SessionContext, build_sessions, simulate_session, run_backtest
        │   │   ├── conditions.py       # Condition/Ref grammar evaluation (all/any/not/feature/time, anchors)
        │   │   ├── fills.py            # trigger_level (default)/bar_close/worst_of_bar/next_open + slippage
        │   │   ├── costs.py            # flat cost = total_lots × 2 legs × per_leg_rt
        │   │   ├── ledger.py · state.py  # Fill/SessionLedger; per-session running-anchor/last-fill state
        │   │   ├── result.py           # SessionResult/AggregateResult, bootstrap_ci (R1a), render_report
        │   │   ├── margin.py           # M-5, R1: classify_strategy_type + return on peak margin
        │   │   └── registry.py         # Run history in the shared trading-data catalog (package=
        │   │                           # 'options_dsl', since 2026-09-30 — was data/registry.sqlite).
        │   │                           # The `strategy_yaml` column (M-5) lets export-personality
        │   │                           # reconstruct a run's exact strategy from just its run_id
        │   ├── analytics/                 # M-5: research tools that consume the engine's output, not part
        │   │   │                          # of a single backtest run
        │   │   ├── walkforward.py      # same-strategy in-sample/out-of-sample split (no re-fitting)
        │   │   ├── sweep.py            # run a base strategy against many change-dicts over one window
        │   │   ├── overfit.py          # CSCV/PBO + simplified (Gaussian) Deflated Sharpe over a sweep
        │   │   └── regime_source.py    # reads daily_regime_tags from Postgres, gated on DATABASE_URL,
        │   │                           # lazy psycopg import; no connection without DATABASE_URL
        │   ├── export/
        │   │   └── personality.py        # M-5, R3: StrategySpec -> PersonalityConfigM2 candidate
        │   │                             # ({entryType, managementStyle, params}); unrepresentable DSL
        │   │                             # constructs go under manual_review, never guessed; never writes
        │   │                             # to any database
        │   ├── api/                      # FastAPI service (M-4), loopback-only (127.0.0.1:8000) — the
        │   │   │                         # Fastify proxy is the only public-facing surface in front of it
        │   │   ├── app.py              # create_app() factory + `obt-api` uvicorn entry point
        │   │   ├── routes.py           # validate/runs/presets/coverage/health
        │   │   └── models.py           # pydantic request/response models
        │   ├── mcp/
        │   │   └── server.py             # `obt-mcp` stdio MCP server (M-4/M-5) — mcp 2.x's MCPServer (see
        │   │                             # DECISIONS.md); tools: plan_requests, validate_strategy,
        │   │                             # run_backtest, run_walkforward, run_sweep, check_overfit,
        │   │                             # list_runs, critique_result, export_personality, propose_strategy;
        │   │                             # BL-120 Phase 2: validate_rule, test_rule, list_rule_tests (the
        │   │                             # rule tester over ruletest/, always locked mode, no reveal tool)
        │   └── cli.py                    # `obt` — ingest plan | ingest | validate | run | registry |
        │                                 # walkforward | sweep [--overfit] | export-personality
        ├── tests/{golden,parity,unit}/    # tests/golden/test_engine_golden.py is the M-3 exit gate —
        │                                   # reproduces golden_15_sessions.expected.txt to the rupee for A/B/C/D
        └── research/blNNN/                 # one folder per research backlog item (BL-054 …): variant
                                            # generators, runners and evaluation scripts, with shared
                                            # code in research/common/varlib.py. Generated output
                                            # (variants, results, curves) is git-ignored; see below
```

## Architecture

The system is a **real-time event-driven pipeline** in four layers:

1. **Data Ingestion:** Fyers WebSocket (or simulator) → raw tick → Redis `market.ticks` stream
2. **Event Processing:** Redis Streams fan-out to straddle calculator and VIX feed
3. **Signal Generation:** Straddle calc → ROC/acceleration engine → peak detection → signal router → personality filter stages → paper trade execution
4. **Execution & Retrospection:** Paper trades stored in PostgreSQL; BullMQ EOD job runs retrospection; rule engine queues parameter suggestions

**Personality routing:** Every signal is broadcast to all active personalities simultaneously. Each personality runs its own 5-stage filter chain independently. There is no shared state between personalities at decision time.

**BrokerFeed interface:** All broker adapters implement a common `BrokerFeed` interface (`src/ingestion/brokers/types.ts`). The simulator and the Fyers adapter are interchangeable. New brokers follow this pattern.

**Hypertables:** `market_ticks`, `straddle_snapshots`, and `option_ticks` are TimescaleDB hypertables (auto-partitioned by time). Queries against these tables must always include a time-range filter — full-table scans on hypertables are extremely slow and should never appear in production code.

**Continuous aggregates:** `straddle_1min` is a TimescaleDB materialized view. Refresh is automatic. Do not manually insert into it.

**Clockwork immutability:** `personality_configs.is_frozen = TRUE` for the Clockwork row. The evolution engine checks this flag before applying any rule and throws `FROZEN_VIOLATION` (not silently skips) if violated. Never bypass this check.

**Comparison integrity:** Precision, Adjuster, and Reducer all use `entry_type = MOMENTUM_EXHAUSTION`. Their `min_probability` thresholds must stay within 8 percentage points of each other. The `checkComparisonIntegrity()` function enforces this and pauses evolution on the outlier if breached.

## Key Patterns & Conventions

- **No ORM:** All DB access is raw SQL via the `pg` pool. Query results are typed against the interfaces in `apps/server/src/db/schema.ts`
- **Migration files:** Named `NNN_description.sql` in `apps/server/src/db/migrations/`. The runner applies them in order and records applied versions in `schema_migrations`. Always add new migrations as new files — never edit applied ones. Runner identifies migrations by **filename only** (no content checksum): once a file is applied, its name is registered in `schema_migrations` and re-runs are skipped. Editing already-applied migrations affects only fresh installs; existing databases skip them. For schema changes, determine the canonical source: `personality_configs` and `straddle_signals` are canonically defined in `001_core_schema.sql` (params-shape); later migration files that repeat these CREATE TABLEs are no-ops on fresh installs. When editing historical migrations, verify the change applies to the intended phase of deployment (fresh vs. existing DB).
- **Broker symbol format (Fyers):** Weekly options: `NSE:NIFTY{YY}{M}{DD}{STRIKE}{TYPE}` where months Oct–Dec use single letter codes (O, N, D). See `instrument-registry.ts` for the encoder/decoder
- **ATM strike intervals:** NIFTY = 50pt, BankNifty = 100pt, Sensex = 100pt. Always use `getAtmStrike()` — never compute this inline
- **Broker adapter selection:** All brokers (Fyers, Angel One, simulator) implement the common `BrokerFeed` interface. The `createBroker()` factory in `apps/server/src/ingestion/brokers/broker-factory.ts` selects the adapter based on `BROKER` and `SIMULATE` env vars: `BROKER=fyers` → FyersBroker, `BROKER=angelone` → AngelOneBroker, `BROKER=sim` or `SIMULATE=true` → MarketDataSimulator. If `BROKER` is unset/empty AND `SIMULATE !== 'true'`, the factory throws a descriptive error at startup — safe default-throw prevents silent misconfiguration in live environments.
- **TOTP generation is centralised in `@trading/broker-identity`:** `generateTotp()` (RFC 6238, SHA-1/30s/6-digit) is the one implementation in the repo. `apps/server/src/ingestion/brokers/angelone.ts` (live Angel One WebSocket auth) and `packages/broker-login` (Playwright AlgoTest automation, which also uses the package's `freshTotp`/`waitForNextWindow` for its retry-on-stale-code flow) both depend on it — apps/server no longer depends on `otplib`. Never add a second TOTP generator; import this one.
- **Canonical broker identifier is `finvasia`, not `shoonya`:** `@trading/broker-identity` exports `BrokerId = 'angelone' | 'finvasia'`. `packages/broker-login` used `shoonya` as its internal key until 2026-09 (Shoonya was Finvasia's old product name); every internal identifier there (the broker's `key`, `config.ts`'s field, `selectors.ts`'s `finvasiaForm`/`brokerNames`/`dataBrokerKeys`, the filename `brokers/finvasia.ts`) now says `finvasia`, matching `packages/contract-notes` (which always did). The `SHOONYA_CLIENT_ID`/`SHOONYA_PASSWORD`/`SHOONYA_TOTP_SECRET` env vars deliberately were NOT renamed — they are already-configured GitHub Actions repository secrets (an external contract); only the internal code identifier changed.
- **All monetary arithmetic uses `decimal.js` — never native JS number arithmetic.** This applies repo-wide, not just `apps/server` (where it was already the rule for straddle/P&L math in `trading/`): `packages/contract-notes/brokers/segments.js`'s `parseAmounts()` returns `Decimal` instances (constructed directly from the matched digit string, never routed through `Number.parseFloat` first), and every sum/subtraction/tolerance-comparison in `brokers/finvasia.js`, `brokers/angelone.js`, and `record.js`'s `fnoBlock()` stays in `Decimal` until the final boundary, where `.toNumber()` converts back to a plain number only because that's what the stored JSON line holds. Before 2026-09, the sheet writer computed `total_charges`/`final_net` with native `+`/`-` on real rupee figures — silently imprecise the same way `0.1 + 0.2 !== 0.3` is, just usually not visible at 2dp display precision. See `tests/record.test.js`'s `'derives total charges and final net exactly'` test for the regression case.
- **Simulation mode:** Controlled by `SIMULATE=true` env var. The simulator generates realistic random-walk NIFTY tick data at configurable interval AND emits synthetic ATM CE/PE option-leg ticks so the straddle pipeline works end-to-end. Everything downstream is identical — simulation is not a test mode, it uses the real pipeline. Hypertable writes are trimmed to ~10000 rows via MAXLEN on all ingestion xadds.
- **Regime tagging:** Every retrospection result must carry a `market_regime` tag. Never compare personality performance across different regimes without filtering. The four tags are: `RANGING`, `TRENDING_STRONG`, `VOLATILE_REVERTING`, `EVENT_DAY`
- **Probability scores:** Not empirically calibrated yet. Treat as relative rankings, not absolute probabilities. Brier scores are tracked in `retrospection_results.signal_brier_score`
- **TypeScript strict mode:** Enabled. `fyers-api-v3` has no official types — the shim at `apps/server/src/types/fyers-api-v3.d.ts` covers the SDK surface we use
- **No default exports:** Use named exports throughout
- **Research scripts live in `packages/option-backtesting/research/blNNN/`** (one folder per backlog item, run with `uv run python research/blNNN/<script>.py`). They are one-off analysis, not product code: the pre-registered rule is in the item, the scripts write only under their own folder (never into `strategies/legwise/`, which `obt daily` runs in full), generated files are git-ignored, and Ruff does not enforce line length there (`pyproject.toml` per-file-ignores, like `tests/`). Anything two items need goes in `research/common/`, not imported across item folders. DuckDB `hour(ts)`/`minute(ts)` on a `TIMESTAMPTZ` read the session zone: `SET TimeZone='Asia/Kolkata'` before filtering by exchange time of day
- **Merges into `main` go through green CI (BL-014).** Branch protection requires the four
  CI jobs that run on every PR. In Claude Code, `.claude/hooks/merge-guard.py` (a `PreToolUse`
  hook on Bash) refuses `gh pr merge` while any check is failing or pending, `--admin`, a PR over
  500 changed lines (data, fixtures and lockfiles excluded) without the `reviewed` label, and a
  push to `main` that changes anything but `*.md` outside `packages/*/src/`. Add `reviewed` only
  after `/code-review` has run and its result is on the PR. `/code-review-merge` (`.claude/skills/code-review-merge/`) automates the whole loop: Opus review, Haiku CI poller every 5 minutes, merge, sync local `main`
- **Dashboard colours and type come from tokens** — never a hex in a component. Token roles,
  the chart palette helpers (`lib/chartTheme.ts`) and the font setup (self-hosted `next/font/local`, IBM Plex
  Sans / Mono) are in `docs/dashboard-design-tokens.md`
- **Guide pages stay in step with their screens** — a change to a dashboard screen's controls, labels,
  defaults or metrics updates its page in `apps/dashboard/src/guide/content/` in the same commit; a new
  screen or sub-section gets a page and a `guide/registry.ts` entry (conventions in `apps/dashboard/CLAUDE.md`)
- **Dashboard display formatting lives in `apps/dashboard/src/lib/format.ts`** — components
  never call `Intl.*`, `toFixed` or `toLocaleString`. Use `formatInr`, `formatPct` (takes a
  fraction; pass `{ unit: 'percent' }` otherwise), `formatPp`, `formatNumber`, `formatDay`
  (a zone-less 'YYYY-MM-DD'), `formatIstDate` / `formatIstTime` (instants), `EMPTY`
- **Dashboard analytics pages follow one pattern** — icon-rail sidebar, run bar + settings drawer,
  headline strip with a benchmark picker, a full-width hero chart with a follow tooltip, and widgets
  that load after the chart paints. The rules and vocabulary are in `apps/dashboard/CLAUDE.md` →
  Analytics page pattern; a new result page reuses it rather than adding side columns or tabs
- **Dashboard controls come from `components/ui/`** — `SegmentedControl` for one-of-N,
  `Tabs` for any tab bar (the only place `role="tablist"` appears), `Input` / `Select` /
  `NumberField` for fields, `RefreshButton`, `CopyButton`, `toast()`. Do not hand-roll another
- **Dashboard data fetching goes through `usePolledResource<T>`**
  (`apps/dashboard/src/hooks/usePolledResource.ts`) — never hand-roll another
  AbortController + in-flight-guard fetch loop. It existed independently in
  ~10 hooks before being extracted, and two of them (usePersonalities,
  useRegimeTags) had a real bug from that duplication: calling `refresh()`
  while a fetch was already in flight aborted it and then skipped starting a
  replacement, leaving the view stuck on "loading" forever. The shared hook
  fixes this by construction — `refetch()` (including the initial mount
  fetch) always cancels and replaces; only a poll tick skips itself when one
  is already in flight, so a slow endpoint does not pile up overlapping
  requests. Pass `{ intervalMs }` for a polling hook (e.g. `usePaperTrades`);
  omit it for fetch-once-with-manual-refresh (most of the others). Add
  `{ cache: true }` when a view re-mounts often (the Momentum sections, the
  global `useMeta` / `useFyersAuthStatus` / `usePaymentBalance`): it
  starts from the last response for that URL, kept in memory for the session,
  and still revalidates; `fetchCached()` shares that cache for one-off reads.
  Instances share one in-flight request per URL (mount and poll ticks join it,
  `refetch()` starts afresh). Poll ticks pause while the tab is hidden. Poll a
  job's status only while it runs (`useMomentumWeeklyJob`, `useDailyJob`)

## Testing

- **Unit tests (Vitest):** Peak detection algorithm, decision engine filter stages (each stage independently), evolution rule trigger conditions, P&L calculations, parameter clamping, ATM strike rounding, symbol builder correctness
- **Integration tests (Vitest):** Signal → personality → paper trade full flow; Redis Streams message passing; TimescaleDB continuous aggregate correctness. Require Docker services to be running
- **E2E tests (Playwright):** Dashboard renders live data; trade log updates in real-time; retrospection results display
- **Dashboard hook tests (Vitest + `@testing-library/react` + `happy-dom`):**
  `apps/dashboard/src/hooks/__tests__/usePolledResource.test.tsx` — the only
  hook test file so far, and the only one needing a DOM. It opts in per-file
  via a `// @vitest-environment happy-dom` pragma rather than changing
  `vitest.config.ts`'s shared `'node'` default, so the two existing
  pure-logic test files are unaffected
- **Tailwind class test (Vitest):**
  `apps/dashboard/src/lib/__tests__/tailwindClasses.test.ts` compiles Tailwind over
  `src/**` and fails on any token-bearing utility (`bg-`, `text-`, `border-`, `ring-`,
  `shadow-`, `rounded-`, `font-`, …) that emits no CSS — Tailwind drops an unknown class
  silently, which is how `bg-positive/12` and `bg-surface-1` shipped with no style. A
  utility-shaped string that is not a class goes in that file's `NOT_CLASSES`
- **No coverage threshold set yet** — will be added when Sprint 2 test suite stabilises
- **Backtesting requirement:** Before any production deployment, run against minimum 6 months of historical tick data with separate training and test periods

## Environment Variables

Critical variables whose misconfiguration causes real pain:

| Variable | Notes |
|---|---|
| `DATABASE_URL` | Must point at PostgreSQL 16 with TimescaleDB extension installed. Missing extension → migration fails with `type "timestamptz" does not exist in hypertable` or similar |
| `REDIS_URL` | Must be Redis 7+. BullMQ uses Redis Streams features not in Redis 6 |
| `FYERS_ACCESS_TOKEN` | **Expires daily.** Fallback when no valid dashboard `broker_tokens` row is available; a fresh Broker logins token takes precedence. AUTH_FAILURE on stale token is detected and surfaced to the frontend via /api/meta `authDegraded=true` and /api/auth/fyers/status `needsReauth=true` |
| `FYERS_APP_ID` | Format is `XXXXXXXXXXXX-100` (app ID + `-100` suffix). Wrong format → Fyers SDK auth failure. A stored token minted for a different app ID is rejected and the UI requires re-login |
| `FYERS_APP_SECRET` | Server-only OAuth secret. Also supplies pgcrypto's passphrase for AES-256 encryption of new `broker_tokens` rows; never returned to or stored by the browser. Existing plaintext rows remain readable only until the next login rewrites them encrypted |
| `QUANTIPLY_API_KEY` | Required in live mode. Missing → paper trade writes fail silently if error handling isn't tight |
| `BROKER` | Selects the adapter: `fyers` (default), `angelone`, or `sim`. Omitting this AND omitting `SIMULATE=true` → safe default-throw error at startup (no silent fallback) |
| `SIMULATE` | Set to `true` for credential-free development mode. When set, MarketDataSimulator is selected regardless of `BROKER` value |
| `HOST` | Address `apps/server` listens on (default `127.0.0.1`, laptop only). Set `0.0.0.0` only where another machine or a container must reach it |
| `CORS_ORIGIN` | Comma-separated browser origins `apps/server` allows (default the local dashboard: `http://localhost:5190`, `http://127.0.0.1:5190`, `:5173` likewise). Requests without an `Origin` header (curl, the dashboard's Next rewrites) are unaffected. The test-only `src/api/server.ts` reads it too, defaulting to `*` |
| `MAX_WS_CONNECTIONS` | Max concurrent /ws/ticks WebSocket connections (default 50). Positive integers only; non-positive values silently fall back to 50 |
| `EVOLUTION_REQUIRE_APPROVAL` | Should be `true` in any environment where the retrospection engine runs. Setting `false` allows the system to autonomously modify personality parameters without human review |
| `TOKEN_VALIDITY_SCHEDULER_ENABLED` | When set to `true`, registers a BullMQ cron job that checks Fyers token expiry at 08:45 IST weekdays. Disabled by default; opt-in via this flag |
| `BACKTEST_API_URL` | Base URL of the loopback-only Python FastAPI service (default `http://127.0.0.1:8000`). The Fastify proxy validates this resolves to loopback/private address space at startup — a public host throws (safe default-throw), the proxy never starts against it |
| `MOMENTUM_API_URL` | Base URL of the loopback-only Momentum FastAPI service (default `http://127.0.0.1:8765`). The Fastify `/api/momentum/*` proxy applies the same loopback/private-host guard as options backtesting |
| `MOMENTUM_DIRECT_API_URL` / `OBT_DIRECT_API_URL` | Dashboard build-time origins for the `MOMENTUM_DIRECT=1` / `OBT_DIRECT=1` rewrites (defaults `http://127.0.0.1:8765` / `http://127.0.0.1:8000`). Point them at Cloudflare Tunnel hostnames to run the dashboard off the backend laptop — see `docs/remote-dashboard.md` |
| `SCHEDULER_API_PORT` / `SCHEDULER_DIRECT` / `SCHEDULER_DIRECT_API_URL` | The scheduler (`apps/scheduler`, `jobs serve`) runs a loopback-only JSON API on `127.0.0.1:$SCHEDULER_API_PORT` (default 8790). `SCHEDULER_DIRECT=1` (set by `scripts/dev-stack.mjs`; off in a plain production build) makes the dashboard rewrite `/api/scheduler/*` to `SCHEDULER_DIRECT_API_URL` (default `http://127.0.0.1:8790`), ahead of the `/api/*` catch-all. The dev stack never starts a second scheduler loop |
| `DASHBOARD_PASSWORD` | Password for the dashboard (`apps/dashboard/src/middleware.ts`): a `/login` page that sets a 30-day signed `HttpOnly` session cookie for people, and HTTP Basic (username ignored) for `/api/*` and curl. Changing it signs everyone out. **Required** whenever the dashboard is reachable remotely — a production build, or either `UPSTREAM_ACCESS_*` var set — and a missing one makes every request 503 rather than serve openly. Unset is fine only for local `next dev` |
| `UPSTREAM_ACCESS_CLIENT_ID` / `UPSTREAM_ACCESS_CLIENT_SECRET` | Cloudflare Access service token the dashboard's Next server adds to `/api/*` requests it forwards to the tunnel hostnames; client-supplied copies are always stripped. Set both or neither: one without the other (or one blank) makes every request 503 rather than letting every API call fail upstream |
| `ACCESS_TEAM_DOMAIN` / `ACCESS_AUD` | Optional. The dashboard host sits behind a Cloudflare Access application that signs people in (Google, one-time PIN). Set both (team hostname `<team>.cloudflareaccess.com` and the application's AUD tag; plain Worker vars, not secrets) and the dashboard accepts only requests carrying a valid signed Access token (`apps/dashboard/src/lib/cfAccess.ts`); `DASHBOARD_PASSWORD` and `/login` are then unused. One without the other, or a team domain outside `cloudflareaccess.com`, makes every request 503 |
| ~~`MOMENTUM_DATABASE_URL`~~ | **Retired 2026-09-30** (TODO 3.11.5) — `packages/momentum-backtesting`'s price history and weekly signals now live in the shared `momentum_prices`/`momentum_signals` tables (`TRADING_DATA_ROOT`), not a separate Neon Postgres. `DATABASE_URL` (unrelated, still live) is what momentum's `fyers.py` reads for `broker_tokens` |
| `FYERS_TOKEN_FILE` | Path of the 0600 JSON token `packages/broker-login`'s `bun run fyers-token` writes in CI (headless Fyers login: `FYERS_CLIENT_ID`/`FYERS_PIN`/`FYERS_TOTP_SECRET` + app id/secret/redirect). `mbt` reads it after the dashboard token and `FYERS_ACCESS_TOKEN`; the workflow deletes it when the job ends |
| `KITE_API_KEY` / `KITE_API_SECRET` | BL-142: the Zerodha Kite Connect app (Personal plan, free) whose redirect URL is the hosted dashboard's `https://<dashboard-host>/api/momentum/kite/callback` (forwarded through the tunnel to `mbt serve`'s `/api/kite/callback`, so a phone login works; `http://127.0.0.1:8765/api/kite/callback` for a laptop-only setup). `mbt` reads the owner's Kite holdings and free cash with it, read-only; the day's token is cached 0600 in `packages/momentum-backtesting/data/.kite_token.json` and dies at 06:00 IST. Missing = the Broker logins Kite card shows Not configured |
| `KITE_AUTO_LOGIN` / `KITE_USER_ID` / `KITE_PASSWORD` / `KITE_TOTP_SECRET` | `on` lets the `morning-open` chain's first login step also log in to Kite on every trading day (`mbt kite auto-login`; Fridays and Mondays only before 2026-11-06, owner 2026-10-28; Zerodha says automating its login is not allowed, see `business.md`). The other three are the Kite user ID, password and external-TOTP seed; redacted from every message. Anything but `on`: no Kite login, the reminders stay |
| `DASHBOARD_PUBLIC_URL` | The hosted dashboard's origin (`https://dashboard.codifie.dev`). The Fyers login reminders link to its Broker logins page so the owner can log in from a phone; unset = the reminders give the laptop way only. A phone login also needs `FYERS_REDIRECT_URI` = `<origin>/api/auth/fyers/callback` (and the same URL on the Fyers app), the Kite app's redirect URL = `<origin>/api/momentum/kite/callback`, and the launchd agents `com.ai-trading-agent.momentum-api` and `com.ai-trading-agent.tunnel` running (`docs/remote-dashboard.md`) |
| `MOMENTUM_LOT_RULE` | BL-236: how a due lot that holds shares is rebalanced on Kite. `equal` (default, owner 2026-11-19): it trades what its sleeve's backtest trades that week (sells the names the sleeve's book drops, splits the proceeds and its cash equally over what the sleeve buys; `orders.plan_equal_split`). `target`: the BL-142 rule, orders to the sleeve's end weights. A new lot and a lot not due are unaffected. Read by the Momentum API and `mbt orders` at start: restart the API after changing it |
| `MOMENTUM_OWNER` | Owner ID on Momentum's Your orders rows (settings, holdings, orders; BL-051). Default `rahul`; a second person would run with their own. Tests also set `MOMENTUM_STATE_DIR` / `SCHEDULER_STATE_DIR` to temp folders so they never touch the real `data/` files or the scheduler's run history |
| `ALGOTEST_UPLOAD` | `on` lets `packages/broker-login`'s strategy uploader (BL-137; the `algotest-export` / `algotest-upload` / `algotest-setup` steps of the `evening` chain) change AlgoTest: upload the T1 picks as saved strategies and, with `--allow-delete` (passed by the evening job), delete every one it uploaded for an earlier session, by id through AlgoTest's own API call, and upload the next session's picks afresh, an unchanged pick included (the owner may edit one on AlgoTest during the day; owner, 2026-11-18; an evening retry keeps what it already uploaded for that session); then (BL-197, the evening job's last step) set up each T1 pick's execution on /live with Trade monitoring on Candle Close, so the `morning-open` chain's `algotest-activate` step only activates it. Anything else: the job logs in, prints the plan and changes nothing. Never deploys |
| `ALGOTEST_DEPLOY` | `on` lets `packages/broker-login`'s deployer (BL-138 / BL-197 Phase 2; the `algotest-activate` step of `morning-open` (from about 08:20), and the `algotest-deploy-check` step of `close-out` 15:35) activate last evening's list for every list an AlgoTest row uploads (`--from-settings`) on AlgoTest's /live right after the AlgoTest login (`strategy-deploy.ts --morning`: each strategy the 16:40 run uploaded and set up, one instance per AlgoTest row that uploads T1, through the broker sheet; a strategy already deployed is left alone, one whose entry minute has come is reported, never activated late; the Buy add-on is left out when no AlgoTest row has it on now, `algotestAddon`). The evening list is what trades on AlgoTest: the 09:16 `algotest-deploy` and 09:18 `algotest-topup` were retired on 2026-11-04 (owner, 2026-11-02: the 09:16 difference is ignored there). BL-140 Phase 4: it never sets the sheet's multiplier, so with an uploading AlgoTest row above 1 it activates nothing and says to deploy by hand; the 15:35 check is unaffected. Anything else: the jobs do nothing. On since 2026-10-28 The same switch lets `src/broker-stop.ts` (`morning-open`'s `algotest-stop` step, just before) set AlgoTest's broker stop for each AlgoTest row with an MTM SL in Settings (off until switched on; before 09:15 only; stop loss only). |
| `ALGOTEST_SHOONYA_SITE_FROM` | Optional: the first session the Shoonya (Finvasia) AlgoTest row trades through `shoonya.algotest.in` instead of `algotest.in` (`YYYY-MM-DD`; default 2026-12-29), or `off` to stay on algotest.in. Signing in there uses the `SHOONYA_*` credentials, not `ALGOTEST_PHONE`. Read by `packages/broker-login` and the Rotation page's upload status; restart the scheduler and the options API after changing it, and set the GitHub repository variable of the same name (`gh variable set ALGOTEST_SHOONYA_SITE_FROM --body off`) so the backup login follows. `packages/broker-login/CLAUDE.md`, "Two AlgoTest sites" |
| `MARGIN_CHECK` / `DEPLOY_CHECK` / `LOSS_ALERTS` | BL-143: `on` switches on one part of `packages/broker-login`'s read-only trade monitor (job `trade-monitor`, trading days 09:04-15:30): 09:05-09:10 the free margin per broker account against the day's picks (BL-205: the need from last evening's margin plan, `rotation/margin-plan/<day>.json`, when one was saved; margin.csv otherwise) (Finvasia's from AlgoTest's `GET /brokers`, Angel One's from `obt angel funds`; Shoonya's own API is never logged in to); then **no login and no open session 09:10-09:25** (the deploy and top-up jobs log in), and none on a platform while a scheduler job that logs in to it runs (the scheduler's `GET /jobs`, read before every login; a due one blocks until 10:00 / 17:30); at 09:25 the check that AlgoTest /live and Quantiply hold exactly the picks at 1 lot, per Settings › Automation row that uploads; a pick missing from a platform reads "not in AlgoTest" / "not in Quantiply" (never uploaded), and a pause in Settings is said instead of reporting those gaps; 09:25-15:30 the minute-by-minute combined MTM with a -₹5,000 warning and a -₹8,000 alert, once each a day (marked sent only when Telegram took it). Anything else: that part does nothing (all three off = no login). Never changes or squares off anything. State per day in `TRADING_DATA_ROOT/monitor/<day>.json`; locks in `TRADING_DATA_ROOT/locks/` (the AlgoTest login, one monitor at a time) |
| `QUANTIPLY_UPLOAD` | `on` lets `packages/broker-login`'s Quantiply uploader (BL-139; the `quantiply-export` / `quantiply-upload` steps of the `evening` chain, the `quantiply-topup` step of `morning-topup` 09:19) change Quantiply through its API: (BL-140 Phase 4: with a row's Multiplier above 1 each algo is created with `configurations.multiplier` set to it, read back, and the deployer matches the same text; a manual run without `--from-settings` uploads at 1) create the picks of each account's list (dashboard Settings › Automation, BL-140) as algos for the session's weekday, and delete the finished algos it created that are no longer picked. Anything else: the `--apply` runs stop at once and change nothing (a run without `--apply` logs in and prints the plan). A refused login holds that account until its `.env` credentials change; exit 3 is never retried. Never enables (deploys) |
| `QUANTIPLY_DEPLOY` | `on` lets `packages/broker-login`'s Quantiply deployer (BL-139 Phase 4, `src/quantiply-deploy.ts`; the `quantiply-deploy` and `quantiply-deploy-shoonya` steps of `morning-open` (about 08:06) and the `quantiply-deploy-topup` step of `morning-topup`) switch the uploader's algos on through Quantiply's API (`PUT /algos/:id/enable`). An enabled algo trades the real account on its weekday every week. Enabling also needs the dashboard's Automated deployment and the account's row uploading a list; only algos in that account's uploader ledger for the session are touched, each read back against its export, never within 90 s of its start, never one this session already switched (the deploy ledger), and the list is re-read after every change (anything unexpected exits 3, alerted). Anything else: the enable runs stop before logging in. Switching off (`quantiply-disable` 15:40, `--mode disable`) is never gated by it: the safety net always runs. Built ready, off |
| `STOP_BUTTON` | `on` (in the repo-root `.env`) starts the Telegram "stop everything" button (BL-143 Phase 4) in `jobs serve` (`apps/scheduler/src/stop-button.ts`): the scheduler becomes the bot's ONE `getUpdates` consumer (nothing else may poll the bot), offers the button at 09:00 and on `/stop`, and on the owner's second tap (within 2 minutes) runs `packages/broker-login/src/stop-button.ts --apply`: the hold first (`TRADING_DATA_ROOT/stop/HOLD.json` and a copy in `SCHEDULER_STATE_DIR`; if neither can be written it still squares off and says "HOLD NOT SAVED" first, and the scheduler holds in memory), then Quantiply's own square off & terminate plus disable for the tool's algos and AlgoTest's /live square-off for the tool's deploys, in passes, reported per platform. The hold lasts until the owner lifts it (Resume / `/resume` and a confirm tap, or `--clear-hold`): no upload, enable or deploy job runs meanwhile, and the 09:00 message says so daily. REAL exit orders through the platforms, never a broker order. Only `TELEGRAM_CHAT_ID` (a private chat, never the friends' group) is obeyed. Anything else: no listener, and `--apply` refuses. Needs a scheduler restart. Built ready, off |
| `NOTIFY_PREFS_FILE` | Optional override for the notification preferences file (default `~/.config/ai-trading-agent/notifications.json`, `{"disabled": [type, ...]}`) that `@trading/notify` and both Python `notify.py` copies read before every Telegram send (BL-012). Missing or broken = everything on |
| `TELEGRAM_ROTATION_CHAT_ID` | Optional Telegram group chat ID. `obt rotation result` sends the evening result and the next session's lists (both lists, without the owner's live-vs-paper lines) to this group (the 09:16 picks message was retired on 2026-11-09) as well as the existing private `TELEGRAM_CHAT_ID`; errors and other notifications stay private. Add the existing bot to the group first. An identical ID sends only once |
| `LOCAL_LOGIN_DONE` | GitHub Actions **repository variable** (BL-172), set by the Mac's `morning-open` chain (`local-login.ts`; the last asked part, at once after a part that failed) to the UTC day it ran the login: the workflow's cron backstops skip that day. Never set by hand |
| `BROKER_LOGIN_ONLY` | GitHub Actions **repository variable** (not a secret) read by `.github/workflows/daily-broker-login.yml`: `finvasia` or `angelone` logs only that broker into AlgoTest, for the laptop's 08:00 dispatch and the workflow's cron backstop alike; unset or empty logs both. A manual dispatch's `only` input overrides it. Set with `gh variable set BROKER_LOGIN_ONLY --body finvasia`, clear with `gh variable delete BROKER_LOGIN_ONLY`. Any other value fails the run with a Telegram alert |
| `QUANTIPLY_LOGIN` | GitHub Actions **repository variable** read by the same workflow: `on` also logs in to Quantiply (Angel One's algo platform, `packages/broker-login/src/quantiply.ts`) with the `ANGELONE_CLIENT_CODE`/`_MPIN`/`_TOTP_SECRET` secrets: before AlgoTest's 08:16 window when it can finish by then, else after the AlgoTest logins; unset, empty or `off` = no Quantiply login (the default). Independent of `BROKER_LOGIN_ONLY`. A bad value, or blank Angel One secrets while AlgoTest's Angel One login is off, is reported as a Quantiply failure and the AlgoTest logins still run. A Quantiply failure fails the run through its own "Quantiply login" step; a cron backstop never logs in to Quantiply once any run happened that day. A manual dispatch's `quantiply` input overrides it. Set with `gh variable set QUANTIPLY_LOGIN --body on`, turn off with `gh variable set QUANTIPLY_LOGIN --body off` |
| `ANGELONE_API_KEY` / `ANGELONE_CLIENT_CODE` / `ANGELONE_MPIN` / `ANGELONE_TOTP_SECRET` | The Angel One SmartAPI app key (smartapi.angelone.in) plus the account's client code, 4-digit PIN and TOTP seed. `obt angel fetch` logs in with them over REST (no browser). The last three are the same values AlgoTest's broker login uses; the key is separate. `ANGELONE_PUBLIC_IP` is optional (sent as `X-ClientPublicIP`). `ANGELONE_MIN_INTERVAL_S` is optional (default 0.4): the gap between candle requests in the evening Angel One fallback (BL-231); a blank, non-numeric or non-positive value falls back to 0.4. A rate limit is waited out up to 20 minutes in all per run, then the run stops (`AngelRateLimited`) |
| `BROKER_ACCOUNTS_JSON` | `packages/contract-notes` (BL-168): a JSON array of Gmail mailboxes, each `{email, emailPassword (a Gmail app password), accounts: [{broker: finvasia\|angelone\|kite, accountId, pdfPassword}]}`. **One line, single-quoted** in `.env`: a pretty-printed value is read as `[` and the run fails. An account whose broker has no reader yet is skipped with a notice; an account may carry `from` (notes before that day are not stored; `kite` defaults to 2026-10-16, Momentum's start). The scheduler registers every password with `@trading/notify`'s redaction. `sheetStartColumn` from the old sheet writer is ignored |
| `TRADING_DATA_ROOT` | The local research database (`packages/trading-data`): `catalog.duckdb` + the Parquet `lake/` + gzipped `raw/` vendor responses. Default `~/TradingData`. On the owner's laptop it is `/Volumes/TradingData`, an APFS disk image on the external SSD (BL-034: ~110k day files would cost 2×256 KiB each on ExFAT). Every process refuses a root on a `/Volumes/<name>` that is not mounted (`trading_data.db.check_mounted`) rather than writing elsewhere; `tdata mount` attaches it. `obt`, `obt-api` and `obt-mcp` load the repo `.env` at start, `mbt` already did; `tdata` reads the environment only. Replaced `FYERS_DATA_DIR` (2026-09-30). The Fyers 1-minute data in it cannot be re-downloaded once contracts expire — back it up monthly with `tdata backup --to <disk>` |
| `TRADING_DATA_IMAGE` | Path of the disk image `tdata mount` attaches (and the `trading-data-mount` LaunchAgent at login / when a volume appears). Must be double-quoted in `.env`: the launchd jobs `source` it with bash and the SSD's name contains an apostrophe and a space |
| `SCHEDULER_STATE_DIR` / `SCHEDULER_LOG_DIR` | `apps/scheduler`'s run history (`scheduler.db`) and per-job logs. Defaults `~/Library/Application Support/ai-trading-agent` and `~/Library/Logs/ai-trading-agent` |
| `ATA_PORTFOLIO_CACHE_DIR` | Optional override for the disposable cache of replayed one-lot paths behind the Rotation page's portfolio stop (BL-095; default `~/.cache/ai-trading-agent/portfolio-paths`, one folder per data root, keyed on the day's lake files, the reference CSVs and the strategy file). Deleting it only makes the next request replay again; `obt rotation portfolio-warm` refills it |
| `BACKUP_VOLUME` | Mount point of the external disk the scheduler's monthly `backup` job copies `TRADING_DATA_ROOT` to (default `/Volumes/RAHUL'S SSD`). Not mounted → `~/Downloads/TradingData-backup` plus a Telegram warning |
| `BACKTEST_DATA_DIR` | Optional override for where the FastAPI/MCP service reads its Parquet bar cache (`<dir>/cache`). Defaults to `packages/option-backtesting`'s own `data/` when unset. The run registry no longer lives under this — it's in the shared `trading_data` catalog, rooted at `TRADING_DATA_ROOT` |

## Common Tasks

**Add a new broker adapter:**
1. Implement `BrokerFeed` interface from `apps/server/src/ingestion/brokers/types.ts`
2. Add the adapter file under `apps/server/src/ingestion/brokers/`
3. Update `apps/server/src/index.ts` to select the new adapter based on an env var

**Add a new personality:**
1. Insert a row into `personality_configs` in the seed migration (or via a new migration)
2. Add the personality's evolution rules to the rule engine
3. If Phase 2+, set `phase = 2` so it is gated behind the Phase 2 flag

**Add a database table:**
1. Create a new migration file `apps/server/src/db/migrations/NNN_description.sql`
2. Add TypeScript interface to `apps/server/src/db/schema.ts`
3. Run `bun run migrate` to apply

**Change a signal parameter:**
1. Adjust the env var (e.g., `SIGNAL_MIN_EXPANSION_PCT`) — no code change needed for thresholds in `PeakDetectionConfig`
2. For structural algorithm changes, modify `apps/server/src/ingestion/straddle-calc.ts`

## Gotchas

- **NIFTY lot-size gotcha** — `apps/server` once hard-coded NIFTY's lot size at 50; the real,
  effective-dated reference data (`packages/option-backtesting/src/option_backtesting/data/
  reference/lot_sizes.csv`, also read by `packages/market-reference`) said 65. Every paper P&L
  was ~30% out for months because nothing compared the two. Never hard-code a lot size or
  strike interval anywhere — always call `lotSize()`/`strikeStep()` from `@trading/market-reference`
  (TypeScript) or read the CSVs directly (Python); see that package's `CLAUDE.md` for the
  filesystem-level link between it and `option-backtesting`'s reference data.
- **Lot size belongs to the contract's expiry, not the trading day** — the exchanges revise a lot size per contract, and a contract listed before a revision keeps its old size until it expires. On 2025-01-15 NIFTY's 16 Jan weekly is 75 while the 30 Jan monthly is still 25. `lot_sizes.csv`'s `effective_date` is therefore the first expiry a size applies to (history 2024-10 → today for all six indices, each value checked against the circulars and against the vendor volumes, whose per-minute quantities are multiples of the lot). Look it up with the leg's expiry (`ReferenceData.lot_size(underlying, expiry)`, `lotSize(underlying, expiry)`) — the legwise engine's `execution.lot_sizing: historical`. Its default is `current` (owner, 2026-10-07, like AlgoTest): today's lot on every day, so a rupee stop means the same throughout. A day-keyed lookup is 3× wrong for the weeklies between 2024-11-20 and 2025-01-01.
- **Fyers token dies at the next 06:00 IST, not 24h after login** — `expires_in` is ignored: `fyersTokenExpiry()` (`packages/broker-identity`; Python mirror `fyers.token_expiry`) sets the expiry, stored rows are clamped on read from `updated_at`, and `/api/auth/fyers/status` also probes Fyers' profile endpoint so a revoked token shows Expired. Nothing refreshes it unattended: Fyers' login page has a human check (2026-10-10) and its refresh-token API is disabled (`code -16`, SEBI), so the dashboard's Login button, once a trading day, is the only way. New dashboard-login tokens are AES-256 encrypted at rest in `broker_tokens` through PostgreSQL pgcrypto; the browser receives only app ID/status/expiry. Missing, expired, or app-ID-mismatched tokens surface as “No API token” and require re-login. A pre-market token-validity check job runs at 08:45 IST on weekdays (opt-in via TOKEN_VALIDITY_SCHEDULER_ENABLED).
- **TimescaleDB is not optional** — the standard `postgres:16-alpine` image does NOT have TimescaleDB. The Docker Compose uses `timescale/timescaledb:latest-pg16`. Pointing the app at a vanilla PostgreSQL instance will fail on migration
- **Hypertable full-table scans** — a query on `market_ticks` or `straddle_snapshots` without a `WHERE time > ...` filter will scan years of data. Always filter by time range
- **Two test commands** — `bun run test:integration` requires Docker services running. Running it without them produces confusing connection errors, not a test-not-found error
- **Clockwork evolution guard** — the `is_frozen` flag must be checked in the evolution engine before any rule application. If you add a new rule that bypasses this check, Clockwork parameters will silently drift and invalidate months of comparative data
- **Comparison integrity drift** — if Precision, Adjuster, or Reducer `min_probability` thresholds drift more than 8 percentage points apart, the management comparison is invalidated. The `checkComparisonIntegrity()` function must run before any threshold evolution rule is applied
- **Simulation is not a mock** — `SIMULATE=true` runs the full production pipeline with synthetic data. It writes to the real database and Redis. Use `docker compose down -v` to reset state between test runs if needed
- **Port conflicts** — PostgreSQL default port 5432, Redis default 6379. If either is in use locally, edit the port mapping in `docker-compose.yml` and update the corresponding `_URL` env var
- **`data/cache/` is gitignored and the Python tests need it** — a fresh clone
  has no Parquet cache, so ~16 tests in `tests/unit/test_mcp_server.py` fail with
  `{"error": "no_data"}` before you have done anything wrong. Run
  `packages/option-backtesting/scripts/build-cache.sh`, which rebuilds it from
  the raw JSON committed under `data/raw/` (range derived from the fixture
  filenames, so it does not rot). CI does the same, behind an `actions/cache`
  keyed on `data/raw/**`
- **Hoisting differs by bun version** — 1.2 hoists, 1.3 isolates. A transitive
  dependency that resolves by accident under 1.2 will fail under 1.3. Four such
  latent bugs were found during the monorepo merge (`fastify-plugin`, `ws`,
  `google-auth-library`, and the `bun-types` types reference). **Always declare
  what you import**; never rely on a transitive copy being reachable
- **Notifications go through `@trading/notify`** — never call the Telegram API
  directly. It redacts every outbound string against the same registry that
  masks GitHub Actions logs, and it deliberately never sets `parse_mode`
  (broker names break Telegram's Markdown parser and Telegram then drops the
  whole message silently). `send()` is the structured API; `sendText()` is for
  a caller that builds its own layout. Buttons are `callback_data`, never
  URLs — Telegram pre-fetches links for previews, so a URL fires before anyone
  taps it. **The boundary is the contract, not a service:** `broker-login`
  runs in GitHub Actions while `apps/server` runs on Railway, so routing
  alerts through the server would mean losing the alert that says the server
  is down. Python callers reimplement ~40 lines against the same
  `Notification` shape
- **`DATABASE_URL` must be exported in the process that runs `obt`/`obt-api`** —
  not merely present in a `.env` the *server* reads. The regime section is
  omitted silently when it is missing, so a backtest that "lost" its regime
  buckets is usually this, not a data problem
- **Dashboard shows a proxy error (HTTP 502)** — the options API is not running (launchd agent
  `com.ai-trading-agent.options-api`, or `bun run py:api` by hand), or
  `BACKTEST_API_URL` does not match where it bound. The dashboard never talks
  to the Python service directly; everything goes through the Fastify proxy
- **Backtest returns "no cached sessions"** — wrong `--cache-dir`, or
  `BACKTEST_DATA_DIR` pointing somewhere other than the cache you built
- **Bun-only repo** — do not run `npm install` or `yarn install`. They generate a `package-lock.json` or `yarn.lock` that will conflict with `bun.lock`
