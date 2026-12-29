/**
 * The list the evening Telegram message saved for a session
 * (`TRADING_DATA_ROOT/rotation/result-notifications/<day>.tentative.json`, written by
 * `obt rotation result`) is what that session trades. The morning activation compares the export
 * with it and activates nothing when they differ (2026-12-16: the 16:40 export ran before the
 * results were in, and its list was activated).
 */

import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import type { ManifestEntry } from './strategy-plan.js';

const KEYS: Record<string, string> = { core: 'adaptive', t1: 't1' };

/** Why this export must not be activated, or null when it holds the saved list. */
export function savedListProblem(
  doc: unknown,
  book: string,
  day: string,
  strategies: ManifestEntry[],
): string | null {
  const saved = (doc as Record<string, { day?: unknown; core?: unknown; buy?: unknown }> | null)?.[
    KEYS[book] ?? ''
  ];
  if (saved?.day !== day || !Array.isArray(saved.core) || !saved.core.length) {
    return 'no list from the evening message is saved for this session, so the export cannot be checked; nothing activated';
  }
  const core = saved.core as string[];
  const buy = Array.isArray(saved.buy) ? (saved.buy as string[]) : [];
  const held = new Set(strategies.filter((s) => !s.addon).map((s) => s.variant));
  // an add-on the settings leave out is fine; one the message did not name is not
  const extra = [
    ...[...held].filter((v) => !core.includes(v)),
    ...strategies.filter((s) => s.addon && !buy.includes(s.variant)).map((s) => s.variant),
  ];
  const missing = core.filter((v) => !held.has(v));
  if (!extra.length && !missing.length) return null;
  const parts = [
    missing.length ? `missing ${missing.join(', ')}` : '',
    extra.length ? `not in the message ${[...new Set(extra)].join(', ')}` : '',
  ].filter(Boolean);
  return `the export is not the list the evening message sent (${parts.join('; ')}); nothing activated`;
}

/** Picks whose export file is not what the tool last uploaded under that name: AlgoTest still
 * holds another day's content, which activating by name would trade. */
export function changedSinceUpload(
  uploaded: Map<string, string>,
  picks: Array<{ name: string; sha: string }>,
): string[] {
  return picks.filter((p) => (uploaded.get(p.name) ?? p.sha) !== p.sha).map((p) => p.name);
}

export async function readSavedList(root: string | undefined, day: string): Promise<unknown> {
  if (!root?.trim()) return null;
  try {
    const path = join(root.trim(), 'rotation', 'result-notifications', `${day}.tentative.json`);
    return JSON.parse(await readFile(path, 'utf8'));
  } catch {
    return null;
  }
}
