# HG-C1-1 — Research Cost Assumption Canonical Carrier / Semantic Owner

> **Type:** Governance decision（Research Cost Assumption 的 canonical carrier 方向与 semantic owner）
> **Date (UTC):** 2026-09-28
> **Decision ID:** `HG-C1-1`
> **Status:** **APPROVED / CLOSED**
> **Decision:** Carrier = independent canonical Research-owned artifact ｜ Owner = **Research**
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-sigforge-development-roadmap.md` > this document.
> **Provenance note:** 本文件是 Human Decision 的治理材料化（materialization），
> 内容取自 Human 提供的 HG-C1-1 决议文本。`approved_by` 记录为
> `HUMAN_GOVERNANCE_DECISION`；决议文本未给出个人身份，**未推断任何身份**，
> 也未发明 `decision_timestamp_utc`。
> **Schema note:** 沿用仓库既有 governance-decision 命名与格式约定
> （`docs/governance/YYYY-MM-DD-<slug>-decision.md`），未发明第二套格式。
> **Scope note:** 本 artifact **只记录语义方向**，不定义 schema / class / module /
> registry / namespace / storage design（见 §9）。

---

## 1. Decision Status

```text
HG-C1-1 = APPROVED / CLOSED

Decision:
  Canonical Carrier = independent canonical Research-owned artifact / carrier
  Semantic Owner    = Research

保持既有语义（STOP-7）：
  value        = 17.0 bps
  source_class = CONSERVATIVE_MODEL
```

前置 Gate 状态（继承，未改变）：

```text
HG-C1-0 = APPROVED · Decision = C
  economic_measurement_contract_identity 与 17.0 Research cost assumption
  是不同 semantic identity；前者可作为后者的 structural / reference basis
```

---

## 2. Baseline

```text
HEAD        = 9d9eea34b6b4bd9e51a4aa37c0867b4ec5160942
branch      = master
modified    = 11 ｜ untracked = 19 ｜ staged = 0
Frozen Zone = ZERO-DIFF
本次写入    = docs/governance/ 下的本文件 + CHANGE-LEDGER 一行（CHG-2026-09-069）
```

---

## 3. Inherited HG-C1-0 Decision

```text
HG-C1-0 = APPROVED · Decision = C

EconomicMeasurementContract
        │ structural / reference basis
        ↓
ResearchCostAssumption
        value        = 17.0 bps
        source_class = CONSERVATIVE_MODEL
        owner        = Research

economic_measurement_contract_identity ≠ Research Cost Assumption identity
```

本 Gate 不重新讨论 A/B/C 关系。

---

## 4. Human Decision

```text
HG-C1-1 = APPROVED

`17.0 CONSERVATIVE_MODEL` Research Cost Assumption 应作为
**独立的 canonical Research-owned artifact / carrier** 存在。

当前既有对象中不存在可直接复用的 canonical carrier（见 §8）。
```

---

## 5. Canonical Carrier Decision

```text
Carrier = independent canonical Research-owned artifact

本 Gate 只授权该**语义方向**。
不授权：
  implementation / schema creation / identity creation / provenance implementation /
  binding changes / EvidencePackage changes / Certification changes / Production Assembly
```

具体 carrier 的模块、契约族、字段、存储根与生命周期**均未在本 Gate 决定**（见 §9 / §10）。

---

## 6. Semantic Owner

```text
Semantic Owner = Research

value        = 17.0 bps
source_class = CONSERVATIVE_MODEL
```

本 Gate **不修改** STOP-7 Q5 / FINDING-1 的既有语义。

（FACT 记录：`StrategyDecision.expected_cost_bps` 仍是 consumer-side decision result 字段，
不因本 Gate 成为 Research cost assumption 的 canonical carrier。）

---

## 7. Structural / Reference Basis

```text
economic_measurement_contract_identity
    = structural / reference basis

但：
economic_measurement_contract_identity
    ≠ Research Cost Assumption identity
```

不得把两者合并为同一 semantic identity（HG-C1-0 = C 已定）。

---

## 8. Existing Carrier Rejections

本 Gate 明确**不复用**以下既有对象作为 Research Cost Assumption 的 canonical carrier：

| # | 对象 | 不复用理由（事实） |
|---|---|---|
| 1 | `ResearchUnit.cost_model_ref` | 仅为 reference 字段（三种取值来源均为字符串引用）；不承载 value / source_class；不进入 ResearchUnit identity |
| 2 | `economic_measurement_contract_identity` | 是 structural/reference basis，不是 17.0 assumption identity；其 payload 声明 realized 公式与组件名称，不含 17.0 与 source class |
| 3 | `ResearchResult.edge_metrics` | 语义属 realized economic result（由 `EconomicSample.economics_payload()` 派生） |
| 4 | `ResearchEvidence.edge_metrics` | 同上 |
| 5 | `CostComponentProvenance` | 属 HG-11 realized lifecycle cost provenance（语义依赖 `lifecycle_ref`） |
| 6 | `StrategyDecision.expected_cost_bps` | 属 consumer-side decision result；不改变 Research ownership |
| 7 | `EvidencePackage` | schema / fingerprint 已 CLOSED，不作为 carrier |

同时记录的事实（不构成本 Gate 的裁决）：既有 legacy research 侧的
`conservative_tca()`（含 components 分解与 provenance dict）与
`canonical_cost.TradingCost` / `expected_round_trip_cost` 均属
**非 canonical legacy 路径**，本 Gate 亦未授权将其提升为 canonical carrier。

---

## 9. Explicit Non-Decisions

以下事项**尚未裁决**，分别保留给后续 Human Gate / implementation authorization：

```text
1  Research Cost Assumption 的 identity / fingerprint
2  identity namespace
3  canonical schema
4  provenance schema
5  producer contract
6  source-class validation contract
7  value mutation semantics
8  ResearchUnit / ResearchRun / ResearchEvidence 的具体引用方式
9  EvidencePackage schema / fingerprint
10 Certification eligibility
11 Certification criteria
12 22 bps / sample_n_min
13 EconomicSample realized-truth semantics
```

明确记录：

```text
HG-C1-1 不授权 implementation
HG-C1-1 不授权 schema creation
HG-C1-1 不授权 identity creation
HG-C1-1 不授权 provenance implementation
HG-C1-1 不授权 binding changes
HG-C1-1 不授权 EvidencePackage changes
HG-C1-1 不授权 Certification changes
HG-C1-1 不授权 Production Assembly
```

后续 Gate 的已知 Gap（仅作为 HG-C1-2 输入记录，本 Gate 不解决）：

```text
G-1 carrier 的具体模块 / 契约族 / 存储根未定义
G-2 identity namespace 是否需要新增，尚待 HG-C1-2 明示
G-3 既有 external artifact reference + fingerprint 结构先例
    （ResearchResult.returns_ref / returns_fingerprint；oos_artifact_refs）
G-4 ResearchUnit.cost_model_ref 是否成为未来引用点尚未决定
G-5 contracts/research.py 与 contracts/research_result.py 的对象边界
```

---

## 10. Governance Compatibility

| 约束 | 判定 | 依据 |
|---|---|---|
| STOP-7 Q5（`expected_cost_bps` owner = Research；17.0 = CONSERVATIVE_MODEL） | **COMPATIBLE**（保持不变） | `docs/governance/2026-09-28-stop-7-economic-semantics-decision.md` §7 |
| STOP-7 Q8（CONSERVATIVE_MODEL 不得升级为 realized truth；不得新增 HG-11 plane） | **COMPATIBLE** | 同上 §10 |
| FINDING-1（17.0 = Research statistical assumption） | **COMPATIBLE** | 同上 §11 |
| FINDING-2（EvidencePackage ≠ HG-11 plane） | **COMPATIBLE** | 同上 §13 |
| HG-M2-E04（no EvidencePackage schema/fingerprint change） | **COMPATIBLE**（EvidencePackage 明确不作 carrier） | `docs/governance/2026-09-22-m2-evidence-boundary-decision.md:38` |
| DEC-CERTAUTH §9.9（package key set / `evidence_fingerprint` UNCHANGED） | **COMPATIBLE** | `docs/governance/2026-09-19-dec-certauth-section-10-…md:248-249,285` |
| DEC-CERTAUTH §9.12（no new identity namespace） | **DEFERRED**（新 artifact 的 namespace 属 non-decision #2，须由 HG-C1-2 明示授权） | 同上 `:307` |
| P0-6（binding = Certification entry precondition） | **COMPATIBLE**（未新增 binding 字段） | `research_certification.py:316-320` |
| Certification criteria / 22 bps / `sample_n_min` / D-1 / HG-D-1 / HG-D-2 / C06-C08 / Frozen Zone / REAL_TRADING_ELIGIBLE | **NO IMPACT**（均未触碰） | 各对应治理 artifact |

---

## 11. Gate State

```text
HG-C1-0 = APPROVED / C
HG-C1-1 = APPROVED / CLOSED
HG-C1-2 = OPEN
HG-C1-3 = BLOCKED ON HG-C1-2
HG-C2-1 = BLOCKED ON C-1 CLOSURE

C-1 = OPEN
C-2 = OPEN

Implementation      = NOT AUTHORIZED
Production Assembly = NOT AUTHORIZED

GAP C1-1-M1 = RESOLVED（本 Gate 的治理材料化已完成）
```

---

## 12. Materialization Record

```text
本次 materialization（TYPE C / governance artifact）：
  · 新增本文件：docs/governance/2026-09-28-hg-c1-1-cost-assumption-carrier-decision.md
  · 新增 CHANGE-LEDGER 行：CHG-2026-09-069（append-only，未改写历史行）
  · 未修改任何 src / tests / config / registry / canonical data
  · 未创建 cost assumption schema / class / identity / fingerprint / namespace
  · 未修改 ResearchUnit / ResearchRun / ResearchEvidence / EvidencePackage /
    CanonicalEconomicBinding / Certification / StrategyDecision / C06-C08 / HG-11
  · 未修改 17.0 / 22 bps / sample_n_min / Frozen Zone
  · 未运行 pytest / build / migration / formatter
  · 未 commit / push
  · 基线核验：HEAD = 9d9eea34b6b4bd9e51a4aa37c0867b4ec5160942；Frozen Zone ZERO-DIFF
```
