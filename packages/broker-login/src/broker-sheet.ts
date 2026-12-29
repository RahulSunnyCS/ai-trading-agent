import type { Locator } from 'playwright';
import type { Broker } from './automation-settings.js';
import { BROKER_LABELS, checkBrokerSheet, isBrokerRow } from './deploy-plan.js';

/** How long the sheet must hold still, and how long to wait for that. */
export interface SheetTiming {
  quietMs: number;
  timeoutMs: number;
}
const TIMING: SheetTiming = { quietMs: 2_000, timeoutMs: 20_000 };
const POLL_MS = 100;
/** times the ticks are set again after the page changed them */
const ATTEMPTS = 3;

const byLabelOf = (lots: ReadonlyMap<Broker, number>) =>
  new Map([...lots].map(([b, n]) => [BROKER_LABELS[b] ?? b, n]));
const brokerBoxes = (sheet: Locator) => sheet.locator('input[type=checkbox][readonly]');
const rowOf = (box: Locator) => box.locator('xpath=..');
const cardOf = (box: Locator) =>
  box.locator('xpath=ancestor::div[contains(@class,"grid-cols-4")][1]');
const isChecked = (box: Locator) => box.evaluate((e) => (e as HTMLInputElement).checked);
/** The wanted broker (by its display name) whose row this is. */
const wantedLabel = (row: string, byLabel: ReadonlyMap<string, number>) =>
  Object.entries(BROKER_LABELS).find(([b, l]) => byLabel.has(l) && isBrokerRow(row, b))?.[1];

/**
 * Wait until the sheet is `ready` and its text, ticks and numbers have not changed for `quietMs`.
 * The pop-up opens empty and fills in later, and AlgoTest may tick brokers itself after that
 * (2026-11-30). False when it never became ready and still within the time.
 */
async function settledSheet(
  sheet: Locator,
  timing: SheetTiming,
  ready: () => Promise<boolean> = async () => true,
): Promise<boolean> {
  const read = () =>
    sheet.evaluate((e) =>
      JSON.stringify([
        (e as HTMLElement).innerText,
        Array.from(e.querySelectorAll('input'), (i) => [i.checked, i.value]),
      ]),
    );
  const end = Date.now() + timing.timeoutMs;
  let last = await read();
  let since = Date.now();
  while (Date.now() < end) {
    await sheet.page().waitForTimeout(POLL_MS);
    const now = await read();
    if (now !== last) {
      last = now;
      since = Date.now();
    } else if (Date.now() - since >= timing.quietMs && (await ready())) return true;
  }
  return false;
}

/**
 * Stop unless exactly the wanted brokers are ticked, each at its quantity. Read by broker name, so
 * it can be run again right before Activate.
 */
export async function assertSheet(
  sheet: Locator,
  lots: ReadonlyMap<Broker, number>,
): Promise<void> {
  const byLabel = byLabelOf(lots);
  const boxes = brokerBoxes(sheet);
  const ticked: { box: Locator; label: string }[] = [];
  for (let i = 0; i < (await boxes.count()); i++) {
    const box = boxes.nth(i);
    if (await isChecked(box)) ticked.push({ box, label: (await rowOf(box).innerText()).trim() });
  }
  if (ticked.length !== byLabel.size)
    throw new Error(
      `${ticked.length} broker(s) ticked on the broker sheet, expected ${byLabel.size}`,
    );
  for (const { box, label } of ticked) {
    const broker = wantedLabel(label, byLabel);
    if (broker === undefined)
      throw new Error(`"${label.split('\n')[0]}" is ticked on the broker sheet, not wanted`);
    const want = byLabel.get(broker) ?? 1;
    const card = cardOf(box);
    const have = await card.locator('input[type=number]').inputValue({ timeout: 5_000 });
    const text = (await card.innerText()).replace(/\s+/g, ' ');
    if (Number(have) !== want || !new RegExp(`= ${want}(?!\\d)`).test(text))
      throw new Error(`${broker}'s quantity reads "${have}" on the broker sheet, expected ${want}`);
  }
}

/** Click the broker's row until its box reads `want`. */
async function setTick(box: Locator, label: string, want: boolean): Promise<void> {
  // The page commits a click a moment later (as the quantity does below): look for the new state
  // for a few seconds, and click once more only if the first click clearly did nothing.
  const settled = async (): Promise<boolean> => {
    for (let waited = 0; waited <= 3_000; waited += 100) {
      if ((await isChecked(box)) === want) return true;
      await box.page().waitForTimeout(100);
    }
    return false;
  };
  if ((await isChecked(box)) === want) return;
  await rowOf(box).click();
  if (await settled()) return;
  await rowOf(box).click();
  if (!(await settled()))
    throw new Error(`could not ${want ? 'tick' : 'untick'} "${label}" on the broker sheet`);
}

async function applyTicks(sheet: Locator, byLabel: ReadonlyMap<string, number>): Promise<void> {
  const boxes = brokerBoxes(sheet);
  for (let i = 0; i < (await boxes.count()); i++) {
    const box = boxes.nth(i);
    const label = (await rowOf(box).innerText()).trim();
    const broker = wantedLabel(label, byLabel);
    await setTick(box, label, broker !== undefined);
    if (broker === undefined) continue;
    // An empty quantity is ticked afresh. Not seen on the live page: the empty boxes in the
    // 2026-11-30 capture were blanked by safeScreenshot itself, which empties every input except
    // checkboxes and radios.
    const input = cardOf(box).locator('input[type=number]');
    if ((await input.count()) && (await input.inputValue()) === '') {
      await setTick(box, label, false);
      await setTick(box, label, true);
    }
    await setQuantity(box, broker, byLabel.get(broker) ?? 1);
  }
}

/**
 * Tick exactly the wanted brokers in the open broker sheet (BL-197) and set each one's Quantity
 * Multiplier (BL-209 Phase 3). Waits for the sheet to finish loading first, and checks again once
 * it holds still, setting the ticks anew if the page changed them. Each row's checkbox is read-only
 * and the row takes the click; every box and quantity is read back, so a click that missed stops
 * the run before Activate.
 */
export async function tickBrokers(
  sheet: Locator,
  lots: ReadonlyMap<Broker, number>,
  timing: SheetTiming = TIMING,
): Promise<void> {
  const brokers = [...lots.keys()];
  const byLabel = byLabelOf(lots);
  const listed = async () =>
    checkBrokerSheet(await sheet.innerText(), brokers).missing.length === 0 &&
    (await brokerBoxes(sheet).count()) >= brokers.length;
  const ready = await settledSheet(sheet, timing, listed);
  const check = checkBrokerSheet(await sheet.innerText(), brokers);
  if (check.missing.length) throw new Error(`broker sheet lists no ${check.missing.join(', ')}`);
  if (check.notLoggedIn.length)
    throw new Error(`${check.notLoggedIn.join(', ')} not LOGGED IN on the broker sheet`);
  if (!ready) throw new Error('the broker sheet did not finish loading');
  for (let attempt = 1; ; attempt++) {
    try {
      // the page can tick or blank a box while this is clicking: its errors are tried again too
      await applyTicks(sheet, byLabel);
      if (!(await settledSheet(sheet, timing))) throw new Error('the broker sheet kept changing');
      await assertSheet(sheet, lots);
      return;
    } catch (error) {
      if (attempt >= ATTEMPTS) throw error;
      await settledSheet(sheet, timing);
    }
  }
}

/**
 * Does the sheet's Activate button read for `n` ticked brokers? AlgoTest writes "Activate on 1
 * Brokers" (no singular, seen 2026-11-12 to 2026-11-20); "Activate on 1 Broker" is accepted too.
 */
export function activateLabelIsFor(label: string, n: number): boolean {
  return new RegExp(`^Activate on ${n} Brokers?$`).test(label.trim());
}

/**
 * The ticked broker's card ("Quantity Multiplier: 1 x [- n +] = n", seen 2026-11-06 in the
 * owner's session): step the number with its own Increase / Decrease buttons (shown on hover) until it reads
 * `want`, then check the card's total says the same.
 */
async function setQuantity(box: Locator, label: string, want: number): Promise<void> {
  const card = box.locator('xpath=ancestor::div[contains(@class,"grid-cols-4")][1]');
  const input = card.locator('input[type=number]');
  await input.waitFor({ state: 'visible', timeout: 5_000 }).catch(() => {
    throw new Error(`no Quantity Multiplier shown for ${label} on the broker sheet`);
  });
  let have = Number(await input.inputValue());
  if (!Number.isInteger(have) || have < 1)
    throw new Error(`${label}'s quantity reads "${await input.inputValue()}" on the broker sheet`);
  for (let step = 0; have !== want; step++) {
    if (step >= 20) throw new Error(`could not set ${label}'s quantity to ${want}`);
    // the two buttons are invisible until the stepper is hovered, and an invisible button has no
    // role to find: hover the number between them first
    await input.hover();
    await card
      .getByRole('button', { name: have < want ? 'Increase' : 'Decrease', exact: true })
      .click();
    // the page may commit the new number a moment after the click: look for it for a short time
    let next = have;
    for (let waited = 0; next === have && waited < 3_000; waited += 100) {
      next = Number(await input.inputValue());
      if (next === have) await input.page().waitForTimeout(100);
    }
    if (next === have) throw new Error(`${label}'s quantity did not move from ${have}`);
    have = next;
  }
  const text = (await card.innerText()).replace(/\s+/g, ' ');
  if (!new RegExp(`= ${want}(?!\\d)`).test(text))
    throw new Error(
      `${label}'s card does not total ${want} after setting it: "${text.slice(0, 120)}"`,
    );
}
