#!/usr/bin/env bun
import { readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { telegramSink } from './alerts.js';
import { jobEnv } from './env.js';
import { type Heartbeat, readHeartbeat } from './heartbeat.js';
import { History, rowAlive } from './history.js';
import { formatIst } from './schedule.js';
import { stateDir } from './stop-hold.js';

/**
 * Restarts a scheduler whose loop has stopped ticking. launchd runs this every 2 minutes as
 * its own short-lived process (com.ai-trading-agent.scheduler-watchdog), and it waits with
 * `Bun.sleepSync`, so it depends on none of the timers that stalled.
 */
const STALE_MS = 3 * 60_000;
/** A stalled heartbeat is read again this many times, this far apart, before acting. */
const CONFIRM_STEPS = 9;
const CONFIRM_STEP_MS = 10_000;
/** A confirm step that took this long means the Mac slept through it: judge next time. */
const SLEPT_MS = 30_000;
/** How long a restart waits for running jobs before going ahead anyway. */
const MAX_DEFER_MS = 20 * 60_000;
const LABEL = 'com.ai-trading-agent.scheduler';

export interface WatchdogState {
  /** The stalled heartbeat being handled (its `at`), and when it was first confirmed. */
  stalledAt?: string;
  firstSeen?: string;
  /** What has already been said about it, so each message is sent once. */
  waitingAlerted?: boolean;
  restarted?: boolean;
  failedAlerted?: boolean;
  gaveUpAlerted?: boolean;
}

export interface WatchdogDeps {
  now: () => Date;
  sleep: (ms: number) => void;
  heartbeat: () => Heartbeat | null;
  /** Ids of jobs whose process is still running. */
  running: () => string[];
  /** Restart the scheduler; an error message, or null when launchd took it. */
  restart: () => string | null;
  alert: (text: string) => Promise<void>;
  state: WatchdogState;
}

export type Verdict =
  | 'no-heartbeat'
  | 'healthy'
  | 'slept'
  | 'waiting'
  | 'restarted'
  | 'restart-failed'
  | 'still-stalled';

export async function checkOnce(
  deps: WatchdogDeps,
): Promise<{ verdict: Verdict; state: WatchdogState }> {
  const { now, sleep, heartbeat } = deps;
  const first = heartbeat();
  // Never written: the running scheduler predates the heartbeat, or it is not installed.
  if (!first) return { verdict: 'no-heartbeat', state: deps.state };
  const fresh = (hb: Heartbeat) => now().getTime() - Date.parse(hb.at) <= STALE_MS;
  if (fresh(first)) return { verdict: 'healthy', state: {} };

  // Just after a wake the heartbeat is old but the loop is fine: give it time awake to tick.
  for (let step = 0; step < CONFIRM_STEPS; step++) {
    const before = now().getTime();
    sleep(CONFIRM_STEP_MS);
    if (now().getTime() - before > SLEPT_MS) return { verdict: 'slept', state: deps.state };
    const hb = heartbeat();
    if (hb && hb.at !== first.at) return { verdict: 'healthy', state: {} };
  }

  const state: WatchdogState =
    deps.state.stalledAt === first.at
      ? { ...deps.state }
      : { stalledAt: first.at, firstSeen: now().toISOString() };
  const head = [
    `Scheduler watchdog, ${formatIst(now())} IST`,
    '',
    `The scheduler last ticked ${formatIst(new Date(first.at))} IST.`,
  ];
  const byHand = `By hand: launchctl kickstart -k gui/$(id -u)/${LABEL}`;

  // One restart per stalled heartbeat: if it never advanced, restarting again will not help.
  if (state.restarted) {
    if (!state.gaveUpAlerted) {
      await deps.alert(
        [
          '❌ scheduler still stalled after a restart',
          ...head,
          'No job is being started. Check ~/Library/Logs/ai-trading-agent/scheduler.log.',
          byHand,
        ].join('\n'),
      );
      state.gaveUpAlerted = true;
    }
    return { verdict: 'still-stalled', state };
  }

  const running = deps.running();
  const waited = now().getTime() - Date.parse(state.firstSeen as string);
  if (running.length && waited < MAX_DEFER_MS) {
    if (!state.waitingAlerted) {
      await deps.alert(
        [
          '⚠️ scheduler stalled',
          ...head,
          `No new job is being started. Running now: ${running.join(', ')}.`,
          `It restarts when they finish, or in ${MAX_DEFER_MS / 60_000} minutes.`,
          byHand,
        ].join('\n'),
      );
      state.waitingAlerted = true;
    }
    return { verdict: 'waiting', state };
  }

  const error = deps.restart();
  if (error) {
    // Not marked restarted: the next run tries again, saying so only once.
    if (!state.failedAlerted) {
      await deps.alert(
        ['❌ scheduler stalled and the restart failed', ...head, error, byHand].join('\n'),
      );
      state.failedAlerted = true;
    }
    return { verdict: 'restart-failed', state };
  }
  state.restarted = true;
  await deps.alert(
    [
      '⚠️ scheduler was stalled and has been restarted',
      ...head,
      'Slots it missed are caught up or reported missed, as after a sleep. Check the Jobs page.',
      ...(running.length
        ? [`Was running: ${running.join(', ')}. Any later steps of it did not run.`]
        : []),
    ].join('\n'),
  );
  return { verdict: 'restarted', state };
}

async function main(): Promise<void> {
  const repoRoot = resolve(import.meta.dirname, '../../..');
  // process.env, not the repo .env: the folder `jobs serve` itself writes to
  const dir = stateDir(process.env as Record<string, string>);
  const statePath = join(dir, 'watchdog.json');
  let state: WatchdogState = {};
  try {
    state = JSON.parse(readFileSync(statePath, 'utf8')) as WatchdogState;
  } catch {
    // first run, or nothing to remember
  }
  const save = (next: WatchdogState) => writeFileSync(statePath, JSON.stringify(next));
  const env = jobEnv(repoRoot);
  const sink = telegramSink(env, 'scheduler.failure');
  const result = await checkOnce({
    now: () => new Date(),
    sleep: (ms) => Bun.sleepSync(ms),
    heartbeat: () => readHeartbeat(dir),
    running: () => {
      try {
        const history = new History(join(dir, 'scheduler.db'));
        const open = history.open().filter((row) => rowAlive(row));
        history.close();
        return open.map((row) => row.job);
      } catch (error) {
        console.error(`history: ${String(error)}`);
        return [];
      }
    },
    restart: () => {
      const uid = process.getuid?.() ?? 0;
      const out = Bun.spawnSync(['/bin/launchctl', 'kickstart', '-k', `gui/${uid}/${LABEL}`]);
      return out.exitCode === 0
        ? null
        : `launchctl exit ${out.exitCode}: ${out.stderr.toString().trim()}`;
    },
    alert: async (text) => {
      console.log(`${formatIst(new Date())} ${text}`);
      await sink(text);
    },
    state,
  });
  save(result.state);
  if (result.verdict !== 'healthy') console.log(`${formatIst(new Date())} ${result.verdict}`);
}

if (import.meta.main) await main();
