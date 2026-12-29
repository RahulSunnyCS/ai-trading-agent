# BL-262 — External SSD nearly full: jobs fail with "no space left on device"

| | |
|---|---|
| **Priority** | P2 — owner, 2026-12-17: leave for now |
| **Status** | Idea |
| **Type** | chore |
| **Area** | infra |
| **Created** | 2026-12-17 |
| **Depends on** | none |
| **TODO.md row** | — (filled in when started) |

## Context

On 2026-12-17 at 14:19 IST the external SSD had 2.4 GB free of 931 GB. `TradingData` (`TRADING_DATA_ROOT`) is a disk
image with the same 2.4 GB free. The same morning:

- `algotest-activate` (run 1763, 09:02 attempt) could not open `/Volumes/TradingData/locks/login-algotest.lock`
  (`ENOSPC`); a manual attempt at 09:12 got past it.
- `angel-login-check` reported `[Errno 28] No space left on device`.

The monthly `backup` job, which copies to the external SSD, also failed on 2026-12-07 ("tdata backup exited 1");
whether space was the cause is not checked. What fills the SSD is not known.

## Goal

The SSD has enough room for daily collection and the monthly backup, and low space is reported before a job fails.

## Out of scope

Moving the research database off the SSD or to a server (BL-249 covers the T1 cloud server).

## Plan

No phases yet. First step: a read-only listing of what uses the space; the owner decides what goes.

## Risks

Until this is done, any job that writes to the SSD can fail, the 15:45 evening run and the morning activation included. Nothing is deleted without the owner confirming it.

## Open questions

- What else is on the SSD, and can it move?
- At how many GB free should the warning fire?

## Log

- 2026-12-17 — created from the dashboard review session; the owner set P2 and asked to leave the issue for now. Nothing investigated beyond the logs, nothing changed.
