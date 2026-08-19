# Production Alpha First-Order Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the approved Production Alpha Contract so production live can only authorize a first order from a certified measured edge, mandatory Alpha Authority, direction consistency, OpsGate, HITL, and clean ledger states.

**Architecture:** Preserve the current L2→L4→Alpha/Gate→TradeIntent order. Harden the existing gate seam instead of adding a new parallel decision path. Add small, testable modules for direction consistency, measured-edge binding, first-order authorization, and proposal-state separation.

**Tech Stack:** Python 3.11, Pydantic, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-08-16-production-alpha-contract-design.md`

## Global Constraints

- Do not lower `valid_samples` below 50.
- Do not lower `soak_days_target` below 14.
- Do not set `force_open=true`.
- Do not add live to `auto_confirm_modes`.
- Do not allow heuristic edge or confidence to enter production live authorization.
- Missing/stale/unknown evidence must fail closed.
- BTC evidence must not be used as SOL evidence.
- Demo/testnet evidence must not be used as production live evidence.
- Tests passing do not prove Alpha validity.

---

## Task 1: Alpha semantics and edge contract

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/edge_contract.py`
- Modify: `src/sigforge/layer7_evolution/alpha/gate.py`
- Test: `tests/test_alpha_edge_contract.py`

**Interfaces:**
- Produces:
  - `ProductionEdge(direction, edge_bps, provenance)`
  - `edge_requires_authority(mode, authority_edge_bps) -> bool`
  - `direction_from_prob(value) -> str`

- [ ] Write failing tests for:
  - confidence must not enter production edge
  - heuristic edge must not be used for production live authorization
  - missing authority edge returns `None`
- [ ] Run tests and confirm they fail.
- [ ] Add `ProductionEdge` and `resolve_production_edge(mode, authority, fallback_edge)`.
- [ ] Update `run_alpha_gate` so production live uses authority edge only.
- [ ] Run targeted tests.
- [ ] Commit:
  `feat(alpha): enforce production measured edge contract`

## Task 2: Direction consistency gate

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/direction_consistency.py`
- Modify: `src/sigforge/application/decision_pipeline.py`
- Test: `tests/test_alpha_direction_consistency.py`

**Interfaces:**
- Produces:
  - `evaluate_direction_consistency(action, alpha_direction) -> DirectionConsistencyVerdict`
  - `DirectionConsistencyVerdict.allowed: bool`
  - `DirectionConsistencyVerdict.reason: str`

- [ ] Write failing tests for:
  - `OPEN_LONG + long` passes
  - `OPEN_SHORT + short` passes
  - `OPEN_LONG + short` blocks
  - `HOLD` blocks
- [ ] Run tests and confirm they fail.
- [ ] Add consistency module.
- [ ] Call consistency check before AlphaGate.allow in production path.
- [ ] Run targeted tests.
- [ ] Commit:
  `feat(alpha): add direction consistency gate`

## Task 3: Measured edge direction/horizon binding

**Files:**
- Modify: `src/sigforge/layer7_evolution/alpha/measured_edge.py`
- Test: `tests/test_measured_edge_direction_binding.py`

**Interfaces:**
- Produces:
  - `MeasuredEdge.direction: str`
  - `MeasuredEdge.horizon: int`

- [ ] Write failing tests for:
  - direction missing fails closed
  - horizon missing fails closed
  - stale record fails closed
  - symbol mismatch fails closed
- [ ] Run tests and confirm they fail.
- [ ] Extend `resolve_measured_edge` with `direction` and `horizon`.
- [ ] Run targeted tests.
- [ ] Commit:
  `feat(alpha): add measured edge and tca certification`

## Task 4: HITL canonical preflight runner

**Files:**
- Modify: `src/sigforge/application/hitl_gate.py`
- Test: `tests/test_hitl_gate_canonical_runner.py`

**Interfaces:**
- Produces:
  - `run_hitl_gate(app, symbol, heartbeat_path, preflight_runner=None)`

- [ ] Write failing test proving default runner calls `application.live_preflight.run_live_preflight` with `config_dir` and `data_dir`.
- [ ] Run test and confirm it fails.
- [ ] Fix `_default_preflight`.
- [ ] Run targeted tests.
- [ ] Commit:
  `fix(hitl): use canonical live preflight runner`

## Task 5: Draft intent vs authorized proposal separation

**Files:**
- Create: `src/sigforge/contracts/proposal_state.py`
- Modify: `src/sigforge/application/trade_service.py`
- Modify: `src/sigforge/persistence/decision_ledger.py`
- Test: `tests/test_trade_intent_proposal_separation.py`

**Interfaces:**
- Produces:
  - `ProposalStage` enum
  - `intent_stage_for(authorized: bool) -> ProposalStage`

- [ ] Write failing tests proving:
  - analysis draft is recorded as `TRADE_INTENT_DRAFT`
  - authorized proposal is recorded as `PROPOSAL_AUTHORIZED`
  - old `TRADE_INTENT` no longer implies proposal
- [ ] Run tests and confirm they fail.
- [ ] Add stage constants and update `TradeService` ledger writes.
- [ ] Run targeted tests.
- [ ] Commit:
  `feat(trading): separate draft intent from authorized proposal`

## Task 6: First-order authorization gate

**Files:**
- Create: `src/sigforge/application/first_order_authorization.py`
- Test: `tests/test_first_order_authorization.py`

**Interfaces:**
- Produces:
  - `evaluate_first_order_authorization(checks: dict) -> FirstOrderAuthorizationResult`
  - `FirstOrderAuthorizationResult.verdict: Literal["READY", "NOT_READY"]`

- [ ] Write failing tests for:
  - all true -> READY
  - any false -> NOT_READY
  - missing key -> NOT_READY
  - unknown/stale -> NOT_READY
- [ ] Run tests and confirm they fail.
- [ ] Implement gate.
- [ ] Run targeted tests.
- [ ] Commit:
  `feat(trading): add first-order authorization gate`

## Task 7: Alpha Gate/Auth/OpsGate ledger evidence

**Files:**
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/persistence/decision_ledger.py`
- Test: `tests/test_alpha_gate_ledger_evidence.py`

**Interfaces:**
- Produces:
  - decision ledger stages `ALPHA_GATE`, `ALPHA_AUTHORITY`, `OPS_GATE`

- [ ] Write failing tests asserting gate decisions are appended.
- [ ] Run tests and confirm they fail.
- [ ] Add ledger writes in factory path.
- [ ] Run targeted tests.
- [ ] Commit:
  `feat(trading): add production gate ledger evidence`

## Task 8: SOL evidence pipeline skeleton and data check

**Files:**
- Create: `src/sigforge/layer7_evolution/alpha/sol_evidence.py`
- Test: `tests/test_sol_evidence_pipeline.py`

**Interfaces:**
- Produces:
  - `SolEvidenceStatus`
  - `evaluate_sol_evidence_availability(data_dir, symbol="SOL/USDT")`

- [ ] Write failing tests for:
  - missing SOL artifacts returns NOT_READY
  - BTC artifacts are not accepted for SOL
  - no outcome data returns insufficient sample
- [ ] Run tests and confirm they fail.
- [ ] Implement read-only status evaluator.
- [ ] Run targeted tests.
- [ ] Commit:
  `feat(alpha): add sol alpha evidence pipeline`

## Task 9: Full first-order gate-chain E2E

**Files:**
- Create: `tests/test_first_order_gate_chain_e2e.py`
- Modify: any integration seam needed by the test only if required.

**Interfaces:**
- Uses existing production modules with injected fixtures.

- [ ] Write failing E2E test:
  - L2 reject -> no proposal
  - Alpha pass -> OpsGate block
  - OpsGate pass -> direction mismatch block
  - all pass -> proposal authorized, but no order
- [ ] Run tests and confirm they fail.
- [ ] Fix any gaps.
- [ ] Run targeted tests.
- [ ] Commit:
  `test(alpha): add production fail-closed gate coverage`

## Task 10: Final verification and readiness report

**Files:**
- Create: `docs/audits/2026-08-16-first-order-readiness-report.md`

- [ ] Run targeted test suite.
- [ ] Run affected module regression tests.
- [ ] Run static searches for forbidden fallback/force/auto confirm.
- [ ] Generate machine-verifiable readiness report.
- [ ] Commit report only if all evidence supports the documented verdict.

---

## Self-Review

- Spec coverage: all Phase B sections are mapped to Tasks 1-10.
- Placeholder scan: no TBD/TODO.
- Type consistency: interfaces are named consistently.
- Scope check: single implementation plan.
