import { describe, expect, it } from 'bun:test';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { readHeartbeat, writeHeartbeat } from '../heartbeat.js';
import { History } from '../history.js';
import { startLoop } from '../loop.js';
import { type WatchdogState, checkOnce, deliver, runningWork } from '../watchdog.js';

const T0 = Date.parse('2026-11-30T04:00:00Z');

/** A fake scheduler: `beat` is the heartbeat's instant, `clock` moves only when slept. */
function world(options: { ageMin?: number | null; running?: string[]; restartError?: string }) {
  const w = {
    clock: T0,
    beat: options.ageMin === null ? null : T0 - (options.ageMin ?? 60) * 60_000,
    running: options.running ?? [],
    restarts: 0,
    alerts: [] as string[],
    /** What each sleep adds beyond what was asked (a Mac asleep). */
    overshoot: 0,
    /** Tick during the confirm wait, as a healthy loop does after a wake. */
    ticksOnSleep: false,
    state: {} as WatchdogState,
    saveError: false,
  };
  const run = async () => {
    const result = await checkOnce({
      now: () => new Date(w.clock),
      sleep: (ms) => {
        w.clock += ms + w.overshoot;
        if (w.ticksOnSleep) w.beat = w.clock;
      },
      heartbeat: () => (w.beat === null ? null : { at: new Date(w.beat).toISOString(), pid: 1 }),
      running: () => w.running,
      restart: () => {
        w.restarts++;
        return options.restartError ?? null;
      },
      alert: async (text) => {
        w.alerts.push(text);
      },
      state: w.state,
      save: () => {
        if (w.saveError) throw new Error('disk full');
      },
    });
    w.state = result.state;
    return result.verdict;
  };
  return { w, run };
}

describe('watchdog', () => {
  it('does nothing while the loop ticks', async () => {
    const { w, run } = world({ ageMin: 1 });
    expect(await run()).toBe('healthy');
    expect([w.restarts, w.alerts.length]).toEqual([0, 0]);
  });

  it('does nothing before a heartbeat was ever written', async () => {
    const { w, run } = world({ ageMin: null });
    expect(await run()).toBe('no-heartbeat');
    expect(w.restarts).toBe(0);
  });

  it('restarts a stalled scheduler and says so', async () => {
    const { w, run } = world({});
    expect(await run()).toBe('restarted');
    expect(w.restarts).toBe(1);
    expect(w.alerts[0]).toContain('has been restarted');
  });

  it('leaves a loop that ticks again after a wake alone', async () => {
    const { w, run } = world({});
    w.ticksOnSleep = true;
    expect(await run()).toBe('healthy');
    expect(w.restarts).toBe(0);
  });

  it('judges nothing when the Mac slept during the confirm wait', async () => {
    const { w, run } = world({});
    w.overshoot = 60 * 60_000;
    expect(await run()).toBe('slept');
    expect(w.restarts).toBe(0);
  });

  it('waits for a running job, alerting once, then restarts when it ends', async () => {
    const { w, run } = world({ running: ['options-evening'] });
    expect(await run()).toBe('waiting');
    expect(await run()).toBe('waiting');
    expect([w.restarts, w.alerts.length]).toEqual([0, 1]);
    w.running = [];
    expect(await run()).toBe('restarted');
    expect(w.restarts).toBe(1);
  });

  it('restarts anyway after 20 minutes of a job that has not finished', async () => {
    const { w, run } = world({ running: ['rotation-live-board'] });
    await run();
    w.clock += 20 * 60_000;
    expect(await run()).toBe('restarted');
    expect(w.alerts.at(-1)).toContain('Open at the restart: rotation-live-board');
  });

  it('restarts only once for a heartbeat that never advances', async () => {
    const { w, run } = world({});
    await run();
    expect(await run()).toBe('still-stalled');
    expect(await run()).toBe('still-stalled');
    expect([w.restarts, w.alerts.length]).toEqual([1, 2]);
  });

  it('restarts again for a later stall', async () => {
    const { w, run } = world({});
    await run();
    w.beat = w.clock;
    expect(await run()).toBe('healthy');
    w.clock += 10 * 60_000;
    expect(await run()).toBe('restarted');
    expect(w.restarts).toBe(2);
  });

  it('tries a refused restart again, reporting it once', async () => {
    const { w, run } = world({ restartError: 'no such service' });
    expect(await run()).toBe('restart-failed');
    expect(await run()).toBe('restart-failed');
    expect([w.restarts, w.alerts.length]).toEqual([2, 1]);
    expect(w.alerts[0]).toContain('no such service');
  });
});

describe('watchdog safeguards', () => {
  it('does not restart when it cannot write down that it did', async () => {
    const { w, run } = world({});
    w.saveError = true;
    expect(await run()).toBe('restart-failed');
    expect(w.restarts).toBe(0);
    expect(w.alerts[0]).toContain('could not be written');
  });

  it('counts a square-off and an unreadable history as running', () => {
    const dir = mkdtempSync(join(tmpdir(), 'watchdog-'));
    const db = join(dir, 'scheduler.db');
    expect(runningWork(db, () => true)).toEqual(['stop-button square-off']);
    expect(runningWork(join(dir, 'no', 'such.db'), () => false)).toEqual([
      'unknown (run history unreadable)',
    ]);
  });

  it('judges an open run by its step process group, not the scheduler pid', () => {
    const dir = mkdtempSync(join(tmpdir(), 'watchdog-'));
    const db = join(dir, 'scheduler.db');
    const h = new History(db);
    const at = new Date(T0);
    // every row's pid is the scheduler's own (alive): no step, or a step whose group is gone
    h.start('rotation-live-board', 'schedule', null, '/dev/null', at);
    const gone = h.start('trade-monitor', 'schedule', null, '/dev/null', at);
    h.setChild(gone, 424242);
    const live = h.start('deploy', 'schedule', null, '/dev/null', at);
    h.setChild(live, 515151);
    h.close();
    expect(
      runningWork(
        db,
        () => false,
        (pgid) => pgid === 515151,
      ),
    ).toEqual(['deploy']);
    expect(
      runningWork(
        db,
        () => false,
        () => false,
      ),
    ).toEqual([]);
  });

  it('does not wait for an all-day job whose step is alive', () => {
    const dir = mkdtempSync(join(tmpdir(), 'watchdog-'));
    const db = join(dir, 'scheduler.db');
    const h = new History(db);
    const at = new Date(T0);
    for (const job of ['rotation-live-board', 'trade-monitor', 'deploy']) {
      h.setChild(h.start(job, 'schedule', null, '/dev/null', at), 515151);
    }
    h.close();
    expect(
      runningWork(
        db,
        () => false,
        () => true,
      ),
    ).toEqual(['deploy']);
  });

  it('keeps a message Telegram refused', async () => {
    const unsent = await deliver(['a', 'b'], async (text) => (text === 'a' ? 'failed' : 'sent'));
    expect(unsent).toEqual(['a']);
  });
});

describe('heartbeat', () => {
  it('is written by the loop and read back', () => {
    const dir = mkdtempSync(join(tmpdir(), 'heartbeat-'));
    const history = new History(':memory:');
    expect(readHeartbeat(dir)).toBeNull();
    const stop = startLoop({
      ctx: { repoRoot: dir, env: {}, logDir: dir, history, builtins: {} },
      jobs: [],
      alerts: async () => {},
      onTick: () => writeHeartbeat(dir, new Date(T0)),
    });
    stop();
    history.close();
    expect(readHeartbeat(dir)).toEqual({ at: new Date(T0).toISOString(), pid: process.pid });
  });
});
