# BL-249 — Run the T1 daily trading jobs on a small cloud server

| | |
|---|---|
| **Priority** | P1 — protects real money: the morning jobs depend on a MacBook staying awake |
| **Status** | Planned |
| **Type** | feature |
| **Area** | infra / options / broker-login |
| **Created** | 2026-12-01 |
| **Depends on** | the AlgoTest activation failures being fixed (separate session, 2026-12-01); BL-234 (scheduler job chains) changes the job list this moves |
| **TODO.md row** | — (filled in when started) |

## Context

The owner (2026-12-01): the Mac was chosen as the server because the backtest database is large
and costly to host. T1 does not need the old data, so run it in the cloud with little expense, and
have the morning activation work on time.

Measured on 2026-12-01:

- `TRADING_DATA_ROOT` is 47 GB. Under it: `research/` about 24 GB, `lake/` 15 GB (1-minute bars
  12 GB), `raw/` 5.5 GB.
- Stored rotation results, which the ranking reads: about 24 MB (`rotation/results` and
  `rotation/track_t1/results`). The catalog is 232 MB.
- NIFTY + SENSEX option bars: about 180 MB per 80 trading days (about 2.3 MB a day).
- The ranking needs 63 days to start (`WARMUP`) and looks back at most 126 (`LOOKBACKS_NEW`).
  The T1 drawdown line reads 730 calendar days of results.
- 2026-12-01: `broker-login` started 08:04, the Mac slept on battery, it timed out at 08:50, and
  `algotest-activate` then found the data volume not mounted. The wake time was 08:50; it is now
  07:55 with `sleep 0` on charger (owner, 2026-12-01).
- `algotest-activate` ended with exit 1 on almost every run since 2026-11-09, including awake
  mornings. Hosting does not change that.

## Goal

The daily T1 loop (logins, activation, collection, ranking, Telegram) runs on a server that does
not sleep, at about US$25 a month or less, and the Mac keeps the full history without hand work.
AlgoTest accepts broker logins only from 08:15 IST, so the target is: login and activation done by
08:30 on every trading day, well before the 09:17 first entry.

## Out of scope

- Hosting the research database, backtests, sweeps or Momentum research.
- Deleting data on a rolling window: at under 1 GB a year for NIFTY and SENSEX it saves nothing
  and risks removing the wrong data.
- Any change to what is traded or how it is ranked.

## Plan

### Phase 1 — What moves, and where it runs
- **Tasks:** list every scheduler job as server, Mac or either, with what it reads and writes
  (including margin inputs from `contract-notes`, the catalog, derived tables, the live board).
  Mark the jobs that need a home IP (`needs: home`). Compare hosts with prices read from their own
  pages: an Indian region, 2 vCPU / 4 GB.
- **Deliverables:** the job table and the data set to copy, with sizes, in this file.
- **Done when:** the owner has picked the host and the job split.

### Phase 2 — Runs on Linux
- **Tasks:** replace the Mac-only parts (launchd, disk image and mount check, `caffeinate`,
  `~/Library` paths); install Bun, Node 20, uv, Playwright, qpdf; a supervised service that
  restarts; secrets file readable only by the service; SSH keys only, no open ports beyond what is
  needed; the dashboard tunnel and phone logins (Fyers, Kite) pointed at the server.
- **Deliverables:** a setup script and a runbook under `deploy/`.
- **Done when:** from a clean server the script brings up the scheduler with every switch off.

### Phase 3 — Data seed and one-way sync
- **Tasks:** copy results, catalog, rotation journals and about six months of NIFTY and SENSEX
  options. Decide the single writer per file: the server writes new days and the journals; the Mac
  pulls them when awake and never writes them back.
- **Deliverables:** a seed command and a scheduled pull on the Mac, both safe to re-run.
- **Done when:** after a week the Mac's copy of each new day matches the server's.

### Phase 4 — Shadow run
- **Tasks:** two weeks with the server collecting, ranking and exporting, all upload, deploy and
  stop switches off; compare its picks and exports with the Mac's each day. Try AlgoTest and
  Quantiply logins from the server's address.
- **Deliverables:** a daily difference line and a short result here.
- **Done when:** picks and exports match on every day, or each difference is explained, and logins
  work from the server.

### Phase 5 — Cutover
- **Tasks:** on a non-trading day, turn the Mac's live jobs off first, then the server's on.
  Update the GitHub backup login, `technical.md`, `overview.md` and `business.md`. Write the
  fall-back-to-Mac steps.
- **Deliverables:** the switched setup and the fall-back steps.
- **Done when:** five trading days run on the server, and the fall-back has been read through once.

## Risks

- **Double activation** if both machines have live switches on: switch the Mac off first and keep
  one holder of the switches.
- **Broker passwords and TOTP seeds on a rented machine:** copy only what the server's jobs need,
  lock it down, and know how to rotate each one.
- **Brokers or platforms treating a data-centre address differently:** found in Phase 4.
- **Pick drift** from a partial history (the ranking hashes the history it read; the standing line
  needs two years): copy the whole results store, which is small.
- **New strategies need back-filling** over old days: do that on the Mac and copy the results.
- **Server down at 08:00:** keep an alert that does not depend on the server, and the manual path.

## Open questions

- Which host and monthly budget (an earlier web search showed about US$20-24 for 4 GB in Mumbai;
  a free Oracle tier was not checked)?
- Does Momentum's Friday work move too, or stay on the Mac?
- Do the contract-notes run and its PDFs (needed for margin figures) move?
- Does the dashboard point at the server, the Mac, or both?
- Would an always-on Mac mini at home be preferred over a rented server?

## Log

- 2026-12-01 — created from the owner's discussion; priority P1 assigned.
