# First-Order Readiness / Blocking-Gate Audit

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `09a8e8b`
- Mode: read-only audit, no production code/config changes

## 0. Executive Verdict

```text
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
READY_FOR_HUMAN_APPROVAL = NO
```

The production gate chain is intact and fail-closed, but the dominant blocker is
real: there is no certified SOL/USDT 6h production alpha, no accumulated live
operational evidence, and no `data/small_live` runtime/soak footprint in this
worktree. None of these can be truthfully cleared by code changes.

## 1. Current State

```text
HEAD = 09a8e8b
branch = codex/production-alpha-first-order
working_tree = only untracked docs/audits/2026-08-16-min-edge-certification-semantics-audit.md
frozen_zone = ZERO_DIFF from 86a4317 to HEAD
```

Recent commits:

```text
09a8e8b feat(alpha): add canonical ci-lower evidence validation
1f65cbc feat(alpha): add provider signal and evidence envelopes
a49af13 fix(alpha): fail closed when live alpha gate is missing
547cbff fix(alpha): use canonical production min-edge default
bd17439 docs(plan): add alpha provider boundary implementation plan
86a4317 docs(design): freeze alpha provider boundary architecture
```

## 2. Gate Matrix

| Gate | Status | Evidence |
| --- | --- | --- |
| production config | PASS | `config/small_live/sigforge.yaml` loads; profile_role=trading |
| credentials | UNKNOWN | no fresh mainnet credential/read-only balance probe in this audit |
| clock/heartbeat | BLOCKED | no fresh heartbeat; `data/small_live` absent |
| data isolation | PASS | small_live isolation design is present in config |
| universe | PASS | `symbols: [SOL/USDT]` |
| L1 data | UNKNOWN | no fresh mainnet data-gate run in this audit |
| L2 SOL evidence | BLOCKED | measured_edge_6h.json certified=false |
| calibration | BLOCKED | Brier ~ random, no discriminative probability semantics |
| measured edge | BLOCKED | long CI lower 1.844 < 22; combined edge negative |
| measured edge >= min | BLOCKED | not certified |
| TCA / min_edge | PASS | 17.0 bps TCA, 22.0 bps min edge unchanged |
| Alpha Authority | BLOCKED | no ENHANCE_ACTIVE |
| L4 decision | UNKNOWN | no fresh live decision evidence |
| direction consistency | BLOCKED | no certified direction to bind |
| AlphaGate | BLOCKED | live requires measured edge/authority |
| OpsGate | BLOCKED | live_count < 50, soak_days < 14 |
| Venue Gate | UNKNOWN | no fresh venue readiness run in this audit |
| Truth | UNKNOWN | no fresh runtime execution truth snapshot |
| Reconciliation | UNKNOWN | no fresh runtime reconciliation run |
| RiskGuard | PASS | code path present; no live order attempted |
| Kill Switch | PASS | code path present; no live runtime state inspected |
| Flatten | PASS | code path present; no live order attempted |
| HITL preflight | UNKNOWN | code seam present; no fresh small_live run |
| approval | NOT_REACHED | no approval created |
| OMS readiness | NOT_REACHED | no submit path exercised |
| ledger/provenance | BLOCKED | no certified authority/edge ledger records |
| force_open=false | PASS | config false |
| auto_confirm=false | PASS | config empty |
| **FIRST_ORDER_AUTHORIZATION** | **BLOCKED** | multiple required keys false/unknown |

## 3. Blockers

### B1 — No certified SOL/USDT 6h alpha evidence

- category: `ALPHA RESEARCH BLOCKER`
- severity: CRITICAL
- source: `data/production_alpha/sol_usdt/reports/measured_edge_6h.json`
- current_behavior:
  - long `certified=false`, CI lower `1.844 bps`
  - short `certified=false`, net `-19.099 bps`
  - combined edge `-12.619 bps`
- required_behavior: locked-OOS 95% CI lower >= 22.0 bps
- evidence: measured_edge_6h.json and `first_order_authorization.json`
- resolution_condition: a real, reproducible, locked-OOS certified candidate; not
  synthetic, demo, testnet, or heuristic evidence

### B2 — Calibration not credible

- category: `EVIDENCE BLOCKER`
- severity: CRITICAL
- source: `data/production_alpha/sol_usdt/reports/calibration_6h.json`
- current_behavior: Brier ~ 0.249, directional accuracy ~ 53%, no probability
  discrimination
- required_behavior: credible calibration and reliability on frozen OOS
- evidence: calibration report and prior final report
- resolution_condition: a real calibrated model with meaningful probability output

### B3 — Alpha Authority cannot be ENHANCE_ACTIVE

- category: `EVIDENCE BLOCKER`
- severity: CRITICAL
- source: `src/sigforge/layer7_evolution/alpha/authority.py`,
  `runtime_factory.py`
- current_behavior: BLOCKED because no certified edge and no live registry
- required_behavior: ENHANCE_ACTIVE only when certified evidence + all governance
  conditions + human approval pass
- resolution_condition: B1 and B2 resolved, plus registry/approval/evidence

### B4 — OpsGate live soak not accumulated

- category: `OPERATIONAL BLOCKER`
- severity: CRITICAL
- source: `src/sigforge/layer7_evolution/alpha/ops_gate.py`,
  `src/sigforge/layer7_evolution/alpha/sample_progress.py`
- current_behavior: no real live fills/valid samples, `soak_days < 14`
- required_behavior: `valid_samples >= 50`, `soak_days >= 14` from real live data
- resolution_condition: real-time production observations, not backtest/testnet

### B5 — No small_live runtime / soak footprint

- category: `ENVIRONMENT BLOCKER`
- severity: CRITICAL
- source: worktree `data/` has no `small_live` directory
- current_behavior: no small_live DB, heartbeat, ledger, or runtime artifacts
- required_behavior: isolated `data/small_live` with heartbeat and ledgers
- resolution_condition: bring up Demo/Testnet -> soak -> Small Live in the correct
  environment, without using main worktree data

### B6 — Ledger/provenance incomplete for authority and edge

- category: `EVIDENCE BLOCKER`
- severity: HIGH
- source: `first_order_authorization.json` `ledger_provenance_complete=false`
- current_behavior: no certified authority/edge ledger records
- required_behavior: complete provenance and fingerprint for certified evidence
- resolution_condition: B1/B3 resolved with full ledger evidence

### B7 — Config feature-set contract drift

- category: `CONTRACT DRIFT`
- severity: MEDIUM (secondary; not the first-order root blocker)
- source: `config/small_live/sigforge.yaml` `forecast.prediction.feature_set: extended`
- current_behavior: config still references extended features while the contract
  amendment proposed `ohlcv` for production ML
- required_behavior: resolve whether production ML feature contract is `ohlcv` or
  `extended`; do not silently guess
- resolution_condition: explicit human contract decision before any production
  artifact rebuild

## 4. Static Integrity Checks

```text
rg -n "min_edge_bps: float = 8.0" src/sigforge/layer7_evolution/alpha
=> no production default

rg -n "resolve_measured_edge" src/sigforge
=> deprecated definition only; no production certification caller
```

## 5. Frozen Zone

```text
git diff --name-only 86a4317 HEAD
=> no layer5_execution/**, oms, truth, risk, safety, exchange/binance, hitl_gate
FROZEN_ZONE = ZERO_DIFF
```

## 6. Decision

```text
READINESS_AUDIT = BLOCKED
READINESS_RECHECK = NOT_RUN (blocked before recheck)
ALPHA_EVIDENCE = NONE_CERTIFIED
ALPHA_CI_LOWER = 1.844 bps (long) / negative combined
ALPHA_THRESHOLD = 22.0 bps
ALPHA_AUTHORITY = BLOCKED
ALPHA_GATE = BLOCKED
RISK_GATE = NOT_EXERCISED_WITH_LIVE_INTENT
SAFETY_GATE = NOT_EXERCISED_WITH_LIVE_INTENT
HITL_GATE = NOT_REACHED
OMS_READY = NOT_REACHED
RECONCILIATION_READY = UNKNOWN
RECOVERY_READY = UNKNOWN
SOAK_READY = NO
EXCHANGE_READY = UNKNOWN
FIRST_ORDER_AUTHORIZATION = BLOCKED
```

No code was changed. This audit is a negative, evidence-first result, not a
production authorization.
