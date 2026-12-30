import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Page } from 'playwright';
import { MAIN_SITE, SHOONYA_SITE } from './algotest-site.js';
import { brokerRefusal } from './deploy-plan.js';
import { readLiveWithBrokers } from './live-brokers.js';

interface Answer {
  status?: number;
  body?: unknown;
  csrf?: boolean;
  text?: string;
}

/** A stand-in page: its text, its CSRF cookie and what `GET /brokers` answers. */
function pageWith({ status = 200, body, csrf = true, text = 'Algo Trade' }: Answer) {
  const calls: string[] = [];
  const page = {
    waitForFunction: async () => undefined,
    evaluate: async () => text,
    context: () => ({
      cookies: async () => (csrf ? [{ name: 'csrf_access_token', value: 'x' }] : []),
      request: {
        get: async (url: string) => {
          calls.push(url);
          return {
            ok: () => status < 300,
            status: () => status,
            json: async () => {
              if (body === undefined) throw new SyntaxError('not JSON');
              return body;
            },
          };
        },
      },
    }),
  };
  return { page: page as unknown as Page, calls };
}

const until = (ms: number) => new Date(Date.now() + ms).toISOString().replace('Z', '');
const shoonya = (ms: number) => ({
  brokers: [{ broker: 'Broker.ShoonyaPartner', logged_until: until(ms) }],
});

test("Shoonya's site: logged in or not, from GET /brokers", async () => {
  const read = async (ms: number) =>
    brokerRefusal(await readLiveWithBrokers(pageWith({ body: shoonya(ms) }).page, SHOONYA_SITE));
  assert.equal(await read(3_600_000), null);
  assert.match((await read(-3_600_000)) ?? '', /no broker logged in/);
});

test("Shoonya's site: an answer that cannot be read is refused", async () => {
  const body = shoonya(3_600_000);
  for (const bad of [{ status: 401, body }, { status: 500, body }, { csrf: false, body }, {}]) {
    const live = await readLiveWithBrokers(pageWith(bad).page, SHOONYA_SITE);
    assert.equal(live.brokersLoggedIn, null);
    assert.match(brokerRefusal(live) ?? '', /could not read/);
  }
});

test('algotest.in: the page count only, never GET /brokers', async () => {
  const shown = pageWith({ text: 'Broker Login 1/2', body: shoonya(3_600_000) });
  assert.equal((await readLiveWithBrokers(shown.page, MAIN_SITE)).brokersLoggedIn, 1);
  const unread = pageWith({ body: shoonya(3_600_000) });
  assert.equal((await readLiveWithBrokers(unread.page, MAIN_SITE)).brokersLoggedIn, null);
  assert.deepEqual([...shown.calls, ...unread.calls], []);
});
