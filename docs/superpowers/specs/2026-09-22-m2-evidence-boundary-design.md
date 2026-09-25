# HG-M2-EVIDENCE-DESIGN REPORT

状态：`HG-M2-EVIDENCE-DESIGN READY`  
范围：设计、决策登记、迁移计划；不包含实现授权。

## 1. Baseline

- **FACT** — HEAD：`e458222b53bb6f26913bd720153457ba437afb7e`。
- **FACT** — branch：`master`。
- **FACT** — `origin/master`：`612954d3440e6c5e2f93ca3906cbde2fa0eaa174`。
- **FACT** — 工作树包含既有 modified/untracked 工作；本设计不清理、覆盖、回滚或删除。
- **FACT** — `src/sigforge/layer5_execution/` 当前 diff 为空。
- **FACT** — 当前已实现并验证到 `ResearchResultStore`。
- **FACT** — Full suite 先前因长时间无输出中断，状态为 `INCONCLUSIVE`，不能宣称通过。

## 2. Approved Decisions

以下四项来自本次 Human Gate 指令，均标记为 **APPROVED DESIGN**：

| Gate | 决策 |
|---|---|
| HG-M2-E01 | 允许独立的 Research-only Evidence；不得创建 Candidate、Certification、Production Authority、TradeIntent 或 Execution。 |
| HG-M2-E02 | ResearchResult 必须以显式 `research_result_id` / fingerprint 进入 provenance；不得以 run、trace、metrics 反推 result。 |
| HG-M2-E03 | 允许 `ResearchResult → ResearchEvidence → QualificationResult → Candidate`；QualificationResult 可在 Candidate 前持久化；`form_candidate()` 保持独立边界。 |
| HG-M2-E04 | 允许 Evidence 语义版本化迁移，但不得重解释或破坏现有 Candidate-bound EvidencePackage。 |

## 3. ResearchEvidence Contract

**NEW CONTRACT / APPROVED DESIGN**：新增独立 `ResearchEvidence`，不修改 `EvidencePackage`。

建议字段：

```text
research_evidence_id
research_result_id
research_result_fingerprint
research_run_id
research_unit_ref
hypothesis_ref
dataset_identity_fingerprint
validation_trace_ids
validation_contract_ref
measurement_status
sample_count
returns_ref
returns_fingerprint
oos_artifact_refs
edge_metrics
window_returns_source
measurement_source_fingerprint
evidence_fingerprints
injected_measurement
skip_or_failure_reason
schema_version
producer_identity
produced_at_utc
```

**APPROVED DESIGN**：

- `research_result_id` 是 ResearchResult 的 canonical provenance anchor。
- `research_result_fingerprint` 必须与已加载 ResearchResult 的 canonical identity 一致。
- 缺失、格式错误、任意 binding mismatch 均为 `BLOCK`。
- 不包含 `candidate_id`、certification status、production authority、TradeIntent 或 execution identity。

## 4. Identity / Fingerprint

**NEW CONTRACT / PROPOSAL FOR IMPLEMENTATION**：

`ResearchEvidence` 的 identity payload 应包含：

```text
fingerprint_target = "research_evidence_v1"
research_result_id
research_result_fingerprint
research_run_id
research_unit_ref
hypothesis_ref
dataset_identity_fingerprint
validation_trace_ids
validation_contract_ref
measurement_status
sample_count
returns_ref
returns_fingerprint
oos_artifact_refs
edge_metrics
window_returns_source
measurement_source_fingerprint
evidence_fingerprints
injected_measurement
skip_or_failure_reason
```

排除：

```text
producer_identity
produced_at_utc
filesystem path
temporary artifact location
```

语义：

- **APPROVED DESIGN** — ResearchResult canonical 内容变化必须改变 ResearchEvidence identity。
- **APPROVED DESIGN** — producer/time/path 变化不得改变 identity。
- **APPROVED DESIGN** — 不允许从 run、trace 或 metrics 重新计算/猜测 `research_result_id`。
- **EXISTING CONTRACT** — `ResearchResult.research_result_id` 仍由现有 `ResearchResult.canonical_payload()` 计算；本设计不修改它。

## 5. Provenance

**NEW CONTRACT / APPROVED DESIGN**：

ResearchEvidence builder 只能从 canonical `ResearchResultStore` 读取已验证 artifact：

```text
research_result_id
  → ResearchResultStore.find_by_id()
  → exact ResearchResult
  → ResearchEvidence
```

验证必须覆盖：

```text
result id / fingerprint
research_run_id
research_unit_ref
hypothesis_ref
dataset_identity_fingerprint
validation_trace_ids
validation_contract_ref
window_returns_source
measurement/evidence fingerprints
```

**FACT** — 当前 `ResearchResultStore.find_by_run_and_trace()` 只按 run + trace 查找，且测试已证明会产生 ambiguity。  
**APPROVED DESIGN** — 新 ResearchEvidence 不得使用该组合推测 ResearchResult；必须显式持有并解析 result ID。

## 6. ResearchEvidence → Qualification

现有实际 producer 消费：

```text
claim
OOS
robustness
replication
multiplicity
```

因此新路径应为：

```text
ResearchEvidence
  → provenance / input resolver
  → existing qualification artifact resolver
  → build_qualification_result()
  → QualificationResultStore
```

- **EXISTING CONTRACT** — 缺 criterion artifact → `NOT_RUN`。
- **EXISTING CONTRACT** — artifact hash mismatch → `FAIL`。
- **EXISTING CONTRACT** — `CLAIMED + locked unit + four criteria PASS` 才能得到 `QUALIFIED`。
- **APPROVED DESIGN** — ResearchEvidence 只能提供 provenance/input，不能直接制造 PASS 或 QUALIFIED。
- **APPROVED DESIGN** — 不复制 qualification 判定逻辑，不改变 QualificationResult semantics。

## 7. Qualification → Candidate

```text
QualificationResult
  → form_candidate()
  → CandidateRegistry
```

- **FACT** — `form_candidate()` 消费 persisted、可验证且 `QUALIFIED` 的 QualificationResult。
- **FACT** — `form_candidate()` 不消费 ResearchResult，也不直接消费 EvidencePackage。
- **APPROVED DESIGN** — Candidate formation 继续保持独立 Human Gate/formation boundary。
- **APPROVED DESIGN** — ResearchEvidence alone 永远不能形成 Candidate。
- **APPROVED DESIGN** — 本阶段不由 ResearchOrchestrator 自动调用 `form_candidate()`。

## 8. Candidate-bound EvidencePackage

**EXISTING CONTRACT / PRESERVED**：

```text
candidate_id required
candidate-bound identity
existing fingerprint semantics
existing certification semantics
```

- **FACT** — `candidate_id` 参与现有 EvidencePackage canonical fingerprint。
- **FACT** — 现有 certification authority 读取 candidate-bound EvidencePackage。
- **APPROVED DESIGN** — 不把 `candidate_id=null` 当作 research-only 兼容方案。
- **APPROVED DESIGN** — 不修改 `src/sigforge/contracts/evidence_package.py`。
- **APPROVED DESIGN** — ResearchEvidence 不得被旧 EvidencePackage consumer 隐式接受。

## 9. Certification Boundary

```text
ResearchEvidence ──X──> Certification

Candidate
  + QualificationResult
  + Candidate-bound EvidencePackage
  + certification criteria
  → existing Certification authority
```

- **EXISTING CONTRACT** — Certification 继续验证 candidate-bound package、qualification ref 和 certification criteria。
- **APPROVED DESIGN** — Research-only artifact 不得直接产生 CertificationDecision。
- **APPROVED DESIGN** — 不创建 Certification、Production Authority、StrategyDecision、TradeIntent 或 Execution artifact。

## 10. AlphaEvidence Migration

**FACT** — 当前 AlphaEvidence 不包含 `research_result_id`、ResearchResult fingerprint、ResearchRun、validation contract 或 dataset identity。

因此：

- **APPROVED DESIGN** — AlphaEvidence 继续作为 legacy/compatibility envelope。
- **APPROVED DESIGN** — 不直接把旧 AlphaEvidence 重命名为 canonical ResearchEvidence。
- **PROPOSAL** — 若未来需要迁移，adapter 必须显式接收 `research_result_id`，从 ResearchResultStore 读取结果，再核对 AlphaEvidence 的 trace、hypothesis、window source 和可用测量字段。
- **BLOCKER** — 缺显式 result ID 时不得迁移；不得从 run/trace/metrics 猜测。
- **APPROVED DESIGN** — 无法无损迁移的旧 AlphaEvidence 保持 legacy，不进入 ResearchEvidence canonical store。

## 11. Legacy Compatibility

### Old

```text
EvidencePackage v1
candidate-bound
```

### New

```text
ResearchEvidence v1
research-only
```

- **APPROVED DESIGN** — Old artifacts 继续由既有 `EvidencePackage.load()` 读取。
- **APPROVED DESIGN** — New artifacts 使用独立 `kind`、独立 schema version、独立 store。
- **APPROVED DESIGN** — 不回写、重指纹或重解释旧 EvidencePackage。
- **APPROVED DESIGN** — 新 ResearchEvidence 不暴露给旧 Certification consumer。
- **PROPOSAL** — 迁移采用 additive forward path；回滚方式是停止读取新 kind，保留旧 artifacts 不变。

## 12. Test Plan

### ResearchEvidence identity

- same ResearchResult + metadata-only change → same ID
- different ResearchResult → different ID
- different validation contract → different ID
- different dataset identity → different ID
- different trace binding → different ID
- missing/mismatched ResearchResult ID/fingerprint → `BLOCK`

### Provenance

- run mismatch → `BLOCK`
- dataset mismatch → `BLOCK`
- trace mismatch → `BLOCK`
- contract mismatch → `BLOCK`
- window source mismatch → `BLOCK`
- missing measurement/evidence fingerprint → `BLOCK`

### Qualification

- missing criterion → `NOT_RUN`
- artifact hash mismatch → `FAIL`
- all required criteria PASS → `QUALIFIED`
- ResearchEvidence alone → never `QUALIFIED`

### Candidate / Certification / Safety

- ResearchEvidence alone → never Candidate
- QualificationResult → independent `form_candidate()` boundary
- ResearchEvidence → never Certification
- Candidate-bound EvidencePackage → existing certification path
- no Execution, Binance, Mainnet, Collector, Scheduler, Production Authority or TradeIntent changes

## 13. File Change Plan

本节是后续 implementation 的计划，不是本轮实现。

### New

```text
src/sigforge/contracts/research_evidence.py
src/sigforge/application/research_evidence_builder.py
src/sigforge/application/research_evidence_store.py
src/sigforge/application/research_evidence_qualification.py
```

### Tests

```text
tests/test_m2_research_evidence.py
tests/test_m2_research_evidence_provenance.py
tests/test_m2_research_evidence_qualification.py
tests/test_m2_alpha_evidence_migration.py
```

### Preserved

```text
src/sigforge/contracts/evidence_package.py
src/sigforge/application/research_certification.py
src/sigforge/application/candidate_formation.py
src/sigforge/application/qualification_result_producer.py
src/sigforge/layer5_execution/
```

### Governance

```text
docs/governance/CHANGE-LEDGER.md
docs/governance/2026-09-22-m2-evidence-boundary-decision.md
```

## 14. Remaining CONFLICT / UNKNOWN

- **RESOLVED BY APPROVED DESIGN** — `CONFLICT-02`：不再尝试把 ResearchResult 塞入现有 candidate-bound EvidencePackage；新增独立 ResearchEvidence。
- **RESOLVED BY APPROVED DESIGN** — `UNKNOWN-04`：不再把 run + trace 当作唯一映射；显式 `research_result_id` 是唯一 provenance anchor。
- **PRESERVED CONSTRAINT** — 后续实现不得修改旧 EvidencePackage schema/fingerprint；否则必须重新申请 Human Gate。
- **APPROVED DESIGN** — ResearchEvidence 只承载 ResearchResult canonical payload 的既有 measurement/evidence 字段及其 refs/fingerprints；不得新增、推导或从 Qualification 反推 economic metrics。

## 15. Final Canonical Mainline

```text
ResearchUnit
  → ResearchRun
  → ValidationRun
  → ResearchResult
  → ResearchEvidence
  → QualificationResult
  → Candidate
  → Candidate-bound EvidencePackage
  → Certification
  → Production Strategy Authority
  → StrategyDecision
  → TradeIntent
  → Policy / Risk / HITL
  → OMS
  → Binance
  → Execution Truth
  → EconomicSample
  → Evaluation
  → Evolution
  → Research
```

边界标签：

- **FACT** — ResearchUnit/ResearchRun/ValidationRun/ResearchResult/Store 已存在。
- **NEW CONTRACT** — ResearchEvidence 及其独立 store/builder。
- **EXISTING CONTRACT** — QualificationResult、Candidate、Candidate-bound EvidencePackage、Certification。
- **HUMAN GATE** — Candidate formation、Certification、Production Authority 和 Execution 仍为独立门。

## 16. Human Gate Status

```text
HG-M2-E01 APPROVED
HG-M2-E02 APPROVED
HG-M2-E03 APPROVED
HG-M2-E04 APPROVED

HG-M2-EVIDENCE-DESIGN READY
STOP
```

本文件只登记设计与迁移边界，不授权代码实现。
