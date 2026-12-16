# BL-258 — Friday straddle spike: sell the base Widesl after the rolling straddle rises and holds above its low

| | |
|---|---|
| **Priority** | P2 — a Friday-only entry idea from the owner, a variant of BL-091's held spike that BL-091 never split by weekday |
| **Status** | Done — killed: confirmation p 0.112 on 8 NIFTY 2022–24 events (direction repeated: +₹940 vs placebo) |
| **Type** | research |
| **Area** | options |
| **Created** | 2026-11-12 |
| **Depends on** | BL-091 (the held-spike idea, its rolling straddle `research/common/straddle_series.py`), BL-220 / BL-221 (Fridays far from expiry) |
| **TODO.md row** | 3.10.70 |

## Context

The owner, 2026-11-12, after BL-220 / BL-221 showed that Fridays far from expiry earn about nothing: "what if
on a Friday (non-expiry), when a rolling straddle becomes 40 points up from its lowest point, we take a
Widesl". BL-091 tested selling into a held straddle spike (25 points NIFTY / 90 SENSEX, held 5 minutes) on
all days: no arm passed, and in 2025 every Widesl arm did worse after a spike than on non-spike days
(NIFTY −₹166 to −₹1,259 per spike; its comparator was not causal). BL-123's late-day version was
inconclusive. Neither split by weekday. This item tests the owner's Friday version once, with a causal
comparator.

## Goal

A yes / no on whether, on Fridays that are not an expiry day, selling the base Widesl the minute after the
rolling ATM straddle has held 40 points (SENSEX 120) above its day's low beats selling the same Widesl at
the same minute on Fridays without that rise.

## Out of scope

- Other weekdays, other thresholds, other Widesl settings, re-entries, Dir.
- Any change to what trades. A pass ends in a proposal to the owner.

## Plan

### Phase 0 — Pre-register (owner's answers 2026-11-12; committed before any run)
- **Hypothesis:** on a Friday far from expiry, a premium spike that holds is followed by decay, so a
  Widesl sold after it does better than one sold at the same minute on a quiet Friday.
- **Days:** Fridays that are not their index's expiry day (the nearest expiry in the day's option file is
  not that day) and that `data_quality` does not exclude. Learning: **2025-01-10 → 2026-11-12, NIFTY and
  SENSEX**. Confirmation (once): **NIFTY 2022-01-03 → 2024-10-08** (Thursday expiry; no SENSEX in the lake).
- **Trigger (per index, per Friday):** the rolling ATM straddle (`straddle_series.rolling_straddle`: ATM
  from each minute's index close, nearest expiry, each leg's last real trade at most 5 minutes old) and its
  running low since the first priced minute. Minute m qualifies when the straddle is at least **40 points
  (NIFTY) / 120 points (SENSEX)** above the running low at m; the trigger is the first m whose 5 minutes
  m−4 … m all qualify (an unpriced minute does not qualify). One entry a day, at **m + 1**, any time of day;
  no entry later than 15:00 (the Widesl exits at 15:28).
- **Trade:** the live base Widesl of that index, one lot, its entry time set to the entry minute:
  `strategies/rotation/N_wide_0917.yaml` (OTM1 strangle, SL 115 % trailed 15 / 10, ₹2,500 overall stop,
  exit 15:28) and `S_wide_0917.yaml` (OTM2, SL 114 / 115 %, the same trail, stop and exit); the legwise
  engine with `SIZING_DATE`, **0.5 % slippage**, brokerage ₹20 × 1.18 × 2 per trade. Days before 2024-10 use
  BL-214's reference fallback for lot sizes (the sizing date's lot; nothing else changes).
- **Comparator (causal placebo):** for each event (index, Friday, entry minute e), the same Widesl entered
  at e on the **10 nearest Fridays** of the same index and period on which the trigger had **not** fired
  before e (it may fire later; nothing after e is read). The event's placebo is their mean.
- **Look-ahead check:** the trigger at m reads only bars stamped ≤ m; the trade enters at m + 1; the
  placebo's eligibility reads only minutes before e; the expiry test reads the day's listed expiries,
  known before the open.
- **Read and pass rule:**
  - *Learning (exploratory):* report events, the event mean, the placebo mean and event − placebo, per
    index and pooled, with a one-sided bootstrap p (2,000 resamples of events, seed 20261112). If pooled
    event − placebo is **not above 0**, the idea is **killed** and the confirmation is not run.
  - *Confirmation (registered, once):* NIFTY 2022–24 **passes** if event − placebo is above 0 with one-sided
    p ≤ 0.05 **and** the event mean after brokerage is above 0. Otherwise **killed**.
- **Will not run:** any other threshold, hold length, time window, Widesl setting, weekday or comparator;
  a second confirmation. Running one needs `override: <reason>` in the Log.
- **Tests counted:** 2 (the learning read and the confirmation), on top of BL-091's 31 arms and BL-123.
  The learning Fridays were read heavily by BL-220 / BL-221 and include BL-091's unread P1 (2025-12-03 →
  2026-10-08): this item reads P1's Fridays for this rule only. NIFTY 2022–24 Fridays were read by BL-220
  (the universe by weekday) but never with this trigger.

### Phase 1 — Learning read
- **Tasks:** `research/bl222/spike.py learn`; the table in this file.
- **Done when:** the learning read is logged and the go / kill for the confirmation decided by the rule.

### Phase 2 — Confirmation (only if Phase 1 allows)
- **Tasks:** `research/bl222/spike.py confirm`, once.
- **Done when:** pass or kill is logged; `research/options/strategies/straddle-exhaustion/README.md` cites it.

## Results (2026-11-12)

₹ per event at one lot, after 0.5 % slippage and brokerage. Placebo = the same Widesl entered at the same
minute on the 10 nearest Fridays where the trigger had not fired yet. Outputs `research/bl222/out_*_2026-11-12.txt`
(tracked); event rows `out/*.csv` (git-ignored, regenerate with `spike.py`).

| Read | Fridays | Events | Event mean | Placebo mean | Event − placebo | One-sided p | Events won |
|---|---|---|---|---|---|---|---|
| Learning, NIFTY (2025-01 → 2026-11) | 89 | 13 | 1,322 | 114 | 1,207 | 0.059 | 11 / 13 |
| Learning, SENSEX | 89 | 15 | 493 | −309 | 803 | 0.115 | 10 / 15 |
| **Learning, pooled** | 178 | **28** | **878** | **−113** | **991** | **0.021** | 21 / 28 |
| **Confirmation, NIFTY 2022-01 → 2024-10 (registered)** | 137 | **8** | **789** | **−152** | **940** | **0.112** | 5 / 8 |

**Verdict: killed** by the registered rule (p 0.112 > 0.05). The direction and size repeated (+₹940 against
+₹991), but 8 events cannot show it. Reading:

- The trigger is rare: 13–15 % of Fridays in 2025–26, 6 % on NIFTY 2022–24 (the 2022–24 vendor chains carry
  only traded minutes, so the 5-minute hold breaks more often there; BL-071's caveat).
- The learning events cluster: both indices fired on the same day 9 times (pooled p treats them as
  separate), 10 of 28 fell in Jan–Jun 2025, 6 in March 2026.
- Entries spread from 09:49 to 14:52; losers were −₹2,800 to −₹3,600 (the ₹2,500 stop plus slippage and
  brokerage), winners up to +₹5,200.
- It runs the other way from BL-091's all-days result (selling into a held spike did worse than quiet
  days), on different days, threshold and comparator; BL-091's comparator was not causal.

What would decide it: more events. A forward paper shadow on live Fridays would take years: the trigger fired on
about one Friday in six or seven per index in 2025–26. A new item, if wanted.

### Override read: Core's Dir ATM at the same trigger (descriptive, 2026-11-12)

Same events, same placebo rule; `spike.py <period> dir`; outputs `out_*_dir_2026-11-12.txt` (tracked). The
simulation reproduced the stored Core Dir ATM to the paisa on four non-Friday days first.

| Read | Events | Dir at the trigger | Dir, same minute, quiet Fridays | Difference | Won | Widesl at the trigger (above) |
|---|---|---|---|---|---|---|
| 2025-01 → 2026-11, NIFTY | 13 | −570 | −308 | −262 | 7 / 13 | +1,322 |
| 2025-01 → 2026-11, SENSEX | 15 | −602 | −245 | −358 | 6 / 15 | +493 |
| 2025-01 → 2026-11, both | 28 | **−587** | −274 | **−313** | 13 / 28 | **+878** |
| NIFTY 2022-01 → 2024-10 | 8 | **−225** | −94 | **−131** | 3 / 8 | **+789** |

Dir ATM loses at the trigger in both periods, and does worse than the same Dir on a quiet Friday at that minute;
on the same events the Widesl made money. Days already seen: descriptive, no verdict.

### Override read: the same trigger on Monday–Thursday (descriptive, 2026-11-12)

Same trigger and Widesl on non-expiry Mon–Thu; placebo from the same weekday; outputs
`out_*_monthu_2026-11-12.txt` (tracked). ₹ per event, one lot, after 0.5 % slippage and brokerage.

| Read | Events | Widesl at the trigger | Same weekday, same minute, no trigger | Difference | Won | Fridays (above) |
|---|---|---|---|---|---|---|
| 2025-01 → 2026-11, NIFTY Mon–Thu | 32 | −216 | −35 | −181 | 15 / 32 | +1,322 (13) |
| 2025-01 → 2026-11, SENSEX Mon–Thu | 31 | −607 | −311 | −297 | 12 / 31 | +493 (15) |
| 2025-01 → 2026-11, both | **63** | **−409** | −171 | **−238** | 27 / 63 | **+878 (28)** |
| NIFTY 2022-01 → 2024-10, Mon–Wed (Thu was expiry) | **17** | **−439** | −28 | **−410** | 8 / 17 | **+789 (8)** |

By weekday (2025–26), event − placebo: NIFTY Mon −1,645 (5), Tue +1,529 (9), Wed −798 (12), Thu −294 (6);
SENSEX Mon −108 (13), Tue +3,867 (2), Wed −1,087 (10), Thu −777 (6). NIFTY 2022–24: Mon −39 (7), Tue −1,836
(4), Wed +107 (6). Every weekday cell is small.

Reading: away from Friday the same spike Widesl loses, and does worse than the same Widesl on a quiet day of
that weekday, in both periods; that matches BL-091's all-days result. Friday is the only weekday positive in
both periods. Friday was the owner's choice before any of this was read, which counts for it; but the
evidence is 28 + 8 Friday events, the confirmation failed, and a Friday-only effect needs a reason that holds
on unseen days.

## Risks

- Few events: a Friday hold of 40 / 120 points may fire on a minority of Fridays; the bootstrap is wide.
- The 2022–24 vendor chains are expiry-week chains with traded minutes only (BL-071's caveat), so the
  rolling straddle has more unpriced minutes there.

## Open questions

Answered 2026-11-12 (owner): NIFTY 40 / SENSEX 120; held at least 5 minutes, any time; the live base Widesl;
learn on the last two years' Fridays, confirm once on NIFTY 2022–24 Fridays.

## Log

- 2026-11-12 — created from the owner's question; Phase 0 written from the owner's answers and committed
  before any run.
- 2026-11-12 — learning read once: 28 events, event − placebo +₹991, p 0.021 (exploratory; allows the
  confirmation). Confirmation run once: 8 events, +₹940, p 0.112: **killed**. Checks before the reads: the
  simulation reproduced the stored base Widesl to the paisa on six non-Friday days; the trigger finder on
  three made-up series.
- 2026-11-12 — override: owner 2026-11-12, Dir ATM at the BL-258 trigger, descriptive only, days already
  seen. Core's Dir ATM (`N_dir_0917.yaml` / `S_dir_0917.yaml`: ATM straddle sold, 21 % SL per leg, one
  re-entry at cost, ₹3,000 overall stop, exit 15:28; the files differ only by entry time) entered at the
  trigger minute, on the same 28 + 8 trigger Fridays, the same causal placebo rule, 0.5 % slippage, after
  brokerage. Run once per period; no pass or fail; it does not reopen BL-258.
- 2026-11-12 — the override's Dir ATM read run once per period: −₹587 an event (2025–26) and −₹225 (NIFTY
  2022–24), below the placebo both times; the Widesl stays the better trade at the trigger.
- 2026-11-12 — override: owner 2026-11-12, the BL-258 trigger and Widesl on non-expiry Monday–Thursday,
  descriptive only, days already seen. Same trigger, trade, costs and periods; each index's expiry days left
  out as on Fridays; the placebo is the 10 nearest days **of the same weekday** on which the trigger had not
  fired before the entry minute. Run once per period; no pass or fail; it does not reopen BL-258.
- 2026-11-12 — the override's Mon–Thu read run once per period: −₹409 an event on 63 events (2025–26) and
  −₹439 on 17 (NIFTY 2022–24), below the placebo both times. Friday is the only weekday where the trigger's
  Widesl was positive in both periods.
