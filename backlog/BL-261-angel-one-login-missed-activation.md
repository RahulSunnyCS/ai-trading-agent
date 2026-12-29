# BL-261 — AlgoTest: an Angel One login that does not stick leaves its list unactivated

| | |
|---|---|
| **Priority** | P2 — owner, 2026-12-17: leave for now |
| **Status** | Idea |
| **Type** | bug |
| **Area** | broker-login |
| **Created** | 2026-12-17 |
| **Depends on** | none |
| **TODO.md row** | — (filled in when started) |

## Context

On Thu 17 Dec 2026 the Core list was not activated on AlgoTest · Angel One by the morning jobs:

- `broker-login` (run 1756, catch-up, 08:59 IST): Finvasia logged in; Angel One was "submitted but row still shows
  logged_out (on /broker) - NOT retried". The log heading says "attempt 1/2".
- `algotest-activate` (run 1763): the 09:02 attempt stopped on `ENOSPC` (BL-262). The 09:12 manual attempt deployed
  the three T1 picks on Finvasia, then exited 1 with "Core · S_ditm1_1102: Angel One not LOGGED IN on the broker
  sheet". The log shows no Core pick deployed.

Not checked: AlgoTest itself, or whether the owner activated Core by hand later. The cause of the login not
sticking is unknown.

## Goal

An Angel One login that does not stick is retried or clearly reported before the first entry, and a list left unactivated on an account cannot go unnoticed.

## Out of scope

Changing which list each account trades (Settings › Automation).

## Plan

No phases yet. First step: find why the row stayed logged out, and whether the missing second attempt is deliberate.

## Risks

Real-money path: a retry must not submit a login twice or deploy a pick twice.

## Open questions

- Should activation wait and try again when one broker is logged out, and until what time?

## Log

- 2026-12-17 — created from the dashboard review session; the owner set P2 and asked to leave the issue for now. Nothing investigated beyond the logs, nothing changed.
