# Canonicalization Authority — L0 policy and namespace registry

> **Type:** Architecture + governance fact record（L0 Closure Envelope）
> **Date (UTC):** 2026-09-27
> **Human Gate:** HG-L0-1（ADOPTED 2026-09-27）· HG-L0-2（ADOPTED 2026-09-27）
> **Precedence:** unchanged（Accepted ADR > architecture constitution > this file）

## 1. Policy（HG-L0-1）

```text
单一 L0 canonicalization primitive + namespace-specific canonical contracts

1  src/sigforge/contracts/canonical_serialization.py 是 L0 canonicalization
   primitive 的唯一权威。
2  L0 primitive 负责：canonical 语义 · 确定性序列化规则 · fingerprint 机制 ·
   namespace key（fingerprint_target）· identity 重算语义。
3  已存在的 namespace-specific canonical contract 保留自己的 encoding；
   不追溯迁移、不重算既有 identity、不机械统一实现。
4  每一个 namespace-specific canonical contract 必须能回答：
   namespace / canonical owner / identity-bearing payload / recomputation rule。
5  禁止新增未经声明、未经治理批准的 identity-bearing canonicalization authority。
6  L0 primitive 不提供 clock authority；它只规范化被交给它的时刻。
```

```text
编号映射（L0 Entry Audit 2026-09-27）
  G-01 → 本策略的治理要求（非 L0 repair target）
  G-02 → ACCEPTED BY GOVERNANCE（D7 timestamp encoding 维持现状）
  G-03 → ACCEPTED AS OUT-OF-SCOPE（Owner = namespace-specific contract；
          future review = L3/L4/L5 boundary）
  G-04 → OUT OF L0（Owner = persistence infrastructure / store owner）
```

## 2. Namespace registry

`VERIFIED` = 本轮直接读取代码确认；`TO REGISTER` = 已识别 owner，但尚未逐个
记录 identity payload / recomputation rule（不得假定其语义）。

| namespace | canonical owner | identity-bearing payload | recomputation rule | 状态 |
|---|---|---|---|---|
| HG-13 canonical identities（lifecycle / economic_sample / event / dataset_identity / mapping / sequence / research_run / run_fingerprint） | `src/sigforge/contracts/canonical_serialization.py` | 各契约的 `canonical_payload()`（含 `fingerprint_target`） | `sha256(canonical_json(payload))`，NFC + 定点 Decimal + 拒绝 float | VERIFIED |
| Sealed EvidencePackage | `src/sigforge/contracts/evidence_package.py` | `canonical_payload()`（`produced_at_utc`／`rules_version_ref` 排除） | `package_id == evidence_fingerprint == sha256(canonical_json(payload))` | VERIFIED |
| QualificationResult | `src/sigforge/contracts/qualification_result.py` | sealed payload（`produced_at_utc`／`rules_version_ref` 排除） | `result_id == qualification_result_fingerprint` | VERIFIED |
| ResearchAttempt | `src/sigforge/contracts/research_attempt.py` | identity payload（`status`／`produced_at_utc` 排除） | `attempt_id = sha256(canonical payload)` | VERIFIED |
| EvidenceEnvelope | `src/sigforge/contracts/evidence_envelope.py` | binding fields + data（`produced_at` 排除） | `fingerprint_envelope(payload)` | VERIFIED |
| Bootstrap measurement | `src/sigforge/contracts/bootstrap_measurement.py` · `bootstrap_measurement_dataset.py` | `canonical_payload()`（scope / authorization） | `_fingerprint = sha256(_canonical_json(payload))` | VERIFIED |
| Measurement qualification threshold / aggregate | `src/sigforge/contracts/measurement_qualification_threshold.py` · `..._aggregate.py` | threshold / aggregate payload | `_canonical_json` + sha256 | VERIFIED |
| ProductionExecutionAuthorization (D7) | `src/sigforge/contracts/production_execution_authorization.py` | `identity_payload()`（scope+window）／`canonical_payload()`（+approval+lifecycle） | `compute_authorization_id` · `compute_authorization_fingerprint` | VERIFIED |
| Production Strategy Registry | `src/sigforge/application/production_strategy_registry.py` | `canonical_payload()`（`record_fingerprint`／`created_at_utc`／`updated_at_utc` 排除） | `compute_fingerprint()` | VERIFIED |
| Reproducible run manifest | `src/sigforge/persistence/manifest.py` | `deterministic` block（`environment`／`run_id` 排除） | `reproducible_hash(deterministic)` | VERIFIED |
| Production simulation evidence | `src/sigforge/application/production_simulation/evidence.py` | per-record projection | `fingerprint(payload)` | TO REGISTER |
| Alpha lifecycle / promotion / forecast / experiments（`core/canonical_json.py` 消费者，15 个模块） | `src/sigforge/core/canonical_json.py` + 各消费契约 | per-consumer | `sha256(canonical_json(...))` | TO REGISTER |

## 3. Rule for new namespaces (governance requirement)

```text
新增 identity-bearing canonicalization authority 必须先声明：
  namespace · canonical owner（file）· identity-bearing payload ·
  recomputation rule · 是否排除 runtime metadata
未声明的 authority 视为违规（FORBIDDEN-SHORTCUTS 的新增语义变更需 Human Gate）。
```

## 4. Open tooling gap (recorded, not implemented)

```text
当前 governance checker 无法检测"新增了未声明的 identity-bearing
canonicalization authority"（governance/checks/ 只约束包间 import 方向）。
已记录为后续 governance/tooling gap；本阶段不扩大实现。
```

## 5. Evidence

* `src/sigforge/contracts/canonical_serialization.py`
* `tests/test_hg13_canonical_serialization.py`（49 passed）
* `tests/test_hg13_contracts.py` · `tests/test_hg13_economic_lifecycle.py` ·
  `tests/test_hg13_research_run_store.py` · `tests/test_hg13_research_run_builder.py`
* `tests/test_m2_research_result*.py` · `tests/test_m2_research_evidence*.py` ·
  `tests/test_evidence_identity_materialization.py` ·
  `tests/test_research_result_economic_adapter.py` ·
  `tests/test_hg13_dataset_hypothesis.py` · `tests/test_event_store.py` ·
  `tests/test_run_manifest.py` · `tests/test_l0_closure_envelope.py`（本轮新增）
