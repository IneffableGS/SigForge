# C07 Production Canonical Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Enforce C07 production publication as C06-only while preserving explicitly authorized paper/offline, pilot, experiment, research, simulation, bootstrap, and backtest capabilities.

**Architecture:** Add a small application-layer admission gate that validates canonical source, typed provenance, deterministic identity, and an injected `TradeIntentProvenanceResolver`. The existing C06 adapter remains the sole canonical producer; the gate never creates or rewrites provenance. Wire the gate only at the production publication boundary, fail closed when no resolver is configured, and leave paper/offline publication behavior unchanged.

**Tech Stack:** Python 3, Pydantic contracts, pytest/pytest-asyncio, existing `SigForgeApp` mode semantics.

**Spec:** `docs/governance/2026-09-22-core-convergence-c07-semantic-human-gate.md` and the task-issued C07 Final Human Decision.

## Global Constraints

- C06 remains `StrategyDecision -> TradeIntent`; no C06 semantic changes.
- Production publication is C06-only.
- `paper`, `dry_run`, `simulation`, `research`, `backtest`, and `replay` remain non-canonical scopes.
- No `strategy_id`/`model_version`/candidate fallback becomes canonical identity/version.
- Do not modify `src/sigforge/layer5_execution`, OMS, Policy, Risk, HITL, Binance, Mainnet, or `REAL_TRADING_ELIGIBLE`.
- Do not create runtime TradeIntent/events/orders in tests.
- Do not delete legacy producers; isolate production reachability.
- No commit or push.

### Task 1: Add failing C07 gate tests

**Files:**
- Create: `tests/test_c07_production_canonical_gate.py`

**Interfaces:**
- Tests will import `ProductionCanonicalTradeIntentGate` and `ProductionCanonicalGateError` from `sigforge.application.production_canonical_gate`.
- The resolver test double exposes `resolve(intent)` and returns or raises.

- [ ] **Step 1: Write the failing tests**

Cover:

```python
def test_accepts_c06_intent_when_reverse_resolver_succeeds(): ...
def test_rejects_non_canonical_source(): ...
def test_rejects_missing_provenance(): ...
def test_rejects_tampered_intent_id(): ...
def test_rejects_missing_resolver(): ...
def test_rejects_reverse_resolution_failure(): ...
```

The accepted fixture must be a C06-shaped `TradeIntent` with
`IntentSource.STRATEGY_DECISION`, a complete `DecisionProvenance`, and
`intent_id == computed_intent_id`. No publisher or execution pipeline is used.

- [ ] **Step 2: Run the focused tests**

Run:

```bash
rtk pytest tests/test_c07_production_canonical_gate.py -q
```

Expected: FAIL because the gate module does not yet exist.

### Task 2: Implement the minimal production canonical gate

**Files:**
- Create: `src/sigforge/application/production_canonical_gate.py`

**Interfaces:**

```python
class ProductionCanonicalGateError(RuntimeError): ...

class ProductionCanonicalTradeIntentGate:
    def __init__(self, resolver: Any | None): ...
    def validate(self, intent: TradeIntent) -> None: ...
```

Validation order:

1. Require `TradeIntent`.
2. Require `intent_source is IntentSource.STRATEGY_DECISION`.
3. Require `decision_provenance.is_canonical_strategy_decision`.
4. Require `intent.intent_id == intent.computed_intent_id`.
5. Require a resolver; missing resolver fails closed.
6. Call `resolver.resolve(intent)`; propagate as `ProductionCanonicalGateError`.

The gate must not create, mutate, normalize, alias, or fallback any provenance.

- [ ] **Step 1: Implement only the validation above**
- [ ] **Step 2: Run focused tests**

Run:

```bash
rtk pytest tests/test_c07_production_canonical_gate.py -q
```

Expected: all focused gate tests pass.

### Task 3: Wire the gate into production publication

**Files:**
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/application/trade_intent_publish.py` only if required by the existing call signature
- Modify: `src/sigforge/application/orchestrator wiring` only where current app mode is available
- Test: `tests/test_c07_production_canonical_gate.py`

**Interfaces:**

- Add an optional `production_canonical_gate` field to `SigForgeApp`, defaulting to `None`, without changing existing positional construction.
- In `AnalyzeService._publish_trade_intent`, after existing cross-state/data/structural gates and before `ensure_trade_intent_published`, require the gate for `live` and `testnet` modes.
- If the gate is absent or rejects, return a fail-closed gate reason and do not publish.
- For `paper` and `dry_run`, preserve the existing publisher behavior so non-canonical research/paper producers remain available.
- Do not alter `ExecutionPipeline`.

- [ ] **Step 1: Add a failing integration test**

Use a recording bus and minimal app namespace:

```python
@pytest.mark.asyncio
async def test_live_publication_rejects_without_c06_gate(...):
    ...
    assert bus.events == []
```

Add a paper-mode companion proving the existing non-canonical paper path remains publishable.

- [ ] **Step 2: Run the integration tests and observe RED**
- [ ] **Step 3: Wire the gate and implement fail-closed publication**
- [ ] **Step 4: Run the focused C07 test file and verify GREEN**

### Task 4: Close production reachability for legacy L4 and StrategyIntentResolver

**Files:**
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/application/trade_service.py` only if a direct production bypass remains after the publication gate
- Test: `tests/test_c07_production_canonical_gate.py`

**Interfaces:**

- Ensure `AnalyzeService` does not request direct orchestrator publication in `live` or `testnet` mode.
- Keep `TradeService -> StrategyIntentResolver` available for paper/offline compatibility.
- In live/testnet, the legacy result must be rejected by the C07 gate before publication; no fallback or identity mapping is permitted.

- [ ] **Step 1: Add failing tests for live direct-publish suppression and legacy resolver rejection**
- [ ] **Step 2: Run the tests and observe RED**
- [ ] **Step 3: Apply the smallest mode-aware guard**
- [ ] **Step 4: Run focused C07 tests and relevant existing publication tests**

### Task 5: Deprecation/isolation evidence for alternate producers

**Files:**
- Modify: `src/sigforge/application/hourly_research_cycle.py` only if a non-invasive deprecation marker is already supported; otherwise no source change
- Test: `tests/test_c07_production_canonical_gate.py`

**Interfaces:**

- Do not delete hourly, Pilot, Experiment, Alpha, Research Advisory, Simulation, Bootstrap, or Backtest producers.
- Verify their source values remain non-canonical.
- Verify production publication rejects them while paper/offline direct pipeline paths remain unchanged.

- [ ] **Step 1: Add source-isolation assertions**
- [ ] **Step 2: Run tests and observe RED where enforcement is missing**
- [ ] **Step 3: Implement only missing production-boundary enforcement**
- [ ] **Step 4: Run focused C07 tests**

### Task 6: Verification and governance closure preparation

**Files:**
- Create only after all implementation verification passes: `docs/governance/2026-09-22-core-convergence-c07-implementation-closure.md`
- Append only after verification: `docs/governance/CHANGE-LEDGER.md`

- [ ] **Step 1: Run focused C07 tests**
- [ ] **Step 2: Run C06 regression**
- [ ] **Step 3: Run C02–C05 relevant regression**
- [ ] **Step 4: Run governance regression**
- [ ] **Step 5: Run compileall and diff check**
- [ ] **Step 6: Verify Frozen Zone, execution layer, OMS, Binance, Mainnet, production artifacts, and `REAL_TRADING_ELIGIBLE` are unchanged**
- [ ] **Step 7: If and only if all required checks pass, append C07 closure with the next ledger ID**
- [ ] **Step 8: Perform C08 readiness audit only; do not implement C08**

