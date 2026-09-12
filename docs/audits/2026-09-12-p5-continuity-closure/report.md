# P5 Continuity — Closure of the 2026-08-28 chain + supervised daily verification

- Date (UTC): 2026-09-12
- HEAD at closure: `43ee393` (D1) / this commit (D2)
- Scope: observation / scheduling / evidence / stale-detection only.
  No trading, no round-trip, no acceptance-criteria change, no new chain
  started automatically.

## 1. Closure verdict

```text
CHAIN      = 2026-08-28 .. 2026-09-03 (anchor 2026-08-28T14:43:25Z)
STATUS     = P5_FAIL_CLOSED
QUALIFYING = 2026-08-28, 2026-08-29, 2026-08-30   (3/7)
MISSING    = 2026-08-31, 2026-09-01, 2026-09-02, 2026-09-03   (4 days)
TARGET     = 2026-09-04T14:43:25Z (passed 8 days before closure)
```

The chain can never be reported as a continuous 7×24h soak: 4 UTC days have
no formal daily evidence and the completion target has passed. Per Master
Execution Guide M1 the correct action is FAIL-CLOSED — **no backfill, no
reconstruction, no automatic new chain**.

Independent recomputation (raw evidence only, no runner memory):

```text
python scripts/p5_continuity_verify.py \
  --state docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json \
  --legacy-pilot-evidence pilot_data/pilot
-> verdict FAIL, problems [], recomputed P5_FAIL_CLOSED,
   qualifying [08-28, 08-29, 08-30], missing [08-31, 09-01, 09-02, 09-03]
```

## 2. The seven P5 questions (evidence-based answers)

### Q1 — What was P5's original objective?
Produce real, continuous, independently verifiable 7×24h production-soak
evidence for the Execution Spine: that the sanctioned mainnet runtime stays
truthful, reconciled, venue-ready, flat and non-trading across consecutive
UTC days (`docs/ops/pilot-p5-soak-plan.md`, Master Guide M1).

### Q2 — What does the 7×24 daily check actually prove?
One formal read-only check per UTC day proves for that day:
startup truth can be established; reconciliation converged
(`ledger_unresolved = 0`); venue readiness 3/3; flat (no venue position, no
regular/algo open orders, no OMS open positions); `approvals_created = 0`
and `orders_placed = 0`; `safety_state = normal`. Seven consecutive days
prove this is a *continuous* property, not a one-off snapshot.

### Q3 — Minimal sufficient daily evidence set
The payload written by `scripts/pilot_soak_daily_check.py`
(`passed`, `truth_verified`, `recovery_state`, `venue_ready`, `venue_rounds`,
`ledger_count`, `ledger_unresolved`, `flat_verified`, `flat_checks`,
`oms_open_positions`, `safety_state`, `approvals_created`, `orders_placed`,
`ts`) plus the envelope added this round:
`date_utc`, `checked_at_utc`, `head_sha`, `scope`, `check_exit_code`,
`source_evidence_file`, `source_evidence_sha256`, `evidence_fingerprint`.

### Q4 — What can be automated?
Everything except the gates below: running the read-only daily check,
writing the evidence envelope, recomputing the chain state, detecting a
past-due/missing day, the intra-day stale watchdog, and the independent
verifier. None of these place orders or create approvals.

### Q5 — What still requires a Human Gate?
1. **Establishing a new Day-0** (starting a new 7×24 chain) — the previous
   chain required an explicit, recorded approval (`approval_record.md`), and
   M1 forbids auto-restarting a chain.
2. **Any sanctioned mainnet round-trip / live drill.** `pilot-p5-soak-plan.md`
   §6 requires ≥3 sanctioned round-trips (including one mid-soak restart
   drill); these are real orders and remain NOT AUTHORIZED.
3. **The final P5 PASS judgement** and the Post-P5 Production Readiness
   Decision.
4. **Pointing repository governance at the new chain**
   (`config/governance.yaml` → `inputs.p5_state_path`) — a governance-config
   change.

### Q6 — Why could the chain sit silently at `P5_IN_PROGRESS`?
1. The daily check was a **manual action** — there was no scheduler, so a
   day without a human run produced nothing.
2. The continuity state was only written **by the daily check itself**; no
   run ⇒ no state update.
3. The original verifier treated future days as "not failures yet" and only
   enforced day-0, so overdue days surfaced only if someone *ran* the
   verifier.
4. After 2026-08-30 nobody ran the verifier or the governance check: the
   work of 09-01..09-11 was on the research/experiment tracks and every one
   of those audits recorded "P5 impact = 0".
5. `governance_state` only reported a *time-gated pending* reason and had no
   past-due rule, so the governance panel could not distinguish
   "8 days still to go" from "broken for 8 days".

### Q7 — How is "no evidence produced for a day" made FAIL / STALE?
Three layers, all implemented and tested this round:

| Layer | Mechanism | Behaviour |
| --- | --- | --- |
| runtime (15 min) | `p5_continuity_supervisor.py watchdog` | today's evidence missing after `04:00Z` ⇒ `stale=true`, exit 1; a FAIL_CLOSED chain is reported as stale/terminal, never as fine |
| chain state | `p5_continuity_supervisor.py run-daily` recomputes from evidence | any past-due UTC day without qualifying evidence ⇒ `missing_days` ⇒ `status = P5_FAIL_CLOSED` (never stays `IN_PROGRESS`) |
| governance | `governance_state` check | `P5_IN_PROGRESS` + past-due missing day ⇒ **BLOCK FAIL** ("p5 chain stalled"); `P5_FAIL_CLOSED` is a known status with an explicit pending reason (no longer "unknown p5 status") |

## 3. New mechanism

```text
approved Day-0 (Human Gate)
   ↓
SigForge-P5-DailyVerify (Task Scheduler, daily 02:00 UTC, StartWhenAvailable)
   └─ p5_continuity_supervisor.py run-daily
        ├─ inert unless state.status == P5_IN_PROGRESS
        ├─ runs scripts/pilot_soak_daily_check.py (read-only, no orders)
        ├─ writes daily/<date>.json envelope (head_sha + sha256 + fingerprint)
        └─ recomputes/updates the continuity state from evidence
   ↓
SigForge-P5-Watchdog (Task Scheduler, every 15 min)
   └─ p5_continuity_supervisor.py watchdog -> p5_supervisor_health.json
   ↓
scripts/p5_continuity_verify.py  (independent: re-reads raw evidence only)
   ↓
7 consecutive qualifying days -> P5_PASS (verifier) -> Post-P5 Readiness
   ↓
HUMAN Production Readiness Decision
```

Task definitions (registered 2026-09-12; inert while no chain is active):

```xml
<!-- \SigForge-P5-DailyVerify : daily 02:00 UTC -->
<TimeTrigger><StartBoundary>2026-09-13T02:00:00+00:00</StartBoundary>
  <Repetition><Interval>P1D</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
</TimeTrigger>
<Exec><Command>python.exe</Command>
  <Arguments>D:\SigForge\scripts\p5_continuity_supervisor.py run-daily</Arguments></Exec>
<!-- \SigForge-P5-Watchdog : every 15 minutes -->
<Exec><Command>python.exe</Command>
  <Arguments>D:\SigForge\scripts\p5_continuity_supervisor.py watchdog</Arguments></Exec>
```

Both tasks use `MultipleInstancesPolicy=IgnoreNew`, `StartWhenAvailable=true`,
`DisallowStartIfOnBatteries=false`, `StopIfGoingOnBatteries=false`. They run
under the interactive user token (S4U/`run whether logged on or not` requires
elevation, which this account does not have) — a documented residual
constraint, shared with the Phase 13 collection tasks.

Runtime health artifact: `data/p5_continuity/health.json` (written every 15
minutes by the watchdog). The independent verifier writes
`verify_report.json` next to the chain **only if it does not already exist**;
otherwise it refuses (exit 3) and requires an explicit `--out`, so published
verification evidence cannot be silently overwritten.

## 4. Current state (after this round)

```text
active P5 chain      = NONE (the 08-28 chain is FAIL_CLOSED)
new Day-0            = NOT established (requires Human Gate)
daily verifier       = registered + inert (prints CHAIN_TERMINAL, exit 0)
watchdog             = registered + quiet (stale=false)
governance check     = PENDING, 0 findings, explicit FAIL_CLOSED reasons
```

## 5. What a new chain needs (Human Gate)

1. Approve a new Day-0 (date + scope), recorded like
   `docs/audits/2026-08-28-p5-continuity/approval_record.md`.
2. Decide the round-trip requirement: `pilot-p5-soak-plan.md` §6 asks for
   ≥3 sanctioned round-trips inside the soak. If that applies to the new
   chain, real mainnet orders (and therefore a live authorization) are
   required — this round did **not** assume either way.
3. Point `config/governance.yaml` → `inputs.p5_state_path` at the new chain
   state file (and, if the chain is new, create its evidence directory).

Until then the mechanism stays armed and inert; it can never fabricate a
PASS, and a stalled chain can no longer hide behind `P5_IN_PROGRESS`.

## 6. Evidence-integrity note (disclosed)

While preparing this closure the historical
`docs/audits/2026-08-28-p5-continuity/verify_report.json` was unintentionally
overwritten by the new verifier's default output path. It was restored
byte-exactly (working-tree blob hash `142143a5…` equals `HEAD:`, `git diff`
empty), and the verifier now refuses to overwrite an existing published
report (`--out` required). The closure verification report for this round is
`docs/audits/2026-09-12-p5-continuity-closure/verify_report.json`.
