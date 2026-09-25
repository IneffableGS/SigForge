# M2 Canonical Research Runtime Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不触碰 Candidate、Certification、Production Authority 或 Frozen Zone 的前提下，落地 ResearchUnit admission、ValidationRun → canonical ResearchResult、append-only ResearchResultStore，并在现有 EvidencePackage candidate-boundary 冲突处 fail-closed 停止。

**Architecture:** 复用现有 `ResearchRun` / `ResearchRunStore` / `DatasetIdentity` / `HypothesisIdentity` 作为上游事实源。新增一个 immutable ResearchUnit contract/resolver、独立的 canonical ResearchResult contract/adapter/store；Evidence handoff 只增加一个显式阻断 adapter，不修改 EvidencePackage schema，不伪造 candidate。

**Tech Stack:** Python 3.x、Pydantic v2、dataclasses、现有 canonical serialization、pytest、tmp_path。

**Spec:** `docs/superpowers/specs/2026-09-22-m2-canonical-research-runtime-design.md`

## Global Constraints

- 只修改 M2 contract、resolver、adapter、store 与对应 tests。
- 禁止修改 `src/sigforge/layer5_execution/`、OMS、Execution Truth、Ledger、Reconciliation、Binance、live preflight、small_live、soak_demo、secrets。
- 不创建 `ResearchUnitV2`、`ResearchResultV2`、Candidate 新类型、Strategy 新类型、registry、event bus 或 DI framework。
- 不修改 `run_validation()` 统计与生命周期语义；adapter 只读 `ValidationRun`。
- 缺失、未知、歧义、fingerprint mismatch、provenance mismatch 一律 BLOCK/fail-closed。
- ResearchResult 不得直接产生 EvidencePackage、QualificationResult、Candidate 或 Certification。
- 所有新生产函数必须先有失败测试，再写最小实现。
- 不运行真实 research、collector、Binance、mainnet、scheduler。
- 不提交或覆盖既有 dirty 文件；git add 若需要只能指定本计划新增文件。

---

### Task 1: ResearchUnit contract and read-only resolver

**Files:**
- Create: `src/sigforge/contracts/research_unit.py`
- Create: `src/sigforge/application/research_unit_resolver.py`
- Test: `tests/test_m2_research_unit.py`

**Interfaces:**
- `ResearchUnit`：immutable Pydantic model，暴露 `research_unit_ref`、lock/identity fingerprints、hypothesis identity、dataset declaration/ref、universe、timeframes、cost/evaluation contract、economic unit version、lifecycle 与 metadata。
- `ResearchUnit.canonical_payload()`：只包含 identity-bearing semantic fields，不包含 producer/time/path。
- `ResearchUnit.research_unit_identity_sha256` 必须与 artifact 声明的 canonical identity payload 相符。
- `resolve_research_unit(lock_path, *, admission_path=None, dataset_root=None) -> ResearchUnit`：读取并验证 lock/admission；失败抛出 `ResearchUnitResolutionError`，错误字符串包含机器可读原因。

- [ ] **Step 1: Write failing contract tests**

```python
def test_locked_research_unit_identity_excludes_metadata(tmp_path):
    lock = write_locked_fixture(tmp_path)
    first = resolve_research_unit(lock)
    second = resolve_research_unit(lock, admission_path=None)
    assert first.research_unit_identity_sha256 == second.research_unit_identity_sha256

def test_unlocked_unit_is_blocked(tmp_path):
    lock = write_locked_fixture(tmp_path, lock_state="NOT_LOCKED")
    with pytest.raises(ResearchUnitResolutionError, match="RESEARCH_UNIT_NOT_ADMITTED"):
        resolve_research_unit(lock)

def test_lock_hash_or_identity_mismatch_is_blocked(tmp_path):
    lock = write_locked_fixture(tmp_path)
    mutate_json(lock, "lock_sha256", "0" * 64)
    with pytest.raises(ResearchUnitResolutionError, match="LOCK_FINGERPRINT_MISMATCH"):
        resolve_research_unit(lock)

def test_missing_dataset_declaration_is_blocked(tmp_path):
    lock = write_locked_fixture(tmp_path)
    mutate_json(lock, "dataset_refs", [])
    with pytest.raises(ResearchUnitResolutionError, match="DATASET_DECLARATION_MISSING"):
        resolve_research_unit(lock)
```

- [ ] **Step 2: Run RED**

Run: `pytest tests/test_m2_research_unit.py -q`

Expected: FAIL because the contract and resolver do not exist.

- [ ] **Step 3: Implement the smallest contract/resolver**

Use the repository’s canonical JSON serialization and existing `is_hex64` semantics. Verify:

1. `lock_type/schema_version`, `identity_state=FROZEN`, `classification_state=FINAL`, `lock_state=LOCKED`.
2. self-excluded `lock_sha256` and declared `identity_sha256`.
3. non-empty hypothesis, dataset declaration, evaluation contract, timeframe, and lifecycle.
4. admission hash/binding when an admission artifact is supplied.
5. declared dataset refs are safe relative paths; when `dataset_root` is supplied, every declared file must exist. Do not equate declaration fingerprint with byte-level `DatasetIdentity`.

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/test_m2_research_unit.py -q`

Expected: PASS.

- [ ] **Step 5: Run targeted existing governance tests**

Run: `pytest tests/governance/test_research_unit_identity_timing.py tests/test_hg13_dataset_hypothesis.py -q`

Expected: PASS with no changes to existing governance semantics.

---

### Task 2: Canonical ResearchResult contract and ValidationRun adapter

**Files:**
- Create: `src/sigforge/contracts/research_result.py`
- Create: `src/sigforge/application/research_result_adapter.py`
- Test: `tests/test_m2_research_result.py`

**Interfaces:**
- `ResearchResult`：immutable canonical model；`research_result_id` 是由 schema version、run id、trace binding、validation contract 与 measurement payload 计算的 content address。
- `ResearchResult.from_validation_run(validation_run, *, research_run, validation_contract_ref, validation_trace_ids, injected_measurement=False, measurement_source_fingerprint="", returns_ref="", returns_fingerprint="", edge_metrics=None, oos_artifact_refs=None, ir=None, sharpe=None, max_drawdown=None, calmar=None, producer_identity, produced_at_utc="") -> ResearchResult`
- `ResearchResult.measurement_status`：`MEASURED | KILLED | BACKLOG | SKIPPED | BLOCKED`。
- `ResearchResult.canonical_payload()` 排除 `produced_at_utc` 与 `producer_identity`；缺失 metric 保持 `None`，不转零。

- [ ] **Step 1: Write failing adapter/identity tests**

```python
@pytest.mark.parametrize(("gate", "status"), [
    ("passed", "MEASURED"),
    ("killed", "KILLED"),
    ("backlog", "BACKLOG"),
    ("skipped", "SKIPPED"),
])
def test_validation_run_status_maps_without_remeasurement(gate, status, run):
    validation = ValidationRun(
        hypothesis_id="hyp-1", measured=0 if gate == "skipped" else 1,
        gate_status=gate, judgment=None, ic_mean=None,
        normalized_ic_mean=None, sample_n=0, status_after=None,
        reason_primary=None, skipped_reason="no_ic_points" if gate == "skipped" else "",
    )
    result = ResearchResult.from_validation_run(
        validation, research_run=run, validation_contract_ref="claim-policy-v1",
        validation_trace_ids=("trace-1",), producer_identity="test",
    )
    assert result.measurement_status == status
    assert result.ic_mean is None
    assert result.sample_count == 0

def test_metadata_only_change_keeps_research_result_id(result):
    changed = result.model_copy(update={"producer_identity": "other", "produced_at_utc": "later"})
    assert changed.research_result_id == result.research_result_id

def test_measurement_payload_change_changes_research_result_id(result):
    changed = result.model_copy(update={"ic_mean": 0.01})
    assert changed.research_result_id != result.research_result_id

def test_injected_measurement_requires_trace_and_source_fingerprint(run):
    with pytest.raises(ResearchResultAdapterError, match="INJECTED_SOURCE_FINGERPRINT_MISSING"):
        ResearchResult.from_validation_run(
            validation_run, research_run=run,
            validation_contract_ref="claim-policy-v1",
            validation_trace_ids=(), injected_measurement=True,
            producer_identity="test",
        )
```

- [ ] **Step 2: Run RED**

Run: `pytest tests/test_m2_research_result.py -q`

Expected: FAIL because the canonical contract and adapter do not exist.

- [ ] **Step 3: Implement contract and pure adapter**

Validate run id, unit binding, dataset fingerprint, non-empty validation contract and trace. Map `ValidationRun` fields verbatim; do not call measurement functions, ledgers, gates, or lifecycle writers. Reject `BLOCKED` persistence later, but preserve it as a diagnostic model state.

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/test_m2_research_result.py -q`

Expected: PASS.

- [ ] **Step 5: Run legacy research evaluation tests**

Run: `pytest tests/test_research_evaluation.py tests/test_validation_runner.py -q`

Expected: PASS; legacy `layer7_evolution.alpha.research_evaluation.ResearchResult` remains unchanged.

---

### Task 3: Append-only ResearchResultStore

**Files:**
- Create: `src/sigforge/application/research_result_store.py`
- Modify: `src/sigforge/contracts/research_result.py` only if serialization helper is required by Task 2 tests.
- Test: `tests/test_m2_research_result_store.py`

**Interfaces:**
- `ResearchResultStore.from_root(root) -> ResearchResultStore`
- `save(result) -> Path`
- `find_by_id(research_result_id) -> ResearchResult`
- `find_by_run_and_trace(research_run_id, trace_ids) -> ResearchResult` (exactly one match; zero/ambiguous fail closed)
- malformed/unknown kind/blocked artifacts are invisible.

- [ ] **Step 1: Write failing store tests**

```python
def test_round_trip_and_same_payload_idempotency(tmp_path, result):
    store = ResearchResultStore.from_root(tmp_path)
    first = store.save(result)
    assert store.save(result) == first
    assert store.find_by_id(result.research_result_id) == result

def test_same_id_different_payload_is_conflict(tmp_path, result):
    store = ResearchResultStore.from_root(tmp_path)
    store.save(result)
    changed = result.model_copy(update={"ic_mean": 0.2})
    with pytest.raises(ResearchResultStoreError, match="RESULT_ID_CONFLICT"):
        store.save(changed)

def test_malformed_unknown_and_blocked_artifacts_are_hidden(tmp_path, result):
    store = ResearchResultStore.from_root(tmp_path)
    write_json(tmp_path / "bad.json", {"kind": "research_result", "result": {}})
    write_json(tmp_path / "unknown.json", {"kind": "other", "result": result.model_dump()})
    write_json(tmp_path / "blocked.json", {"kind": "research_result_block", "result": result.artifact_payload()})
    with pytest.raises(ResearchResultStoreError, match="RESEARCH_RESULT_NOT_FOUND"):
        store.find_by_id(result.research_result_id)

def test_duplicate_run_trace_is_ambiguous(tmp_path, result):
    store = ResearchResultStore.from_root(tmp_path)
    store.save(result)
    second = result.model_copy(update={"validation_contract_ref": "other-contract"})
    store.save(second)
    with pytest.raises(ResearchResultStoreError, match="RESEARCH_RESULT_AMBIGUOUS"):
        store.find_by_run_and_trace(result.research_run_id, result.validation_trace_ids)
```

- [ ] **Step 2: Run RED**

Run: `pytest tests/test_m2_research_result_store.py -q`

Expected: FAIL because the store does not exist.

- [ ] **Step 3: Implement append-only canonical store**

Use `kind="research_result"`, canonical JSON, explicit result id/fingerprint verification, no overwrite, same-id same-payload idempotency, and exact-match lookup for Evidence binding. Do not add a generic storage framework.

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/test_m2_research_result_store.py -q`

Expected: PASS.

- [ ] **Step 5: Run existing canonical store tests**

Run: `pytest tests/test_hg13_research_run_store.py tests/test_qualification_result.py -q`

Expected: PASS.

---

### Task 4: Evidence boundary audit and fail-closed handoff

**Files:**
- Create: `src/sigforge/application/research_result_evidence.py`
- Test: `tests/test_m2_evidence_boundary.py`

**Interfaces:**
- `ResearchEvidenceHandoffError(RuntimeError)`
- `build_evidence_package_from_research_result(result, *, result_store, candidate_id=None, **existing_producer_args) -> EvidencePackage`

- [ ] **Step 1: Write failing boundary test**

```python
def test_research_result_cannot_create_candidate_bound_evidence(result, store):
    with pytest.raises(ResearchEvidenceHandoffError, match="CANDIDATE_BOUNDARY_REQUIRED"):
        build_evidence_package_from_research_result(
            result, result_store=store, candidate_id=None,
        )
```

- [ ] **Step 2: Run RED**

Run: `pytest tests/test_m2_evidence_boundary.py -q`

Expected: FAIL because the M2 handoff function does not exist.

- [ ] **Step 3: Implement explicit fail-closed boundary**

Resolve `result_store.find_by_run_and_trace()` first. If no unique result binding exists, or `candidate_id` is absent, raise `ResearchEvidenceHandoffError`. Do not synthesize a candidate id, do not modify `EvidencePackage`, and do not call certification.

- [ ] **Step 4: Run GREEN**

Run: `pytest tests/test_m2_evidence_boundary.py -q`

Expected: PASS and prove `ResearchResult → EvidencePackage` is BLOCKED by the approved candidate boundary.

- [ ] **Step 5: Stop and report Human Gate blocker**

Record as `CONFLICT-02 / UNKNOWN-04`: current EvidencePackage schema requires candidate identity and does not preserve explicit ResearchResult identity. Do not implement Qualification handoff or ResearchOrchestrator until a Human Gate approves either a research-only EvidencePackage schema or an equivalent reversible binding contract.

---

## Verification checklist

- [ ] `git diff --check`
- [ ] M2 targeted tests for Tasks 1–4
- [ ] `python -m compileall src/sigforge/contracts src/sigforge/application`
- [ ] Existing research/run/store regression tests
- [ ] Full suite attempted only after targeted tests; classify failures as M2 regression, pre-existing, dirty-worktree interaction, or environment failure.
- [ ] `git diff -- src/sigforge/layer5_execution/` remains empty.
- [ ] No Candidate, Certification, Production Authority, Strategy Registry, TradeIntent, Binance, Mainnet, collector, or scheduler activity.

## Stop condition

The implementation is intentionally incomplete at the existing EvidencePackage boundary. Completion of Evidence → Qualification → Orchestrator requires a new Human Gate decision because the current contract is candidate-bound while this task forbids Candidate creation. No implementation may use a fabricated candidate id or modify the EvidencePackage fingerprint schema implicitly.
