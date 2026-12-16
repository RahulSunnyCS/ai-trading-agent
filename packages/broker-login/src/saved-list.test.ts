import assert from 'node:assert/strict';
import test from 'node:test';
import { changedSinceUpload, savedListProblem } from './saved-list.js';

const DAY = '2026-12-16';
const DOC = { t1: { day: DAY, core: ['N_dir_1117', 'S_wide_0932'], buy: ['N_buy_0947'] } };
const entry = (variant: string, addon = false) => ({
  variant,
  name: variant,
  addon,
  file: `${variant}.algtst`,
});
const core = [entry('N_dir_1117'), entry('S_wide_0932')];

test('the saved list passes, with or without its add-on, and as split copies', () => {
  assert.equal(savedListProblem(DOC, 't1', DAY, core), null);
  assert.equal(savedListProblem(DOC, 't1', DAY, [...core, entry('N_buy_0947', true)]), null);
  assert.equal(savedListProblem(DOC, 't1', DAY, [...core, entry('N_dir_1117')]), null);
});

test('another list is refused and named', () => {
  const problem = savedListProblem(DOC, 't1', DAY, [entry('N_dir_1117'), entry('N_p150_1047')]);
  assert.match(problem ?? '', /missing S_wide_0932; not in the message N_p150_1047/);
  assert.match(
    savedListProblem(DOC, 't1', DAY, [...core, entry('N_buy_0917', true)]) ?? '',
    /not in the message N_buy_0917/,
  );
});

test('no saved list for the session or book is refused', () => {
  for (const [doc, book, day] of [
    [null, 't1', DAY],
    [DOC, 'core', DAY],
    [DOC, 't1', '2026-12-17'],
  ] as const) {
    assert.match(savedListProblem(doc, book, day, core) ?? '', /cannot be checked/);
  }
});

test('a copy AlgoTest holds with other content is named; one never uploaded is not', () => {
  const uploaded = new Map([
    ['T1 · a', 'x'],
    ['T1 · b', 'mismatch:y'],
  ]);
  const picks = [
    { name: 'T1 · a', sha: 'x' },
    { name: 'T1 · b', sha: 'y' },
    { name: 'T1 · c', sha: 'z' },
  ];
  assert.deepEqual(changedSinceUpload(uploaded, picks), ['T1 · b']);
});
