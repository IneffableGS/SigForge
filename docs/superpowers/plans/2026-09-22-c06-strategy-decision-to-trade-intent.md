# C06 StrategyDecision → TradeIntent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现一个只消费已持久化、已验证且可反向解析的 `StrategyDecision` 的 canonical adapter，并生成具有独立确定性 identity 与 typed provenance 的 `TradeIntent`，闭合到 `StrategyDecision → TradeIntent` 后停止。

**Architecture:** 新增独立 `StrategyDecisionToTradeIntentAdapter`，依赖 `StrategyDecisionStore`、`FoundationProvenanceResolver` 和 `StrategyDefinitionRegistry`，不进入 `StrategyIntentResolver`、TradeService 或执行层。复用现有 `DecisionProvenance` 作为唯一 provenance carrier；在 `TradeIntent` 上提供 canonical payload/fingerprint helper，legacy `strategy_source` 保留但不作为 canonical identity 输入，`valid_until` 作为 TradeIntent-specific canonical expiry 字段保留。

**Tech Stack:** Python 3.11+, Pydantic v2, dataclasses, pytest, 现有 canonical SHA-256 serialization。

**Spec:** `docs/governance/2026-09-22-core-convergence-c06-semantic-human-gate.md` and user-provided C06 implementation authorization.

## Global Constraints

- Canonical source is exactly `IntentSource.STRATEGY_DECISION`.
- `TradeIntent.intent_id` is deterministic and independent from `strategy_decision_id`.
- Adapter must resolve through `StrategyDecisionStore` and `FoundationProvenanceResolver`; all failures are fail-closed.
- Strategy identity/version come from exact-one canonical `StrategyDefinitionRegistry` resolution.
- Legacy fields (`strategy_id`, `model_version`, `candidate.strategy_id`, `evidence.model_version`) are never canonical fallbacks.
- `StrategyIntentResolver`, BYPASS-001/002/003, C07/C08, ExecutionPipeline, OMS, Binance and Frozen Zone remain untouched.
- Tests use `tmp_path`, in-memory stores or fakes only; no production artifacts or event publication.
- Do not commit, push, reset, restore, clean, stash, checkout or rebase.

---

### Task 1: Define failing C06 contract and identity tests

**Files:**
- Create: `tests/test_c06_strategy_decision_to_trade_intent.py`
- Test: `src/sigforge/contracts/intent_source.py`, `src/sigforge/contracts/provenance.py`, `src/sigforge/contracts/intent.py`, `src/sigforge/application/strategy_engine/strategy_decision_to_intent.py`

**Interfaces:**
- Consumes: existing `StrategyDecision`, `StrategyDecisionStore`, `FoundationProvenanceResolver`, `CanonicalStrategyDefinition`, `TradeIntent`.
- Produces: executable expectations for `StrategyDecisionToTradeIntentAdapter.adapt()` and `TradeIntentProvenanceResolver.resolve()`.

- [ ] **Step 1: Write the failing tests**
  - Assert happy-path OPEN conversion has `STRATEGY_DECISION`, independent deterministic `intent_id`, complete typed provenance and canonical strategy identity/version.
  - Assert missing/tampered decision, missing provenance, inactive authority, strategy-definition mismatch and legacy-only fields all reject.
  - Assert timestamp/correlation-only changes do not change canonical intent identity, while canonical field changes do.
  - Assert reverse resolver verifies fingerprint and delegates to foundation provenance without invoking execution.

- [ ] **Step 2: Run the focused tests and verify the expected RED state**

Run: `rtk pytest tests/test_c06_strategy_decision_to_trade_intent.py -q`

Expected: FAIL because `IntentSource.STRATEGY_DECISION`, the C06 adapter/resolver, typed provenance fields and deterministic TradeIntent identity are not yet implemented.

### Task 2: Add the canonical source and typed provenance carrier

**Files:**
- Modify: `src/sigforge/contracts/intent_source.py`
- Modify: `src/sigforge/contracts/provenance.py`
- Modify: `src/sigforge/contracts/intent.py`

**Interfaces:**
- Consumes: existing legacy provenance fields and Pydantic v2 model behavior.
- Produces: `IntentSource.STRATEGY_DECISION`, C06 provenance fields on `DecisionProvenance`, `TradeIntent.canonical_payload()`, `TradeIntent.computed_intent_id`.

- [ ] **Step 1: Implement the minimal typed fields**
  - Add the source enum member.
  - Add explicit strategy-decision, authority, candidate, certification and canonical strategy identity/version fields to `DecisionProvenance` without changing legacy defaults.

- [ ] **Step 2: Implement deterministic TradeIntent identity helpers**
  - Build a canonical JSON-compatible payload excluding only `intent_id`, correlation/runtime tracing and legacy `strategy_source`; normalize nested Decimal fields and retain canonical `valid_until`.
  - Hash it with the existing canonical serializer.
  - Keep arbitrary legacy intent IDs accepted for compatibility; the C06 adapter alone supplies `computed_intent_id`.

- [ ] **Step 3: Run focused contract tests**

Run: `rtk pytest tests/test_c06_strategy_decision_to_trade_intent.py tests/test_provenance_contract.py tests/test_contracts_intent.py -q`

Expected: contract tests pass except adapter-specific cases that remain RED.

### Task 3: Implement the independent canonical adapter and reverse resolver

**Files:**
- Create: `src/sigforge/application/strategy_engine/strategy_decision_to_intent.py`
- Modify: `src/sigforge/application/strategy_engine/__init__.py`

**Interfaces:**
- Consumes:
  - `StrategyDecisionStore.find_by_id(strategy_decision_id)`
  - `FoundationProvenanceResolver.resolve(strategy_decision)`
  - `StrategyDefinitionRegistry.resolve_identity_version(strategy_identity, strategy_version)`
- Produces:
  - `StrategyDecisionToTradeIntentAdapter.adapt(strategy_decision_id, symbol=...) -> TradeIntent`
  - `TradeIntentProvenanceResolver.resolve(intent) -> FoundationProvenance`
  - `CanonicalTradeIntentError` for all fail-closed rejection paths.

- [ ] **Step 1: Validate the persisted StrategyDecision**
  - Load exactly one record from `StrategyDecisionStore`.
  - Recompute ID/fingerprint from `canonical_payload()`.
  - Reject non-OPEN decisions, malformed IDs and any missing required canonical references.

- [ ] **Step 2: Resolve the complete foundation graph**
  - Call `FoundationProvenanceResolver.resolve()` and reject every exception or invalid verdict.
  - Resolve exactly one canonical Strategy Definition and require identity/version equality with the verified decision and authority.
  - Never import or call `StrategyIntentResolver`, use legacy fields, use fallbacks or publish events.

- [ ] **Step 3: Build canonical TradeIntent**
  - Map only verified decision fields into existing EntrySpec/ExitSpec.
  - Set `intent_source=IntentSource.STRATEGY_DECISION`.
  - Build the single typed `DecisionProvenance` block.
  - Construct once with a placeholder ID, compute `computed_intent_id`, then return an immutable copy with that ID.

- [ ] **Step 4: Implement reverse resolution**
  - Require source and typed provenance.
  - Resolve the StrategyDecision by ID, compare fingerprint, then delegate to `FoundationProvenanceResolver`.
  - Reject source/provenance mismatch without guessing from `strategy_id` or `model_version`.

- [ ] **Step 5: Run the focused C06 tests**

Run: `rtk pytest tests/test_c06_strategy_decision_to_trade_intent.py -q`

Expected: PASS.

### Task 4: Add foundation-only integration coverage and regression verification

**Files:**
- Modify: `tests/test_c06_strategy_decision_to_trade_intent.py`
- No production execution-layer files.

**Interfaces:**
- Consumes: existing C02–C05 offline foundation assembly fixtures.
- Produces: one end-to-end test ending at `TradeIntent` and reverse provenance.

- [ ] **Step 1: Add the offline chain test**
  - Assemble Research → EvidenceIdentityV1 → QualificationResult → Candidate → Binding → CertificationDecision → Authority → StrategyDecision using `tmp_path`.
  - Persist the StrategyDecision, adapt it, reverse-resolve it, and assert no execution/event bus object is touched.

- [ ] **Step 2: Run C06 and relevant C02–C05 regressions**

Run: `rtk pytest tests/test_c06_strategy_decision_to_trade_intent.py tests/test_core_convergence_foundation.py tests/test_core_convergence_remediation.py tests/test_strategy_intent_adapter.py -q`

Expected: PASS.

### Task 5: Final verification

**Files:** None.

- [ ] **Step 1: Compile Python sources**

Run: `rtk python -m compileall -q src tests`

Expected: exit 0.

- [ ] **Step 2: Check formatting and scope**

Run: `rtk git diff --check`

Expected: no output and exit 0.

- [ ] **Step 3: Verify safety boundary**
  - Confirm Frozen Zone diff is zero.
  - Confirm no `TRADE_INTENT` publication, `ExecutionPipeline`, OMS, Binance or production artifact was added.
  - Confirm `REAL_TRADING_ELIGIBLE` is unchanged.

- [ ] **Step 4: Report PASS/FAIL/NOT RUN explicitly**
  - Do not commit or push.
  - Stop at `StrategyDecision → TradeIntent`.
