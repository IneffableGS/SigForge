# First Order Readiness Report

Date: 2026-08-16
Branch: `codex/production-alpha-first-order`
HEAD: `21b7319`
Parent HEAD: `8a2e070`

## Verdict

**NOT READY**

This is a machine-judged verdict based on current production evidence. It is
not a warning or an "almost ready" state. Real first order is not authorized.

## Commits

```text
21b7319 test(alpha): add production fail-closed gate coverage
6a43cdc feat(alpha): add sol alpha evidence pipeline
531c1bc feat(trading): add production gate ledger evidence
c14ad70 feat(trading): add first-order authorization gate
9095b6d feat(trading): separate draft intent from authorized proposal
fe31f4e fix(hitl): use canonical live preflight runner
a65b309 feat(alpha): add measured edge direction and horizon binding
affc291 feat(alpha): add direction consistency gate
8ff8266 feat(alpha): enforce production measured edge contract
```

## Changed Files

```text
src/sigforge/application/decision_pipeline.py
src/sigforge/application/factory.py
src/sigforge/application/first_order_authorization.py
src/sigforge/application/hitl_gate.py
src/sigforge/application/trade_gate_ledger.py
src/sigforge/application/trade_service.py
src/sigforge/contracts/proposal_state.py
src/sigforge/layer7_evolution/alpha/direction_consistency.py
src/sigforge/layer7_evolution/alpha/edge_contract.py
src/sigforge/layer7_evolution/alpha/measured_edge.py
src/sigforge/layer7_evolution/alpha/sol_evidence.py
tests/*
docs/superpowers/plans/2026-08-16-production-alpha-first-order.md
docs/superpowers/specs/2026-08-16-production-alpha-contract-design.md
```

## Verification Evidence

Targeted and affected tests:

```text
89 passed, 1 warning
```

Command:

```text
pytest \
  tests/test_alpha_edge_contract.py \
  tests/test_alpha_direction_consistency.py \
  tests/test_measured_edge_direction_binding.py \
  tests/test_hitl_gate_canonical_runner.py \
  tests/test_trade_intent_proposal_separation.py \
  tests/test_first_order_authorization.py \
  tests/test_alpha_gate_ledger_evidence.py \
  tests/test_sol_evidence_pipeline.py \
  tests/test_first_order_gate_chain_e2e.py \
  tests/test_alpha_gate_authority.py \
  tests/test_alpha_gate_production_path.py \
  tests/test_measured_edge.py \
  tests/test_hitl_gate.py \
  tests/test_ops_gate_phases.py \
  tests/test_decision_ledger.py -q
```

Static search confirmed:

- No `force_open: true`.
- No live entry in `auto_confirm_modes`.
- Production live path has no heuristic fallback when authority edge is absent.
- `DEFAULT_COST_BPS=5` and heuristic edge remain only in non-live/research path.

## First-Order Gate Matrix

| Gate | Status | Evidence |
|---|---|---|
| production config | PASS | small_live config present |
| credentials | PASS | prior app_state trusted risk state; not re-probed in worktree |
| clock/heartbeat | NOT_VERIFIED | no live heartbeat evidence generated in this branch |
| data isolation | PASS | small_live config disables CWD-relative providers |
| universe | PASS | exactly SOL/USDT |
| L1 data | PASS | prior trace/DB data quality |
| L2 SOL evidence | **FAIL** | no SOL ML artifacts; only BTC artifacts exist |
| L2 calibration | **FAIL** | no SOL calibration artifact |
| measured edge | **FAIL** | no certified SOL measured edge |
| measured edge >= min | **FAIL** | no certified edge |
| Alpha Authority | **FAIL** | `alpha_preflight` registry/authority/provenance closed |
| L4 decision non-hold | PASS | prior trace produced `open_long` |
| direction consistency | **FAIL** | no measured edge direction to bind |
| Alpha Gate | **BLOCKED** | production live now requires measured edge |
| OpsGate | **BLOCKED** | `valid_samples=1<50`, `soak=0<14d` |
| Venue Gate | PASS | prior no block |
| Truth | PASS | `truth_verified=true` |
| Reconciliation | PASS | `reconciliation_pass=true` |
| Risk | PASS | trusted/ALLOW |
| Kill Switch | PASS | NORMAL |
| Flatten | PASS | inactive |
| HITL preflight | **BLOCKED** | canonical runner fixed, but production evidence not fully available |
| pending approval conflict | PASS | no pending approval |
| ledger/provenance | **FAIL** | no certified authority/edge provenance |
| force_open=false | PASS | config false |
| auto_confirm=false | PASS | config empty |
| FIRST_ORDER_AUTHORIZATION | **BLOCKED** | multiple hard checks false |

## Explicit Blockers

1. No SOL/USDT ML artifact.
2. No SOL OOS calibration evidence.
3. No certified SOL measured edge.
4. Alpha Authority/registry is not ready.
5. OpsGate Phase 2 is no-go:
   `valid_samples 1 < 50; soak 0.0d < 14d`.
6. No TCA-derived `min_edge_bps`; current 8 bps is not production-certified.
7. Ledger/provenance chain has no authorized SOL proposal.

## What Was Completed Independently of Blocked Evidence

- Production live heuristic fallback removed.
- Confidence no longer enters live authorization edge.
- Direction consistency gate added.
- Measured edge can bind direction and horizon.
- HITL canonical runner fixed.
- Draft intent vs authorized proposal stage separated.
- First-order authorization gate implemented.
- Gate decisions can be written to decision ledger.
- SOL evidence availability checker implemented.

## Final Decision

**NOT READY.**

No real order is authorized. A real order is not the success condition of this
branch; `FIRST ORDER READY` is, and it has not been reached.
