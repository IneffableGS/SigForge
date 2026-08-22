# LIVE_EXECUTION_PILOT — P5 Production Soak Plan (proposal)

- Date: 2026-08-22
- Status: NOT STARTED — requires P4 enablement + human approval of this plan.

## 1. Purpose

Validate long-running production reliability of the execution spine after P4
controlled Mainnet expansion: truth/venue readiness consistency across
restarts, watchdog observability, reconciliation continuity, protection
cleanup, idempotency, and evidence continuity under repeated manual HITL
round-trips.

## 2. Preconditions (all must hold)

- P4 = PASS (human-approved enablement + executed sample per runbook)
- `PILOT_REAL_EXECUTION_ENABLED.mainnet200 = True` (human approval)
- Unified sanctioned runtime init in use (verified)
- Watchdog / kill / flatten / recovery / truth tests green (test-verified)

## 3. Infrastructure / constraints

- The pilot is deliberately stateless single-shot CLI (no scheduler/daemon);
  soak uses repeated manual request -> approval -> confirm -> exit cycles.
- Continuous runtime hosting (VPS / Windows service / NSSM) is an
  EXTERNAL/MANUAL condition if required; not automated.
- No auto-trading, no scheduler, no auto-confirm at any point.

## 4. Required checks per day (manual / read-only where possible)

1. Fresh startup truth (`run_trading_startup_recovery` / startup gate)
2. Venue readiness 3/3 + reconciliation (ledger recovery = 0 unresolved)
3. Watchdog heartbeat present + no SEV1 (runtime health)
4. Restart drill: terminate process; re-run runtime-truth + status;
   pending approvals survive; truth re-established in-process
5. One sanctioned HITL round-trip (or as many as human-approved)
6. Verify flat: venue=0, OMS=None, regular open=0, algo open=0
7. Evidence continuity: one evidence file per run, cert fields None

## 5. Failure criteria (any -> FAIL-CLOSED)

- Reconciliation SEV-1 / unresolved > 0
- Truth unverified or recovery != synced
- Fill truth missing on a confirmed entry/exit
- Residual algo protection after exit (cleanup failed)
- Watchdog SEV1 / heartbeat stale
- Any Gate bypass (auto-confirm, force-open, scheduler, cap/leverage drift)

## 6. Duration (proposal — human-approved)

Proposed: **>= 7 consecutive UTC days** with **>= 3 sanctioned P4 round-trips**
(including at least one restart drill mid-soak). Final duration is a human
decision; real time must pass — hermetic tests cannot substitute.

## 7. Evidence location

`pilot_data/pilot/` (runtime truth + evidence); audit/incident records in
`docs/ops/` on human decision. No certification/promotion writes.

## 8. Exit criteria

All daily checks pass for the approved duration; post-soak review generates
`POST_P5_PRODUCTION_SOAK_REPORT` and stops for human review.
