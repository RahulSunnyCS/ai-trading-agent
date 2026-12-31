import { istToday } from './strategy-plan.js';
import { NAME_PREFIXES } from './strategy-plan.js';

/**
 * What the AlgoTest deployer (BL-138) does, decided without a browser. It deploys only the day's
 * recorded picks, each once, in entry-time order, within AlgoTest's 08:00–15:40 window and its
 * strategy limit ("n/6 Strategy Deployed"), never a pick whose entry minute has come, never with no
 * broker logged in. `docs/algotest-execution.md` §7 has the page this reads.
 */

export const WINDOW_OPEN = 8 * 60;
export const WINDOW_CLOSE = 15 * 60 + 40;
/** a pick is deployed only if its entry is at least this many minutes away */
export const LEAD_MINUTES = 1;

export interface ActivationRow {
  name: string;
  status: string;
  deployed: number;
  /** the seven execution-day cells, "-" when not ticked */
  days: string[];
}

export interface LiveState {
  /**
   * "Broker Login n/m" on /live. null when the page did not show it (not rendered yet, or a
   * redesign): unread, never taken as "no broker logged in" (2026-11-03 refused 0/0 that way
   * while both brokers were logged in).
   */
  brokersLoggedIn: number | null;
  brokersTotal: number | null;
  slotsUsed: number;
  /** null when /live does not show "n/6 Strategy Deployed" (gone by 2026-11-02): no limit read */
  slotsMax: number | null;
  rows: ActivationRow[];
}

export interface Pick {
  name: string;
  /** minutes after midnight IST */
  entry: number;
}

export interface DeployPlan {
  /** why nothing may be deployed now, or null */
  refused: string | null;
  deploy: Pick[];
  already: string[];
  tooLate: string[];
  missing: string[];
  noSlot: string[];
}

export function minutesOf(hhmm: string): number {
  const [h = '0', m = '0'] = hhmm.split(':');
  return Number(h) * 60 + Number(m);
}

export function istMinutes(now: Date = new Date()): number {
  const ist = new Date(now.getTime() + 330 * 60_000);
  return ist.getUTCHours() * 60 + ist.getUTCMinutes();
}

/** Seconds from `now` until the start of the `entry` minute (IST); negative once it has come. */
export function secondsUntil(entry: number, now: Date = new Date()): number {
  const ist = new Date(now.getTime() + 330 * 60_000);
  const secs = ist.getUTCHours() * 3600 + ist.getUTCMinutes() * 60 + ist.getUTCSeconds();
  return entry * 60 - secs;
}

/** The last moment a pick may still be activated: 30 s before its entry minute. */
export const ACTIVATE_LEAD_SECONDS = 30;

export function planDeploy(picks: Pick[], live: LiveState, now: number): DeployPlan {
  const out: DeployPlan = {
    refused: null,
    deploy: [],
    already: [],
    tooLate: [],
    missing: [],
    noSlot: [],
  };
  if (now < WINDOW_OPEN || now >= WINDOW_CLOSE) {
    out.refused = 'outside AlgoTest deploy hours (08:00-15:40 IST)';
  } else {
    out.refused = brokerRefusal(live);
  }
  const rows = new Map(live.rows.map((r) => [r.name, r]));
  const candidates: Pick[] = [];
  for (const pick of [...picks].sort((a, b) => a.entry - b.entry)) {
    if (!NAME_PREFIXES.some((p) => pick.name.startsWith(p))) {
      out.missing.push(pick.name);
      continue;
    }
    const row = rows.get(pick.name);
    if (!row) out.missing.push(pick.name);
    else if (row.deployed > 0) out.already.push(pick.name);
    else if (pick.entry - now < LEAD_MINUTES) out.tooLate.push(pick.name);
    else candidates.push(pick);
  }
  if (out.refused) return out;
  const free =
    live.slotsMax === null ? candidates.length : Math.max(0, live.slotsMax - live.slotsUsed);
  out.deploy = candidates.slice(0, free);
  out.noSlot = candidates.slice(free).map((p) => p.name);
  return out;
}

/** How a broker is named on AlgoTest's broker sheet: "<label> - <account holder>". */
export const BROKER_LABELS: Record<string, string> = {
  finvasia: 'Finvasia',
  angelone: 'Angel One',
};

/**
 * The names a broker's row may start with: shoonya.algotest.in calls the Finvasia account "Shoonya"
 * (read in the site's own broker list, 2026-12-28; its sheet was not seen yet).
 */
const SHEET_LABELS: Record<string, readonly string[]> = { finvasia: ['Finvasia', 'Shoonya'] };

/** Is this line of the broker sheet `broker`'s row ("<label> - <account holder>")? */
export function isBrokerRow(line: string, broker: string): boolean {
  const labels = SHEET_LABELS[broker] ?? [BROKER_LABELS[broker] ?? broker];
  // no " - <holder>" when the account has no alias (shoonya.algotest.in's My Brokers, 2026-12-30)
  const first = (line.split('\n')[0] ?? '').trim();
  return labels.some((l) => first === l || first === `${l} -` || first.startsWith(`${l} - `));
}

export interface BrokerSheetCheck {
  /** wanted brokers the sheet does not list */
  missing: string[];
  /** wanted brokers listed but not LOGGED IN */
  notLoggedIn: string[];
}

/**
 * BL-197: the broker sheet "Activate" opens, read from its text (each broker's line, then, further
 * down its block, the badge): is every wanted broker listed and logged in? A ticked broker has its
 * quantity lines between the two (2026-11-30); a block ends at the next broker or at Cancel.
 */
export function checkBrokerSheet(text: string, wanted: readonly string[]): BrokerSheetCheck {
  const lines = text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean);
  const out: BrokerSheetCheck = { missing: [], notLoggedIn: [] };
  for (const broker of wanted) {
    const label = BROKER_LABELS[broker] ?? broker;
    const at = lines.findIndex((l) => isBrokerRow(l, broker));
    if (at < 0) {
      out.missing.push(label);
      continue;
    }
    const rest = lines.slice(at + 1);
    const end = rest.findIndex(
      (l) =>
        l.includes(' - ') ||
        l === 'Cancel' ||
        Object.keys(BROKER_LABELS).some((other) => isBrokerRow(l, other)),
    );
    // the row's own badge is the first one: never a later broker's
    const badge = rest
      .slice(0, end < 0 ? rest.length : end)
      .find((l) => /^(LOGGED[ _]?(IN|OUT)|(RE-?)?LOG ?IN)$/i.test(l));
    if (badge !== 'LOGGED IN') out.notLoggedIn.push(label);
  }
  return out;
}

/** Status of an Activation row whose execution has not been set up yet. */
export const SETUP_PENDING = 'Setup Pending';

export interface SetupPlan {
  /** picks to set up, in entry-time order (also those already set up: setting up again is safe) */
  setup: Pick[];
  /** already deployed today: their sheet is left alone */
  deployed: string[];
  /** not on /live (the upload has not run, or failed) */
  missing: string[];
}

/**
 * BL-197: the evening Setup Execution, decided without a browser. Every uploaded pick is set up
 * (re-saving a sheet that is already set up changes nothing), except one already deployed.
 */
export function planSetup(picks: Pick[], live: LiveState): SetupPlan {
  const out: SetupPlan = { setup: [], deployed: [], missing: [] };
  const rows = new Map(live.rows.map((r) => [r.name, r]));
  for (const pick of [...picks].sort((a, b) => a.entry - b.entry)) {
    const row = rows.get(pick.name);
    if (!row || !NAME_PREFIXES.some((p) => pick.name.startsWith(p))) out.missing.push(pick.name);
    else if (row.deployed > 0) out.deployed.push(pick.name);
    else out.setup.push(pick);
  }
  return out;
}

export interface MorningPicks<T> {
  kept: T[];
  /** the Buy add-on picks left out because no AlgoTest row has the add-on on */
  leftOut: string[];
}

/**
 * BL-197 Phase 2: the evening list as the morning activates and checks it. The evening export
 * carried the add-on if the settings then said so; the morning reads the settings again, so an
 * add-on switched off overnight is left in AlgoTest unactivated (and said), never traded.
 */
export function morningPicks<T extends { name: string; addon?: boolean }>(
  entries: readonly T[],
  addonOn: boolean,
): MorningPicks<T> {
  const out: MorningPicks<T> = { kept: [], leftOut: [] };
  for (const e of entries) {
    if (e.addon && !addonOn) out.leftOut.push(e.name);
    else out.kept.push(e);
  }
  return out;
}

/** Tool strategies that would run again on a later day (a ticked execution day). */
export function repeating(live: LiveState): string[] {
  return live.rows
    .filter((r) => NAME_PREFIXES.some((p) => r.name.startsWith(p)))
    .filter((r) => r.days.some((d) => d !== '-'))
    .map((r) => r.name);
}

// The ticker line ("NIFTY") is sometimes absent (seen at night), so it is optional.
const ROW =
  /([^\n]+)\n+(?:[A-Z]+\n+)?•\n+INTRADAY\n+([^\n]+)\n+(\d+) Deployed\n+((?:[^\n]+\n+){6}[^\n]+)/g;

export interface DeployedCard {
  /** as shown: long names are cut and end in "..." */
  name: string;
  state: string;
}

const CARD = /\n([^\n]+)\n+(?:[A-Z]+\n+)?•\n+Open Pos: \d+\n+([A-Z][A-Z ]*[A-Z])\n/g;

/** The Deployed Strategies cards (above the Activation table) as name and state. */
export function parseCards(text: string): DeployedCard[] {
  const start = text.indexOf('Deployed Strategies');
  const end = text.indexOf('\nActivation\n');
  if (start < 0) return [];
  const body = text.slice(start, end > start ? end : undefined);
  return [...body.matchAll(CARD)].map((m) => ({
    name: (m[1] ?? '').trim(),
    state: (m[2] ?? '').trim(),
  }));
}

/** A card shows `name` if its text is the name, or the name's start cut with "...". */
export function cardShows(card: DeployedCard, name: string): boolean {
  const cut = card.name.replace(/(\.\.\.|…)$/, '');
  return card.name === name || (cut !== card.name && name.startsWith(cut));
}

/**
 * Is `name` deployed and not finished? "n Deployed" alone may still count instances squared off
 * earlier in the day, so a strategy counts only if a card that could be it is not "SQD OFF". A
 * cut card name that fits several strategies counts for all of them (never deletes a live one).
 */
export function stillDeployed(name: string, live: LiveState, cards: DeployedCard[]): boolean {
  const row = live.rows.find((r) => r.name === name);
  if (!row) return true; // unreadable: assume deployed
  if (row.deployed === 0) return false;
  return cards.some((c) => cardShows(c, name) && c.state !== 'SQD OFF');
}

/**
 * Why AlgoTest cannot trade now, from /live's broker count, or null when a broker is logged in.
 * A count the page did not show, or only its "0/0" placeholder, is its own refusal: deploying blind
 * is not safe, and "0/0" in the message would read as "logged out".
 */
export function brokerRefusal(live: LiveState): string | null {
  // "0/0" is the placeholder the page shows before its real count: also unread, never "logged out"
  if (live.brokersLoggedIn === null || live.brokersTotal === 0)
    return 'could not read the broker count on AlgoTest /live (no "Broker Login n/m" on the page, nor a usable answer from its broker list)';
  if (live.brokersLoggedIn < 1)
    return `no broker logged in on AlgoTest (Broker Login ${live.brokersLoggedIn}/${live.brokersTotal})`;
  return null;
}

/**
 * The broker count from `GET /brokers`, for a site whose /live has no "Broker Login n/m"
 * (shoonya.algotest.in, 2026-12-30): a broker is logged in while its `logged_until` (UTC, written
 * without a zone) is ahead. Only the site's own accounts (`brokerIds`) count: another broker's login
 * says nothing about them. An answer without one stays unread, so it is still refused.
 */
export function withBrokersAnswer(
  live: LiveState,
  json: unknown,
  brokerIds: readonly string[],
  now = new Date(),
): LiveState {
  if (live.brokersLoggedIn !== null && live.brokersTotal) return live;
  const list = (json as { brokers?: unknown } | null)?.brokers;
  if (!Array.isArray(list)) return live;
  const linked = (list as Array<Record<string, unknown>>).filter(
    (b) => b?.deleted !== true && brokerIds.includes(String(b?.broker)),
  );
  if (!linked.length) return live;
  const until = (b: Record<string, unknown>) =>
    typeof b.logged_until === 'string'
      ? Date.parse(b.logged_until.replace(/(Z|[+-]\d\d:?\d\d)?$/, (z) => z || 'Z'))
      : Number.NaN;
  return {
    ...live,
    brokersLoggedIn: linked.filter((b) => until(b) > now.getTime()).length,
    brokersTotal: linked.length,
  };
}

/** "Broker Login n/m", also split over lines or spaced ("Broker Login\n2 / 2"). */
export const BROKER_COUNT = /Broker Login\s*(\d+)\s*\/\s*(\d+)/;

/** The /live page's text (document.body.innerText) as counts and Activation rows. */
export function parseLive(text: string): LiveState {
  const broker = BROKER_COUNT.exec(text);
  const slots = /(\d+)\/(\d+) Strategy Deployed/.exec(text);
  const start = text.indexOf('\nActivation\n');
  const body = start >= 0 ? text.slice(start) : text;
  const rows: ActivationRow[] = [];
  for (const m of body.matchAll(ROW)) {
    rows.push({
      name: (m[1] ?? '').trim(),
      status: (m[2] ?? '').trim(),
      deployed: Number(m[3]),
      days: (m[4] ?? '')
        .split('\n')
        .map((d) => d.trim())
        .filter(Boolean)
        .slice(0, 7),
    });
  }
  return {
    brokersLoggedIn: broker ? Number(broker[1]) : null,
    brokersTotal: broker ? Number(broker[2]) : null,
    slotsUsed: slots ? Number(slots[1]) : 0,
    slotsMax: slots ? Number(slots[2]) : null,
    rows,
  };
}

/** The IST days of the deploy ledger's rows (each `{at, name, ok, ...}`); a bad line is skipped. */
export function ledgerDays(text: string): string[] {
  const days: string[] = [];
  for (const line of text.split('\n')) {
    try {
      const at = (JSON.parse(line) as { at?: unknown }).at;
      if (typeof at === 'string') days.push(istToday(new Date(at)));
    } catch {
      // a torn last line, or a blank one
    }
  }
  return days;
}

/**
 * BL-140: why the deployer has nothing to do on AlgoTest, decided before it logs in, or null when
 * it must go on. A deploy needs an AlgoTest row in Settings › Automation that uploads the book (the
 * tool's strategies get into AlgoTest only through such a row). The 15:35 check is the safety net,
 * so it still runs when the deploy ledger has a row from today (a deploy before the owner switched
 * the row off); the earlier days' deploys were checked on their own days.
 */
export function nothingOnAlgotest(
  uploads: readonly string[],
  book: string,
  check: boolean,
  ledgerDays: readonly string[],
  today: string,
): string | null {
  if (uploads.includes(book)) return null;
  const why = `no AlgoTest row in Settings › Automation uploads the ${book.toUpperCase()} list`;
  if (!check) return `${why}: nothing to deploy`;
  if (ledgerDays.includes(today)) return null;
  return `${why} and the tool deployed nothing today: nothing to check`;
}
