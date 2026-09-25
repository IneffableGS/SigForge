# M2 Evidence Boundary Migration Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不改变 Candidate-bound EvidencePackage、QualificationResult 语义或 Frozen Zone 的前提下，新增独立、可验证的 ResearchEvidence contract。

**Architecture:** ResearchEvidence 是 ResearchResult 的 research-only provenance/input 投影，拥有独立 schema、identity 和 append-only store。Qualification handoff 只验证 ResearchEvidence 并调用现有 qualification producer；Candidate formation、Certification 和 Execution 保持独立边界。

**Tech Stack:** Python 3.x、Pydantic v2、现有 canonical serialization、pytest、临时目录测试。

**Spec:** `docs/superpowers/specs/2026-09-22-m2-evidence-boundary-design.md`

## Global Constraints

- 不修改 `src/sigforge/contracts/evidence_package.py` 或其 fingerprint semantics。
- 不创建 Candidate、Certification、Production Authority、StrategyDecision、TradeIntent 或 Execution artifact。
- 不修改 `run_validation()`、legacy `ResearchResult` 或 `src/sigforge/layer5_execution/`。
- 缺失、未知、歧义、fingerprint mismatch、provenance mismatch 一律 fail-closed。
- 不从 run、trace、metrics 或 caller 字符串猜测 `research_result_id`。
- 先写失败测试，再写最小实现；每个任务独立验证。

### Task 1: ResearchEvidence canonical contract

**Files:**
- Create: `src/sigforge/contracts/research_evidence.py`
- Test: `tests/test_m2_research_evidence.py`

**Interfaces:**
- `ResearchEvidence`：immutable Pydantic model。
- `ResearchEvidence.canonical_payload() -> dict[str, Any]`
- `ResearchEvidence.research_evidence_id -> str`
- `ResearchEvidence.from_research_result(result: ResearchResult, *, producer_identity: str, produced_at_utc: str = "") -> ResearchEvidence`

- [ ] Step 1: Write tests for required fields and identity payload.
- [ ] Step 2: Verify tests fail because the contract does not exist.
- [ ] Step 3: Implement the model with `fingerprint_target="research_evidence_v1"`.
- [ ] Step 4: Exclude producer/time/path from canonical identity.
- [ ] Step 5: Require `research_result_id == research_result_fingerprint` for the loaded canonical result.
- [ ] Step 6: Run `rtk pytest -q tests/test_m2_research_evidence.py`.

### Task 2: ResearchEvidence builder and store

**Files:**
- Create: `src/sigforge/application/research_evidence_builder.py`
- Create: `src/sigforge/application/research_evidence_store.py`
- Test: `tests/test_m2_research_evidence_provenance.py`

**Interfaces:**
- `build_research_evidence(research_result_id: str, *, result_store: ResearchResultStore, producer_identity: str, produced_at_utc: str = "") -> ResearchEvidence`
- `ResearchEvidenceStore.from_root(root) -> ResearchEvidenceStore`
- `ResearchEvidenceStore.save(evidence) -> Path`
- `ResearchEvidenceStore.find_by_id(research_evidence_id) -> ResearchEvidence`
- `ResearchEvidenceStore.find_by_result_id(research_result_id) -> ResearchEvidence`

- [ ] Step 1: Add tests for exact result-ID lookup, malformed artifacts, unknown kinds, same-ID idempotency, and same-ID conflict.
- [ ] Step 2: Add tests for run, unit, hypothesis, dataset, trace, contract, and fingerprint mismatch.
- [ ] Step 3: Verify the tests fail before implementation.
- [ ] Step 4: Load the result only through `ResearchResultStore.find_by_id()`.
- [ ] Step 5: Copy canonical result fields without recomputation or caller overrides.
- [ ] Step 6: Implement independent `kind="research_evidence"` persistence.
- [ ] Step 7: Run `rtk pytest -q tests/test_m2_research_evidence_provenance.py`.

### Task 3: Qualification provenance adapter

**Files:**
- Create: `src/sigforge/application/research_evidence_qualification.py`
- Test: `tests/test_m2_research_evidence_qualification.py`

**Interfaces:**
- `verify_research_evidence_for_qualification(research_evidence_id: str, *, evidence_store: ResearchEvidenceStore, expected_research_run_id: str | None = None, expected_dataset_identity_fingerprint: str | None = None) -> ResearchEvidence`
- `build_qualification_from_research_evidence(research_evidence: ResearchEvidence, *, qualification_kwargs: dict[str, Any]) -> QualificationResult | None`

- [ ] Step 1: Test that missing evidence blocks.
- [ ] Step 2: Test that ResearchEvidence identity mismatch blocks.
- [ ] Step 3: Test missing criterion → `NOT_RUN`.
- [ ] Step 4: Test artifact hash mismatch → `FAIL`.
- [ ] Step 5: Test all existing criteria PASS can produce `QUALIFIED` only through `build_qualification_result()`.
- [ ] Step 6: Ensure the adapter never writes PASS, QUALIFIED, Candidate, or Certification itself.
- [ ] Step 7: Run `rtk pytest -q tests/test_m2_research_evidence_qualification.py`.

### Task 4: Legacy AlphaEvidence compatibility adapter

**Files:**
- Create: `src/sigforge/application/legacy_alpha_evidence_adapter.py`
- Test: `tests/test_m2_alpha_evidence_migration.py`

**Interfaces:**
- `adapt_legacy_alpha_evidence(evidence: AlphaEvidence, *, research_result_id: str, result_store: ResearchResultStore, producer_identity: str, produced_at_utc: str = "") -> ResearchEvidence`

- [ ] Step 1: Test missing explicit `research_result_id` blocks.
- [ ] Step 2: Test trace, hypothesis, window source, and measurement mismatch blocks.
- [ ] Step 3: Test a matching explicit result ID produces ResearchEvidence.
- [ ] Step 4: Ensure no run/trace/metrics guessing path exists.
- [ ] Step 5: Keep unresolvable legacy AlphaEvidence outside the canonical ResearchEvidence store.
- [ ] Step 6: Run `rtk pytest -q tests/test_m2_alpha_evidence_migration.py`.

### Task 5: Boundary and regression verification

**Files:**
- Modify only if tests need explicit assertions: `tests/test_m2_evidence_boundary.py`
- Do not modify: EvidencePackage, certification, candidate, execution, collector, scheduler, Binance, or `run_validation()`.

- [ ] Step 1: Assert ResearchEvidence cannot enter `evaluate_evidence_package()`.
- [ ] Step 2: Assert ResearchEvidence alone cannot call `form_candidate()`.
- [ ] Step 3: Run M2 tests and existing qualification/certification tests.
- [ ] Step 4: Run `rtk python -m compileall -q src tests`.
- [ ] Step 5: Run `rtk git diff --check`.
- [ ] Step 6: Verify `rtk git diff --stat -- src/sigforge/layer5_execution/` is empty.
- [ ] Step 7: If full suite is attempted and interrupted, report `FULL SUITE = INCONCLUSIVE`.

## Stop condition

After the design is implemented and verified, stop before Candidate formation, Certification, Production Authority, TradeIntent, or Execution changes. Any request to alter Candidate-bound EvidencePackage schema/fingerprint requires a new Human Gate and a separate migration design.
