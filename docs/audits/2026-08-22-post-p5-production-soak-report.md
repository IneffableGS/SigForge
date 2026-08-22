# POST_P5_PRODUCTION_SOAK_REPORT

- Soak start: 2026-08-22T11:48:05Z (fresh mainnet runtime truth
  `mainnet_runtime_truth_20260822T114805Z.json`)

## Status: P5 = WAITING_FOR_EXTERNAL_CONDITION (real time)

Per `docs/ops/pilot-p5-soak-plan.md`: >= 7 consecutive UTC days, >= 3 sanctioned
P4 round-trips (met: 4 total incl. P3), >= 1 restart drill (met, LIVE
VERIFIED). Real time cannot be compressed; hermetic tests do not substitute.

## Day-0 checks (2026-08-22)

- startup truth: true; recovery=synced; reconciliation=0 unresolved
- venue readiness: 3/3; safety=normal
- venue position=0; OMS=None; regular open=0; algo open=0
- watchdog: enabled (TEST VERIFIED; no live daemon)
- evidence continuity: 4 round-trip evidence chains present
- no orphan position/order; no Gate drift

## Classification

- LIVE VERIFIED: day-0 checks, restart/recovery, 4 round-trips
- TEST VERIFIED: watchdog/kill/flatten/failure injection
- EXTERNAL: 7-day wall-clock duration (daily checks by operator/agent)
- NOT VERIFIED: full soak completion

