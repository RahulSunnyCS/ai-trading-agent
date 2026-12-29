/**
 * BL-172: the morning switch-on's accounts as ONE Telegram message (owner, 2026-10-28). Each
 * account's run adds its report as a JSON line `{text}` to `MORNING_REPORT_FILE`
 * (`quantiply-deploy.ts`'s `deliver`); `morning-report.ts` sends this.
 */
export function combineReports(
  fileText: string | null,
  day: string,
  expected?: number,
  title?: string,
): string;
export function combineReports(
  fileText: string | null,
  day: string,
  expected: number,
  title: string,
  quietIfEmpty: true,
): string | null;
/**
 * `quietIfEmpty` (BL-173, the evening upload): no account had anything worth saying, so nothing
 * is sent (null).
 */
export function combineReports(
  fileText: string | null,
  day: string,
  expected = 0,
  title = 'Quantiply morning switch-on',
  quietIfEmpty = false,
): string | null {
  const blocks: string[] = [];
  for (const line of (fileText ?? '').split('\n')) {
    if (!line.trim()) continue;
    try {
      const { text } = JSON.parse(line) as { text?: unknown };
      if (typeof text === 'string' && text.trim()) blocks.push(text.trim());
    } catch {
      // a torn line is skipped; the account's own lines are in the job log
    }
  }
  if (!blocks.length) {
    if (quietIfEmpty) return null;
    return `⚠️ ${title} ${day}: no account reported. Open the job log (quantiply-deploy) and Quantiply before 09:17.`;
  }
  // every account's run reports, also when held or crashed; one missing was killed (a timeout)
  if (blocks.length < expected) {
    blocks.push(
      `⚠️ ${expected - blocks.length} account(s) did not report (stopped?): check Quantiply before 09:17`,
    );
  }
  const warn = blocks.some((b) => b.startsWith('⚠️'));
  const head = warn ? `⚠️ ${title} ${day}: check Quantiply` : `✅ ${title} ${day}`;
  // each account's own heading loses its icon, the message's head carries it
  const body = blocks.map((b) => b.replace(/^(✅|⚠️)\s*/u, ''));
  return [head, '', body.join('\n\n')].join('\n');
}

/** The Mac's morning login outcome (`<state>/broker-login/<day>.json`), as `local-login.ts` writes it. */
export interface LoginStatus {
  ok: boolean;
  nothing?: boolean;
  github?: string;
  result?: {
    algotest: { name: string; status: string }[] | null;
    quantiply: { name: string; status: string } | null;
    quantiplyShoonya: { name: string; status: string } | null;
  } | null;
  /** Kite's unattended login on every trading day (`KITE_AUTO_LOGIN=on`) */
  kite?: { name: string; status: string };
}

/**
 * BL-173: the morning message's first line, the morning login (whose own report is sent only on a
 * failure). Null when the Mac did not run it today, or there was nothing to log in.
 */
export function loginLine(status: LoginStatus | null): string | null {
  if (!status) return null;
  const kite = status.kite && status.kite.status !== 'SKIPPED' ? [status.kite] : [];
  // GitHub's run answers only when nothing failed: with two parts, one can be GitHub's and the other failed
  if (status.nothing || (status.ok && status.github)) {
    // no broker login of the Mac's to report: Kite's own, when it ran, is the line
    const kiteOk = kite.every((x) => x.status !== 'FAIL');
    if (!kiteOk) return '⚠️ Login failed: Kite';
    if (status.github) return `✅ Logged in by GitHub's backup${kite.length ? ' · Kite' : ''}`;
    return kite.length ? '✅ Logged in: Kite' : null;
  }
  const r = status.result;
  const lines = [
    ...(r
      ? [
          ...(r.algotest ?? []).map((x) => ({ ...x, name: `AlgoTest · ${x.name}` })),
          r.quantiply,
          r.quantiplyShoonya,
        ]
      : []),
    ...kite,
  ].filter((x): x is { name: string; status: string } => !!x);
  const failed = lines.filter((x) => x.status === 'FAIL').map((x) => x.name);
  if (!status.ok || failed.length) {
    return `⚠️ Login failed: ${failed.join(', ') || 'see the login report'}`;
  }
  return `✅ Logged in: ${lines.map((x) => x.name).join(' · ') || 'nothing asked'}`;
}

/**
 * BL-234 Phase 4 (the `morning-open` chain's last step): the switch-on step wrote no report file
 * because it did not run (the stop button or a pause held it, or it was too
 * late). The message still goes, with the login line and why there is no switch-on to report.
 */
export function switchOnNotRun(day: string, login: string | null): string {
  return [
    `⚠️ Quantiply morning switch-on ${day}: not run (the stop hold or a pause held it, or it was too late): check Quantiply before 09:17; the 09:19 top-up chain enables what is left`,
    ...(login ? ['', login] : []),
  ].join('\n');
}
