import { chmodSync, existsSync } from 'node:fs';
import { mkdir, rm, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import type { Browser, BrowserContext, Page } from 'playwright';
import { MAIN_SITE, type Site } from './algotest-site.js';
import { visibleErrorText } from './algotest.js';
import { settingsPath } from './automation-settings.js';
import { BrokerLoginError } from './brokers/types.js';
import { normalizePhone } from './config.js';
import { describe, dumpHtml, safeScreenshot } from './diagnose.js';
import { algotestLoginLocked, withLoginLock } from './login-lock.js';
import { dismissOverlays } from './overlays.js';
import { isShoonyaLoginUrl } from './quantiply-rules.js';
import {
  LoginRefused,
  type QCredentials,
  checkLoginHold,
  claimedWindow,
  quantiplyCredentials,
  stampTotpWindow,
  takeLoginLock,
  waitOutTotpWindow,
  writeLoginHold,
} from './quantiply-session.js';
import { registerSecret } from './secrets.js';
import { shoonyaSitePage } from './selectors.js';
import { throughShoonyaPage } from './shoonya-page.js';
import { csrfToken, listViaApi } from './strategy-delete.js';

/**
 * A signed-in browser page on one of the AlgoTest sites (`algotest-site.ts`), for every job.
 *
 * algotest.in: the phone login, afresh each time, as before.
 *
 * shoonya.algotest.in: its only sign-in is Shoonya's own login page, so each sign-in is a Shoonya
 * broker login. No document says one leaves the session AlgoTest trades through alone, so:
 * - the browser session is kept (`<scheduler state>/algotest-shoonya-session.json`, readable by the
 *   owner only) and used again until AlgoTest no longer accepts it;
 * - a new sign-in is refused on weekdays 09:15-15:30 IST, except by the morning login;
 * - the TOTP window is the one the Quantiply · Shoonya jobs keep, and their refused-login hold is obeyed;
 *   a refusal here writes a hold of its own, so it can never stop `quantiply-disable` from logging in.
 */

const CONTEXT = {
  viewport: { width: 1440, height: 900 },
  locale: 'en-IN',
  timezoneId: 'Asia/Kolkata',
  acceptDownloads: true,
} as const;

export const sessionPath = (env: NodeJS.ProcessEnv = process.env): string =>
  join(dirname(settingsPath(env)), 'algotest-shoonya-session.json');

/** The `.env` names a site's login needs and does not have. */
export function missingCredentials(site: Site, env: NodeJS.ProcessEnv = process.env): string[] {
  const names =
    site.key === 'algotest'
      ? ['ALGOTEST_PHONE', 'ALGOTEST_PASSWORD']
      : ['SHOONYA_CLIENT_ID', 'SHOONYA_PASSWORD', 'SHOONYA_TOTP_SECRET'];
  return names.filter((n) => !env[n]?.trim());
}

/** Weekdays 09:15-15:30 IST: positions may be open. */
export function marketHours(now: Date = new Date()): boolean {
  const ist = new Date(now.getTime() + 330 * 60_000);
  const minutes = ist.getUTCHours() * 60 + ist.getUTCMinutes();
  const weekday = ist.getUTCDay() >= 1 && ist.getUTCDay() <= 5;
  return weekday && minutes >= 9 * 60 + 15 && minutes < 15 * 60 + 30;
}

export interface OpenOptions {
  /** ignore the kept session and sign in again (the morning login: the broker login is daily) */
  fresh?: boolean;
  /** sign in even while the market is open (the morning login only) */
  duringMarket?: boolean;
}

export async function openAlgotest(
  browser: Browser,
  site: Site,
  who: string,
  opts: OpenOptions = {},
): Promise<{ context: BrowserContext; page: Page }> {
  const missing = missingCredentials(site);
  if (missing.length) throw new Error(`${missing.join(' / ')} missing from .env`);
  if (site.key === MAIN_SITE.key) {
    const password = process.env.ALGOTEST_PASSWORD?.trim() ?? '';
    registerSecret(password);
    const context = await browser.newContext(CONTEXT);
    const page = await context.newPage();
    page.setDefaultTimeout(20_000);
    const phone = normalizePhone(process.env.ALGOTEST_PHONE ?? '');
    await algotestLoginLocked(page, { phone, password }, who);
    return { context, page };
  }
  return withLoginLock('algotest-shoonya', who, async () => {
    const kept = opts.fresh ? null : await reopen(browser, site);
    if (kept) return kept;
    if (!opts.duringMarket && marketHours())
      throw new Error(
        `not signed in to ${site.url}: no kept session, and a new Shoonya login is not made between 09:15 and 15:30, while AlgoTest may be trading through the one it has`,
      );
    return signIn(browser, site);
  });
}

/** The kept session, when AlgoTest still accepts it; else null and the file is removed. */
async function reopen(
  browser: Browser,
  site: Site,
): Promise<{ context: BrowserContext; page: Page } | null> {
  const path = sessionPath();
  if (!existsSync(path)) return null;
  let context: BrowserContext | null = null;
  try {
    context = await browser.newContext({ ...CONTEXT, storageState: path });
    const page = await context.newPage();
    page.setDefaultTimeout(20_000);
    await listViaApi(context.request, await csrfToken(context));
    await page.goto(`${site.url}/live`, { waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(3_000);
    if (!signedInUrl(page.url(), site)) throw new Error('sent back to the login page');
    await keep(context);
    return { context, page };
  } catch (error) {
    console.log(`  ${site.name}: the kept session no longer works (${describe(error)})`);
    await context?.close().catch(() => undefined);
    // a network failure says nothing about the session: only an answer from AlgoTest ends it
    if (/answered 4\d\d|login page|not logged in/.test(describe(error)))
      await rm(path, { force: true }).catch(() => undefined);
    // while the market is open, never make a new Shoonya login over a blip
    else if (marketHours()) throw error;
    return null;
  }
}

async function keep(context: BrowserContext): Promise<void> {
  if (process.env.GITHUB_ACTIONS) return; // nothing to keep on a runner
  const path = sessionPath();
  try {
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, JSON.stringify(await context.storageState()), { mode: 0o600 });
    chmodSync(path, 0o600);
  } catch (error) {
    console.error(`  could not keep the session: ${describe(error)}`);
  }
}

/** On the site, past its sign-in pages. */
export function signedInUrl(url: string, site: Site): boolean {
  let u: URL;
  try {
    u = new URL(url);
  } catch {
    return false;
  }
  return u.origin === site.url && !/^\/(login|sso-shoonya|confirm_broker)(\/|$)/.test(u.pathname);
}

/** Where the Quantiply · Shoonya jobs keep the account's hold and TOTP stamp; null on GitHub. */
function shoonyaStateDir(): string | null {
  const root = process.env.TRADING_DATA_ROOT?.trim();
  return root ? join(root, 'rotation', 'quantiply') : null;
}

/** This site's own hold, apart from the shared one that `quantiply-disable` obeys. */
const ownHold = (dir: string) => join(dir, 'login-hold-algotest-shoonya.json');

/** One sign-in, under the account's login lock: no other Shoonya login may type the same code. */
async function signIn(
  browser: Browser,
  site: Site,
): Promise<{ context: BrowserContext; page: Page }> {
  const dir = shoonyaStateDir();
  const release = dir ? await takeLoginLock(dir, 'finvasia') : null;
  try {
    return await signInOnce(browser, site, dir);
  } finally {
    await release?.();
  }
}

async function signInOnce(
  browser: Browser,
  site: Site,
  dir: string | null,
): Promise<{ context: BrowserContext; page: Page }> {
  const creds: QCredentials = quantiplyCredentials('finvasia');
  if (dir) {
    await checkLoginHold(creds, dir);
    await checkLoginHold(creds, dir, ownHold(dir));
    await waitOutTotpWindow(dir, 'finvasia');
    await stampTotpWindow(dir, 'finvasia', claimedWindow());
  }
  const context = await browser.newContext(CONTEXT);
  try {
    const page = await shoonyaSiteLogin(await context.newPage(), site, {
      userId: creds.user,
      password: creds.secret,
      totpSecret: creds.totpSecret,
    });
    page.setDefaultTimeout(20_000);
    // signed in only when the API takes the session, whatever the page shows
    await listViaApi(context.request, await csrfToken(context));
    await keep(context);
    return { context, page };
  } catch (error) {
    await context.close().catch(() => undefined);
    if (error instanceof BrokerLoginError && error.kind === 'CREDENTIALS_REJECTED') {
      if (dir) await writeLoginHold(creds, dir, describe(error), ownHold(dir));
      throw new LoginRefused(`Shoonya refused the login: ${describe(error)}`);
    }
    throw error;
  } finally {
    if (dir) await stampTotpWindow(dir, 'finvasia');
  }
}

/** "Connect your Shoonya account" -> Shoonya's page -> /sso-shoonya -> signed in. One attempt. */
export async function shoonyaSiteLogin(
  page: Page,
  site: Site,
  creds: { userId: string; password: string; totpSecret: string },
): Promise<Page> {
  const capture = async (p: Page, label: string) => {
    if (p.isClosed() || signedInUrl(p.url(), site)) return;
    await safeScreenshot(p, `shoonya-site-${label}`);
    await dumpHtml(p, `shoonya-site-${label}`);
  };
  await page.goto(`${site.url}/login`, { waitUntil: 'domcontentloaded', timeout: 45_000 });
  const connect = shoonyaSitePage.connect(page);
  await connect.waitFor({ state: 'visible', timeout: 30_000 }).catch(async () => {
    await capture(page, 'no-connect-button');
    throw new BrokerLoginError(
      `${site.url}/login shows no "Connect your Shoonya account"`,
      'UNKNOWN',
    );
  });
  await dismissOverlays(page);
  const popup = page
    .context()
    .waitForEvent('page', { timeout: 30_000 })
    .catch(() => null);
  const sameTab = page
    .waitForURL(isShoonyaLoginUrl, { timeout: 30_000 })
    .then(() => null)
    .catch(() => null);
  await connect.click();
  const target = (await Promise.race([popup, sameTab])) ?? page;

  let ssoSince = 0;
  const landed = await throughShoonyaPage(page, target, creds, {
    name: site.url,
    landed: (p) => !p.isClosed() && signedInUrl(p.url(), site),
    capture,
    // Shoonya took the login; AlgoTest's own page says so when it does not
    check: async (p) => {
      if (p.isClosed() || !p.url().startsWith(`${site.url}/sso-shoonya`)) return;
      ssoSince ||= Date.now();
      const text = Date.now() - ssoSince > 5_000 ? await visibleErrorText(p) : '';
      if (!text) return;
      await capture(p, 'sso-error');
      // never "credentials rejected": Shoonya accepted them, so nothing is held
      throw new BrokerLoginError(`AlgoTest did not take the Shoonya login: ${text}`, 'UNKNOWN');
    },
  });
  if (target !== landed && target !== page && !target.isClosed())
    await target.close().catch(() => undefined);
  return landed;
}
