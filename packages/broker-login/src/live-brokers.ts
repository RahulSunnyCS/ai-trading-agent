import type { Page } from 'playwright';
import { MAIN_SITE, type Site } from './algotest-site.js';
import { type LiveState, parseLive, withBrokersAnswer } from './deploy-plan.js';
import { describe } from './diagnose.js';
import { livePage } from './selectors.js';
import { ALGOTEST_API, csrfToken } from './strategy-delete.js';

/**
 * The open /live page with its broker count. algotest.in shows "Broker Login n/m" after the rows;
 * Shoonya's site shows none, so there it is read from `GET /brokers` (only `broker`,
 * `logged_until` and `deleted`, never the entry's keys). Unread stays null, which every caller refuses.
 */
export async function readLiveWithBrokers(page: Page, site: Site): Promise<LiveState> {
  const main = site.key === MAIN_SITE.key;
  if (main) await livePage.brokerCountLoaded(page, 20_000).catch(() => undefined);
  const live = parseLive(await page.evaluate(() => document.body.innerText));
  if (main) return live;
  try {
    const response = await page.context().request.get(`${ALGOTEST_API}/brokers`, {
      headers: { 'X-CSRF-TOKEN-ACCESS': await csrfToken(page.context()) },
      failOnStatusCode: false,
      timeout: 20_000,
    });
    if (!response.ok()) throw new Error(`answered ${response.status()}`);
    return withBrokersAnswer(live, await response.json(), Object.values(site.brokerId));
  } catch (error) {
    console.log(`  ${site.name}: AlgoTest /brokers not read (${describe(error)})`);
    return live;
  }
}
