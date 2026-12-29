import type { Automation, Broker, Row } from './automation-settings.js';
import type { Session } from './day-type.js';
import { istToday } from './strategy-plan.js';

/**
 * Which AlgoTest website each broker account trades through (owner, 2026-12-28). Angel One stays on
 * algotest.in, signed in to with the phone number. Finvasia (Shoonya) moved to AlgoTest's own site
 * for Shoonya clients, shoonya.algotest.in: another AlgoTest account, signed in to through Shoonya's
 * login page (`algotest-session.ts`), with the same pages and the same API host. Each site has its
 * own saved strategies, deploys and ledgers, so every job works on one site at a time with the
 * settings cut down to that site's rows (`algotestSites`).
 */

export type SiteKey = 'algotest' | 'shoonya';

export interface Site {
  key: SiteKey;
  /** for messages */
  name: string;
  url: string;
  brokers: readonly Broker[];
  /** AlgoTest's `broker` value per account in its API (`GET /brokers`) */
  brokerId: Partial<Record<Broker, string>>;
}

export const MAIN_SITE: Site = {
  key: 'algotest',
  name: 'AlgoTest',
  url: 'https://algotest.in',
  brokers: ['finvasia', 'angelone'],
  brokerId: { finvasia: 'Broker.Finvasia', angelone: 'Broker.AngelOne' },
};

export const SHOONYA_SITE: Site = {
  key: 'shoonya',
  name: 'AlgoTest · Shoonya',
  url: 'https://shoonya.algotest.in',
  brokers: ['finvasia'],
  brokerId: { finvasia: 'Broker.ShoonyaPartner' },
};

/** The first session Shoonya trades through its own site: uploaded on the evening of 28 December. */
export const SHOONYA_SITE_FROM = '2026-12-29';

/** `ALGOTEST_SHOONYA_SITE_FROM=YYYY-MM-DD|off` moves the switch or undoes it; null = never. */
export function shoonyaSiteFrom(env: NodeJS.ProcessEnv = process.env): string | null {
  const raw = env.ALGOTEST_SHOONYA_SITE_FROM?.trim().toLowerCase();
  if (!raw) return SHOONYA_SITE_FROM;
  if (raw === 'off') return null;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(raw))
    throw new Error(`ALGOTEST_SHOONYA_SITE_FROM=${raw} is neither YYYY-MM-DD nor off`);
  return raw;
}

function nextWeekday(day: string): string {
  const d = new Date(`${day}T00:00:00Z`);
  do d.setUTCDate(d.getUTCDate() + 1);
  while (d.getUTCDay() === 0 || d.getUTCDay() === 6);
  return d.toISOString().slice(0, 10);
}

/** Does Shoonya trade `session` through its own site? */
export function onShoonyaSite(
  session: Session,
  env: NodeJS.ProcessEnv = process.env,
  today: string = istToday(),
): boolean {
  const from = shoonyaSiteFrom(env);
  if (from === null) return false;
  return ('day' in session ? session.day : nextWeekday(today)) >= from;
}

const OFF: Partial<Row> = { login: false, list: 'none', upload: false, mtmSl: null };

/** `a` with the AlgoTest rows of every other site switched off. */
function onlyBrokers(a: Automation, brokers: readonly Broker[]): Automation {
  const rows = { ...a.rows };
  for (const b of ['finvasia', 'angelone'] as const) {
    if (!brokers.includes(b)) rows[`algotest.${b}`] = { ...rows[`algotest.${b}`], ...OFF };
  }
  return { ...a, rows };
}

export interface SiteRun {
  site: Site;
  /** the settings as this site sees them: only its own AlgoTest rows are on */
  automation: Automation;
}

/** Every AlgoTest site in use for `session`, each with its own view of the settings. */
export function algotestSites(
  a: Automation,
  session: Session,
  env: NodeJS.ProcessEnv = process.env,
  today: string = istToday(),
): SiteRun[] {
  if (!onShoonyaSite(session, env, today)) return [{ site: MAIN_SITE, automation: a }];
  return [
    { site: MAIN_SITE, automation: onlyBrokers(a, ['angelone']) },
    { site: SHOONYA_SITE, automation: onlyBrokers(a, SHOONYA_SITE.brokers) },
  ];
}

/** `ledger.jsonl` -> `ledger-shoonya.jsonl` on Shoonya's site; the main site keeps its names. */
export function siteFile(site: Site, name: string): string {
  if (site.key === 'algotest') return name;
  return name.includes('.') ? name.replace('.', `-${site.key}.`) : `${name}-${site.key}`;
}

/** Several sites' exit codes as one: 1 (a retry may help) before 3 (only the owner can) before 0. */
export function worstExit(codes: readonly number[]): number {
  if (codes.includes(1)) return 1;
  return Math.max(0, ...codes);
}
