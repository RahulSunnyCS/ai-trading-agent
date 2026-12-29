import { afterEach, beforeEach, describe, expect, it } from 'bun:test';
import { existsSync, mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { alertDeadlines, deadlineAt, missedDeadlines } from '../deadlines.js';
import { History } from '../history.js';
import { type ChainStep, JOBS, type Job } from '../jobs.js';
import { decide, startLoop } from '../loop.js';
import { type RunContext, runJob } from '../runner.js';
import { istAt } from '../schedule.js';

const DAY = '2026-12-16'; // a Wednesday
const at = (hhmm: string, day = DAY) => istAt(day, hhmm);
const longAgo = new Date('2026-01-01T00:00:00Z');

let dir: string;
let history: History;
beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), 'deadlines-'));
  history = new History(':memory:');
});
afterEach(() => history.close());

const step = (id: string, extra: Partial<ChainStep> = {}, body = 'true'): ChainStep => ({
  id,
  argv: ['/bin/sh', '-c', `echo ${id} >> ${join(dir, 'ran')}; ${body}`],
  fixHint: `fix ${id}`,
  ...extra,
});
const ran = () =>
  existsSync(join(dir, 'ran')) ? readFileSync(join(dir, 'ran'), 'utf8').trim().split('\n') : [];

const evening = (chain: ChainStep[], extra: Partial<Job> = {}): Job => ({
  id: 'evening',
  description: 'the evening',
  schedule: { at: '15:45', on: () => true, label: '' },
  steps: [],
  chain,
  cwd: '.',
  timeoutMinutes: 1,
  retries: 0,
  retryDelayMinutes: 0,
  catchUpHours: 7.25,
  restartIfInterruptedUntil: '23:00',
  fixHint: 'fix it',
  deadlines: [{ by: '17:30', steps: ['upload'] }, { by: '21:00' }],
  ...extra,
});
const three = () => evening([step('collect'), step('upload'), step('last')]);

const ctx = (now: Date, extra: Partial<RunContext> = {}): RunContext => ({
  repoRoot: dir,
  env: { PATH: '/usr/bin:/bin', SCHEDULER_STATE_DIR: dir },
  logDir: join(dir, 'logs'),
  history,
  now: () => now,
  busyPollMs: 5,
  sleep: async () => undefined,
  ...extra,
});

/** A run left open at `collect`, as a collection that hangs leaves it. */
const hanging = () => {
  const run = history.start('evening', 'schedule', at('15:45'), '', at('15:45'));
  history.startStep(run, 'collect', at('15:46'));
  return run;
};

describe('deadlineAt', () => {
  it('is the first such time after the slot, the next day for a job that starts at night', () => {
    expect(deadlineAt(at('15:45'), '17:30')).toEqual(at('17:30'));
    expect(deadlineAt(at('23:31'), '05:30')).toEqual(at('05:30', '2026-12-17'));
  });
});

describe('missedDeadlines', () => {
  it('reports a collection that hangs, once per deadline, naming only what that deadline is for', () => {
    hanging();
    expect(missedDeadlines(three(), at('17:29'), history, longAgo)).toEqual([]);
    expect(missedDeadlines(three(), at('17:30'), history, longAgo)).toEqual([
      { by: '17:30', open: ['upload: not started'] },
    ]);
    expect(missedDeadlines(three(), at('17:31'), history, longAgo)).toEqual([]); // once
    const last = missedDeadlines(three(), at('21:00'), history, longAgo);
    expect(last).toHaveLength(1);
    expect(last[0]?.open[0]).toContain('collect: started');
    expect(last[0]?.open).toHaveLength(3);
    expect(missedDeadlines(three(), at('22:00'), history, longAgo)).toEqual([]);
  });

  it('says nothing when the named steps are done, even if a later one still runs', () => {
    const run = hanging();
    for (const id of ['collect', 'upload']) history.recordStep(run, id, 'ok', at('16:30'));
    history.startStep(run, 'last', at('16:31'));
    expect(missedDeadlines(three(), at('17:40'), history, longAgo)).toEqual([]);
  });

  it('counts a held step as done: the owner stopped it', () => {
    const run = hanging();
    history.recordStep(run, 'upload', 'held', at('16:30'));
    expect(missedDeadlines(three(), at('17:40'), history, longAgo)).toEqual([]);
  });

  it('counts a hand Resume, but not an Apply now of one step as the whole chain', async () => {
    const job = three();
    const run = hanging();
    history.finish(run, 1, 1, at('16:00'), 'collect: exit 1');
    await runJob(job, ctx(at('17:00')), 'manual', null, { only: ['upload'] });
    expect(missedDeadlines(job, at('17:30'), history, longAgo)).toEqual([]);
    const open = missedDeadlines(job, at('21:00'), history, longAgo)[0]?.open ?? [];
    expect(open.map((o) => o.split(':')[0])).toEqual(['collect', 'last']);
  });

  it('leaves alone a slot that passed, one reported missed, one long gone, one before the job', async () => {
    const job = three();
    const slot = at('15:45');
    expect(missedDeadlines(job, at('17:40'), history, at('16:00'))).toEqual([]); // not yet existing
    history.recordMissed('evening', slot, at('17:35'), 'missed');
    expect(missedDeadlines(job, at('17:40'), history, longAgo)).toEqual([]);
    const weekly = { ...job, id: 'w', schedule: { ...job.schedule, on: (d: string) => d === DAY } };
    expect(missedDeadlines(weekly, at('22:00', '2026-12-18'), history, longAgo)).toEqual([]);
    const ok = { ...job, id: 'ok' };
    await runJob(ok, ctx(at('15:45')), 'schedule', slot);
    expect(missedDeadlines(ok, at('21:30'), history, longAgo)).toEqual([]);
  });

  it('works for a job that is not a chain', () => {
    const job = { ...three(), chain: undefined, deadlines: [{ by: '17:30' }] } as unknown as Job;
    const run = history.start('evening', 'schedule', at('15:45'), '', at('15:45'));
    history.finish(run, 1, 1, at('15:50'), 'exit 1');
    expect(missedDeadlines(job, at('17:30'), history, longAgo)[0]?.open[0]).toContain('failed');
  });
});

describe('the loop and its deadlines', () => {
  it('sends one message for several deadlines found passed at once, with the deadline type', async () => {
    history.firstStart(longAgo); // the scheduler has been running for months
    hanging();
    const sent: Array<[string, string | undefined]> = [];
    const stop = startLoop({
      ctx: ctx(at('21:30')),
      jobs: [three()],
      alerts: async (text, type) => {
        sent.push([text, type]);
      },
      pidAlive: () => true,
    });
    stop();
    expect(sent).toHaveLength(1);
    expect(sent[0]?.[0]).toContain('⚠️ evening: not finished by 17:30, 21:00');
    expect(sent[0]?.[0].match(/upload: not started/g)).toHaveLength(1);
    expect(sent[0]?.[1]).toBe('scheduler.deadline');
  });

  it('sends nothing when there is nothing to say', async () => {
    const sent: string[] = [];
    await alertDeadlines(async (t) => void sent.push(t), three(), [], at('21:00'));
    expect(sent).toEqual([]);
  });

  it('the evening has its three, each naming steps the chain has', () => {
    const job = JOBS.find((j) => j.id === 'evening');
    expect(job?.deadlines?.map((d) => d.by)).toEqual(['17:30', '18:00', '21:00']);
    const ids = job?.chain?.map((s) => s.id) ?? [];
    for (const d of job?.deadlines ?? []) for (const s of d.steps ?? []) expect(ids).toContain(s);
  });
});

describe('the evening after a restart (2026-12-16: it refused, and needed a run by hand)', () => {
  const cutOff = (stepId: string) => {
    const run = history.start('evening', 'schedule', at('15:45'), '', at('15:45'));
    history.startStep(run, stepId, at('15:46'));
    history.reapDead(
      at('18:11'),
      () => false,
      () => false,
    );
  };

  it('collects again when the collection was cut off, and goes on', async () => {
    const job = evening([step('collect', { repeatAfterCut: true }), step('upload')]);
    cutOff('collect');
    expect(decide(job, at('18:11'), history, longAgo).kind).toBe('run');
    const result = await runJob(job, ctx(at('18:11')), 'catch-up', at('15:45'));
    expect(result.ok).toBe(true);
    expect(ran()).toEqual(['collect', 'upload']);
  });

  it('still refuses when an upload was cut off', async () => {
    const job = evening([step('collect', { repeatAfterCut: true }), step('upload')]);
    cutOff('upload');
    const result = await runJob(job, ctx(at('18:11')), 'catch-up', at('15:45'));
    expect(result.exitCode).toBe(4);
    expect(ran()).toEqual([]);
  });

  it('no step that uploads, sets up, enables or sends the result is marked safe to repeat', () => {
    const marked = JOBS.flatMap((j) => (j.chain ?? []).filter((s) => s.repeatAfterCut)).map(
      (s) => s.id,
    );
    expect(marked).toEqual([
      'angel-check',
      'collect',
      'contract-notes-capital',
      'rotation-update',
      'derived-rebuild',
      't1-update',
      't1-retry',
      'algotest-export',
      'quantiply-export',
      't1-catch-up',
    ]);
  });
});

describe('a step that must run even when the chain has ended', () => {
  it('runs after the failure; the steps after it stay skipped', async () => {
    const job = evening([
      step('collect', {}, 'exit 1'),
      step('capital', { evenIfEnded: true, onFail: 'continue' }),
      step('update'),
    ]);
    const result = await runJob(job, ctx(at('20:30')), 'schedule', at('15:45'));
    expect(ran()).toEqual(['collect', 'capital']);
    expect(result.steps?.map((s) => s.status)).toEqual(['failed', 'ok', 'skipped']);
  });
});

describe('a chain still going after midnight', () => {
  it('does not wait for a notBefore of the day it serves, and drops what is too late for it', async () => {
    const waits: number[] = [];
    const job = evening([
      step('capital', { notBefore: '15:50', notAfter: '23:55' }),
      step('result', { notBefore: '16:00' }),
    ]);
    const result = await runJob(
      job,
      ctx(at('00:30', '2026-12-17'), { sleep: async (ms) => void waits.push(ms) }),
      'schedule',
      at('15:45'),
    );
    expect(waits).toEqual([]);
    expect(result.steps?.map((s) => s.status)).toEqual(['late', 'ok']);
  });
});

describe('the catalog and the evening', () => {
  const other = {
    ...evening([]),
    id: 'backup',
    chain: undefined,
    group: 'catalog',
  } as unknown as Job;

  it('keeps waiting past the chain’s own timeout when the step says so', async () => {
    // a live process of another scheduler command holds the catalog
    const holder = history.start('backup', 'manual', null, '', at('15:38'));
    let ms = at('15:45').getTime();
    let polls = 0;
    const now = () => {
      ms += 60_000; // every look at the clock is a minute later
      if (++polls === 60) history.finish(holder, 0, 1, new Date(ms));
      return new Date(ms);
    };
    const job = (extra: Partial<ChainStep>) =>
      evening([step('collect', { group: 'catalog', ...extra })]);
    const c = { ...ctx(at('15:45')), now, jobs: [other] };
    const short = await runJob(job({}), c, 'manual');
    expect(short.error).toContain("group 'catalog' still busy with backup");
    const long = await runJob(job({ groupWaitMinutes: 300 }), c, 'manual');
    expect(long.ok).toBe(true);
  });

  it('is not let go while a short step that keeps it runs', async () => {
    const seen = join(dir, 'go');
    const job = evening([
      step('collect', { group: 'catalog' }),
      step('capital', { keepsGroups: true }, `while [ ! -e ${seen} ]; do sleep 0.02; done`),
      step('update', { group: 'catalog' }),
    ]);
    const running = runJob(job, ctx(at('16:00'), { jobs: [job, other] }), 'manual');
    while (!ran().includes('capital')) await new Promise((r) => setTimeout(r, 10));
    expect(history.groupHolders('catalog', [], 0)).toHaveLength(1);
    await Bun.write(seen, '');
    expect((await running).ok).toBe(true);
  });

  it('every data step of the evening waits hours, not the chain’s 20 minutes', () => {
    const chain = JOBS.find((j) => j.id === 'evening')?.chain ?? [];
    for (const id of ['collect', 'rotation-update', 'derived-rebuild', 't1-update'])
      expect(chain.find((s) => s.id === id)?.groupWaitMinutes, id).toBe(300);
    // the one before the uploads still gives up soon
    expect(chain.find((s) => s.id === 't1-retry')?.groupWaitMinutes).toBeUndefined();
  });

  it('a backup caught up on a trading day starts only where it ends before the evening (2026-12-07)', () => {
    const backup = JOBS.find((j) => j.id === 'backup') as Job;
    const kind = (hhmm: string, day: string) =>
      decide(backup, at(hhmm, day), history, longAgo).kind;
    expect(kind('15:38', '2026-12-07')).toBe('idle'); // it held the evening up for two hours
    expect(kind('08:59', '2026-12-08')).toBe('idle');
    expect(kind('09:30', '2026-12-08')).toBe('run');
    expect(kind('00:10', '2026-12-09')).toBe('idle');
    expect(kind('17:00', '2026-12-12')).toBe('run'); // a Saturday
    expect(kind('10:01', '2026-12-06')).toBe('run'); // its own slot
    expect(kind('12:00', '2026-12-13')).toBe('missed'); // a week on: reported, never silent
    const attempts = backup.timeoutMinutes * (backup.retries + 1) + backup.retryDelayMinutes;
    const [, to] = backup.catchUpBetween?.('2026-12-08') ?? [];
    expect(at(to ?? '', '2026-12-08').getTime() + attempts * 60_000).toBeLessThanOrEqual(
      at('15:45', '2026-12-08').getTime(),
    );
  });

  it('a caught-up backup that waits for the catalog past its hours does not start', async () => {
    const holder = history.start('other', 'manual', null, '', at('10:00'));
    let ms = at('10:25').getTime();
    const now = () => {
      ms += 60_000;
      return new Date(ms);
    };
    const job = {
      ...evening([]),
      id: 'backup',
      chain: undefined,
      group: 'catalog',
      steps: [['/bin/sh', '-c', `echo backup >> ${join(dir, 'ran')}`]],
      timeoutMinutes: 120,
      catchUpBetween: () => ['09:30', '10:30'] as const,
    } as unknown as Job;
    const jobs = [job, { ...job, id: 'other' }];
    const result = await runJob(job, { ...ctx(at('10:25')), now, jobs }, 'catch-up', at('10:00'));
    expect(result.ok).toBe(false);
    expect(result.error).toContain('still busy with other');
    expect(ms).toBeLessThan(at('10:45').getTime()); // not the two hours of its timeout
    expect(ran()).toEqual([]);
    // free again, but only after its hours
    history.finish(holder, 0, 1, new Date(ms));
    const late = await runJob(job, { ...ctx(at('11:00')), jobs }, 'catch-up', at('10:00'));
    expect(late.error).toContain('too late to start today');
    expect(ran()).toEqual([]);
    // by hand it runs at any time
    expect((await runJob(job, { ...ctx(at('11:00')), jobs }, 'manual')).ok).toBe(true);
  });
});
