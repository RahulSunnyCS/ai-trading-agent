# BL-234 — Scheduler pipelines: merge the clock-chained jobs into a few ordered chains

| | |
|---|---|
| **Priority** | P2 — fewer things to watch and no more jobs started on a guess of how long the one before takes; the morning chain touches real money, so it is last and careful |
| **Status** | In progress — Phases 1, 2 and 3 live since 2026-12-16; Phases 3b (evening gaps, deadlines) and 4 (`morning-open`) merged 2026-12-29, Phase 4 not run live yet; Phase 2b next |
| **Type** | improvement |
| **Area** | scheduler / infra |
| **Created** | 2026-11-18 |
| **Depends on** | none. Interacts with BL-231 (if the session collects option data, the evening chain loses its first step) |
| **TODO.md row** | 1.14 |

## Context

`apps/scheduler` runs 53 jobs (BL-012). Many are one process chained to another by
**clock time**, not by a real dependency:

- Morning: `angel-login-check` 08:00 → `broker-login` 08:02 → `quantiply-deploy` 08:10 →
  `algotest-activate` 08:11 → `options-rotation-pick` 08:45. The `quantiply` group already makes
  the first four run one after another; the times only say when each may start. The login waits for
  AlgoTest's 08:16 broker window and ends about 08:20, so `quantiply-deploy` in fact starts then
  (on 18 Nov it ran at 08:17, not 08:10).
- Evening: `options-evening` 15:45 → `options-rotation-result` 16:00 (retried to 16:35) →
  `algotest-evening` 16:40 → `quantiply-evening` 16:45 → `options-rotation-t1-update` 21:00. The
  16:40 and 16:45 slots exist only so the two uploads never log in at once, and each has its own
  retry ladder to wait for results that may not be ready.
- About a dozen alert-only checks (`check-*`, `calendar-upkeep`, `gh-auth-check`, the reminders),
  the contract-notes run plus three retries at 07:30, 10:30 and 15:30, the Friday momentum jobs
  from 19:30 to 22:00, and the 15:30–15:55 close-out jobs.

The runner already supports a job with several `steps` run in order, stopping at the first failure
(`options-evening` is five steps). What it lacks is what the morning chain needs: a per-step
failure policy, resume after a failure or a sleep without redoing finished steps, and a per-step
status on the Jobs page.

Last list of jobs and the groups they sit in: the scheduler's `jobs status` and `apps/scheduler/src/jobs.ts`.

## Goal

Roughly 18–20 jobs instead of 53 (34 after Phase 3, counting BL-242's silver job from main; 29 after Phase 4), with these true:

- A chain starts its next step when the one before it **ends**, not at a guessed clock time; a step
  that must not run early declares `notBefore`.
- A failed step does not stop the steps that do not depend on it, and a re-run or catch-up after a
  sleep resumes at the first unfinished step.
- The Jobs page shows each step's result, so one red chain never hides which step failed.
- Nothing that today waits for the exchange, a mailbox or the owner's phone moves off its time.

## Out of scope

- The MCX jobs (`mcx-forward-spread` 18:00 quotes, `mcx-collect` waiting for the close,
  `mcx-forward-score`), `backup`, `weekly-digest`, the Kite reminders.
- The fixed-time jobs: `trade-monitor`, `rotation-live-board`, Friday `momentum-orders` /
  `momentum-preview` / `momentum-final`, the 08:05 Fyers reminder, `morning-summary`.
- Changing what any job does. Only when and in what order they start.
- Logging in to any platform more often, or retrying a login that was refused.

## Plan

### Phase 1 — Merge what needs no runner change (revised 2026-11-18)
Reading the code showed that only two of the planned merges are safe before the runner has a
per-step failure policy. The rest moved to Phase 2 (below).
- **Done (built 2026-11-18, branch `bl-234-scheduler-pipelines`, not yet merged or restarted):**
  - `morning-checks` (trading days 08:30): `check-nifty50-membership`, `calendar-upkeep`,
    `check-blocked-dates`, `gh-auth-check`, `universe-refresh-reminder`,
    `check-stock-ca-baseline-age`, `check-stock-review-queue`. `evening-checks` (17:00):
    `check-lot-sizes`, `check-expiry-calendar`. A suite runs every member and never stops at a problem;
    a member with retries (the three network checks, 2 × 30 min) is retried alone; the alert is ONE
    message naming each problem with its own fix. Nine jobs become two.
  - `contract-notes`: one job at 00:00, 07:30, 10:30 and 15:30 (`Schedule.at` may now be a list; the
    loop serves the latest slot only). Four jobs become one.
  - 53 jobs → 43. Tests: the suite's behaviour, multi-time schedules, the registry.
- **Moved out of Phase 1, and why:**
  - `momentum-friday-evening`: `momentum-journal-check`, `momentum-live-rules` and `momentum-history`
    `alertsItself` and write their own `logFile`s that the Momentum dashboard reads; `live-rules` and
    `history` are independent safety checks that a failed `journal-score` must not skip. Needs
    per-step `alertsItself`, `logFile` and failure policy (Phase 2).
  - `close-out`: `quantiply-disable` is the safety net that must run even when `live-capture` fails;
    a chain that stops at the first failure would skip it. Needs the failure policy (Phase 2).
  - `morning-topup`: `quantiply-topup` has `retries: 1` (not on exit 3) and a 0.5 h catch-up;
    `quantiply-deploy-topup` has `retries: 0` and 3 h. A whole-job retry would re-run an enable, which
    must never repeat. Needs per-step retries and catch-up (Phase 2).
- **Done when:** `jobs status` lists the merged jobs, and one week of trading days runs with the same
  Telegram messages and alerts as before (one message per bad morning where there were several),
  and `jobs run morning-checks` runs by hand. The scheduler must be restarted to read `jobs.ts`
  (`launchctl kickstart -k gui/$(id -u)/com.ai-trading-agent.scheduler`).

### Phase 2 — Runner: step failure policy, resume, per-step status
- **Done (built 2026-11-18, same branch, not merged or restarted):**
  - **Chains.** A `Job` may carry `chain: ChainStep[]` instead of `steps`. Each step has its own timeout,
    retries and delay, `noRetryExitCodes`, `onFail` (`stop` or `continue`), `requires` (skipped when a step
    it needs did not pass; held when that step was held), `notBefore` / `notAfter` (wait for a time, or
    record the step `late`, which is no failure), `alertsItself`, `logFile`, `holdId` and `fixHint`. A chain
    has no job-level retries. (`chain.ts`, `step.ts`.)
  - **Step rows.** `run_steps` in `scheduler.db`: `ok`, `failed`, `skipped`, `held`, `late`, `carried`,
    `running`, `unknown`. `GET /runs/:id/steps`; `GET /jobs` lists a chain's step ids.
  - **Resume.** The loop restarting a slot whose run was cut off (`restartIfInterruptedUntil`) resumes the
    earlier run of that slot by itself; a hand run resumes with `jobs run <chain> --resume` (or the API's
    `{"resume": true}`), starts at a step with `--from <step>`, or ignores the past with `--fresh`. A step
    that passed is `carried`, never run again. A step that was `running` when the run was cut off is
    `unknown`, and a resume refuses (exit 4) rather than repeat it: a login sent or an algo enabled must not
    repeat; `--from` runs it or skips it on purpose.
  - **Alerts.** One message per chain failure naming each failed or skipped step with its own fix, what
    passed, and the resume command; a step that alerts itself and really ran is left out.
  - **Holds per step.** The stop button's hold and the settings pause check a step's `holdId`, so the held
    lists keep the old job ids (`quantiply-topup`, `quantiply-deploy-topup`); `quantiply-disable` has none.
  - **Jobs page.** A chain's latest run opens a Steps panel (result, tries, time, note) and a Resume button
    behind a confirmation.
  - **The trade monitor** (`packages/broker-login/src/monitor-plan.ts`) names `close-out` and
    `morning-topup` for its "does a login job run now" test; the pause's "next session" cutoff moved from
    09:22 to 09:52, the end of the top-up chain.
  - **Merged by it:** `close-out` (15:30: `fyers-login-recheck`, `algotest-deploy-check`, `live-capture`,
    `quantiply-disable`, `contract-notes-capital`, `live-capture-retry`; every step `continue`, so the
    switch-off always runs) and `morning-topup` (09:19: `quantiply-export`, `quantiply-topup`,
    `quantiply-deploy-topup`; a failed top-up does not stop the enable, as before). Eight jobs become
    two: 43 → 37 jobs.
- **Not done, and why:** `momentum-friday-evening`. The Momentum API reads those jobs' run rows by job id
  and labels them with fixed clock times (`api.py` `_SCHEDULED_RUNS`, `_SCHEDULER_JOB_IDS`,
  `_scheduler_last_runs`), and their own log files for "ran late". Merging them needs that panel changed to
  read step rows and a different "when" per step, in another package (**Phase 2b**).
- **Tested:** 22 chain tests (order, stop, continue, requires, retries, `notBefore`, holds, resume,
  unknown step refusal, `--from`, alerts), API, registry, the monitor's lists, the dashboard panel; typecheck,
  Biome, scheduler 303, broker-login 358, dashboard 2098 tests.
- **Done when:** a simulated failure in each kind of step gives the expected result and resumes correctly
  (tested), a login step is never sent twice on a resume (tested: no retries, `unknown` refusal), and one
  week of live runs of `close-out` and `morning-topup` match the old jobs' messages and uploads.
- **Before the live restart:** restart the scheduler outside 09:19–12:19 and 15:30–21:30 on a trading day, or
  the first start will catch up the new chain slot at once (the new job ids count as new).

### Phase 2b — `momentum-friday-evening`
- **Tasks:** make the Momentum panel read `run_steps` (step ids `momentum-stock-ingest`,
  `momentum-journal-check`, `momentum-live-rules` kept as step ids), drop its fixed "Fri 21:00" labels for a
  chain, then merge `momentum-stock-ingest` → `momentum-journal-score` → `momentum-journal-check` →
  `momentum-live-rules` → `momentum-history` (the three `alertsItself` steps and their `logFile`s kept;
  `journal-score` requires the ingest; the rest independent).
- **Done when:** the Momentum "scheduled runs" panel shows the same four runs from the chain's steps.
- **Watch:** a chain holds the `catalog` group for its whole run, so the 21:00 T1 update on Fridays waits
  behind it.

### Phase 3 — `evening` chain
- **Done (built 2026-11-19, same branch, not merged or restarted):** one chain `evening` (15:45 trading days)
  replaces `options-evening`, `options-rotation-result`, `options-rotation-t1-update`, `algotest-evening` and
  `quantiply-evening`: 37 → 33 jobs (34 with BL-242's silver spread job). Steps, each starting when the one before ends:
  `collect` → `rotation-update` → `derived-rebuild` (retried 17:15 / 18:45 / 20:15 as before; a failure stops
  the chain) → `t1-update` (`--soft-fail`) → `result` (never before 16:00, retried every 5 minutes to 16:35;
  a failure does not stop the uploads) → `algotest-export`, `algotest-upload`, `algotest-setup` → 
  `quantiply-export`, `quantiply-upload` (each platform's steps `continue` past the other's failure; `requires`
  inside a platform; retried 4 × 1 h, never on exit 3; held under the old job ids) → `t1-catch-up` (strict,
  retried twice an hour apart) → `t1-result`. The 16:40 / 16:45 slots and the retry ladders that waited for the
  results are gone: the uploads cannot start before the data is in.
- **Runner additions it needed:**
  - **Step groups, taken lazily.** A step may name a `group` (`catalog` for the data steps, `quantiply` for the
    AlgoTest and Quantiply steps). A chain takes a group when it reaches that step and holds it until a step that does not use it runs, and takes it again when a later step needs it (first
    built as 'to the end'; the review fixes let it go earlier), so the chain starts at 15:45 without waiting for
    the 15:30 close-out's `quantiply` group, which it meets only at its first upload step, after the switch-off. Without this the whole evening
    would have started about 40 minutes late. `groupsOf(job, only)` is every group a run holds.
  - **`only`.** `jobs run evening --only a,b` and `{"only": [...]}` run just those steps; the others count as
    done, leave no rows and never resume. The dashboard's **Apply now** buttons (Settings › Automation) now run
    `algotest-export`, `algotest-upload`, `algotest-setup` or `quantiply-export`, `quantiply-upload`, not a
    whole chain; they used to start the two upload jobs.
- **What else moved with it:** `monitor-plan.ts` (the monitor's login-job list names `evening`), the Options Lab
  evening run bar (`EVENING_JOB_ID = 'evening'`, so its status now includes the uploads), the Python overview's
  wording, the Guide, the launchd README and the project docs. The stop hold and the pause keep their old ids
  (`algotest-evening`, `quantiply-evening`) as step hold ids, so a pause still counts the evening upload as for
  the next session.
- **Tested:** the chain's shape and order, holds, groups and `only` in `chain.test.ts` and `schedule.test.ts`;
  the API's `only` and `groups`; the dashboard's Apply now body. Scheduler 313, dashboard 2098, broker-login
  monitor plan 34 tests; typecheck and Biome clean.
- **Done when:** three evenings run end to end with the same messages and the same AlgoTest and Quantiply
  uploads as the old jobs, including one evening where the data is late.
- **Risks found:**
  - On a bad evening the chain is long: data retries run to about 20:15, then each upload retries up to four
    times an hour apart, one platform after the other, so a worst case ends after midnight and holds the
    `catalog` and `quantiply` groups meanwhile. The old jobs ran in parallel, so one platform's failure did not
    delay the other's. Both uploads are only needed by 08:02 / 08:11, so I kept the old retry counts.
  - The Options Lab run bar reads the chain as the evening run, so an upload failure shows there as failed.
  - **Fixed after the PR #459 review (2026-11-19):** resume now takes the latest row of each step across the
    runs of the slot or day (`priorSteps`), so a refused resume or an Apply now cannot make it repeat a passed
    step; a chain lets a group go when a step that does not use it runs, and takes it again for a later one (`run_groups`), so the evening chain no
    longer holds `catalog` through the uploads; the AlgoTest steps take the `quantiply` group, so they start
    after the close-out as the 16:40 slot did; an Apply now whose every picked step is held answers 409 again.
    Still open from that review: the monitor lists the whole `evening` chain as a login job, the unscheduled
    check `Job`s kept for the suites, and the repeated chain descriptions across docs.
  - A group held by a lazily taking chain can in principle deadlock with a job that needs both groups; none does.

### Phase 4 — `morning-open` chain (real money; last)
- **Owner answers, 2026-11-19 (asked before any code):**
  - **The Telegram message:** ONE message, at the end of the chain (about 08:20), with the logins and each Quantiply
    account's switch-on report, as today's 08:10 message; Quantiply is switched on at about 08:06 but is reported then.
  - **GitHub's backup:** handed over after each part (Quantiply's failure right away), and `LOCAL_LOGIN_DONE` set when the
    last asked part ends. (I also set it at once after a part that failed, so a refused PIN is never sent again by the
    backstop between the two parts; recorded here because it is a small step beyond the literal answer.)
  - **Quantiply · Shoonya's verification login** stays after AlgoTest's login, in the AlgoTest part (same process as
    AlgoTest's Finvasia login, so the in-process TOTP rule applies).
  - **Latest useful times** keep the old catch-up windows: Angel One check 09:10, Quantiply switch-on 09:05 (the 09:19
    `morning-topup` chain is the net), AlgoTest catch-up and activation 12:40. *(Corrected in the PR #462 review: the first
    build also cut the two LOGINS down to 09:05 and 12:40; the old `broker-login` job caught up for 7 h, so the Quantiply
    · Angel One + Kite login and the AlgoTest login are `notAfter: 15:00` again.)*
- **Built (2026-11-19, on top of the Phase 3 branch, not merged or restarted):** one chain `morning-open` (08:00, trading
  days, catch-up 7 h, a restart before 12:40 resumes it) replaces `angel-login-check`, `broker-login`,
  `quantiply-deploy` and `algotest-activate`: 33 → 30 jobs. Steps: `angel-check` → `quantiply-login` →
  `quantiply-deploy` (Angel One's account) → `quantiply-deploy-shoonya` → `algotest-login` (`notBefore` 08:16) →
  `algotest-catch-up` → `algotest-activate` → `morning-message`. `options-rotation-pick` (08:45) and `morning-summary` (09:00) stay fixed-time jobs.
  - **Failure policy:** a failed check stops nothing; a failed Quantiply · Angel One login skips only that account's
    switch-on (Shoonya's own switch-on has no `requires`: it logs in by itself, as the old 08:10 job did for both
    accounts); a failed AlgoTest login skips nothing. **Corrected in the PR #462 review:** the first build had
    `algotest-activate` `requires` the AlgoTest login, but `--part algotest` exits 1 when only one broker, or only
    Quantiply · Shoonya, fails, so one failure cost every AlgoTest account its day; the old 08:11 job did not depend on
    the login and the activation reports each broker not logged in, so the dependency is removed (the order stays). The
    message says "switch-on not run" when that step did not run.
  - **No retries** on any login, catch-up or activation step (a refused PIN sent again locks an account, a second
    activation double-activates real money). The old 5-minute retry of the Angel One check is gone too: it only helped a
    network blip and would have held Quantiply's switch-on back. A step cut off mid-run is `unknown` and a resume refuses.
  - **A step past its time** is recorded `late` (checked before the `notBefore` wait, again after it and again after the
    group wait, so a Mac that sleeps through a wait starts nothing late), never waited for, and (new `alertLate` on a chain step, `chain.ts`,
    `alerts.ts`) counted as a problem so the one alert names it; its dependents are held.
  - **GitHub's "already logged in today" check** (`local-login.ts`, `githubLoggedInToday`) no longer counts a run this
    machine dispatched itself: the Quantiply part's Quantiply-only fallback (`only=none`) would otherwise make the
    AlgoTest part exit 0 with nobody logged in on AlgoTest or Quantiply · Shoonya (PR #462 review; unit-tested).
  - **`broker-login` split:** `local-login.ts --part quantiply|algotest` (no flag = the whole login, as before); each part
    records its own body under `parts` in `<state>/broker-login/<day>.json`, the top level is them combined, so the 09:00
    summary and the message read it unchanged. `main.ts` is untouched: the parts narrow its environment. The Quantiply part
    waits for the next TOTP window before its first Angel One code (the check ran on the same seed seconds before; the old
    jobs were two minutes apart) and after its login (the switch-on logs in next).
  - **Holds:** the stop hold and the pause keep their old ids as step `holdId`s (`quantiply-deploy`, `algotest-activate`
    for the catch-up and the activation); the held lists in `stop-hold.ts` are unchanged and a test pins them. The logins and the
    message are never held.
  - **The `quantiply` group** is taken at the first Quantiply step (`quantiply-login`) and let go after the last step that needs it (`algotest-activate`), so the message step holds nothing; the old jobs held it for the same span. It is NOT
    retired: `close-out`, `morning-topup` and `evening` still use it.
  - **Dry run:** `jobs run morning-open --dry-run [--at HH:MM]` (`chain-plan.ts`): the order, the 08:16 wait and any hold or
    late skip, with no process, login, row or log; steps are taken as instant.
  - **Other readers moved:** the trade monitor's platform-job list (`morning-open`), the Overview Logins card (reads the
    chain's latest run), the Guide's Jobs, Broker logins, Overview and Settings pages, the scheduler and broker-login
    `CLAUDE.md`, `technical.md` and `overview.md` (name the chain, not its steps), the launchd README.
- **Tested:** `morning-open.test.ts` (the real chain with its commands replaced: order, the 08:16 wait, each failure
  policy, one alert, the stop hold, a late start at 09:30 and 13:00, a cut-off login refused on resume, the dry run), the
  registry and monitor-plan tests, `local-login-plan` (the parts, their combined body), the morning report's "not run".
  None of it logs in anywhere, and no test depends on resume across a refused or `only` run (PR #459's review finding).
- **Not done / open:**
  - Not run live: nothing in this phase has logged in, switched on or activated anything.
  - `maxRunMinutes` ignores a chain's waits and a step's group wait (the 08:16 wait, one timeout per group); the monitor
    only uses it for rows nothing closed.
  - The Overview card shows the whole chain's result as "Morning login": a failed Angel One check makes it read failed.
  - `LOCAL_LOGIN_DONE` is set at once when a login part fails, the Quantiply one included (a refused PIN must not be sent
    again), so if the Mac dies between the two parts GitHub's backstop does not log AlgoTest in either.
- **Changed before merging (2026-12-29, the reviews of 21 Nov to 9 Dec and `main` since):**
  - Quantiply · Shoonya's switch-on runs after its own login again (order: `quantiply-login`, `quantiply-deploy`,
    `algotest-login`, `quantiply-deploy-shoonya`, `algotest-stop`, `algotest-catch-up`, `algotest-activate`), as the live
    jobs had it; switching it on before that login was never verified.
  - `quantiply-deploy` no longer `requires` the login: that step exits 1 even when GitHub then logs the account in.
  - The login steps' timeouts (20 and 33 min) are longer than `local-login.ts`'s own limits (12 and 25).
  - The 09:00 summary and the message read each part, so one part handed to GitHub cannot hide the other's refusal; a
    whole login by hand replaces the morning's failed parts.
  - `algotest-stop` carries main's daily AlgoTest book stop (2026-11-27), which the old `algotest-activate` job ran first.
  - A restart's own resume, and `--resume`, no longer repeat a login, switch-on or activation that FAILED
    (`neverRepeat`; only `--from <step>` does), and a cut during `angel-check` no longer blocks the morning.
  - When the first part gave GitHub the whole login, the AlgoTest part stays off even if the settings read again.
  - 32 → 29 jobs. The step order under "Built" above is the first build's; the one here is current.
  - If PR #459's fixes to resume (`previousForSlot` / `lastSince`) land differently, rebase and re-run `morning-open.test.ts`.
- **Done when:** a dry run over a week of recorded timings matches the old order; then two live mornings with the old
  jobs switched off by `jobs settings` one at a time, no refused PIN, no double activation, one morning message and the
  09:00 summary unchanged.

## Risks

- **A resend of a refused PIN locks an account.** The old jobs avoid it with `retries: 0`; a chain
  that re-ran from the top after a late failure would resend it. Phase 2's resume record is the guard;
  Phase 4 does not start without it.
- **Double activation.** `algotest-activate` is never retried for the same reason. A resume must
  treat a step that started but did not record its end as unknown and stop for the owner, not repeat it.
- **One stuck step delays everything after it** and the 09:17 entries with it. Per-step timeouts and
  the "too late" skip.
- **Catch-up windows differ** per job today (login 7 h, activation 4.5 h, Angel check 70 min). A
  chain needs one rule per step, kept from the old values.
- **Losing the old run history** the Jobs page and alerts read. Keep old ids readable, map them.
- **A merged check job hides a quiet failure**, because the alert is per step only if Phase 2 is done
  first.

### Phase 3b — Close the evening's gaps, and deadlines (built 2026-12-17)

From the analysis of the run history (7 Oct to 17 Dec 2026) the owner asked for:

- **A restart no longer ends the evening.** `repeatAfterCut` marks the steps that are safe to do twice
  (the data steps, the two exports, the margin reading); a resume runs them again. An upload, a setup
  or the result message that was cut off still refuses, as before. On 16 Dec `collect` was cut off and
  the evening needed a run by hand.
- **A busy catalog no longer ends it.** The data steps wait 5 hours (`groupWaitMinutes`) for another
  process, not the chain's 20 minutes.
- **The backup keeps out of its way.** `catchUpBetween`: a caught-up backup starts 09:30 to 10:30 on a
  trading day, 09:30 to 18:00 on others. On 7 Dec one held the evening up for two hours.
- **`contract-notes-capital` moved from `close-out` to right after `collect`**: 8 failures came from
  reading beside the collection. It keeps the catalog meanwhile (`keepsGroups`), runs even when the
  collection failed (`evenIfEnded`), and holds the uploads up by at most 14 minutes.
- **A chain's clock limits are of its own day**, so one still going after midnight does not wait for
  16:00 again.
- **Deadlines** (`Job.deadlines`, `src/deadlines.ts`): checked every tick, one `scheduler.deadline`
  message each: uploads 17:30, margin 18:00, whole evening 21:00. Starting values. They only report.
  Other jobs get theirs with their own chains; the logins and activations were left alone on purpose.
- **Accepted:** the margin reading can now fall beside `live-capture-retry` (Quantiply logins, 15:55 to
  about 16:30), as the collection's own Angel One login already could.
- **Not covered:** the scheduler cannot report a deadline while it or the Mac is down; the watchdog is
  not installed.

## Open questions

Answered by the owner on 2026-11-18 (the start of the item):

- Order: **Phase 1 first**, with the checks as one job that runs every check and exits non-zero at the
  end naming each problem; Phase 2's failure policy is not needed for them.
- Quantiply and AlgoTest: **Quantiply first**, switched on before AlgoTest's 08:16 window opens.
- `options-rotation-pick` **stays at 08:45** as its own fixed-time job, not a step of the morning chain.
- `morning-summary` **stays a fixed 09:00 job**, not a step of the chain.
- BL-231 (collect during the session) is not waited for: the evening chain is built so its collection
  step can be dropped when BL-231 lands.

Found when reading the code on 2026-11-18, to settle in the phase that meets each:

- The stop button's hold (`STOP_HELD_JOBS`) and the settings pause (`PAUSE_JOBS`) hold jobs **by id**.
  A chain that mixes held steps (uploads, deploys, enables) with read-only ones needs the hold per
  step, not per chain (Phases 3 and 4).
- A check is an in-process builtin and a job has one `builtin` or its `steps`, so Phase 1's merged
  checks need a composite builtin.
- The alert and notification catalogue, the 09:00 summary's slot list, the dashboard Jobs page and the
  Guide's jobs page all key on job ids; merging retires ids.
- The trade monitor reads `GET /jobs` before every login to see whether a login job is due or running;
  a chain widens that window and must still be seen as logging in to its platforms.

## Log

- 2026-11-18 — created from the owner's question whether the 08:00–08:11 jobs and the evening jobs
  could run as one chain. Read of `jobs.ts`: the morning is already ordered by the `quantiply` group;
  the clock times only start each job.
- 2026-11-18 — started. Owner answers recorded above (Phase 1 first, Quantiply first, 08:45 pick and
  09:00 summary stay fixed). Branch `bl-234-scheduler-pipelines` in `~/Projects/ata-bl234`, cut from
  origin/main, so the launchd checkout is not touched.
- 2026-11-18 — Phase 1 built and revised. The code showed `close-out`, `morning-topup` and the
  Friday-evening chain cannot merge safely before Phase 2, so Phase 1 is the two check suites and the
  one contract-notes job: 53 → 43 jobs. Typecheck, Biome and 273 scheduler tests pass; nothing committed,
  scheduler not restarted.
- 2026-11-18 — Phase 2 built: chains (per-step policy, resume, step rows, alerts, holds, Jobs page), and
  `close-out` and `morning-topup` on them: 43 → 37 jobs. `momentum-friday-evening` split out as Phase 2b
  because the Momentum panel reads those jobs by id and fixed time. Nothing committed; scheduler not restarted.
- 2026-11-19 — Phase 3 built: the `evening` chain replaces five jobs (37 → 33), with step groups taken lazily
  and `only` runs for Apply now. Nothing committed; scheduler not restarted.
- 2026-11-19 — Fixed the four main findings of the PR #459 review (resume across refused and Apply now runs,
  group release while a step that does not use it runs, AlgoTest in the `quantiply` group, Apply now 409 for held steps).
- 2026-11-19 — Phase 4 built: the `morning-open` chain replaces the four morning jobs (33 → 30). Owner answered the
  four design questions first (one message at the end, GitHub hand-off after each part, Shoonya's check after AlgoTest,
  the old catch-up windows). Nothing run live; scheduler not restarted.
- 2026-11-20 — Fixed the PR #462 review's findings: the AlgoTest part no longer counts its own Quantiply-only GitHub
  run, `algotest-activate` no longer `requires` the AlgoTest login, Shoonya's switch-on is its own step, the logins have
  the old 7 h window back, the chain checks `notAfter` again after each wait, stale job names and times in the docs.
- 2026-12-17 — Phase 3b built on branch `bl-234-evening-deadlines` (worktree `~/Projects/ata-evening-deadlines`).
  Scheduler tests, typecheck and Biome pass. Not merged; scheduler not restarted.
- 2026-12-29 — Phase 4 brought up to `main` and its review findings fixed (list under Phase 4); owner: fix it and merge.
  Nothing run live; the main checkout needs a pull and the scheduler a restart before it takes over.
