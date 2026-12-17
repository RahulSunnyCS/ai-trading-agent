import type { AlertSink } from './alerts.js';
import { type History, INTERRUPTED, MISSED, type RunRow, type StepRow } from './history.js';
import type { Deadline, Job } from './jobs.js';
import { addDays, formatIst, istAt, istDay, previousDue } from './schedule.js';

/**
 * BL-234: must-finish-by times. A chain's failure alert goes out only when the chain ends, so a
 * collection that hangs, waits or retries all evening said nothing. Every tick, a job whose deadline
 * has passed without the work being done is reported, once per deadline. Reporting is all it does.
 */

/** Not reported when found later than this (a laptop off for days, a newly added deadline). */
const TOO_OLD_MS = 24 * 3_600_000;

export interface MissedDeadline {
  by: string;
  /** What is not done, one line each. */
  open: string[];
}

/** The first `by` after the slot: the same day, or the next for a job that starts late at night. */
export function deadlineAt(slot: Date, by: string): Date {
  const day = istDay(slot);
  const same = istAt(day, by);
  return same.getTime() > slot.getTime() ? same : istAt(addDays(day, 1), by);
}

/** A step that ran and passed, or that will not run by the owner's choice or because it is late. */
const DONE: ReadonlySet<string> = new Set(['ok', 'carried', 'held', 'late']);

const clock = (iso: string | null) => (iso ? formatIst(new Date(iso)) : '?');

function describeStep(id: string, row: StepRow | undefined): string {
  if (!row) return `${id}: not started`;
  if (row.status === 'running') return `${id}: started ${clock(row.started_at)}, not finished`;
  if (row.status === 'unknown') return `${id}: cut off ${clock(row.ended_at)}`;
  return `${id}: ${row.status}${row.error ? ` (${row.error})` : ''}`;
}

function describeRun(run: RunRow | undefined): string {
  if (!run) return 'not started';
  if (run.ended_at === null) return `started ${clock(run.started_at)}, not finished`;
  if (run.exit_code === INTERRUPTED) return `cut off ${clock(run.ended_at)}`;
  return `failed ${clock(run.ended_at)} (${run.error ?? `exit ${run.exit_code}`})`;
}

/** What `deadline` still waits for, or an empty list when it is met. */
function openWork(job: Job, deadline: Deadline, runs: RunRow[], history: History): string[] {
  // a scheduled run that passed did everything; a hand run may have picked only some steps
  if (runs.some((r) => r.exit_code === 0 && (r.scheduled_for !== null || !job.chain))) return [];
  if (!job.chain) return [describeRun(runs.at(-1))];
  const latest = new Map<string, StepRow>();
  for (const run of runs) for (const row of history.steps(run.id)) latest.set(row.step, row);
  return (deadline.steps ?? job.chain.map((step) => step.id))
    .filter((id) => !DONE.has(latest.get(id)?.status ?? ''))
    .map((id) => describeStep(id, latest.get(id)));
}

/** The deadlines of the job's latest slot that have passed undone and were not reported yet. */
export function missedDeadlines(
  job: Job,
  now: Date,
  history: History,
  since: Date,
): MissedDeadline[] {
  if (!job.deadlines?.length) return [];
  const slot = previousDue(job.schedule, now);
  if (!slot || slot.getTime() < since.getTime()) return [];
  const passed = job.deadlines.filter((d) => {
    const late = now.getTime() - deadlineAt(slot, d.by).getTime();
    return late >= 0 && late <= TOO_OLD_MS;
  });
  if (passed.length === 0) return [];
  const runs = history.runsForSlot(job.id, slot);
  // a slot that was never run has its own "missed" message
  if (runs.at(-1)?.exit_code === MISSED) return [];
  const out: MissedDeadline[] = [];
  for (const deadline of passed) {
    const open = openWork(job, deadline, runs, history);
    if (open.length === 0) continue;
    if (history.once(`deadline:${job.id}:${slot.toISOString()}:${deadline.by}`, now))
      out.push({ by: deadline.by, open });
  }
  return out;
}

/** One message per job, also when several of its deadlines are found passed at once (a wake-up). */
export async function alertDeadlines(
  sink: AlertSink,
  job: Job,
  missed: MissedDeadline[],
  now: Date,
): Promise<void> {
  if (missed.length === 0) return;
  const open = [...new Set(missed.flatMap((m) => m.open))];
  await sink(
    [
      `⚠️ ${job.id}: not finished by ${missed.map((m) => m.by).join(', ')}`,
      `Scheduler, ${formatIst(now)} IST`,
      '',
      ...open.map((line) => `• ${line}`),
      '',
      'Nothing was stopped. If it is still running it goes on by itself, and a failure is reported when it ends.',
      job.chain
        ? `If it is not running: bun run --filter @ata/scheduler jobs run ${job.id} --resume`
        : `If it is not running: ${job.fixHint}`,
    ].join('\n'),
    'scheduler.deadline',
  );
}
