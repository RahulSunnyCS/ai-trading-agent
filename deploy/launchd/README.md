# Laptop scheduler (launchd)

One LaunchAgent, `com.ai-trading-agent.scheduler`, keeps the scheduler running (a second,
[the watchdog](#the-scheduler-watchdog), restarts one that stops ticking)
(`apps/scheduler`, BL-012). The jobs themselves — times, commands, retries,
catch-up windows — live in [`apps/scheduler/src/jobs.ts`](../../apps/scheduler/src/jobs.ts),
not in plists. See [`apps/scheduler/CLAUDE.md`](../../apps/scheduler/CLAUDE.md).

| Job | When (IST) | What |
|---|---|---|
| `morning-open` | 08:00 trading days (catch-up 7 h; a restart before 12:40 resumes it) | **A chain (BL-234 Phase 4)**: the Angel One check, the Quantiply · Angel One login and switch-on, AlgoTest's logins (from 08:16) with Quantiply · Shoonya's login and switch-on after them, AlgoTest's broker stop and activation, and one Telegram message. Real money: logins and activations are never retried and a cut-off step is never repeated unasked. Steps, failure policy and times: `apps/scheduler/CLAUDE.md`; a plan without running anything: `bun run jobs run morning-open --dry-run [--at HH:MM]`. GitHub's own late cron stays as a backstop |
| `morning-summary` | 09:00 trading days | One Telegram message: logins, Fyers token, last options day collected, checkout branch, disk, last-24h failures |
| `evening` | 15:45 trading days (catch-up to 23:00; a restart before 23:00 resumes it) | **A chain (BL-234 Phase 3)**; a step starts when the one before ends. The data steps (group `catalog`; retried 17:15, 18:45 and 20:15; a failure stops the chain): `collect` (`obt daily`: the day's 1-minute option data from Fyers when its token works, else Angel One, BL-079; judge it, derived tables, every leg-wise strategy, the Telegram summary), `contract-notes-capital` (`obt realised capital`, Angel One's free margin at the close, BL-168: right after `collect` because both use the Angel One login; retried once after 2 minutes, runs even when the collection failed, never stops the chain), `rotation-update` (all 298 rotation variants over the day, BL-058), `derived-rebuild`; then `t1-update` (the T1 track's 223 variants, `--soft-fail`: it Telegrams its own alert and never stops the chain). `result` (never before 16:00, `--wait-until 16:25`, retried every 5 minutes to 16:35, BL-125): one Telegram message with the day's one-lot net paper gain for Adaptive and T1 and tomorrow's strategies in full to the owner, Adaptive's part to the Option signals group; sent markers and a per-day lock make retries safe. Then the uploads, which no step before them waits a clock time for and each platform apart: AlgoTest (`algotest-export`, `algotest-upload` with `--allow-delete`, `algotest-setup`, BL-137 / BL-197; retried 4 times an hour apart, never on exit 3; group `quantiply`, so they start after the close-out) and Quantiply (`quantiply-export`, `quantiply-upload`, BL-139; same retries; group `quantiply` too, taken when the chain reaches its first upload step and let go after the last). Last, `t1-catch-up` (a strict `obt rotation update --track t1`, retried twice an hour apart) and `t1-result` (the T1 part of the result if it was not ready). The upload steps are held by the stop button and a pause under their old job ids (`algotest-evening`, `quantiply-evening`). The dashboard's Apply now runs only one platform's upload steps (`jobs run evening --only algotest-export,algotest-upload,algotest-setup`). A data step or an export cut off by a restart is run again; a cut-off upload, setup or message is not (the alert says so). The data steps wait up to 5 hours for a busy catalog. Deadlines (`Job.deadlines`, one `scheduler.deadline` Telegram each): the uploads by 17:30, `contract-notes-capital` by 18:00, the whole chain by 21:00 |
| `options-rotation-pick` | 08:45 trading days (catch-up to 09:15) | `obt rotation pick --with-t1`: record lists A, B, C and REF before 09:17, hash-chained, then the T1 track in its own journal, from last evening's list (owner, 2026-11-09: the evening is the source of truth; no 09:16 re-pick, no morning message, a private alert only on failure) (BL-058) |
| `close-out` | 15:30 trading days (catch-up 6 h; a restart before 16:30 resumes it) | **A chain (BL-234)**, steps in order, a failed step never stopping the next: `fyers-login-recheck` (`mbt token-remind --evening`, not after 15:45); `algotest-deploy-check` (from 15:35, not after 15:45); `live-capture` (from 15:40, `live-capture.ts --soft-fail`, BL-141: every strategy that ran today on AlgoTest and Quantiply, the tool's or the owner's own, with live ₹, multiplier and fills, to `TRADING_DATA_ROOT/rotation/live/<day>.jsonl`, GET calls only; also back-fills 5 days); `quantiply-disable` (`quantiply-deploy.ts --mode disable --apply`, retried twice 5 min apart: the safety net, never gated, so a stuck algo cannot trade next week); `live-capture-retry` (from 15:55, `--no-backfill`, retried twice 8 min apart, done by about 16:30; alerts once if the day is still not captured). In the `quantiply` group, before the 16:45 upload, which can then delete the algos |
| `morning-topup` | 09:19 trading days (catch-up 3 h; a restart before 10:00 resumes it) | **A chain (BL-234)**: `quantiply-export` and `quantiply-topup` (both held as `quantiply-topup`, not after 09:49, retried once 2 min apart; a failed top-up does not stop the enable), then `quantiply-deploy-topup` (never retried, held as `quantiply-deploy-topup`): enables a pick the 08:10 switch-on missed and switches off an enabled one the day's entry does not have, never an algo within 90 s of its start (TOO LATE, reported) |
| `backup` | 1st Sunday of the month 10:00 (catch-up all week, starting only 09:30 to 10:30 on a trading day and 09:30 to 18:00 on others, so it never holds up the evening) | `tdata backup` to `/Volumes/RAHUL'S SSD/TradingData`; to `~/Downloads/TradingData-backup` with a Telegram warning when the SSD isn't plugged in |
| `fyers-login-reminder` (and the `fyers-login-recheck` step of `close-out`) | 08:05 trading days (catch-up 1 h); the re-check at 15:30 | `mbt token-remind --send`: when Fyers does not accept today's token, a Telegram reminder with a link to the hosted Broker logins page for a phone login (and a warning if the Momentum API or the tunnel below is down); silent otherwise |
| `momentum-orders` | 09:35 on the week's order day (Friday, or the last trading day before a holiday Friday) | `mbt orders run --send --until 10:00`: the one Momentum message of the week, the orders or what is wrong |
| `momentum-preview` / `-final` | Fri 14:40 / 16:45 | `mbt weekly --run preview|final` |
| `momentum-stock-ingest` | Fri 19:30 | `mbt stocks sync`, then the stock/Custom Index/Broad final (needs the GUI session) |
| `momentum-journal-check` | Fri 21:00 | `mbt journal check` (no message) |
| `momentum-live-rules` | Fri 21:30 | `mbt live-rules check` (a rule hit is told by the 22:15 job) |
| `momentum-history` | Fri 22:00 | `mbt verify history` (BL-001 Phase 4): names any stored history up to the anchor Friday that changed (no message) |
| `momentum-next-orders` | Fri 22:15 | `mbt orders next --send`: plans and saves next Friday's orders; a message only on a problem |

Failures and missed runs reach Telegram immediately (a `quiet` Momentum job's only show on the Jobs page and in the summaries); successes only appear in the morning
summary.

## The data-root mount agent

`com.ai-trading-agent.trading-data-mount` is a second LaunchAgent, deliberately **not** a
scheduler job: the scheduler's own jobs read and write the research database, so the volume
holding it must be attached first. `TRADING_DATA_ROOT` is `/Volumes/TradingData`, an APFS disk
image on the external SSD (BL-034). The agent runs `tdata mount` (idempotent: already mounted is
a no-op) at login and whenever a volume appears under `/Volumes`, so plugging the SSD in is
enough. With the SSD unplugged it logs why (`~/Library/Logs/ai-trading-agent/trading-data-mount.log`)
and every reader and writer refuses the unmounted root instead of writing elsewhere. It needs
`TRADING_DATA_ROOT` and `TRADING_DATA_IMAGE` in the repo `.env`; `install.sh` installs it with
the scheduler.

## The scheduler watchdog

`com.ai-trading-agent.scheduler-watchdog` runs `apps/scheduler/src/watchdog.ts` every 2 minutes.
KeepAlive restarts the scheduler only when its process exits; on 2026-11-30 the process stayed up
while its timer stopped, and nothing ran for eleven hours. The loop now writes `heartbeat.json`
(scheduler state folder) after every tick. A heartbeat older than 6 minutes, still unchanged after
90 more seconds awake, is a stall:

- no job running: the scheduler is restarted (`launchctl kickstart -k`) and Telegram says so;
- work running (an open run whose step's process group is still alive; the run's pid is the
  scheduler's own and is ignored; the all-day `rotation-live-board` and `trade-monitor` never count,
  their detached step survives the restart; a stop-button square-off, or a history that cannot be read):
  Telegram says so, and the restart waits for it, at most 20 minutes. A subprocess step already
  started keeps running after the restart; in-process work (the backup, the summaries) does not,
  nor do later steps and retries, and an open run's slot is not run again;
- the restart is written to `watchdog.json` first; if that fails, nothing is restarted;
- a message Telegram refuses is kept and sent by a later run;
- one restart per stall: if the heartbeat never advances, a second alert and no more restarts
  (a restart launchd refuses is tried again every run, reported once).

After the restart, missed slots are caught up or reported as after a sleep. A sleeping Mac is not
covered: the watchdog sleeps too. Log: `~/Library/Logs/ai-trading-agent/scheduler-watchdog.log`.
Alerts use the `scheduler.failure` switch.

To stop the scheduler on purpose, unload the watchdog first
(`launchctl bootout gui/$(id -u)/com.ai-trading-agent.scheduler-watchdog`), or it reports a stall.

## The always-on APIs and tunnel

Three more LaunchAgents, also not scheduler jobs, keep what the hosted dashboard and a phone login
need running (`docs/remote-dashboard.md`): `com.ai-trading-agent.momentum-api` runs `uv run mbt serve`
(127.0.0.1:8765, from this checkout's `packages/momentum-backtesting`),
`com.ai-trading-agent.options-api` runs `uv run obt-api` (127.0.0.1:8000, from
`packages/option-backtesting`; the Options Lab, Rotation and Trade book pages) and
`com.ai-trading-agent.tunnel` runs `cloudflared tunnel run` (`~/.cloudflared/config.yml`). All
start at login and are restarted if they exit; logs `momentum-api.log`, `options-api.log` and
`tunnel.log` in `~/Library/Logs/ai-trading-agent/`. Stop a hand-started `bun run start` stack or
`bun run start:tunnel` before installing, or the agent's copy waits for the port.

`bun run start` / `start:backend` from this checkout restart both APIs through launchd
(`launchctl kickstart -k`) instead of starting second copies, and `bun run stop:research` leaves them
running. From another worktree the ports are taken: `launchctl bootout gui/$(id -u)/com.ai-trading-agent.momentum-api`
(and `…options-api`) first, and `deploy/launchd/install.sh` (or `launchctl bootstrap`) afterwards. After pulling a
Momentum API change: `launchctl kickstart -k gui/$(id -u)/com.ai-trading-agent.momentum-api`; after
an options API change, the same with `com.ai-trading-agent.options-api`.

## Commands

```bash
deploy/launchd/install.sh                                    # install; also retires the old per-job plists
bun run --filter @ata/scheduler jobs status                  # every job: last run, next run
bun run --filter @ata/scheduler jobs run <job>               # run one now
launchctl print gui/$(id -u)/com.ai-trading-agent.scheduler  # loaded? running?
tail -f ~/Library/Logs/ai-trading-agent/scheduler.log
deploy/launchd/uninstall.sh
```

## Things to know

- Moving to a Mac mini: see [`docs/mac-mini.md`](../../docs/mac-mini.md).

- **Install before 07:55 on a trading day**, or run what `install.sh` lists afterwards. The
  scheduler never runs a slot that fell before its first start (those belonged to the old
  plists, which `install.sh` removes), so installing at 08:03 would otherwise skip that
  day's broker-login. `install.sh` prints the slots that are already past, with the command
  to run each (`bun run --filter @ata/scheduler jobs skipped` shows the same).

- **Jobs run from `~/Projects/ai-trading-agent`'s working tree**, so whatever branch is
  checked out there is the code that runs. The morning summary flags a branch other than
  `main`. Restart after pulling a scheduler change:
  `launchctl kickstart -k gui/$(id -u)/com.ai-trading-agent.scheduler`.
- **Asleep at a job's time:** the scheduler catches the slot up on wake if it is still
  within that job's catch-up window, otherwise it alerts that the run was missed.
- **Off:** nothing runs. To wake or power on the Mac before 08:00 on weekdays:
  `sudo pmset repeat wakeorpoweron MTWRF 07:55:00`.
- **The stop button (BL-143 Phase 4) lives in this process.** With `STOP_BUTTON=on` in the
  repo-root `.env` (and a restart: `launchctl kickstart -k gui/$(id -u)/com.ai-trading-agent.scheduler`),
  the scheduler long-polls the Telegram bot and is its only `getUpdates` consumer: nothing else
  may poll the bot. While the scheduler is down (laptop asleep or off) the button does not
  answer; do the stop by hand then (Quantiply's square off & terminate, algotest.in/live's
  Square Off). A confirmed stop holds the tool **until it is lifted** (Telegram's Resume, or
  `cd packages/broker-login && node_modules/.bin/tsx src/stop-button.ts --clear-hold`): no
  `algotest-*` upload or deploy and no `quantiply-*` upload or enable runs, however it is
  started (`jobs status` shows those slots as ok, held). The hold is the file
  `TRADING_DATA_ROOT/stop/HOLD.json` or its copy `stop-hold.json` in the scheduler's state
  folder; if neither could be written, only the running scheduler holds it, in memory, and
  a restart lifts it: the stop's report then says HOLD NOT SAVED. `quantiply-disable` still runs. A slot
  the hold refused is not caught up: run it by hand after lifting the hold.

## Wake schedule (BL-143)

On 2026-10-19 the 16:40 / 16:45 uploads ran at 20:27, as catch-ups, because the laptop slept.
The morning summary now lists the previous trading day's jobs that ran late like that ("Ran late
after sleep"). Keeping the laptop awake is a macOS power setting, so **the owner runs these**; no
job or script in the repo changes them.

1. **The morning wake.** `pmset repeat` keeps one repeating wake, so pick one time:

   ```bash
   sudo pmset repeat wakeorpoweron MTWRF 07:55:00   # recommended: the 08:00 jobs run on time
   sudo pmset repeat wakeorpoweron MTWRF 08:50:00   # BL-143's first suggestion: wake for the 09:00-09:25 jobs only;
                                                    # the `morning-open` chain then runs as a catch-up at ~08:50: its Angel One check (not after 09:10) and the two Quantiply switch-ons (not after 09:05) are late and the alert names them; the logins still run (until 15:00)
   pmset -g sched                                   # check what is set
   ```

2. **An optional second wake for the evening jobs** (16:40 AlgoTest upload, 16:45 Quantiply
   upload, 16:55 Quantiply enable). `pmset repeat` cannot hold a second wake; `pmset schedule`
   adds one-off ones, so schedule the next four weeks' weekdays in one go (re-run monthly):

   ```bash
   for d in $(seq 0 27); do
     day=$(date -v+${d}d +%u)                      # 1-5 = Mon-Fri
     [ "$day" -le 5 ] && sudo pmset schedule wake "$(date -v+${d}d +%m/%d/%y) 16:35:00"
   done
   pmset -g sched
   ```

3. **Staying awake once woken.** A scheduled wake does not stop the Mac going back to sleep at
   its idle timer, and a closed lid on battery always sleeps. On the power adapter, System
   Settings › Battery › Options › "Prevent automatic sleeping on power adapter when the display
   is off" keeps it awake. The `trade-monitor` job (09:04-15:30) holds `caffeinate -i` while it
   runs, so the Mac does not idle-sleep during the session; that assertion ends with the job and
   changes no setting.

**Done when** a trading day's 16:40 job runs at 16:40 (the next morning summary has no "Ran late
after sleep" line).
