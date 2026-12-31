import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  MAIN_SITE,
  SHOONYA_SITE,
  algotestSites,
  onShoonyaSite,
  shoonyaSiteFrom,
  siteFile,
  worstExit,
} from './algotest-site.js';
import { DEFAULT_AUTOMATION, algotestDeployBrokers, uploadBooks } from './automation-settings.js';
import { isBrokerRow } from './deploy-plan.js';
import {
  type SectionLine,
  type StrategyLine,
  algotestBroker,
  sectionOf,
  sectionsToRead,
} from './live-capture-plan.js';
import { fallback, loginEnv } from './local-login-plan.js';

/** Shoonya's own AlgoTest site (2026-12-28): who trades where, and from when. */

const both = () => {
  const a = structuredClone(DEFAULT_AUTOMATION);
  Object.assign(a.rows['algotest.finvasia'], { login: true, upload: true, list: 't1' });
  Object.assign(a.rows['algotest.angelone'], { login: true, upload: true, list: 'core' });
  return a;
};

describe('the AlgoTest sites', () => {
  it('Shoonya moves with the session of 29 December, not before', () => {
    assert.equal(onShoonyaSite({ day: '2026-12-28' }, {}), false);
    assert.equal(onShoonyaSite({ day: '2026-12-29' }, {}), true);
  });

  it('the variable moves the day or undoes it, and a bad value is refused', () => {
    assert.equal(shoonyaSiteFrom({ ALGOTEST_SHOONYA_SITE_FROM: ' OFF ' }), null);
    assert.equal(
      onShoonyaSite({ day: '2027-02-01' }, { ALGOTEST_SHOONYA_SITE_FROM: 'off' }),
      false,
    );
    assert.equal(shoonyaSiteFrom({ ALGOTEST_SHOONYA_SITE_FROM: '2027-01-04' }), '2027-01-04');
    assert.throws(() => shoonyaSiteFrom({ ALGOTEST_SHOONYA_SITE_FROM: 'on' }), /neither/);
  });

  it('before the move one site holds both rows', () => {
    const a = both();
    const runs = algotestSites(a, { day: '2026-12-28' }, {});
    assert.deepEqual(
      runs.map((r) => r.site.key),
      ['algotest'],
    );
    assert.equal(runs[0]?.automation, a);
  });

  it('after it each site sees only its own rows', () => {
    const a = both();
    const [main, shoonya] = algotestSites(a, { day: '2026-12-29' }, {});
    assert.ok(main && shoonya);
    assert.deepEqual(uploadBooks(main.automation, 'algotest'), ['core']);
    assert.deepEqual(uploadBooks(shoonya.automation, 'algotest'), ['t1']);
    assert.deepEqual(algotestDeployBrokers(main.automation, 't1'), []);
    assert.deepEqual(algotestDeployBrokers(shoonya.automation, 't1'), ['finvasia']);
    // Quantiply's rows and the settings passed in are untouched
    assert.deepEqual(shoonya.automation.rows['quantiply.angelone'], a.rows['quantiply.angelone']);
    assert.equal(a.rows['algotest.finvasia'].list, 't1');
  });

  it('keeps separate ledgers, and the main names as they were', () => {
    assert.equal(siteFile(MAIN_SITE, 'ledger.jsonl'), 'ledger.jsonl');
    assert.equal(siteFile(SHOONYA_SITE, 'ledger.jsonl'), 'ledger-shoonya.jsonl');
    assert.equal(siteFile(SHOONYA_SITE, 'deploy-ledger.jsonl'), 'deploy-ledger-shoonya.jsonl');
    assert.equal(siteFile(SHOONYA_SITE, 'STOP'), 'STOP-shoonya');
  });

  it('a retry that may help wins over one that cannot', () => {
    assert.equal(worstExit([0, 0]), 0);
    assert.equal(worstExit([3, 1]), 1);
    assert.equal(worstExit([0, 3]), 3);
  });
});

describe('what reads the Shoonya site', () => {
  it("the broker sheet's row may say Shoonya or Finvasia, never another broker", () => {
    assert.equal(isBrokerRow('Shoonya - SOMEONE', 'finvasia'), true);
    // no alias on the account: the bare name (2026-12-30)
    assert.equal(isBrokerRow('Shoonya', 'finvasia'), true);
    assert.equal(isBrokerRow('Shoonya Partner', 'finvasia'), false);
    assert.equal(isBrokerRow('Shoonya', 'angelone'), false);
    assert.equal(isBrokerRow('Finvasia - SOMEONE', 'finvasia'), true);
    assert.equal(isBrokerRow('Shoonya - SOMEONE', 'angelone'), false);
  });

  it('its live results are a section of their own', () => {
    assert.equal(algotestBroker('Broker.ShoonyaPartner'), 'finvasia');
    const line = { platform: 'algotest', broker: 'finvasia' } as StrategyLine;
    assert.equal(sectionOf(line), 'algotest.all');
    assert.equal(sectionOf({ ...line, site: 'shoonya' }), 'algotest.finvasia');
    const read = [{ kind: 'section', platform: 'algotest', broker: 'all', ok: true }];
    assert.deepEqual(sectionsToRead(read as SectionLine[], ['algotest.all', 'algotest.finvasia']), [
      'algotest.finvasia',
    ]);
  });

  it('a fatal on algotest.in hands over only the broker with no line', () => {
    const env = loginEnv(both());
    assert.ok(env);
    const plan = fallback(env, {
      algotest: [{ name: 'Finvasia', status: 'OK', detail: '' }],
      quantiply: null,
      quantiplyShoonya: null,
      fatal: 'page.goto: Timeout',
    });
    assert.equal(plan?.only, 'angelone');
  });
});
