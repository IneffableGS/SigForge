# C08 Execution Governance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 在不修改 Frozen Zone 的前提下，建立从 C07 canonical `TradeIntent` 到正常 production `ExecutionPipeline` 的唯一应用层 ingress，并保证确认路径再次验证 canonical provenance 与 HITL 边界。

**Architecture:** 新增应用层 `ProductionExecutionAuthority`，只负责 production ingress admission、pending intent re-validation 和对既有 `ExecutionPipeline` 的委托；Pipeline、Policy、Risk、HITL、OrderCommand、OMS 的既有职责保持不变。`ExecutionIntentHandler`、正常 TradeService confirm 和通用 confirm-outcome 入口统一使用该 authority；Pilot、Experiment、Emergency/Protection、Research、Simulation、Replay 保持独立分类。

**Tech Stack:** Python 3, dataclasses, existing Pydantic `TradeIntent`, existing `ProductionCanonicalTradeIntentGate`, existing `ExecutionPipeline`, pytest.

**Spec:** `docs/governance/2026-09-22-core-convergence-c08-execution-governance-human-gate.md`

## Global Constraints

- C08 maximum closure is `OMS Accepted Command`; do not claim exchange submission, execution truth, EconomicSample, Mainnet readiness, or `REAL_TRADING_ELIGIBLE`.
- Production `live`/`testnet` ingress requires `IntentSource.STRATEGY_DECISION`, C07 canonical gate validation, and intent integrity.
- `ExecutionPipeline` remains the sole normal orchestrator and sole normal `OrderCommand` creator; `OMS.execute_command` remains the normal production order authority.
- Production OPEN/ADD/REVERSE cannot be auto-confirmed through the generic application path.
- Do not modify `src/sigforge/layer5_execution/`, Binance adapter, live preflight, secrets, small-live config, or soak-demo config.
- Do not create legacy-to-canonical mappings, synthetic authority, synthetic provenance, orders, or Mainnet artifacts.
- No commit and no push in this task.

### Task 1: Add the application Production Execution Authority

**Files:**
- Create: `src/sigforge/application/production_execution_authority.py`
- Test: `tests/test_c08_execution_governance.py`

**Interfaces:**
- Consumes: `ExecutionPipeline`, optional `ProductionCanonicalTradeIntentGate`, `TradeIntent`.
- Produces: `ProductionExecutionAuthority.propose(intent, trace_id=None)`, `ProductionExecutionAuthority.confirm_and_execute(approval_id, trace_id=None)`, and `build_production_execution_authority(pipeline, mode, canonical_gate=None)`.

- [ ] **Step 1: Write failing tests for production admission and confirmation re-validation**

```python
def test_live_authority_rejects_noncanonical_intent_before_pipeline():
    authority = build_production_execution_authority(
        FakePipeline(mode="live"),
        mode="live",
        canonical_gate=RejectingGate(),
    )
    with pytest.raises(ProductionExecutionAuthorityError):
        authority.propose(intent)
    assert pipeline.proposed == []

def test_live_authority_revalidates_pending_intent_before_confirm():
    pipeline = FakePipeline(mode="live", pending_intent=intent)
    authority = build_production_execution_authority(
        pipeline, mode="live", canonical_gate=RejectingGate()
    )
    with pytest.raises(ProductionExecutionAuthorityError):
        authority.confirm_and_execute("approval-1")
    assert pipeline.confirmed == []

def test_paper_authority_preserves_noncanonical_paper_semantics():
    pipeline = FakePipeline(mode="paper")
    authority = build_production_execution_authority(pipeline, mode="paper")
    result = authority.propose(intent)
    assert result is pipeline.proposal_result
```

- [ ] **Step 2: Run the focused test and verify the expected RED failure**

Run:

```bash
rtk pytest tests/test_c08_execution_governance.py -q
```

Expected: collection/import failure because `production_execution_authority` does not yet exist.

- [ ] **Step 3: Implement the minimal authority**

Implement:

```python
class ProductionExecutionAuthorityError(RuntimeError): ...

@dataclass(frozen=True)
class ProductionExecutionAuthority:
    pipeline: Any
    mode: str
    canonical_gate: Any | None = None

    def propose(self, intent, *, trace_id=None):
        self._validate_production_intent(intent)
        return self.pipeline.propose(intent, trace_id=trace_id)

    def confirm_and_execute(self, approval_id, *, trace_id=None):
        intent = _resolve_pending_intent(self.pipeline, approval_id)
        self._validate_production_intent(intent)
        return self.pipeline.confirm_and_execute(approval_id, trace_id=trace_id)
```

`_validate_production_intent` must use the existing C07 gate for `live` and
`testnet`; a missing gate must fail closed with
`ProductionCanonicalTradeIntentGate(None)`. Paper/dry-run modes delegate without
canonical admission. Missing pending intent in a production confirmation must
fail closed.

- [ ] **Step 4: Run the focused tests and verify GREEN**

Run:

```bash
rtk pytest tests/test_c08_execution_governance.py -q
```

Expected: the authority tests pass.

### Task 2: Route the normal event ingress and application confirmations

**Files:**
- Modify: `src/sigforge/application/execution_handler.py`
- Modify: `src/sigforge/application/factory.py`
- Modify: `src/sigforge/application/confirm_outcome.py`
- Modify: `src/sigforge/application/trade_service.py`
- Test: `tests/test_c08_execution_governance.py`

**Interfaces:**
- Consumes: `ProductionExecutionAuthority` from Task 1.
- Produces: `SigForgeApp.execution_authority`; `ExecutionIntentHandler` delegates proposal and normal confirmation to the authority.

- [ ] **Step 1: Add failing wiring tests**

```python
def test_execution_handler_uses_authority_for_live_intent():
    handler = ExecutionIntentHandler(
        pipeline,
        mode="live",
        production_canonical_gate=AcceptingGate(),
    )
    await handler.handle(trade_intent_event)
    assert pipeline.proposed == [intent]

def test_live_explicit_auto_confirm_is_rejected_for_open_intent():
    result = await trade_service.trade(
        "BTC/USDT", auto_confirm=True, exit_plan=valid_exit_plan
    )
    assert "HITL" in result.message
    assert pipeline.confirmed == []
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
rtk pytest tests/test_c08_execution_governance.py -q
```

Expected: failures showing the handler still calls `pipeline.propose` directly and the generic TradeService path still confirms an OPEN intent.

- [ ] **Step 3: Wire the authority**

Update `ExecutionIntentHandler` to accept an optional authority or construct one
from its pipeline, mode, and canonical gate; call `authority.propose`.

Add an optional `execution_authority` field to `SigForgeApp`. Live/testnet
factories must build it with their existing `production_canonical_gate`;
paper/dry-run factories may build it without a canonical gate. Pass the same
authority to `ExecutionIntentHandler`.

Update `confirm_and_ensure_outcome` and the normal `TradeService` confirmation
branch to call `app.execution_authority.confirm_and_execute`, preserving the
existing outcome publication and ledger behavior.

Add an application-layer guard for `live`/`testnet` OPEN_LONG, OPEN_SHORT, ADD
and REVERSE when generic `auto_confirm=True` is requested. Return a failed
`TradeResult`/`OrderResult` before confirmation; do not change
`approval_policy.py` or Layer 5.

- [ ] **Step 4: Run the focused wiring tests**

Run:

```bash
rtk pytest tests/test_c08_execution_governance.py -q
```

Expected: all C08 authority, handler, confirmation, and auto-confirm tests pass.

### Task 3: Add bypass classification and regression coverage

**Files:**
- Modify: `tests/test_c08_execution_governance.py`
- Create: `tests/test_c08_bypass_classification.py`

**Interfaces:**
- Consumes: existing Pilot, Experiment, NativeFallback, Emergency close, Research Advisory, Simulation, Replay, and direct Binance paths.
- Produces: explicit tests documenting `allowed`, `isolated`, or `forbidden` classification without invoking live/testnet/Binance.

- [ ] **Step 1: Write failing classification assertions**

```python
def test_pilot_is_independent_human_authority():
    assert classify_c08_path("pilot") == "isolated_human"

def test_experiment_is_independent_experimental_authority():
    assert classify_c08_path("experiment") == "isolated_experimental"

def test_research_and_replay_are_non_production():
    assert classify_c08_path("research_advisory") == "paper_only"
    assert classify_c08_path("backtest") == "offline_only"

def test_emergency_close_is_not_strategy_fallback():
    assert classify_c08_path("emergency_close") == "emergency_protection"
```

- [ ] **Step 2: Run RED**

Run:

```bash
rtk pytest tests/test_c08_bypass_classification.py -q
```

Expected: failure because the classification helper and explicit registry do not yet exist.

- [ ] **Step 3: Implement the smallest explicit classification helper**

Add a pure application-level classification function or immutable mapping for
the eleven C08 bypass IDs. It must not route, delete, or mutate any producer;
it only returns the governance class used by tests and audit output.

- [ ] **Step 4: Run GREEN**

Run:

```bash
rtk pytest tests/test_c08_bypass_classification.py -q
```

Expected: all classification assertions pass without starting any runtime.

### Task 4: Cross-phase and safety verification

**Files:**
- No additional source files.

- [ ] **Step 1: Run C08 and C06/C07/C07-R focused regressions**

```bash
rtk pytest \
  tests/test_c08_execution_governance.py \
  tests/test_c08_bypass_classification.py \
  tests/test_c06_strategy_decision_to_trade_intent.py \
  tests/test_c07_production_canonical_gate.py \
  tests/test_c07r_production_provenance_assembly.py \
  tests/test_core_convergence_foundation.py \
  tests/test_core_convergence_remediation.py \
  tests/governance -q
```

- [ ] **Step 2: Run compile and static checks**

```bash
rtk python -m compileall -q src tests
rtk git diff --check
rtk git diff -- src/sigforge/layer5_execution/
```

Expected: compile succeeds, diff check succeeds, and Frozen Zone diff is empty.

- [ ] **Step 3: Verify safety invariants**

Read-only checks must confirm:

```text
No Binance API call
No testnet/Mainnet order
No REAL_TRADING_ELIGIBLE mutation
No legacy-to-canonical mapping
No synthetic authority
No C07 semantic regression
No Frozen Zone modification
```

- [ ] **Step 4: Record final state without commit**

Run:

```bash
rtk git status --short
rtk git diff --name-only
```

Report exact changed files, test results, any full-suite timeout as
`FULL SUITE = NOT COMPLETED`, and state `NO COMMIT / NO PUSH`.
