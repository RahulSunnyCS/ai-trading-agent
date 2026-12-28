import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, beforeEach, describe, it } from 'node:test';
import { DEFAULT_AUTOMATION } from './automation-settings.js';
import { shoonyaSiteByHand } from './stop-button.js';

/** The stop button cannot reach shoonya.algotest.in: it must say so whenever something may run there. */
describe("the stop button's line about Shoonya's own AlgoTest site", () => {
  const saved = { ...process.env };
  let root = '';
  const day = '2026-12-29';
  const settings = (upload: boolean) => {
    const a = structuredClone(DEFAULT_AUTOMATION);
    a.rows['algotest.finvasia'] = { ...a.rows['algotest.finvasia'], upload, list: 't1' };
    writeFileSync(join(root, 'automation-settings.json'), JSON.stringify(a));
  };
  beforeEach(() => {
    root = mkdtempSync(join(tmpdir(), 'stop-site-'));
    process.env.SCHEDULER_STATE_DIR = root;
    Reflect.deleteProperty(process.env, 'ALGOTEST_SHOONYA_SITE_FROM');
  });
  afterEach(() => {
    for (const k of Object.keys(process.env)) if (!(k in saved)) delete process.env[k];
    Object.assign(process.env, saved);
  });

  it('speaks up while the row uploads, and is silent when nothing trades there', async () => {
    settings(true);
    assert.equal((await shoonyaSiteByHand(root, day))?.ok, false);
    settings(false);
    assert.equal(await shoonyaSiteByHand(root, day), null);
    assert.equal(await shoonyaSiteByHand(root, '2026-12-28'), null);
  });

  it('still speaks up when the row was switched off after the morning deploy', async () => {
    settings(false);
    mkdirSync(join(root, 'rotation', 'algotest'), { recursive: true });
    writeFileSync(
      join(root, 'rotation', 'algotest', 'deploy-ledger-shoonya.jsonl'),
      `${JSON.stringify({ at: `${day}T02:45:00.000Z`, name: 'T1 · x', ok: true })}\n`,
    );
    assert.equal((await shoonyaSiteByHand(root, day))?.ok, false);
  });
});
