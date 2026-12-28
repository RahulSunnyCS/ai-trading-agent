import { existsSync } from 'node:fs';
import { appendFile, readFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { sendText } from '@trading/notify';
import { type Page, chromium } from 'playwright';
import { missingCredentials, openAlgotest } from './algotest-session.js';
import { MAIN_SITE, type Site, algotestSites, siteFile } from './algotest-site.js';
import {
  type Automation,
  type Book,
  type Broker,
  DEFAULT_AUTOMATION,
  algotestAddon,
  algotestDeployBrokers,
  algotestMultiplierRefusal,
  describeSource,
  readAutomation,
  uploadBooks,
} from './automation-settings.js';
import { activateLabelIsFor, assertSheet, tickBrokers } from './broker-sheet.js';
import { readTelegramConfig } from './config.js';
import { automationForSession, sessionFor } from './day-type.js';
import {
  ACTIVATE_LEAD_SECONDS,
  BROKER_LABELS,
  type LiveState,
  type Pick,
  SETUP_PENDING,
  istMinutes,
  morningPicks,
  nothingOnAlgotest,
  parseLive,
  planDeploy,
  planSetup,
  repeating,
  secondsUntil,
} from './deploy-plan.js';
import { deployList, placements, staleExport } from './deploy-quantity.js';
import { describe, dumpHtml, safeScreenshot } from './diagnose.js';
import { openLive } from './live-ready.js';
import { hhmm, setupSheet } from './live-sheet.js';
import { changedSinceUpload, readSavedList, savedListProblem } from './saved-list.js';
import { redact } from './secrets.js';
import { livePage } from './selectors.js';
import { stopHeld } from './stop-hold.js';
import { type Manifest, istToday, owned, parseLedger, sha256 } from './strategy-plan.js';
import { visibleWithin } from './wait.js';

/**
 * BL-138: deploy the day's recorded rotation picks on AlgoTest's /live, through the website. Built
 * ready but OFF: `--apply` needs `ALGOTEST_DEPLOY=on`; without it the run logs in, reads /live and
 * prints what it would deploy. The owner may never switch it on (2026-10-19).
 *
 *   tsx src/strategy-deploy.ts --from-settings --morning [--apply]  every book an AlgoTest row
 *       uploads (Settings › Automation), each from its latest-<book>.json, one login each; the
 *       scheduler's jobs use this so a row switched to another list is never left out (2026-11-05)
 *   tsx src/strategy-deploy.ts --latest t1 --morning [--apply]  BL-197 Phase 2: right after the
 *       08:02 login (scheduler `algotest-activate`, 08:11), activate last evening's list: the export
 *       the 16:40 run uploaded and set up, for today. The evening list is what trades on AlgoTest;
 *       the 09:16 pick changes nothing there (owner, 2026-11-02). The Buy add-on is left out when no
 *       AlgoTest row has it on now (`algotestAddon`, read again in the morning)
 *   tsx src/strategy-deploy.ts --latest t1 [--apply]       deploy today's recorded picks (by hand;
 *       the 09:16 job was retired by BL-197 Phase 2)
 *   tsx src/strategy-deploy.ts --latest t1 --check          15:35: anything left repeating or running
 *   tsx src/strategy-deploy.ts --latest t1 --setup [--apply]  BL-197: each evening, after the upload,
 *       Setup Execution for the next session's picks (Trade monitoring on Candle Close); deploys
 *       nothing, so it needs ALGOTEST_UPLOAD=on rather than ALGOTEST_DEPLOY
 *
 * Without --morning only a recorded export for today (`obt rotation algotest-export`, source
 * "recorded") is accepted; --morning takes any export for today (the evening's is "preview").
 * Each pick is set up with AlgoTest's defaults as seen on 2026-10-19 (docs/algotest-execution.md §7:
 * multiplier 1, NRML legs, no execution day ticked, so the deploy is for today only), then
 * activated: "Activate" opens the broker sheet (BL-197, seen 2026-11-03), where every broker whose
 * AlgoTest row uploads the book is ticked, one instance each. If anything else appears, it stops,
 * screenshots and alerts, and never clicks it.
 */

/** The IST days of the deploy ledger's rows (each `{at, name, ok, ...}`); a bad line is skipped. */
function ledgerDays(text: string): string[] {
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

function entryOf(doc: unknown): number {
  const s = (doc as { strategy?: { EntryIndicators?: { Value?: unknown[] } } }).strategy;
  const node = s?.EntryIndicators?.Value?.[0] as
    | { Value?: { Parameters?: { Hour?: number; Minute?: number } } }
    | undefined;
  const p = node?.Value?.Parameters;
  if (p?.Hour === undefined || p.Minute === undefined) throw new Error('no entry time in the file');
  return p.Hour * 60 + p.Minute;
}

async function readLive(
  page: Page,
  site: Site,
  opts: { brokers?: boolean } = {},
): Promise<LiveState> {
  await openLive(page, `${site.url}/live`);
  await livePage.header(page).waitFor({ timeout: 30_000 });
  await livePage.anyRowCount(page).waitFor({ timeout: 30_000 });
  // the broker count renders after the rows; not shown in time = unread (planDeploy refuses)
  if (opts.brokers) await livePage.brokerCountLoaded(page, 20_000).catch(() => undefined);
  return parseLive(await page.evaluate(() => document.body.innerText));
}

/** Too close to a pick's entry minute to activate it: that pick only; later picks still deploy. */
class TooLate extends Error {}

/** What /live shows for `name` after a stop, so nobody deploys it twice by hand. */
async function deployedState(
  page: Page,
  site: Site,
  name: string,
  before: number,
): Promise<string> {
  const now = await readLive(page, site)
    .then((s) => s.rows.find((r) => r.name === name)?.deployed)
    .catch(() => undefined);
  return now === undefined
    ? '/live could not be read: check it before deploying this by hand, it may be live already'
    : now > before
      ? `/live shows ${now} Deployed (was ${before}): it IS deployed, do not deploy it again by hand`
      : `/live shows ${now} Deployed (was ${before}): not deployed`;
}

async function deployOne(
  page: Page,
  site: Site,
  pick: Pick,
  lots: ReadonlyMap<Broker, number>,
): Promise<string> {
  const { name } = pick;
  const brokers = [...lots.keys()];
  await setupSheet(page, pick);

  const before = (await readLive(page, site)).rows.find((r) => r.name === name)?.deployed ?? 0;
  // The plan checked the time at login; setting up may have taken a while, so check again.
  const left = secondsUntil(pick.entry);
  if (left < ACTIVATE_LEAD_SECONDS)
    throw new TooLate(`TOO LATE: ${left} s to its entry minute, not activated`);
  await livePage.row(page, name).click();
  await livePage.activate(page).click();

  // BL-197: Activate opens the broker sheet (seen 2026-11-03). Anything else is unknown: stop.
  const sheet = livePage.brokerSheet(page, name);
  if (!(await visibleWithin(sheet, 8_000))) {
    const popup = livePage.popup(page).first();
    const raw = (await visibleWithin(popup, 1_000))
      ? await popup.innerText({ timeout: 1_000 }).catch(() => '(text not readable)')
      : '(nothing opened)';
    const text = raw.replace(/\s+/g, ' ').slice(0, 200);
    throw new Error(
      `Activate did not open the broker sheet: ${text}. ${await deployedState(page, site, name, before)}`,
    );
  }
  await tickBrokers(sheet, lots);
  if (secondsUntil(pick.entry) < ACTIVATE_LEAD_SECONDS) {
    await sheet.getByRole('button', { name: 'Cancel', exact: true }).click();
    await sheet.waitFor({ state: 'hidden', timeout: 15_000 });
    throw new TooLate('TOO LATE: its entry minute came while choosing brokers, not activated');
  }
  // the page may have changed a tick or a number since: read both once more before Activate
  await assertSheet(sheet, lots);
  const go = livePage.brokerSheetActivate(sheet);
  const label = (await go.innerText()).trim();
  if (!activateLabelIsFor(label, brokers.length))
    throw new Error(
      `the broker sheet's button reads "${label}", expected ${brokers.length} broker(s)`,
    );
  await go.click();
  await sheet.waitFor({ state: 'hidden', timeout: 15_000 });

  // Nothing opened after the sheet on 2026-11-03: anything that does now is unknown, never clicked.
  const popup = livePage.popup(page).first();
  if (await visibleWithin(popup, 3_000)) {
    const raw = await popup.innerText({ timeout: 1_000 }).catch(() => '(text not readable)');
    const text = raw.replace(/\s+/g, ' ').slice(0, 200);
    throw new Error(
      `the broker sheet's Activate opened something not yet seen, not confirmed: ${text}. ${await deployedState(page, site, name, before)}`,
    );
  }
  // /live may lag the sheet: read it back up to three times before calling it a failure
  let after = before;
  for (let i = 0; i < 3 && after !== before + brokers.length; i++) {
    if (i) await page.waitForTimeout(3_000);
    after = (await readLive(page, site)).rows.find((r) => r.name === name)?.deployed ?? 0;
  }
  if (after !== before + brokers.length)
    throw new Error(
      `/live shows ${after} Deployed after Activate (was ${before}), expected ${before + brokers.length}: check it`,
    );
  const on = brokers
    .map((b) => `${BROKER_LABELS[b] ?? b}${(lots.get(b) ?? 1) > 1 ? ` ×${lots.get(b)}` : ''}`)
    .join(' + ');
  return `deployed on ${on} (${after} Deployed)`;
}

interface Values {
  dir?: string | undefined;
  latest?: string | undefined;
  /** every book an AlgoTest row in Settings › Automation uploads, each from its `latest-<book>.json` */
  'from-settings': boolean;
  apply: boolean;
  check: boolean;
  setup: boolean;
  morning: boolean;
  headed: boolean;
  /** by hand: only this AlgoTest site (`algotest` | `shoonya`) */
  site?: string | undefined;
}

async function main(): Promise<number> {
  const values = parseArgs({
    options: {
      dir: { type: 'string' },
      latest: { type: 'string' },
      'from-settings': { type: 'boolean', default: false },
      apply: { type: 'boolean', default: false },
      check: { type: 'boolean', default: false },
      setup: { type: 'boolean', default: false },
      morning: { type: 'boolean', default: false },
      headed: { type: 'boolean', default: false },
      site: { type: 'string' },
    },
  }).values as Values;
  if (values.site && values.site !== 'algotest' && values.site !== 'shoonya') {
    console.error('--site algotest | shoonya');
    return 64;
  }
  if (existsSync('.env')) process.loadEnvFile('.env');
  if ([values.setup, values.check, values.morning].filter(Boolean).length > 1) {
    console.error('--setup, --check and --morning do not go together');
    return 64;
  }
  // BL-197: Setup Execution deploys nothing; it belongs to the upload and its switch
  const gate = values.setup ? 'ALGOTEST_UPLOAD' : 'ALGOTEST_DEPLOY';
  if ((values.apply || values.check) && process.env[gate]?.trim().toLowerCase() !== 'on') {
    console.log(
      `${gate} is not "on": nothing ${values.setup ? 'set up' : 'deployed'} (dry run without --apply)`,
    );
    return 0;
  }
  // BL-143 Phase 4: a confirmed stop holds every deploy until the owner resumes.
  const held = values.apply ? stopHeld() : null;
  if (held) {
    console.log(`AlgoTest deploy ${held}`);
    return 0;
  }
  // BL-140: the dashboard's "Automated deployment" master switch must be on as well. The settings
  // are read once. A deploy fails closed when they cannot be read (readAutomation throws); the 15:35
  // check fails open (it runs), since it only reads /live and is the safety net.
  let automation: Automation | null = null;
  const session = sessionFor(Boolean(values.setup));
  try {
    // BL-211: the lists as they stand on the session worked on: tomorrow's for the evening setup
    automation = await automationForSession(session);
  } catch (error) {
    if (!values.check) throw error;
    console.error(`automation settings unreadable (${String(error)}): the check runs anyway`);
  }
  if (values.apply && automation) {
    if (!values.setup && !automation.masters.deploy) {
      console.log(`Automated deployment is off (${describeSource(automation)}): nothing deployed`);
      return 0;
    }
  }
  // Each AlgoTest site is its own account: its rows' lists, its login, its ledgers. With settings
  // that cannot be read, the check still runs on every site in use.
  const runs: Array<{ site: Site; automation: Automation | null }> = automation
    ? algotestSites(automation, session)
    : algotestSites(DEFAULT_AUTOMATION, session).map(({ site }) => ({ site, automation: null }));
  let worst = 0;
  for (const run of runs) {
    if (values.site && values.site !== run.site.key) continue;
    // by hand with --latest / --dir: the sites whose rows upload a list; none = algotest.in
    if (
      !values['from-settings'] &&
      !values.site &&
      runs.length > 1 &&
      !(await handSite(values, runs, run.site))
    )
      continue;
    // one site's trouble never keeps the other from its list
    const code = await runSite(values, run.site, run.automation, automation).catch(
      async (error) => {
        const text = `❌ ${run.site.name}: ${describe(error)}`;
        console.error(text);
        if (values.apply || values.check)
          await sendText(readTelegramConfig(), redact(text), 'broker.algotest').catch(
            () => undefined,
          );
        return 1;
      },
    );
    worst = Math.max(worst, code);
  }
  return worst;
}

/** Is `site` one a hand run (`--latest` / `--dir`, no `--site`) is about? */
async function handSite(
  values: Values,
  runs: ReadonlyArray<{ site: Site; automation: Automation | null }>,
  site: Site,
): Promise<boolean> {
  const book =
    values.latest ??
    (
      JSON.parse(
        await readFile(join(resolve(values.dir ?? ''), 'manifest.json'), 'utf8'),
      ) as Manifest
    ).book;
  const holding = runs.filter(
    (r) => r.automation && (uploadBooks(r.automation, 'algotest') as string[]).includes(book),
  );
  return holding.length ? holding.some((r) => r.site.key === site.key) : site.key === MAIN_SITE.key;
}

/** One site: every export folder its rows call for. `whole` is the settings with every row. */
async function runSite(
  values: Values,
  site: Site,
  automation: Automation | null,
  whole: Automation | null,
): Promise<number> {
  if (values.apply && automation) {
    // BL-140 Phase 4: the deployer only checks the sheet's multiplier, never sets it
    const refusal = algotestMultiplierRefusal(automation);
    if (refusal) {
      console.log(`${site.name}: ${refusal} (${describeSource(automation)})`);
      return 0;
    }
  }
  const dirs = await exportDirs(values, automation);
  if (dirs === null) return 64;
  if (dirs.length === 0) {
    console.log(`${site.name}: no row in Settings › Automation uploads a list: nothing to do`);
    return 0;
  }
  let worst = 0;
  for (const dir of dirs) {
    if (dir.missing) {
      // a row uploads this book but no export exists: the evening job did not run for it
      console.error(
        `${dir.book.toUpperCase()}: no export (${dir.pointer}); did the evening job run?`,
      );
      if (values.apply && !values.check) worst = Math.max(worst, 1);
      continue;
    }
    worst = Math.max(worst, await runDir(dir.dir, values, site, automation, whole));
  }
  return worst;
}

/** The books the 15:35 check falls back to when the settings name none. */
const CHECK_FALLBACK = ['t1', 'core'] as const;

type ExportDir =
  | { book: string; dir: string; missing: false }
  | { book: string; dir?: undefined; pointer: string; missing: true };

/** The export folders to run: `--dir`, `--latest <book>`, or every book the settings upload. */
async function exportDirs(
  values: Values,
  automation: Automation | null,
): Promise<ExportDir[] | null> {
  if (values.dir) return [{ book: '', dir: values.dir, missing: false }];
  let books = values['from-settings']
    ? automation
      ? (uploadBooks(automation, 'algotest') as string[])
      : []
    : values.latest
      ? [values.latest]
      : [];
  // The 15:35 check reads every tool strategy on /live whatever list it came from, so it runs once,
  // and it is the safety net: with no row uploading a list (or settings that cannot be read) it
  // still runs on whichever export exists, and `nothingOnAlgotest` decides whether to log in.
  if (values.check && values['from-settings']) books = books.length ? books : [...CHECK_FALLBACK];
  if (!values['from-settings'] && !books.length) {
    console.error(
      'usage: --dir <export folder> | --latest <book> | --from-settings [--apply | --check | --setup | --morning]',
    );
    return null;
  }
  const root = process.env.TRADING_DATA_ROOT?.trim();
  if (!root) {
    console.error('--latest / --from-settings need TRADING_DATA_ROOT');
    return null;
  }
  const out: ExportDir[] = [];
  for (const book of books) {
    if (values.check && out.some((d) => !d.missing)) break; // one check run is the whole check
    const pointer = join(root, 'rotation', 'algotest', `latest-${book}.json`);
    if (!existsSync(pointer)) {
      out.push({ book, pointer, missing: true });
      continue;
    }
    out.push({
      book,
      dir: (JSON.parse(await readFile(pointer, 'utf8')) as { dir: string }).dir,
      missing: false,
    });
  }
  return out;
}

/** One export folder: set up, check, activate or deploy its picks (one AlgoTest login each). */
async function runDir(
  dir: string,
  values: Values,
  site: Site,
  automation: Automation | null,
  whole: Automation | null,
): Promise<number> {
  const manifest = JSON.parse(
    await readFile(join(resolve(dir), 'manifest.json'), 'utf8'),
  ) as Manifest;
  const today = istToday();
  if (values.setup) {
    if (manifest.day < today) {
      console.error(`the export is for ${manifest.day}, a past session: nothing to set up`);
      return 1;
    }
  } else if (values.morning) {
    // Only the evening export (`--next`, source "preview") for today: a recorded export for today
    // is a hand export after 09:16, and activating it (a catch-up after sleep) would trade the 09:16
    // list, which the owner's rule says not to.
    if (manifest.day !== today || manifest.source !== 'preview') {
      console.error(
        `the export is ${manifest.source} for ${manifest.day}: --morning activates only last evening's export (preview, for today ${today}); nothing activated${manifest.day !== today ? "; did last evening's algotest-evening run?" : ''}`,
      );
      return 1;
    }
  } else if (!values.check && (manifest.source !== 'recorded' || manifest.day !== today)) {
    console.error(
      `the export is ${manifest.source} for ${manifest.day}, not today's recorded picks`,
    );
    return 1;
  }
  // BL-140: no login at all when the settings give AlgoTest nothing of the tool's to deploy or check.
  if (
    values.setup &&
    automation &&
    !(uploadBooks(automation, 'algotest') as string[]).includes(manifest.book)
  ) {
    console.log(
      `no AlgoTest row in Settings › Automation uploads the ${manifest.book.toUpperCase()} list: nothing to set up (${describeSource(automation)}); AlgoTest not logged in`,
    );
    return 0;
  }
  if ((values.apply || values.check) && automation && !values.setup) {
    const uploads = uploadBooks(automation, 'algotest');
    const ledger = join(resolve(dir), '..', '..', siteFile(site, 'deploy-ledger.jsonl'));
    const nothing = nothingOnAlgotest(
      uploads,
      manifest.book,
      values.check,
      existsSync(ledger) ? ledgerDays(await readFile(ledger, 'utf8')) : [],
      today,
    );
    if (nothing) {
      console.log(`${site.name}: ${nothing} (${describeSource(automation)}); not logged in`);
      // An AlgoTest row uploading another list is deployed by no job: say so, never silently
      // (under --from-settings every uploaded book gets its own run, so there is no "other").
      const other =
        values.apply && !values['from-settings'] ? uploads.filter((b) => b !== manifest.book) : [];
      if (other.length) {
        await sendText(
          readTelegramConfig(),
          `⚠️ AlgoTest: Settings › Automation uploads the ${other.map((b) => b.toUpperCase()).join(', ')} list, but the ${values.morning ? 'morning activation' : '09:16 deploy'} handles ${manifest.book.toUpperCase()} only: deploy those by hand on /live`,
          'broker.algotest',
        ).catch(() => undefined);
      }
      return 0;
    }
  }
  // BL-197: one instance per AlgoTest row that uploads this book, ticked on the broker sheet
  const brokers: Broker[] = automation
    ? algotestDeployBrokers(automation, manifest.book as Book)
    : [];
  if (values.apply && !values.setup && !values.check && !brokers.length) {
    console.error(
      `no AlgoTest row uploads the ${manifest.book.toUpperCase()} list: no broker to deploy to`,
    );
    return 1;
  }
  // BL-197 Phase 2: the add-on follows the settings as they are now, not as the evening export
  // read them (2026-11-04: switched off at 18:47, after the 16:40 export had set it up)
  const addonWanted =
    values.morning && automation && algotestAddon(automation, manifest.book as Book);
  const morning =
    values.morning && automation
      ? morningPicks(manifest.strategies, addonWanted === true)
      : { kept: manifest.strategies, leftOut: [] as string[] };
  // ... and the other way round: an add-on switched on after the evening export is not in AlgoTest
  const addonMissing = addonWanted === true && !manifest.strategies.some((s) => s.addon);
  // BL-209 Phase 3: an export older than the settings now in force is the wrong list for the
  // accounts, and each account's quantity is set on the Activate sheet, so what to deploy is the
  // one-lot strategy per account at its own quantity, not the pre-doubled copies.
  const deploying = values.apply && !values.setup && !values.check;
  const stale =
    deploying && values.morning && automation && automation.version > 0
      ? staleExport(manifest.settings_version, automation.version)
      : null;
  // BL-209: a split export's layout depends on every account trading the list, so it is worked out
  // over all of them and then cut to this site's
  const everyone = whole ? algotestDeployBrokers(whole, manifest.book as Book) : brokers;
  const place = placements(manifest, morning.kept, everyone.length ? everyone : brokers);
  for (const b of [...place.byBroker.keys()]) if (!brokers.includes(b)) place.byBroker.delete(b);
  // what Telegram sent is what trades: an export holding anything else activates nothing
  const otherList = values.morning
    ? savedListProblem(
        await readSavedList(process.env.TRADING_DATA_ROOT, manifest.day),
        manifest.book,
        manifest.day,
        manifest.strategies,
      )
    : null;
  if (otherList && !deploying) console.error(otherList);
  // the same name with other content: the morning top-up never replaces, so do not activate it
  let oldCopy: string | null = null;
  const uploads = join(resolve(dir), '..', '..', siteFile(site, 'ledger.jsonl'));
  if (values.morning && existsSync(uploads)) {
    const files = await Promise.all(
      morning.kept.map(async (s) => ({
        name: s.name,
        sha: sha256(await readFile(join(resolve(dir), s.file), 'utf8')),
      })),
    );
    const changed = changedSinceUpload(owned(parseLedger(await readFile(uploads, 'utf8'))), files);
    if (changed.length)
      oldCopy = `AlgoTest holds other content than today's export for ${changed.join(', ')} (delete those copies and upload again); nothing activated`;
  }
  if (oldCopy && !deploying) console.error(oldCopy);
  const refusal = stale ?? (deploying ? (otherList ?? oldCopy ?? place.problem) : null);
  if (refusal) {
    const text = `⚠️ ${site.name} ${manifest.book.toUpperCase()} for ${manifest.day}: ${refusal}`;
    console.error(text);
    if (values.morning)
      await sendText(readTelegramConfig(), text, 'broker.algotest').catch(() => undefined);
    return 1;
  }
  if (place.problem) console.error(`split export not read: ${place.problem}`);
  // a split export that cannot be read falls back to every strategy on every account at 1
  const plan = deployList(
    place.problem
      ? placements({ strategies: manifest.strategies }, morning.kept, brokers).byBroker
      : place.byBroker,
  );
  const lotsOf = (name: string): Map<Broker, number> =>
    new Map(Object.entries(plan.lots.get(name) ?? {}) as Array<[Broker, number]>);
  const picks: Pick[] = [];
  for (const s of morning.kept.filter((k) => plan.names.includes(k.name))) {
    const doc = JSON.parse(await readFile(join(resolve(dir), s.file), 'utf8'));
    picks.push({ name: s.name, entry: entryOf(doc) });
  }

  const missing = missingCredentials(site);
  if (missing.length) {
    console.error(`${missing.join(' / ')} missing from .env`);
    return 1;
  }
  const what = values.setup
    ? `setup for ${manifest.day}`
    : values.check
      ? '15:35 check'
      : values.morning
        ? 'morning activation'
        : 'deploy';
  const label = `${site.name} ${manifest.book.toUpperCase()} ${what}${values.setup ? '' : ` ${today}`}`;
  const browser = await chromium.launch({ headless: !values.headed });
  let opened: Page | null = null;
  const lines: string[] = [];
  let failed = false;

  try {
    const { page } = await openAlgotest(browser, site, 'strategy-deploy');
    opened = page;
    // setting up needs no broker; the deploy and the 15:35 check read the count
    const live = await readLive(page, site, { brokers: !values.setup });
    if (values.setup) {
      const p = planSetup(picks, live);
      if (p.deployed.length) lines.push(`already deployed, left alone: ${p.deployed.join(', ')}`);
      if (p.missing.length) lines.push(`NOT IN ALGOTEST, not set up: ${p.missing.join(', ')}`);
      if (p.setup.length) lines.push(`set up: ${p.setup.map((d) => d.name).join(', ')}`);
      failed = p.missing.length > 0;
      console.log(`${label}${values.apply ? '' : ' (dry run)'}\n${lines.join('\n')}`);
      if (values.apply) {
        for (const pick of p.setup) {
          try {
            const outcome = await setupSheet(page, pick);
            const row = (await readLive(page, site)).rows.find((r) => r.name === pick.name);
            if (!row || row.status === SETUP_PENDING)
              throw new Error(`still "${row?.status ?? 'not listed'}" after saving the sheet`);
            lines.push(
              `✅ ${pick.name}: ${row.status} (Candle Close, ${hhmm(pick.entry)}${outcome === 'kept' ? ', set up before' : ''})`,
            );
          } catch (error) {
            failed = true;
            await safeScreenshot(page, 'setup-failed');
            await dumpHtml(page, 'setup-failed');
            lines.push(`❌ ${pick.name}: ${describe(error)}`);
            // a sheet that did not behave stops the run: nothing else is set up blind
            break;
          }
        }
      }
    } else if (values.check) {
      const again = repeating(live);
      if (again.length) {
        failed = true;
        lines.push(`repeat days ticked (would trade again): ${again.join(', ')}`);
      } else lines.push('no tool strategy repeats tomorrow');
    } else {
      if (values.morning) {
        lines.push(
          `last evening's list (${manifest.source} export for ${manifest.day}): ${manifest.strategies.map((s) => s.name).join(', ') || 'nothing'}`,
        );
        if (morning.leftOut.length)
          lines.push(`add-on left out (Settings › Automation): ${morning.leftOut.join(', ')}`);
        if (addonMissing)
          lines.push(
            "add-on on in Settings › Automation but not in last evening's list (it was off at the 16:40 export): upload and activate it by hand if it should trade today",
          );
      }
      const p = planDeploy(picks, live, istMinutes());
      if (p.refused) {
        lines.push(`refused: ${p.refused}`);
        // what /live showed, for the next look (2026-11-03's "0/0" left nothing behind)
        await safeScreenshot(page, 'deploy-refused');
        await dumpHtml(page, 'deploy-refused');
      }
      if (p.already.length) lines.push(`already deployed: ${p.already.join(', ')}`);
      if (p.deploy.length)
        lines.push(
          `deploy: ${p.deploy
            .map(
              (d) =>
                `${d.name} on ${
                  [...lotsOf(d.name)]
                    .map(([b, n]) => `${BROKER_LABELS[b] ?? b}${n > 1 ? ` ×${n}` : ''}`)
                    .join(' + ') || '(no broker)'
                }`,
            )
            .join('; ')}`,
        );
      if (p.tooLate.length) lines.push(`TOO LATE, not deployed: ${p.tooLate.join(', ')}`);
      if (p.missing.length) lines.push(`NOT IN ALGOTEST, not deployed: ${p.missing.join(', ')}`);
      if (p.noSlot.length) lines.push(`NO FREE SLOT, not deployed: ${p.noSlot.join(', ')}`);
      failed = p.refused !== null || p.tooLate.length + p.missing.length + p.noSlot.length > 0;
      console.log(`${label}${values.apply ? '' : ' (dry run)'}\n${lines.join('\n')}`);
      if (values.apply) {
        const ledger = join(resolve(dir), '..', '..', siteFile(site, 'deploy-ledger.jsonl'));
        for (const pick of p.deploy) {
          try {
            const verdict = await deployOne(page, site, pick, lotsOf(pick.name));
            lines.push(`✅ ${pick.name}: ${verdict}`);
            await appendFile(
              ledger,
              `${JSON.stringify({ at: new Date().toISOString(), name: pick.name, ok: true, verdict })}\n`,
            );
          } catch (error) {
            failed = true;
            await safeScreenshot(page, 'deploy-failed');
            await dumpHtml(page, 'deploy-failed');
            lines.push(`❌ ${pick.name}: ${describe(error)}`);
            await appendFile(
              ledger,
              `${JSON.stringify({ at: new Date().toISOString(), name: pick.name, ok: false, error: describe(error) })}\n`,
            );
            // too late for this pick only: the later ones still have time. Any other surprise
            // stops the run, so nothing else is deployed blind.
            if (!(error instanceof TooLate)) break;
          }
        }
      }
    }
  } catch (error) {
    failed = true;
    lines.push(`❌ ${describe(error)}`);
    if (opened) await safeScreenshot(opened, 'deploy-fatal');
  } finally {
    await browser.close().catch(() => undefined);
  }

  if (values.apply || (values.check && failed)) {
    const head = failed
      ? `⚠️ ${label}: check ${site.url}/live ${values.setup ? 'before the morning' : 'now'}`
      : `✅ ${label}`;
    await sendText(
      readTelegramConfig(),
      redact([head, ...lines].join('\n')),
      'broker.algotest',
    ).catch(() => undefined);
  }
  console.log(lines.join('\n'));
  return failed ? 1 : 0;
}

main().then((code) => process.exit(code));
