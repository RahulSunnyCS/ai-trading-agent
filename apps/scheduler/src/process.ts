import { spawnSync } from 'node:child_process';
import { readFileSync, statSync } from 'node:fs';

/**
 * Is the process that wrote something still there? A pid alone cannot say: numbers are reused,
 * within minutes of a reboot (2026-12-31: the Claude app got the old scheduler's pid, so the new
 * scheduler refused to start and the live board's cut-off run read as running). Every check here
 * therefore also takes the instant the pid was written down: a process that started after it is
 * another one. A start or boot time that cannot be read counts as alive, since a second scheduler
 * or a repeated run is worse than a stuck one.
 */

/** Allowance for `ps`'s whole seconds and small clock corrections. */
const SLACK_MS = 60_000;

function after(at: Date | null, since: Date | undefined): boolean {
  return at !== null && since !== undefined && at.getTime() > since.getTime() + SLACK_MS;
}

function signalled(target: number): boolean {
  try {
    process.kill(target, 0);
    return true;
  } catch (error) {
    return (error as NodeJS.ErrnoException).code === 'EPERM';
  }
}

/** When this process started; null when it cannot be read. */
export function processStart(pid: number): Date | null {
  const out = spawnSync('/bin/ps', ['-o', 'lstart=', '-p', String(pid)], {
    encoding: 'utf8',
    timeout: 5_000,
    env: { LC_ALL: 'C', TZ: 'UTC' },
  });
  const at = Date.parse(`${(out.stdout ?? '').trim()} UTC`);
  return out.status === 0 && Number.isFinite(at) ? new Date(at) : null;
}

/** When this machine booted; null when it cannot be read (or off macOS). */
export function bootTime(): Date | null {
  if (process.platform !== 'darwin') return null;
  const out = spawnSync('/usr/sbin/sysctl', ['-n', 'kern.boottime'], {
    encoding: 'utf8',
    timeout: 5_000,
  });
  const seconds = /\bsec = (\d+)/.exec(out.stdout ?? '')?.[1];
  return seconds ? new Date(Number(seconds) * 1000) : null;
}

/** Does this process exist and, with `since`, was it already running then? */
export function pidAlive(
  pid: number,
  since?: Date,
  startOf: (pid: number) => Date | null = processStart,
): boolean {
  if (!signalled(pid)) return false;
  return since === undefined || !after(startOf(pid), since);
}

/**
 * Does any process of this group still exist (`kill(-pgid, 0)`: ESRCH = none)? With `since` (when
 * its run was recorded), a group from before the last boot is gone whatever has its number now. The leader's
 * start is no use here: a step begins after its run does, and a leader may exit before its group.
 */
export function pgidAlive(pgid: number, since?: Date, boot: () => Date | null = bootTime): boolean {
  if (!Number.isInteger(pgid) || pgid <= 1) return false;
  if (!signalled(-pgid)) return false;
  return since === undefined || !after(boot(), since);
}

/** The pid of the other live process that wrote this lock file, or null when it is free. */
export function lockHolder(
  path: string,
  alive: (pid: number, since: Date) => boolean = pidAlive,
): number | null {
  try {
    const pid = Number(readFileSync(path, 'utf8'));
    if (!pid || pid === process.pid) return null;
    return alive(pid, statSync(path).mtime) ? pid : null;
  } catch {
    return null; // No lock file yet.
  }
}
