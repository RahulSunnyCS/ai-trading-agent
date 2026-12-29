import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

/**
 * Proof that the loop is ticking, for the watchdog (watchdog.ts). On 2026-11-30 the loop's
 * timer stopped while the process and its API stayed up, so launchd's KeepAlive saw nothing.
 */
export interface Heartbeat {
  /** ISO instant the last tick finished. */
  at: string;
  pid: number;
}

export const heartbeatPath = (stateDir: string): string => join(stateDir, 'heartbeat.json');

export function writeHeartbeat(stateDir: string, now = new Date()): void {
  mkdirSync(stateDir, { recursive: true });
  const path = heartbeatPath(stateDir);
  writeFileSync(`${path}.tmp`, JSON.stringify({ at: now.toISOString(), pid: process.pid }));
  renameSync(`${path}.tmp`, path);
}

/** Null when the file is missing or unreadable. */
export function readHeartbeat(stateDir: string): Heartbeat | null {
  try {
    const hb = JSON.parse(readFileSync(heartbeatPath(stateDir), 'utf8')) as Heartbeat;
    return Number.isNaN(Date.parse(hb.at)) ? null : hb;
  } catch {
    return null;
  }
}
