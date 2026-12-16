import assert from 'node:assert/strict';
import { after, before, describe, it } from 'node:test';
import { type Browser, type Page, chromium } from 'playwright';
import { activateLabelIsFor, assertSheet, tickBrokers } from './broker-sheet.js';

/**
 * Real Chromium against a stand-in of AlgoTest's "Select Broker for <name>" sheet, shaped as the
 * owner's session showed it on 2026-11-06 (read from the DOM): each broker a `grid grid-cols-4`
 * card with a read-only checkbox row and a LOGGED IN badge, and once ticked a
 * "1 x [− n +] = n" block between the two, with Decrease / Increase buttons and a number input
 * (min 1). The two buttons are named by their `title` and are invisible until the stepper is
 * hovered (read from the page saved on 2026-11-30). Skipped where no browser is installed.
 */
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

const SHEET = `
<style>
  /* as on the real page (saved 2026-11-30): the +/- show only while the stepper is hovered */
  .group button { visibility: hidden; }
  .group:hover button { visibility: visible; }
</style>
<div id="sheet"><p>Select Broker for T1 · N_p80_1002</p>
  <div class="flex">
    <div class="grid grid-cols-4 gap-4 cursor-pointer" data-b="Angel One">
      <div class="row"><input type="checkbox" readonly><div>Angel One - Rahul</div></div>
      <div class="badge">LOGGED IN</div>
    </div>
    <div class="grid grid-cols-4 gap-4 cursor-pointer" data-b="Finvasia">
      <div class="row"><input type="checkbox" readonly><div>Finvasia - Shiny</div></div>
      <div class="badge">LOGGED IN</div>
    </div>
  </div>
  <button>Cancel</button><button id="go">Activate</button>
</div>
<script>
  window.stuck = %STUCK%;
  window.lag = %LAG%;   // ms before a click shows in the box (the page commits it later)
  window.swallow = %SWALLOW%; // clicks on the first row that do nothing
  for (const card of document.querySelectorAll('.grid-cols-4')) {
    const row = card.querySelector('.row'); const box = card.querySelector('input[type=checkbox]');
    const toggle = () => { box.checked = !box.checked; };
    row.addEventListener('click', (e) => {
      if (e.target.closest('.qty')) return;
      if (window.swallow > 0 && card.dataset.b === 'Finvasia') { window.swallow--; return; }
      if (window.lag) { setTimeout(() => { toggle(); render(); }, window.lag); return; }
      toggle(); render();
    });
    const render = () => {
      let q = card.querySelector('.qty');
      if (box.checked && !q) {
        q = document.createElement('div'); q.className = 'qty';
        q.innerHTML = '<p>1 x</p><div class="group"><button title="Decrease"><svg width="12" height="12"></svg></button><input type="number" title="number" min="1" value="1"><button title="Increase"><svg width="12" height="12"></svg></button></div><p class="tot">= 1</p>';
        // between the name and the badge, as the saved page of 2026-11-30 has it
        card.insertBefore(q, card.querySelector('.badge'));
        const i = q.querySelector('input'); const t = q.querySelector('.tot');
        const set = (n) => { if (window.stuck) return; i.value = String(Math.max(1, n)); t.textContent = '= ' + i.value; };
        q.querySelector('[title=Increase]').onclick = () => set(Number(i.value) + 1);
        q.querySelector('[title=Decrease]').onclick = () => set(Number(i.value) - 1);
      }
      if (!box.checked && q) q.remove();
    };
  }
</script>`;

async function open(stuck = false, lag = 0, swallow = 0): Promise<Page> {
  assert.ok(browser);
  const p = await (await browser.newContext()).newPage();
  p.setDefaultTimeout(3_000);
  await p.setContent(
    SHEET.replace('%STUCK%', String(stuck))
      .replace('%LAG%', String(lag))
      .replace('%SWALLOW%', String(swallow)),
  );
  return p;
}

const FAST = { quietMs: 300, timeoutMs: 3_000 };
const tick = (p: Page, lots: Parameters<typeof tickBrokers>[1]) =>
  tickBrokers(p.locator('#sheet'), lots, FAST);

const quantity = (p: Page, broker: string) =>
  p.locator(`[data-b="${broker}"] input[type=number]`).inputValue();

describe('tickBrokers with quantities', () => {
  it("ticks the wanted accounts and sets each one's quantity", async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    await tick(
      p,
      new Map([
        ['finvasia', 2],
        ['angelone', 1],
      ]),
    );
    assert.equal(await quantity(p, 'Finvasia'), '2');
    assert.equal(await quantity(p, 'Angel One'), '1');
    await p.context().close();
  });

  it('leaves the other account unticked', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    await tick(p, new Map([['angelone', 2]]));
    assert.equal(await quantity(p, 'Angel One'), '2');
    assert.equal(await p.locator('[data-b="Finvasia"] input[type=number]').count(), 0);
    await p.context().close();
  });

  it('steps a quantity back down', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    // ticked already, standing above the quantity wanted
    await p.locator('[data-b="Finvasia"] .row').click();
    await p.locator('[data-b="Finvasia"] input[type=number]').evaluate((e) => {
      (e as HTMLInputElement).value = '3';
      const total = e.closest('.qty')?.querySelector('.tot');
      if (total) total.textContent = '= 3';
    });
    await tick(p, new Map([['finvasia', 1]]));
    assert.equal(await quantity(p, 'Finvasia'), '1');
    await p.context().close();
  });

  it('stops when the quantity will not move', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open(true);
    await assert.rejects(tick(p, new Map([['finvasia', 2]])), /did not move from 1/);
    await p.context().close();
  });
});

describe('tickBrokers when the page is slow', () => {
  it('waits for a click the page commits late', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open(false, 700);
    await tick(p, new Map([['finvasia', 1]]));
    assert.equal(await quantity(p, 'Finvasia'), '1');
    await p.context().close();
  });

  it('clicks again when the first click did nothing, and never toggles it back', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open(false, 0, 1);
    await tick(p, new Map([['finvasia', 1]]));
    assert.equal(await p.locator('[data-b="Finvasia"] input[type=checkbox]').isChecked(), true);
    await p.context().close();
  });

  it('still stops when the box never ticks', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open(false, 0, 99);
    await assert.rejects(tick(p, new Map([['finvasia', 1]])), /could not tick "Finvasia - Shiny/);
    await p.context().close();
  });
});

/** What AlgoTest's "select all" does: every broker ticked, its quantity box left empty. */
const SELECT_ALL = `for (const card of document.querySelectorAll('.grid-cols-4')) {
  const box = card.querySelector('input[type=checkbox]');
  if (!box.checked) card.querySelector('.row').click();
  card.querySelector('input[type=number]').value = '';
}`;
const later = (p: Page, ms: number, script: string) =>
  p.evaluate(`setTimeout(() => { ${script} }, ${ms})`);
const ticked = (p: Page, broker: string) =>
  p.locator(`[data-b="${broker}"] input[type=checkbox]`).isChecked();

describe('tickBrokers when the sheet is still loading (2026-11-30)', () => {
  it('waits for brokers that appear after the sheet opens', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    await p.evaluate(`{
      const list = document.querySelector('#sheet .flex'); list.style.display = 'none';
      setTimeout(() => { list.style.display = ''; }, 900);
    }`);
    await tick(p, new Map([['angelone', 1]]));
    assert.equal(await ticked(p, 'Angel One'), true);
    assert.equal(await ticked(p, 'Finvasia'), false);
    await p.context().close();
  });

  it('unticks the other account when the page ticks everything afterwards', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    await later(p, 150, SELECT_ALL);
    await tick(p, new Map([['finvasia', 1]]));
    assert.equal(await ticked(p, 'Finvasia'), true);
    assert.equal(await ticked(p, 'Angel One'), false);
    assert.equal(await quantity(p, 'Finvasia'), '1');
    await p.context().close();
  });

  it('ticks afresh a box the page ticked with no quantity', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    await p.evaluate(SELECT_ALL);
    await tick(p, new Map([['finvasia', 2]]));
    assert.equal(await quantity(p, 'Finvasia'), '2');
    assert.equal(await ticked(p, 'Angel One'), false);
    await p.context().close();
  });

  it('stops when the page keeps ticking the other account', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    await p.evaluate(`setInterval(() => {
      const card = document.querySelector('[data-b="Angel One"]');
      if (!card.querySelector('input[type=checkbox]').checked) card.querySelector('.row').click();
    }, 150)`);
    await assert.rejects(tick(p, new Map([['finvasia', 1]])), /ticked|kept changing/);
    await p.context().close();
  });

  it('stops when the brokers never appear', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    await p.evaluate(`document.querySelector('#sheet .flex').remove()`);
    await assert.rejects(tick(p, new Map([['finvasia', 1]])), /lists no Finvasia/);
    await p.context().close();
  });

  it('assertSheet refuses the wrong broker even when the count is right', async (t) => {
    if (skip) return t.skip(skip);
    const p = await open();
    await tick(p, new Map([['angelone', 1]]));
    await assert.rejects(
      assertSheet(p.locator('#sheet'), new Map([['finvasia', 1]])),
      /Angel One - Rahul.*not wanted/,
    );
    await p.context().close();
  });
});

describe('activateLabelIsFor', () => {
  it('takes the plural AlgoTest shows for one broker, and the singular', () => {
    assert.ok(activateLabelIsFor('Activate on 1 Brokers', 1));
    assert.ok(activateLabelIsFor('Activate on 1 Broker', 1));
    assert.ok(activateLabelIsFor(' Activate on 2 Brokers ', 2));
  });
  it('refuses a count that is not the wanted one, or nothing ticked', () => {
    assert.ok(!activateLabelIsFor('Activate on 2 Brokers', 1));
    assert.ok(!activateLabelIsFor('Activate on 11 Brokers', 1));
    assert.ok(!activateLabelIsFor('Activate', 1));
  });
});
