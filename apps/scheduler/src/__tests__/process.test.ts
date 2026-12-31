import { afterEach, beforeEach, describe, expect, it } from 'bun:test';
import { mkdtempSync, rmSync, utimesSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { History } from '../history.js';
import { bootTime, lockHolder, pgidAlive, pidAlive, processStart } from '../process.js';

const MIN = 60_000;
const ago = (minutes: number) => new Date(Date.now() - minutes * MIN);

describe('who wrote this pid (2026-12-31: a reboot gave the scheduler pid to another app)', () => {
  let dir: string;
  let child: ReturnType<typeof Bun.spawn>;
  beforeEach(() => {
    dir = mkdtempSync(join(tmpdir(), 'pid-reuse-'));
    child = Bun.spawn(['sleep', '60']);
  });
  afterEach(async () => {
    child.kill();
    await child.exited;
    rmSync(dir, { recursive: true, force: true });
  });

  it('reads a real start time, in any time zone', () => {
    const start = processStart(child.pid);
    expect(Math.abs((start?.getTime() ?? 0) - Date.now())).toBeLessThan(30_000);
    expect(processStart(2 ** 30)).toBeNull();
  });

  it('a live pid that started after the note is another process', () => {
    expect(pidAlive(child.pid)).toBe(true);
    expect(pidAlive(child.pid, new Date())).toBe(true);
    expect(pidAlive(child.pid, ago(10))).toBe(false);
  });

  it('an unreadable start time counts as alive', () => {
    expect(pidAlive(child.pid, ago(10), () => null)).toBe(true);
  });

  it('a group from before the last boot is gone; one since then, or an unknown boot, is not', () => {
    const out = Bun.spawnSync(['ps', '-o', 'pgid=', '-p', String(child.pid)]);
    const group = Number(out.stdout.toString());
    expect(pgidAlive(group, ago(10), () => ago(5))).toBe(false);
    expect(pgidAlive(group, ago(10), () => ago(500))).toBe(true);
    expect(pgidAlive(group, ago(10), () => null)).toBe(true);
  });

  it('the boot is no later than this process’s own start', () => {
    const own = processStart(process.pid)?.getTime() ?? 0;
    expect(bootTime()?.getTime()).toBeLessThanOrEqual(own);
  });

  it('the scheduler lock: held by its writer, free once the pid is reused or gone', () => {
    const lock = join(dir, 'scheduler.pid');
    expect(lockHolder(lock)).toBeNull();
    writeFileSync(lock, String(child.pid));
    expect(lockHolder(lock)).toBe(child.pid);
    utimesSync(lock, ago(10), ago(10));
    expect(lockHolder(lock)).toBeNull();
    writeFileSync(lock, String(process.pid));
    expect(lockHolder(lock)).toBeNull();
  });

  it('a run cut off before its writer pid was reused is closed; a live one is left', () => {
    const history = new History(join(dir, 'h.db'));
    const db = (history as unknown as { db: import('bun:sqlite').Database }).db;
    const add = (job: string, at: Date | null) =>
      (
        db
          .query(
            `INSERT INTO runs (job, trigger, started_at, pid_at, pid, log_path) VALUES (?, 'schedule', ?, ?, ?, '') RETURNING id`,
          )
          .get(job, ago(10).toISOString(), at?.toISOString() ?? null, child.pid) as { id: number }
      ).id;
    const cut = add('live-board', ago(10));
    const live = add('monitor', new Date());
    const old = add('from an older file', null);
    expect(history.reapDead(new Date())).toBe(1);
    expect(history.get(cut)?.exit_code).toBe(-2);
    expect(history.get(live)?.ended_at).toBeNull();
    expect(history.get(old)?.ended_at).toBeNull();
    history.close();
  });

  it('start() records this process’s own start, whatever the job clock or the time now', () => {
    const history = new History(':memory:');
    const id = history.start('fast', 'manual', null, '', new Date('2026-10-20T02:30:00Z'));
    expect(history.get(id)?.pid_at).toBe(processStart(process.pid)?.toISOString() ?? '');
    expect(history.reapDead(new Date())).toBe(0);
    history.close();
  });
});
