import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, describe, it } from 'node:test';
import { type Browser, type BrowserContext, chromium } from 'playwright';
import {
  marketHours,
  missingCredentials,
  openAlgotest,
  shoonyaSiteLogin,
  signedInUrl,
} from './algotest-session.js';
import { MAIN_SITE, SHOONYA_SITE } from './algotest-site.js';
import { BrokerLoginError } from './brokers/types.js';

/**
 * shoonya.algotest.in's sign-in in real Chromium against stand-in pages: every request is answered
 * by the route below and anything else is aborted, so nothing reaches AlgoTest or Shoonya. The
 * login page's one button and Shoonya's address are as seen on 2026-12-28; what follows Shoonya's
 * login was read from the site's scripts, not seen. Skipped where no browser is installed.
 */

process.chdir(mkdtempSync(join(tmpdir(), 'broker-login-shoonya-site-')));

const CREDS = { userId: 'FA0000', password: 'x', totpSecret: 'JBSWY3DPEHPK3PXP' };
const OAUTH = 'https://api.shoonya.com/OAuthlogin/authorize/oauth?client_id=Algotest';
const SSO = 'https://shoonya.algotest.in/sso-shoonya?code=abc';

type Outcome = 'success' | 'popup' | 'wrong-password' | 'sso-error';

let browser: Browser | null = null;
let skip: string | false = false;
before(async () => {
  try {
    browser = await chromium.launch({ headless: true });
  } catch (error) {
    skip = `no Chromium available: ${error instanceof Error ? error.message.split('\n')[0] : error}`;
  }
});
after(async () => {
  await browser?.close();
});

async function standIn(outcome: Outcome): Promise<{ context: BrowserContext; forms: string[] }> {
  assert.ok(browser);
  const context = await browser.newContext();
  const forms: string[] = [];
  await context.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    const html = (body: string) =>
      route.fulfill({ contentType: 'text/html', body: `<!doctype html>${body}` });
    switch (`${url.hostname}${url.pathname}`) {
      case 'shoonya.algotest.in/login': {
        const go = outcome === 'popup' ? `window.open('${OAUTH}')` : `location.href='${OAUTH}'`;
        return html(`<button onclick="${go}">Connect your Shoonya account</button>`);
      }
      case 'api.shoonya.com/OAuthlogin/authorize/oauth': {
        forms.push('shown');
        // a typed code costs a 30 s TOTP window per test: the consent screen where no form is needed
        if (outcome === 'popup' || outcome === 'sso-error')
          return html(`<button onclick="location.href='${SSO}'">Authorize</button>`);
        const submit =
          outcome === 'wrong-password'
            ? "document.getElementById('err').hidden=false"
            : `location.href='${SSO}'`;
        return html(`<input id="lgnusrid"><input id="lgnpwd" type="password">
          <input id="lgnotp" type="password">
          <button class="lgnBtnClss" onclick="${submit}">LOGIN</button>
          <div id="err" hidden>Invalid password</div>`);
      }
      case 'shoonya.algotest.in/sso-shoonya':
        return html(
          outcome === 'sso-error'
            ? '<div role="alert">Invalid user, login failed</div>'
            : "<script>setTimeout(()=>location.replace('/live'),300)</script>",
        );
      case 'shoonya.algotest.in/live':
        return html('<h1>Live</h1>');
      default:
        return route.abort();
    }
  });
  return { context, forms };
}

describe('shoonyaSiteLogin (stand-in pages)', () => {
  for (const outcome of ['success', 'popup'] as const) {
    it(`signs in through Shoonya's page (${outcome === 'popup' ? 'new tab' : 'same tab'})`, async (t) => {
      if (skip) return t.skip(skip);
      const { context, forms } = await standIn(outcome);
      const page = await shoonyaSiteLogin(await context.newPage(), SHOONYA_SITE, CREDS);
      assert.equal(page.url(), 'https://shoonya.algotest.in/live');
      assert.deepEqual(forms, ['shown']);
      await context.close();
    });
  }

  it('reports a refused password as refused, after one try', async (t) => {
    if (skip) return t.skip(skip);
    const { context, forms } = await standIn('wrong-password');
    await assert.rejects(
      shoonyaSiteLogin(await context.newPage(), SHOONYA_SITE, CREDS),
      (e: unknown) => e instanceof BrokerLoginError && e.kind === 'CREDENTIALS_REJECTED',
    );
    assert.deepEqual(forms, ['shown']);
    await context.close();
  });

  it('an error on AlgoTest after Shoonya took the login never counts as a refused password', async (t) => {
    if (skip) return t.skip(skip);
    const { context } = await standIn('sso-error');
    await assert.rejects(
      shoonyaSiteLogin(await context.newPage(), SHOONYA_SITE, CREDS),
      (e: unknown) =>
        e instanceof BrokerLoginError &&
        e.kind === 'UNKNOWN' &&
        /AlgoTest did not take the Shoonya login/.test(e.message),
    );
    await context.close();
  });
});

describe('openAlgotest on the Shoonya site (stand-in pages and API)', () => {
  it('keeps the session 0600 and uses it again without a second Shoonya login', async (t) => {
    if (skip || !browser) return t.skip(skip || 'no browser');
    const state = mkdtempSync(join(tmpdir(), 'shoonya-state-'));
    const saved = { ...process.env };
    delete process.env.GITHUB_ACTIONS;
    Object.assign(process.env, {
      SCHEDULER_STATE_DIR: state,
      TRADING_DATA_ROOT: state,
      SHOONYA_CLIENT_ID: CREDS.userId,
      SHOONYA_PASSWORD: 'stand-in-password',
      SHOONYA_TOTP_SECRET: CREDS.totpSecret,
    });
    const contexts: Array<{ forms: string[] }> = [];
    let apiStatus = 200;
    // every context the code opens gets the stand-in routes and the API's answers
    const fake = {
      newContext: async (options: object) => {
        const real = await (browser as Browser).newContext(options);
        const forms: string[] = [];
        await real.route('**/*', async (route) => {
          const u = new URL(route.request().url());
          const html = (body: string) => route.fulfill({ contentType: 'text/html', body });
          if (u.hostname === 'api.shoonya.com') {
            forms.push('shown');
            return html(`<button onclick="location.href='${SSO}'">Authorize</button>`);
          }
          if (u.pathname === '/login')
            return html(
              `<button onclick="location.href='${OAUTH}'">Connect your Shoonya account</button>`,
            );
          if (u.pathname === '/sso-shoonya') {
            await real.addCookies([
              { name: 'csrf_access_token', value: 'c', domain: '.algotest.in', path: '/' },
            ]);
            return html("<script>location.replace('/live')</script>");
          }
          return html('<h1>Live</h1>');
        });
        // the API client does not go through page routes: answer it here
        Object.assign(real.request, {
          get: async () => ({
            ok: () => apiStatus === 200,
            status: () => apiStatus,
            json: async () => [],
          }),
        });
        contexts.push({ forms });
        return real;
      },
    } as unknown as Browser;
    try {
      const first = await openAlgotest(fake, SHOONYA_SITE, 'test', { duringMarket: true });
      await first.context.close();
      const file = join(state, 'algotest-shoonya-session.json');
      assert.equal(statSync(file).mode & 0o777, 0o600);
      const again = await openAlgotest(fake, SHOONYA_SITE, 'test');
      await again.context.close();
      assert.deepEqual(
        contexts.map((c) => c.forms.length),
        [1, 0],
      );
      // AlgoTest no longer takes it: the file goes, and in market hours nothing signs in anew
      apiStatus = 401;
      if (marketHours()) {
        await assert.rejects(openAlgotest(fake, SHOONYA_SITE, 'test'), /between 09:15 and 15:30/);
        assert.equal(existsSync(file), false);
      }
    } finally {
      for (const k of Object.keys(process.env)) if (!(k in saved)) delete process.env[k];
      Object.assign(process.env, saved);
    }
  });
});

describe('session rules', () => {
  it('is signed in only past the sign-in pages of its own site', () => {
    assert.equal(signedInUrl('https://shoonya.algotest.in/live', SHOONYA_SITE), true);
    assert.equal(signedInUrl('https://shoonya.algotest.in/login', SHOONYA_SITE), false);
    assert.equal(signedInUrl(SSO, SHOONYA_SITE), false);
    assert.equal(signedInUrl('https://algotest.in/live', SHOONYA_SITE), false);
    assert.equal(signedInUrl('about:blank', SHOONYA_SITE), false);
  });

  it('market hours are weekdays 09:15-15:30 IST', () => {
    assert.equal(marketHours(new Date('2026-12-28T03:44:00Z')), false); // 09:14
    assert.equal(marketHours(new Date('2026-12-28T03:45:00Z')), true);
    assert.equal(marketHours(new Date('2026-12-28T10:00:00Z')), false); // 15:30
    assert.equal(marketHours(new Date('2026-12-27T05:00:00Z')), false); // Sunday
  });

  it('names the credentials each site needs', () => {
    assert.deepEqual(missingCredentials(MAIN_SITE, { ALGOTEST_PHONE: '1' }), ['ALGOTEST_PASSWORD']);
    assert.equal(missingCredentials(SHOONYA_SITE, {}).length, 3);
  });
});
