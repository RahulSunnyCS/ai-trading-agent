import { execFile, spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync } from 'node:fs';
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { promisify } from 'node:util';
import { istTimestamp, sendText } from '@trading/notify';
import { describeSource, readAutomation, settingsPath } from './automation-settings.js';
import type { BrokerResult } from './brokers/types.js';
import { readTelegramConfig } from './config.js';
import { describe } from './diagnose.js';
import {
  BACKUP_SECRETS,
  type GithubRun,
  type LoginEnv,
  type LoginPart,
  type LoginResult,
  type PartBody,
  allLoggedIn,
  changedSecrets,
  combineParts,
  fallback,
  githubLoggedInToday,
  kiteDue,
  kiteResult,
  loginEnv,
  nextParts,
  parsePart,
  partEnv,
  runLimitMinutes,
  secretsReminder,
} from './local-login-plan.js';
import { registerSecret } from './secrets.js';
import { istToday } from './strategy-plan.js';
import { waitForNextWindow } from './totp.js';

/**
 * BL-172 Phases 1-2: the morning broker login runs on the Mac (the scheduler's `morning-open` chain, which was the
 * 08:02 `broker-login` job before BL-234 Phase 4),
 * GitHub's "Daily broker login" only as the backup.
 *
 * 1. Reads Settings › Automation (the scheduler's snapshot) for what to log in: the same rule as
 *    the GitHub variables (`loginEnv`). Unreadable settings: hand the whole login to GitHub, as the
 *    08:00 dispatch did, with a warning.
 * 2. Runs `main.ts` here, credentials from the repo `.env` (the scheduler's job env; `main.ts`'s own
 *    `.env` read never overrides a set variable), and reads its outcome (`LOGIN_RESULT_FILE`).
 *    `main.ts` sends the usual Telegram report.
 * 3. Any part that failed for a reason another machine could fix is dispatched to GitHub, those
 *    parts only (`fallback`); a refused password, PIN or code never is.
 * 4. Sets the repository variable `LOCAL_LOGIN_DONE` to today (UTC, as the workflow reads dates) so
 *    the workflow's cron backstops skip: the Mac ran, and anything left is the backup run's.
 * 5. Writes `<scheduler state>/broker-login/<IST day>.json`, which the 09:00 summary reads.
 * 6. With `KITE_AUTO_LOGIN=on` (owner, 2026-10-28; every trading day from 2026-11-06), logs in to Kite at the
 *    same time (`mbt kite auto-login`), its line in the same file and the chain's morning message. A failure
 *    is alerted at once; Kite is never handed to GitHub (no Kite secrets there).
 *
 * BL-234 Phase 4: the scheduler's `morning-open` chain runs it in two parts, so Quantiply is switched on
 * before AlgoTest's 08:16 window opens (`--part quantiply`: Quantiply · Angel One, and Kite;
 * `--part algotest`: the AlgoTest broker logins, then Quantiply · Shoonya). Each part records its own
 * body in the status file (the top level is the parts combined), hands only its own failures to
 * GitHub, and the last asked part sets `LOCAL_LOGIN_DONE`. No `--part` is the whole login in one
 * run, as before.
 *
 *   tsx src/local-login.ts [--part quantiply|algotest|all] [--dry-run]
 */

const execFileP = promisify(execFile);
const WORKFLOW = 'daily-broker-login.yml';

async function gh(args: string[]): Promise<string> {
  const { stdout } = await execFileP('gh', args, { timeout: 60_000 });
  return stdout;
}

function utcDay(): string {
  return new Date().toISOString().slice(0, 10);
}

async function runMain(env: LoginEnv, resultFile: string, part: LoginPart): Promise<number> {
  return new Promise((resolve) => {
    const child = spawn('node_modules/.bin/tsx', ['src/main.ts'], {
      stdio: 'inherit',
      env: {
        ...process.env,
        ...env,
        LOGIN_RESULT_FILE: resultFile,
        // BL-173: a clean login is said in the chain's morning message, not on its own
        LOGIN_QUIET_SUCCESS: '1',
        // never the Actions outputs: Quantiply's result then counts in the exit code
        GITHUB_OUTPUT: '',
        GITHUB_RUN_ID: '',
      },
    });
    const timer = setTimeout(() => child.kill('SIGTERM'), runLimitMinutes(part) * 60_000);
    child.on('exit', (code) => {
      clearTimeout(timer);
      resolve(code ?? 1);
    });
    child.on('error', () => {
      clearTimeout(timer);
      resolve(1);
    });
  });
}

const KITE_LIMIT_MS = 5 * 60_000;

/** `mbt kite auto-login` in the Momentum package; its outcome, or a FAIL line when it gave none. */
async function runKite(): Promise<BrokerResult> {
  const out = join(tmpdir(), `kite-login-${process.pid}.json`);
  const code = await new Promise<number>((resolve) => {
    const child = spawn(
      'uv',
      [
        'run',
        '--directory',
        '../momentum-backtesting',
        'mbt',
        'kite',
        'auto-login',
        '--json-out',
        out,
      ],
      { stdio: 'inherit', env: process.env },
    );
    const timer = setTimeout(() => child.kill('SIGTERM'), KITE_LIMIT_MS);
    child.on('exit', (c) => {
      clearTimeout(timer);
      resolve(c ?? 1);
    });
    child.on('error', () => {
      clearTimeout(timer);
      resolve(1);
    });
  });
  const result = kiteResult(await readFile(out, 'utf8').catch(() => null));
  await rm(out, { force: true });
  return result ?? { name: 'Kite', status: 'FAIL', detail: `no outcome (exit ${code}, stopped?)` };
}

/** Starts the Kite login when it is due; a failure is alerted as soon as it is known. */
function startKite(day: string, dryRun: boolean): Promise<BrokerResult | null> {
  if (!kiteDue(day, process.env)) return Promise.resolve(null);
  if (dryRun) {
    console.log('Kite: would log in (KITE_AUTO_LOGIN=on)');
    return Promise.resolve(null);
  }
  for (const key of ['KITE_PASSWORD', 'KITE_TOTP_SECRET', 'KITE_API_SECRET']) {
    const value = process.env[key]?.trim();
    if (value) registerSecret(value);
  }
  return runKite().then(async (kite) => {
    if (kite.status === 'FAIL') {
      await sendText(
        readTelegramConfig(),
        `🚨 Kite login failed: ${kite.detail}\nLog in from Broker logins › Kite (the reminder follows before Kite is read).`,
        'broker.kite',
      ).catch(() => undefined);
    }
    return kite;
  });
}

async function dispatch(inputs: Record<string, string>): Promise<string> {
  const since = Date.now();
  const args = ['workflow', 'run', WORKFLOW, '--ref', 'main'];
  for (const [k, v] of Object.entries(inputs)) args.push('-f', `${k}=${v}`);
  await gh(args);
  for (let i = 0; i < 10; i += 1) {
    await new Promise((r) => setTimeout(r, 3_000));
    const runs = JSON.parse(
      await gh([
        'run',
        'list',
        '--workflow',
        WORKFLOW,
        '--event',
        'workflow_dispatch',
        '--limit',
        '5',
        '--json',
        'url,createdAt',
      ]),
    ) as { url: string; createdAt: string }[];
    const run = runs.find((r) => Date.parse(r.createdAt) >= since - 5_000);
    if (run) return run.url;
  }
  return '(dispatched; the run did not appear within 30 s)';
}

async function markDone(): Promise<string> {
  try {
    await gh(['variable', 'set', 'LOCAL_LOGIN_DONE', '--body', utcDay()]);
    return '';
  } catch (error) {
    return `could not set LOCAL_LOGIN_DONE (${describe(error)}): GitHub's 08:15 backstop may log in again`;
  }
}

/**
 * BL-172 Phase 3: GitHub's backup has its own copy of every broker credential (repository secrets,
 * which cannot be read back), so a `.env` change is said once: per-name digests, never a value,
 * kept in `<state>/broker-login/credentials.json`.
 */
async function remindChangedSecrets(telegram: ReturnType<typeof readTelegramConfig>) {
  const file = join(dirname(settingsPath()), 'broker-login', 'credentials.json');
  const now: Record<string, string> = {};
  for (const k of BACKUP_SECRETS) {
    const v = process.env[k]?.trim();
    if (v) now[k] = createHash('sha256').update(`${k}=${v}`).digest('hex');
  }
  let before: Record<string, string> | null = null;
  try {
    before = JSON.parse(await readFile(file, 'utf8')) as Record<string, string>;
  } catch {
    before = null;
  }
  const changed = changedSecrets(before, now);
  if (changed.length) {
    await sendText(telegram, secretsReminder(changed), 'broker.algotest').catch(() => undefined);
  }
  await mkdir(dirname(file), { recursive: true });
  await writeFile(file, `${JSON.stringify(now)}\n`, { mode: 0o600 });
}

async function main(): Promise<number> {
  const dryRun = process.argv.includes('--dry-run');
  const at = process.argv.indexOf('--part');
  const part = parsePart(at >= 0 ? process.argv[at + 1] : undefined);
  const day = istToday();
  // Kite is the first part's (it ran beside Quantiply's login before the split)
  const kite = part === 'algotest' ? Promise.resolve(null) : startKite(day, dryRun);
  const code = await loginBrokers(dryRun, day, kite, part);
  await kite; // never exit under a running Kite login
  return code;
}

async function readStatus(file: string): Promise<Record<string, unknown> | null> {
  try {
    return JSON.parse(await readFile(file, 'utf8')) as Record<string, unknown>;
  } catch {
    return null;
  }
}

async function loginBrokers(
  dryRun: boolean,
  day: string,
  kitePending: Promise<BrokerResult | null>,
  part: LoginPart,
): Promise<number> {
  const telegram = readTelegramConfig();
  if (!dryRun && part !== 'algotest') {
    await remindChangedSecrets(telegram).catch((error) =>
      console.warn(`credential digests not checked: ${describe(error)}`),
    );
  }
  const statusFile = join(dirname(settingsPath()), 'broker-login', `${day}.json`);
  // The file holds each part's own body under `parts` and the parts combined at the top level (what
  // the 09:00 summary and the morning message read); a part run again replaces only its own, a whole login (no `--part`) all.
  const status = async (body: PartBody) => {
    if (dryRun) return;
    const kite = await kitePending;
    const before = await readStatus(statusFile);
    const parts = nextParts(before?.parts as Record<string, PartBody> | undefined, part, body);
    const keptKite = kite ?? (before?.kite as BrokerResult | undefined);
    await mkdir(dirname(statusFile), { recursive: true });
    await writeFile(
      statusFile,
      `${JSON.stringify({ day, at: new Date().toISOString(), parts, ...combineParts(parts), ...(keptKite ? { kite: keptKite } : {}) })}\n`,
    );
  };

  let env: LoginEnv | null;
  let source: string;
  try {
    const automation = readAutomation();
    env = loginEnv(automation);
    source = describeSource(automation);
  } catch (error) {
    // the settings decide nothing: GitHub's run follows the variables of the last save
    const text = `⚠️ Automation settings unreadable (${describe(error)}): the broker login goes to GitHub. Re-save Settings › Automation.`;
    console.warn(text);
    if (dryRun) return 0;
    // the first part already handed the whole login to GitHub
    if (part === 'algotest') {
      const earlier = (await readStatus(statusFile))?.fallback as PartBody['fallback'];
      if (earlier?.parts?.includes('all')) {
        console.log(
          'the whole login was handed to GitHub by the Quantiply part: nothing to do here',
        );
        await status({ ok: false, fallback: earlier });
        return 1;
      }
    }
    try {
      const at = new Date().toISOString();
      const url = await dispatch({});
      await sendText(telegram, `${text}\n🔗 ${url}`, 'broker.algotest').catch(() => undefined);
      await status({ ok: false, fallback: { parts: ['all'], url, at } });
      return 1;
    } catch (dispatchError) {
      await sendText(
        telegram,
        `🚨 Broker login was not run: ${text} and GitHub could not be started (${describe(dispatchError)}). Start "Daily broker login" by hand.`,
        'broker.algotest',
      ).catch(() => undefined);
      return 1;
    }
  }
  // A catch-up after the Mac slept through the morning: GitHub's 08:15 / 08:45 backstop may already
  // have logged in (LOCAL_LOGIN_DONE was not set). Logging in again would resend every password.
  if (!dryRun && env !== null) {
    try {
      const runs = JSON.parse(
        await gh([
          'run',
          'list',
          '--workflow',
          WORKFLOW,
          '--created',
          `>=${utcDay()}`,
          '--json',
          'conclusion,createdAt,url',
        ]),
      ) as GithubRun[];
      // not a run this machine dispatched itself (the Quantiply part's Quantiply-only fallback)
      const done = githubLoggedInToday(runs, await readStatus(statusFile));
      if (done) {
        console.log(`GitHub already logged in today (${done.url}): nothing to do on the Mac`);
        await status({ ok: true, github: done.url });
        return 0;
      }
    } catch (error) {
      console.warn(`could not ask GitHub for today's runs (${describe(error)}): logging in here`);
    }
  }
  // The last part the settings ask for sets LOCAL_LOGIN_DONE when it ends well. A part that failed
  // sets it at once: the Mac tried, and the backstop must not send a refused PIN again.
  const lastAsked = part !== 'quantiply' || (env !== null && partEnv(env, 'algotest') === null);
  const asked = env === null ? null : partEnv(env, part);
  if (asked === null) {
    console.log(
      env === null
        ? `no broker login in the settings (${source}): nothing to do`
        : `the settings ask nothing of the ${part} part (${source}): nothing to do`,
    );
    if (!dryRun) {
      if (lastAsked) await markDone();
      await status({ ok: true, nothing: true });
    }
    return 0;
  }
  console.log(
    `[${istTimestamp()} IST] broker login on the Mac, ${part} part (${source}): ONLY=${asked.ONLY || 'both'} QUANTIPLY_LOGIN=${asked.QUANTIPLY_LOGIN} QUANTIPLY_BROKERS=${asked.QUANTIPLY_BROKERS || '(none)'}`,
  );
  if (dryRun) return 0;

  // The Angel One check ran seconds ago on the same seed (the chain's first step): Angel may refuse
  // a code already used in its 30-second window, so Quantiply's first code comes from the next one.
  if (part === 'quantiply') await waitForNextWindow();

  const resultFile = join(tmpdir(), `broker-login-${process.pid}.json`);
  const code = await runMain(asked, resultFile, part);
  // The Quantiply switch-on logs in again a moment after this step (its own session, the account's
  // TOTP stamp): its first code must come from a later window than the one typed here.
  if (part === 'quantiply' && asked.QUANTIPLY_LOGIN === 'on') await waitForNextWindow();
  // the same after Quantiply · Shoonya's login, whose switch-on is the chain's next step
  if (part === 'algotest' && asked.QUANTIPLY_BROKERS) await waitForNextWindow();
  let result: LoginResult | null = null;
  if (existsSync(resultFile)) {
    try {
      result = JSON.parse(await readFile(resultFile, 'utf8')) as LoginResult;
    } catch {
      result = null;
    }
    await rm(resultFile, { force: true });
  }

  if (result && allLoggedIn(result)) {
    const note = lastAsked ? await markDone() : '';
    if (note) {
      console.warn(note);
      await sendText(telegram, `⚠️ ${note}`, 'broker.algotest').catch(() => undefined);
    }
    await status({ ok: true, result });
    return 0;
  }

  const fb = fallback(asked, result);
  // the Mac ran: from here on the cron backstops never repeat it (a refusal must not be resent)
  const note = await markDone();
  if (!fb) {
    console.log('every failure is a refusal of the credentials: nothing handed to GitHub');
    await status({ ok: false, result, fallback: null, note: note || undefined });
    return code === 0 ? 1 : code;
  }
  try {
    const at = new Date().toISOString();
    const url = await dispatch({
      only: fb.only || 'both',
      quantiply: fb.quantiply,
      quantiply_shoonya: fb.quantiplyShoonya,
    });
    await sendText(
      telegram,
      `🔁 Mac broker login failed for ${fb.parts.join(', ')}: trying again on GitHub\n🔗 ${url}${note ? `\n⚠️ ${note}` : ''}`,
      'broker.algotest',
    ).catch(() => undefined);
    await status({ ok: false, result, fallback: { parts: fb.parts, url, at } });
  } catch (error) {
    await sendText(
      telegram,
      `🚨 Mac broker login failed for ${fb.parts.join(', ')} and GitHub could not be started (${describe(error)}). Start "Daily broker login" by hand.`,
      'broker.algotest',
    ).catch(() => undefined);
    await status({ ok: false, result, fallback: { parts: fb.parts, url: null } });
  }
  return 1;
}

main()
  .then((code) => process.exit(code))
  .catch(async (error) => {
    console.error('local login crashed:', describe(error));
    await sendText(
      readTelegramConfig(),
      `💥 Mac broker login crashed: ${describe(error)}. Start "Daily broker login" by hand if no login report came.`,
      'broker.algotest',
    ).catch(() => undefined);
    process.exit(1);
  });
