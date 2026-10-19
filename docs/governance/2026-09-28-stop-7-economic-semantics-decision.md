# STOP-7 — Economic Semantics Canonical Boundary

> **Type:** Governance decision（Economic Semantics canonical ownership / statistical basis / HG-11 source-class compatibility）
> **Date (UTC):** 2026-09-28
> **Decision ID:** `STOP-7`
> **Status:** **APPROVED — SEMANTIC BOUNDARY CLOSED**
> **Human Decision:** `Q1 = B` · `Q2 = YES` · `Q3 = B` · `Q4 = Research` · `Q5 = Research` · `Q6 = returns_bps − scalar cost` · `Q7 = YES` · `Q8`（见 §10）
> **Clarifications:** `FINDING-1 = CLOSED` · `FINDING-2 = CLOSED` · `FINDING-3 = OPEN`
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-sigforge-development-roadmap.md` > this document.
> **Provenance note:** 本文件是 Human Decision 的治理材料化（materialization），
> 内容取自 Human 提供的 STOP-7 裁决与 FINDING-1 / FINDING-2 clarification 文本。
> `approved_by` 记录为 `HUMAN_GOVERNANCE_DECISION`；决议文本未给出个人身份，
> **未推断任何身份**，也未发明 `decision_timestamp_utc`。
> **Schema note:** 沿用仓库既有 governance-decision 命名与格式约定
> （`docs/governance/YYYY-MM-DD-<slug>-decision.md`），未发明第二套格式。

---

## 1. Decision Context

### 1.1 为什么出现 STOP（FACT）

```text
只读审计确认存在两个互不相同、彼此无派生实现的经济数值体系：

Plane A（realized，逐样本）
  EconomicSample（economic_sample.py:56-62）→ net_bps_series
  （evidence_identity.py:200-203；evidence_binding.py:422-425）
  → EvidenceIdentityV1 / CanonicalEconomicBinding

Plane B（research statistic）
  AlphaEvidence.ci_low / net_edge_bps / gross_edge_bps ← _edge_stats
  （evidence_pipeline.py:294-320）
  → EvidencePackage.net_edge_bps / net_ci_low_bps
  （evidence_package_producer.py:62-64）
  → Certification 数值准则（research_certification.py:114-123）

而 StrategyDecision 的五个经济字段
  （expected_gross_edge_bps / expected_cost_bps / expected_net_edge_bps /
    net_edge_ci_low_bps / net_edge_ci_high_bps，contract.py:152-156）
在 canonical 链中**没有 canonical owner**，其当前唯一实现来源是 legacy
FirstOrderCandidate → StrategyCandidate → StrategyEngine 透传链。
```

因此必须由 Human 裁决经济语义边界与 canonical ownership —— 即本 STOP-7。

### 1.2 本裁决的范围

```text
本裁决**只关闭 Economic Semantics 的语义边界**：
  · 两个经济平面的语义与关系；
  · expected_* 的语义类别与 canonical owner；
  · CI 的 canonical statistical basis 与 CI 对象的完整性；
  · HG-11 source-class 在各平面的兼容性；
  · FINDING-1 / FINDING-2 的语义澄清。

本裁决**不授权任何 runtime implementation**（见 §17 / §20）。
```

---

## 2. STOP-7 总体裁决

```text
STOP-7 = APPROVED — SEMANTIC BOUNDARY CLOSED

EconomicSample    = Canonical Realized Economic Truth 的 canonical basis
EvidencePackage   = Research Statistical Evidence / Estimate 的 sealed container
Plane A           ≠ Plane B
Plane B           ≠ EconomicSample 的默认聚合投影
expected_*        = Historical Research Statistic
expected_net_edge_bps  owner = Research
expected_cost_bps      owner = Research（research cost basis / assumption）
CI basis          = returns_bps − scalar research cost
CI canonical object = [net_edge_ci_low_bps, net_edge_ci_high_bps]（未来 canonical 形态）
Certification economic authority = EXECUTION_TRUTH / ACCOUNTING_TRUTH / recursively eligible DERIVED
CONSERVATIVE_MODEL ≠ Realized Economic Truth
```

---

## 3. Q1 — `expected_*` 的语义

```text
Q1 = B — Historical Research Statistics

expected_gross_edge_bps / expected_cost_bps / expected_net_edge_bps
  = 历史研究/验证窗口产生的经济统计量
  ≠ forward decision expectation
  ≠ realized economic truth
  ≠ StrategyDecision 自身的 decision semantics
```

必须区分（不得相互替代）：

```text
Historical Research Statistics      （研究/验证窗口统计量 —— 当前 expected_* 的真实语义）
realized economic truth             （EconomicSample 的逐样本已实现经济事实）
StrategyDecision decision semantics （决策平面的决策语义，例如 confidence 的决策置信度）
```

代码事实（供追溯）：

```text
AlphaEvidence.gross_edge_bps = round(stats["mean_return_bps"], 4)  evidence_validation.py:127,132
edge = mean − cost_bps                                            evidence_pipeline.py:308-309
AlphaEvidence.net_edge_bps = round(net_edge, 4)                    evidence_validation.py:126,134
当前不存在任何 forward forecast → expected_* 的 producer 路径。
命名错位事实：sample_cost_eligibility.py:131-148 的 `expected_net_bps()` 实际计算
realized 公式（docstring: "The frozen HG-13 net-bps formula"）。
```

不得把 `expected_*` 描述为实际未来收益承诺；若未来要引入真正的 forward / decision
expectation，应定义为**独立语义**，不得复用这些字段。

---

## 4. Q2 — EconomicSample 的 canonical 地位

```text
Q2 = YES

EconomicSample = canonical basis for realized economic truth
```

构成逐样本经济事实及其派生值的字段：

```text
gross_pnl / fee / slippage / funding / net_pnl / net_bps
（contracts/economic_sample.py:56-62；派生公式 economic_lifecycle.py:306-309）
```

同时保留资格约束（不得被 Q2 = YES 抹去）：

```text
canonical basis ≠ automatically certification-eligible
```

HG-11 availability 现状（FACT，仍成立）：

```text
execution_fee               EXECUTION_TRUTH   eligible=True，但注册表 notes 记录 stored fills 的 fee 为 NULL
realized_funding_cash_flow  ACCOUNTING_TRUTH  eligible=True，availability = NOT_AVAILABLE
execution_slippage          EXECUTION_TRUTH   eligible=True，availability = NOT_AVAILABLE
（cost_semantics.py:151-163 / :204-216 / :244-261）
```

⇒ EconomicSample 的 canonical 地位确定，但**其经济事实的完整可认证性仍由 HG-11
eligibility / availability 决定**；不得因 Q2 = YES 而自动把当前全部 EconomicSample
宣称为 certification-eligible。

---

## 5. Q3 — Plane A 与 Plane B 的关系

```text
Q3 = B — Plane B 是独立 research-statistics plane
```

```text
Plane A = EconomicSample → net_bps_series
          表示：已实现、逐样本的 historical realized economic truth

Plane B = AlphaEvidence → EvidencePackage
          表示：研究/验证窗口上的 statistical estimate
          当前形式：mean(returns_bps) − scalar cost，并据此形成 CI
```

因此：**不得**把 Plane B 定义为 Plane A 的默认 canonical projection。

```text
EconomicSample.net_bps ≠ mean(returns_bps) − 17.0
```

（除非未来另行完成完整的 canonical derivation contract；当前不存在该 contract。）

未来若建立 Plane A → Plane B 派生关系，必须另行 Human Gate 明确定义：

```text
1  input sample class
2  inclusion rule
3  cost basis
4  aggregation
5  estimator
6  confidence interval
7  sample_n semantics
8  identity binding
9  research run binding
10 hypothesis binding
11 horizon binding
```

在该 contract 获批并实现之前，两个平面保持独立。**本裁决不实施上述任何一项。**

---

## 6. Q4 — `expected_net_edge_bps` 的 canonical owner

```text
Q4 = Research
```

`expected_net_edge_bps` 描述的是研究/验证窗口产生的经济统计量，不是：

```text
Qualification 的资格结论 ｜ StrategyDefinition 的行为参数 ｜
StrategyDecision 自行计算出的生产决策值
```

等价关系：

```text
Research
  ↓
Evidence / Qualification / Candidate / Certification provenance
  ↓
StrategyDecision reference
```

而**不是**：

```text
StrategyDecision → 自己计算 / 重定义 expected_net_edge_bps
```

---

## 7. Q5 — `expected_cost_bps` 的 canonical owner

```text
Q5 = Research
expected_cost_bps = research cost basis / assumption
17.0 bps          = CONSERVATIVE_MODEL
```

`expected_cost_bps` **不是** realized execution cost truth，且必须与以下字段严格区分：

```text
EconomicSample.fee / EconomicSample.slippage / EconomicSample.funding
```

17.0 bps 属于 `CONSERVATIVE_MODEL`，**不得**升级为 `realized_cost_bps`，
也**不得**进入 `EconomicSample` 充当经济真值。

代码事实（供追溯）：`production_contract.py:4 PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0`；
HG-11 相关条目 `spread_assumption`（CONSERVATIVE_MODEL / eligible=False，
cost_semantics.py:235,240）、`maker_fee_assumption`（同，:169,174）、
`production_min_edge_22`（notes："a threshold, never a cost term to be added to a sample"，:395）。

---

## 8. Q6 — CI 的 canonical statistical basis

```text
Q6 = returns_bps − scalar cost

edge = mean(returns_bps) − scalar_cost_bps
SE   = stdev(returns_bps) / sqrt(n)
CI   = edge ± 1.96 × SE
```

当前 17 bps 是该研究统计计算中的 conservative cost assumption；
**不得**把该假设提升为 realized execution truth。

CI 属于 **Plane B research statistical estimate**；
**不得**将其解释为 `EconomicSample.net_bps` 的 CI。

本裁决不批准把 17.0 bps 作为永久 canonical economic cost；其 source-class、producer、
版本化与 provenance 仍需纳入 Research / Evidence canonical contract（见 §11 / §16）。

代码事实（供追溯）：`evidence_pipeline.py:308-312` 与上述公式逐行一致；
`EvidenceIdentityV1` 只承载 `net_bps_series`，不含任何 CI（`evidence_identity.py:40-43`）。

---

## 9. Q7 — `net_edge_ci_high_bps` 是否必须成为 canonical contract

```text
Q7 = YES
```

若 canonical economic statistical object 定义为完整的区间估计，则
`net_edge_ci_low_bps` 与 `net_edge_ci_high_bps` 应作为**同一 canonical CI object 的两个边界**
共同存在。

但明确：

```text
Certification 当前不要求使用 CI high。
```

（`ci_high` 是否参与 Certification threshold，与"CI 对象是否完整"是两个不同问题。）

同时明确：

```text
不得直接将 legacy AlphaEvidence.ci_high 晋升为 canonical contract。
```

代码事实（供追溯）：统计实现确实产生上界（`evidence_pipeline.py:312`；
`AlphaEvidence.ci_high`，`evidence_envelope.py:18`）；`StrategyDecision.net_edge_ci_high_bps`
已存在（`strategy_engine/contract.py:156`）；而 canonical 侧当前**没有** CI 上界承载者
（`EvidencePackage` 字段清单 `contracts/evidence_package.py:56-85` 仅含 `net_ci_low_bps`）。

---

## 10. Q8 — HG-11 source-class compatibility

### 10.1 EconomicSample

```text
允许作为 realized economic truth 的 authoritative source：
  EXECUTION_TRUTH
  ACCOUNTING_TRUTH
  DERIVED（必须递归满足 eligibility）

不得直接升级为 realized economic truth：
  MARKET_DATA
  CONSERVATIVE_MODEL
```

```text
EXECUTION_TRUTH / ACCOUNTING_TRUTH
        ↓
EconomicSample
        ↓
DERIVED net_pnl / net_bps（仅当全部输入 eligible 时具备 eligibility）
```

`DERIVED` **不等于**自动 authoritative。

### 10.2 Certification

```text
Certification economic claim 允许依赖：
  EXECUTION_TRUTH
  ACCOUNTING_TRUTH
  eligible DERIVED（all declared inputs recursively eligible）

不得作为 authoritative realized economic truth：
  MARKET_DATA
  CONSERVATIVE_MODEL
```

仅依赖 MARKET_DATA / CONSERVATIVE_MODEL 的 research estimate，不得成为
Certification economic claim 的 authoritative basis。

### 10.3 StrategyDecision

StrategyDecision 若引用研究统计量：

```text
· 必须保留其 source class
· 必须保留 provenance
· 不得把 research assumption 升级为 realized truth
```

StrategyDecision 不得自行把 MARKET_DATA / CONSERVATIVE_MODEL 包装成
authoritative production economic truth；字段位于 StrategyDecision 本身
**不构成** source authority 的提升。

### 10.4 EvidencePackage

```text
EvidencePackage ≠ HG-11 plane
EvidencePackage = sealed research evidence container / artifact
```

不得新增 `EVIDENCE_PACKAGE` 作为 HG-11 plane。

EvidencePackage 内部 metric 必须保留各自的：

```text
semantic type ｜ source class ｜ provenance ｜ eligibility ｜ assumptions
```

**但当前不新增承载字段**（见 §12 的 C-1：该承载能力当前不存在，属未来 implementation gap）。

---

## 11. FINDING-1 — 17 bps Conservative Cost 与 Certification 的关系

```text
FINDING-1 = CLOSED（Human clarification completed）
```

```text
17.0 bps = CONSERVATIVE_MODEL
         = Research statistical assumption
         ≠ realized execution cost truth
         ≠ authoritative historical realized economic truth
```

当前代码事实（记录，不构成 semantic 变更）：Certification 确实使用由该 assumption
参与计算得到的 `net_edge_bps` 与 `net_ci_low_bps`
（`research_certification.py:114-123`；数值源自 `AlphaEvidence` ←
`_edge_stats(cost_bps = PRODUCTION_CONSERVATIVE_TCA_BPS)`；默认值见
`evidence_validation.py:52`；生产 provider 未覆盖该默认值：
`production_evidence.py:77-81`；CLI 显式传同一常量：`admin_alpha_commands.py:1777`）。

这**不改变** 17 bps 的 source semantics。当前 Certification 的语义应理解为：

```text
Certification of the defined Research Statistical Evidence
```

而**不得**解释为：

```text
Certification of historical realized net economic performance
```

Certification 不因使用该研究假设而获得将其升级为 EXECUTION_TRUTH / ACCOUNTING_TRUTH 的权力。

本裁决**不修改**：22 bps threshold、`sample_n_min`、Certification criteria、EconomicSample、HG-11。

---

## 12. FINDING-1 的 implementation consequence（C-1）

```text
FINDING-3 / C-1 = OPEN
```

未来若要完整实现 FINDING-1 clarification，canonical chain 必须能够承载：

```text
cost assumption value
  +
source class
  +
provenance
```

当前 `EvidencePackage` **没有**这些 canonical fields（字段清单
`contracts/evidence_package.py:56-85` 不含 cost / source class；§10 binding 的 reason code
集合 `application/evidence_binding.py:100-118` 亦无 cost 相关项）。

这是未来 implementation gap。**本任务不得补字段。** 特别禁止：

```text
修改 EvidencePackage contract ｜ 修改 Evidence binding ｜ 新增 source class ｜
新增 identity namespace ｜ 修改 HG-11 plane ｜ 修改 Certification criteria
```

上述任何工作均不属于 G-S7-1。

---

## 13. FINDING-2 — EvidencePackage 与 HG-11 Plane 的关系

```text
FINDING-2 = CLOSED（Human clarification completed）
EvidencePackage ≠ HG-11 plane
```

HG-11 仍只有现有四个 plane：

```text
RESEARCH
TCA
ECONOMIC_SAMPLE
CERTIFICATION_GRADE
（cost_semantics.py:75-80）
```

禁止新增 `EVIDENCE_PACKAGE` 作为 HG-11 plane。

概念结构：

```text
Research
   ↓
EvidencePackage（sealed container）
   ├── EXECUTION_TRUTH-derived evidence
   ├── ACCOUNTING_TRUTH-derived evidence
   ├── MARKET_DATA-derived evidence
   ├── CONSERVATIVE_MODEL assumptions
   └── recursively DERIVED evidence
```

EvidencePackage 的存在本身**不改变** source class；其内部每一个经济 metric 必须依据
自身的 source class / semantic type / producer / declared assumptions / recursive
provenance / eligibility 判断。进入 Certification 时：

```text
EvidencePackage
       ↓
metric-level source / provenance / eligibility
       ↓
Certification economic claim
```

因此：EvidencePackage 可以承载不同 source class 的 research evidence，
但这**不意味着**这些 evidence 均具备 Certification eligibility。

---

## 14. FINDING-2 的 implementation consequence（C-2）

```text
FINDING-3 / C-2 = OPEN
```

现有 `evaluate_certification_cost_provenance(...)`（`application/cost_provenance.py:181`）
已经存在于 HG-12 / per-sample readiness 路径（唯一调用点
`application/sample_cost_eligibility.py:207`），但**当前 Certification entry 并未调用该
eligibility 判断**（`application/research_certification.py` 内对
`source_class` / `cost_provenance` / `cost_semantics` / `eligib` 的引用数 = 0）。

未来需要研究：

```text
Certification entry
    ↓
metric-level source / provenance / eligibility validation
```

但本任务**不得实现该调用**，不得修改 `research_certification.py`，
不得改变 Certification criteria。

---

## 15. FINDING-3 — 保持 OPEN

```text
FINDING-3 = OPEN
implementation consequence only
```

```text
C-1  canonical chain 承载 cost assumption value + source class + provenance
C-2  Certification entry 的 metric-level HG-11 eligibility validation
```

**C-1 / C-2 均未授权实施。**

---

## 16. 其它保持 OPEN 的 implementation items（不得写成"已完成"）

```text
1  Plane A → Plane B derivation contract
2  Research economic statistic canonical producer
3  expected_* canonical contract / identity / provenance
4  cost assumption provenance carrier
5  canonical CI object including high
6  Certification → StrategyDecision economic provenance
7  StrategyDecision economic producer
8  EconomicSample missing cost data
9  source / test / config / registry implementation
10 Production Assembly
```

以上十项在本裁决中**全部保持 OPEN**。

---

## 17. Explicit NOT AUTHORIZED

```text
❌ 任何 src/** / application/** / layer/** 修改
❌ 任何 test 新增或修改
❌ config/** / registry/** / canonical data 修改
❌ 改变 Certification / EconomicSample / HG-11 / StrategyDecision / C06 / C07 / C08 的运行时语义
❌ 新增 Human Gate ｜ 重新裁决 STOP-7 ｜ 改变任何 CLOSED decision
❌ 修改 D-1 ｜ 修改 HG-D-1 ｜ 修改 HG-D-2
❌ 修改 Certification threshold / 22 bps / sample_n_min
❌ 新增 HG-11 plane（含 EVIDENCE_PACKAGE）
❌ 实施 C-1 / C-2
❌ Production Assembly
❌ 任何 implementation
❌ git add / commit / push / reset / checkout / clean / stash（未经另行授权）
```

---

## 18. 与主线及已关闭 Gate 的关系

```text
本裁决不改变 SigForge canonical mainline：
Research → Evidence → Qualification → Candidate → Certification
  → Production Strategy Authority → StrategyDefinition / Strategy Version
  → StrategyDecision → Human ProductionExecutionAuthorization
  → TradeIntent → C07 / C08 → Execution → Binance
  → Execution Truth → EconomicSample → Evaluation / Evolution

本裁决不重新打开：D-1 IC semantics ｜ HG-D-1 confidence semantic ownership ｜
HG-D-2 / HG-D-2 §13 ｜ P0-6 Commit 1 ｜ Certification criteria ｜ Frozen Zone。
```

---

## 19. Materialization Record

```text
本次 materialization（G-S7-1，TYPE C / governance artifact）：
  · 新增本文件：docs/governance/2026-09-28-stop-7-economic-semantics-decision.md
  · 新增 CHANGE-LEDGER 行：CHG-2026-09-068（append-only，未改写历史行）
  · 未修改任何 source / test / config / registry / canonical data
  · 未修改 Certification / EconomicSample / HG-11 / StrategyDecision /
    C06 / C07 / C08 / Frozen Zone
  · 未运行 pytest / build / migration / formatter
  · 未 commit / push
  · 基线核验：HEAD = 9d9eea34b6b4bd9e51a4aa37c0867b4ec5160942；Frozen Zone ZERO-DIFF
```

---

## 20. Final Gate Status

```text
STOP-7 semantic boundary = CLOSED
FINDING-1                = CLOSED
FINDING-2                = CLOSED
FINDING-3                = OPEN（implementation consequence only）

C-1 = OPEN
C-2 = OPEN

Implementation      = NOT AUTHORIZED
Production Assembly = NOT AUTHORIZED
Frozen Zone         = ZERO-DIFF
```
