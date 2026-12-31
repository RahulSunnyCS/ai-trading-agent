import { type AlertSink, alertMissedAll, alertResult } from './alerts.js';
import { alertDeadlines, missedDeadlines } from './deadlines.js';
import { type History, INTERRUPTED } from './history.js';
import type { Job } from './jobs.js';
import { type RunContext, runJob } from './runner.js';
import { formatIst, istAt, istDay, previousDue } from './schedule.js';

/** A slot started within this long of its time counts as on time, not a catch-up. */
const ON_TIME_MS = 5 * 60_000;

export type Decision =
  | { kind: 'idle' }
  | { kind: 'run'; slot: Date; trigger: 'schedule' | 'catch-up' }
  | { kind: 'missed'; slot: Date; lateByMs: number };

/**
 * What to do about a job right now. Driven entirely by the run history, so a
 * laptop that slept through a slot simply finds it unserved on the next tick —
 * no separate wake detection is needed. Slots before `since` (when the scheduler first
 * saw this job, `History.jobFirstSeen`) are neither run nor reported.
 */
export function decide(job: Job, now: Date, history: History, since: Date): Decision {
  const slot = previousDue(job.schedule, now);
  if (!slot || slot.getTime() < since.getTime()) return { kind: 'idle' };
  const served = history.forSlot(job.id, slot);
  if (served) {
    // BL-143: a job that runs all session (the trade monitor) and was cut off by a scheduler
    // or laptop restart (the run row reaped as interrupted) starts again while its day lasts.
    if (
      job.restartIfInterruptedUntil &&
      served.ended_at !== null &&
      served.exit_code === INTERRUPTED &&
      now.getTime() < istAt(istDay(slot), job.restartIfInterruptedUntil).getTime()
    ) {
      return { kind: 'run', slot, trigger: 'catch-up' };
    }
    return { kind: 'idle' };
  }
  const late = now.getTime() - slot.getTime();
  if (late <= ON_TIME_MS) return { kind: 'run', slot, trigger: 'schedule' };
  if (late <= job.catchUpHours * 3_600_000) {
    const [from, to] = job.catchUpBetween?.(istDay(now)) ?? [];
    const outside =
      from !== undefined &&
      to !== undefined &&
      (now < istAt(istDay(now), from) || now > istAt(istDay(now), to));
    return outside ? { kind: 'idle' } : { kind: 'run', slot, trigger: 'catch-up' };
  }
  return { kind: 'missed', slot, lateByMs: late };
}

/**
 * Today's slots that have already passed with no run recorded. Slots before the
 * scheduler's first start are never run (they belonged to whatever scheduled the job
 * before), so this is what a fresh install tells the owner to run by hand.
 */
export function skippedToday(
  jobs: Job[],
  now: Date,
  history: History,
): Array<{ job: Job; slot: Date }> {
  const today = istDay(now);
  const out: Array<{ job: Job; slot: Date }> = [];
  for (const job of jobs) {
    if (job.builtin) continue; // the morning summary needs no catch-up
    const slot = previousDue(job.schedule, now);
    if (slot && istDay(slot) === today && !history.forSlot(job.id, slot)) out.push({ job, slot });
  }
  return out;
}

export interface LoopOptions {
  ctx: RunContext;
  jobs: Job[];
  alerts: AlertSink;
  tickMs?: number;
  /** Whether a run row's pid still lives; tests pass a fake. */
  pidAlive?: (pid: number, since?: Date) => boolean;
  /** Whether a run row's step process group still lives; tests pass a fake. */
  pgidAlive?: (pgid: number, since?: Date) => boolean;
  /** Called after every tick; `serve` writes the watchdog's heartbeat. */
  onTick?: () => void;
}

/**
 * The long-running scheduler: every tick, decide for each job; start what is
 * due (without waiting for it), report what was missed. A job already in
 * flight in this process is never started twice.
 */
export function startLoop({
  ctx,
  jobs,
  alerts,
  tickMs = 30_000,
  pidAlive,
  pgidAlive,
  onTick,
}: LoopOptions): () => void {
  const now = ctx.now ?? (() => new Date());
  // Rows the previous scheduler left open (it was stopped, crashed, or the laptop restarted) are
  // closed as interrupted before the first tick: an ungrouped job never reaps them itself, and
  // `restartIfInterruptedUntil` (the trade monitor) needs that row to start again.
  const reaped = ctx.history.reapDead(now(), pidAlive, pgidAlive);
  if (reaped) console.log(`${formatIst(now())} closed ${reaped} run(s) left open by a stop`);
  ctx.history.firstStart(now());
  // Per job, not the scheduler's first start: a job added since then has no slots to miss
  // from before it was added.
  const watched = jobs.map((job) => ({
    job,
    since: ctx.history.jobFirstSeen(job.id, now(), job.catchUpHours),
  }));
  const inFlight = new Set<string>();

  const tick = () => {
    // Every tick too: a step left running as an orphan by a stopped scheduler keeps its row open
    // until its process group ends; then it is closed as interrupted here, so the trade monitor's
    // `restartIfInterruptedUntil` still fires. An orphan's exit code cannot be read (it is not
    // this process's child), so a normal exit is also recorded as interrupted.
    try {
      ctx.history.reapDead(now(), pidAlive, pgidAlive);
    } catch (error) {
      console.error(`reap: ${String(error)}`);
    }
    const missed: Array<{ job: Job; slot: Date }> = [];
    for (const { job, since } of watched) {
      if (inFlight.has(job.id)) continue;
      try {
        handle(job, since, missed);
      } catch (error) {
        // A bookkeeping failure (say a locked database) must not take the whole scheduler down.
        console.error(`${job.id}: tick failed: ${String(error)}`);
      }
    }
    // BL-173: one message for every slot this pass found missed
    void alertMissedAll(alerts, missed);
    // BL-234: what should be done by now and is not; after the jobs above have started, so a
    // catch-up that has just begun is reported as running
    for (const { job, since } of watched) {
      try {
        void alertDeadlines(alerts, job, missedDeadlines(job, now(), ctx.history, since), now());
      } catch (error) {
        console.error(`${job.id}: deadline check failed: ${String(error)}`);
      }
    }
    try {
      onTick?.();
    } catch (error) {
      console.error(`heartbeat: ${String(error)}`);
    }
  };

  const handle = (job: Job, since: Date, missed: Array<{ job: Job; slot: Date }>) => {
    const decision = decide(job, now(), ctx.history, since);
    if (decision.kind === 'missed') {
      const reason = `missed: the scheduler was not running at ${formatIst(decision.slot)} IST`;
      ctx.history.recordMissed(job.id, decision.slot, now(), reason);
      missed.push({ job, slot: decision.slot });
    } else if (decision.kind === 'run') {
      inFlight.add(job.id);
      console.log(`${formatIst(now())} start ${job.id} (${decision.trigger})`);
      runJob(job, ctx, decision.trigger, decision.slot)
        .then(async (result) => {
          console.log(`${formatIst(now())} ${job.id}: ${result.ok ? 'ok' : result.error}`);
          await alertResult(alerts, job, result, ctx.history);
        })
        .catch((error: unknown) => console.error(`${job.id}: ${String(error)}`))
        .finally(() => inFlight.delete(job.id));
    }
  };

  tick();
  const timer = setInterval(tick, tickMs);
  return () => clearInterval(timer);
}
