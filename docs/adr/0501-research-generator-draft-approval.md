# ADR Review: B1 Research Generator Draft Approval Model

> **ADR-B1: Research Generator Draft Approval Model（已批准修订）**
> **Status: Approved (with amendments) — v0.2**
> **Architecture Freeze: B v0.1**
> **Date: 2026-08-03**
> **Related:** `docs/B_Autonomous_Alpha_Operating_System.md`（B1）、`docs/implementation/A2_M4_Draft_Pipeline.md`（W2 冻结原文）、`docs/adr/0401-generic-hypothesis-validation.md`（Validation 契约）

## Context

A2 已冻结 W2：**Human-in-the-loop——机器生成候选，人类保留最终研究治理权；人是 author of record**（A2 M4：草拟 + 人工批准；批准 = 注册进 Registry + append Lifecycle Ledger creation event）。

B1 引入批量 Generator（ResearchDirective → DraftBatch），暴露 A2 单发交互无法覆盖的冲突：

- 逐条人工审批（A2 M4 现状）成为吞吐瓶颈；
- 完全自动放行破坏 W2；
- 机器预筛在 A2 中已隐含存在（`validate_draft_contract` + `check_draft_against_memory` 先于 `approve_draft` 运行），但无命名、无 verdict 记录、无职责边界声明。

本 ADR 冻结 B1 的 Draft Approval Model：**机器的低价值筛选职责与人类的研究治理职责的边界**。只冻结架构决策，不描述代码实现。

## Current Architecture Findings

- **F1. A2 M4 是单发交互**：`sf alpha draft` 一次一条，落 `alpha_drafts.json`（`src/sigforge/layer7_evolution/alpha/draft.py`、`src/sigforge/cli/alpha.py`）。`validate_draft_contract`（V1 五要素）+ `check_draft_against_memory`（死因碰撞）先于 `approve_draft` 运行——机器预筛已存在，但无命名、无 verdict 记录、无边界声明。
- **F2. 批准 = Ledger 写入点**：`approve_draft` 注册 `AlphaHypothesis`（status=backlog）并 append creation event（evidence 携带 author_of_record / provenance / rationale / symbol）；驳回仅返回 `DraftDecision`，不写 Ledger。
- **F3. 无持久审计轨迹**：`cmd_alpha_approve` / `cmd_alpha_reject` 处理后均 `store.remove`——rejected / eliminated 草稿的决策只打印、无持久记录。B1 的验收指标（gate 有效率）与审计（"为什么淘汰"）需要数据来源。
- **F4. 无 batch / queue / 批内去重**：无 `ReviewState` 字段，无批次概念。
- **F5. 混层风险**：`DraftHypothesis` 命名含 "Hypothesis"，若 ReviewState 被误解为 Hypothesis 状态，会污染 Registry / Ledger 语义（见 AD-1）。

## Architectural Decisions

- **AD-1 — Draft 是生命周期前的研究材料**：*Draft objects are pre-lifecycle research artifacts. Only approved drafts become Hypothesis lifecycle entities.* `ReviewState`（pending / approved / rejected / eliminated）是 **draft 层**状态，不是 `AlphaHypothesis` 状态；ELIMINATED draft 永远不是 Hypothesis。与既有分层一致：Registry = Hypothesis projection；Ledger = truth source；Memory = evidence projection。
- **AD-2 — Gate Ownership**：确定性机器 gate（G1 V1 Contract / G2 Falsifiability / G3 Lineage / G4 Memory Collision / G5 Dedup）只做**低价值筛除**；研究价值判断（research intent / novelty / 是否值得消耗验证资源 / 研究方向治理）是人的专属权力。机器可以拒绝明显无效假设；机器不能自动决定研究价值；机器不能绕过 Human Governance 进入 Validation。
- **AD-3 — Ledger Write Privilege**：只有人类审批写 Lifecycle Ledger creation event；author_of_record = 审批人；generator 身份进 `provenance`（generator_version + directive hash + seed，契约级确定性 Q6）。机器零 Ledger 写入。
- **AD-4 — W2 Interpretation Refinement（非 Override）**：*Human approval remains mandatory for research governance, while deterministic machine gates may eliminate invalid drafts before review.* approval 职责从字段 / 格式确认**升级**为研究治理签名。死因规避的执行时点从"approval 时 blocked"（A2 M4）提前到"机器 gate 淘汰"；判定标准不变（EXTENDS_PRIOR / COUNTER_HYPOTHESIS / OVERRIDE_PRIOR 豁免，沿用访谈冻结的 lineage 规则）。
- **AD-5 — DraftBatch 是不可变分组工件**：*DraftBatch is an immutable grouping artifact. Lifecycle state belongs to DraftItem, never Batch.* **禁止持久化 `DraftBatch.status` 字段**（防止 Batch.status=CLOSED 但仍有 PENDING item 的第二个状态真相）；batch 状态派生（OPEN if any PENDING else CLOSED）。DraftQueue = 投影（review_state=PENDING 的 items 按 batch 分组），不是新存储。
- **AD-6 — Gate 判决契约（非布尔冻结，队列不变量冻结）**：B1 冻结不变量 *Human Review Queue MUST contain only GateStatus=PASS drafts*；**不冻结"所有 Gate 都是 boolean"**——未来 Gate 可返回 WARNING / SOFT_FAIL，其处置语义（eliminate vs hold）由引入该状态的版本单独定义，B1 不提前造。
- **AD-7 — GateVerdict 版本化与时间戳**：`GateVerdict` 必含 `gate_version`（如 `falsifiability_gate_v1` → v2）+ `created_at`；历史 verdict 可重放、可审计，与 Validation Engine 可审计原则一致。
- **AD-8 — Dedup 边界**：L1 = claim key hash（`source + expected_direction + effective_regime|context`）；**不纳入** `falsifiable_ic_range` / `invalidation_condition`（包络差异是 CONDITIONING / EXTENDS_PRIOR 的素材，不是新草稿）。L2 = lineage collision（同 parent + 同 modification）。B1 不引入 embedding；语义相似留给 B2 Knowledge Graph。
- **AD-9 — 审计轨迹**：每 item 持久化 gate verdicts + `memory_snapshot_ref`；ELIMINATED / REJECTED 保留终端态（修改 A2 M4 的 store.remove 行为——**操作层修改，非 W2 语义修改**）；APPROVED 可移除（Ledger creation event 已携带全部证据）。

## Frozen Flow

```
ResearchDirective（Q5 dataclass）
   ↓
Generator（规则 + LLM；契约级确定性 Q6）
   ↓
DraftBatch（batch_id, directive_hash, items[], gate_verdicts[]）
   ├─ 机器 Gate（确定性预筛，全部写 verdict + reason_code + gate_version）
   │    G1 V1 Contract      → ELIMINATED: CONTRACT_INVALID
   │    G2 Falsifiability   → ELIMINATED: NOT_FALSIFIABLE（4 硬规则）
   │    G3 Lineage Valid    → ELIMINATED: LINEAGE_INVALID
   │    G4 Memory Collision → ELIMINATED: DEATH_COLLISION_UNEXPLAINED（带快照引用）
   │    G5 Dedup            → ELIMINATED: DEDUP_STRUCTURAL / DEDUP_LINEAGE
   ↓
DraftQueue（投影：GateStatus=PASS 且 review_state=PENDING，按 batch 分组）
   ↓
Human Governance Review（唯一写 Ledger 的入口）
   ├─ APPROVED → 注册 + creation event（author_of_record=审批人，provenance=generator）
   └─ REJECTED → 保留终端态 + reason
   ↓
Validation（M1 引擎，零改动）
```

## Data Structures

```python
@dataclass(frozen=True)
class GateVerdict:
    gate: str                     # v1_contract | falsifiability | lineage | memory_collision | dedup
    gate_version: str             # 如 falsifiability_gate_v1
    passed: bool
    reason_code: str              # CONTRACT_INVALID / NOT_FALSIFIABLE / LINEAGE_INVALID /
                                  # DEATH_COLLISION_UNEXPLAINED / DEDUP_STRUCTURAL / DEDUP_LINEAGE
    detail: str = ""
    memory_snapshot_ref: str | None = None
    created_at: str

class ReviewState(str, Enum):     # draft 层状态；不是 Hypothesis 状态（AD-1）
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    ELIMINATED = "eliminated"

@dataclass(frozen=True)
class DraftBatch:                 # 不可变分组工件；无 status 字段（AD-5）
    batch_id: str
    directive_hash: str
    generated_at: str
    items: tuple[str, ...]
```

DraftQueue 不新增对象：查询投影 `{batch_id: [d for d in store if d.review_state == PENDING]}`——与 A2 "Ledger 是真相，投影是派生"同构。

## Alternatives Considered

- **B — 保留逐条审批**（预算压到 ≤5/轮）：拒绝——B1 产量被人工带宽锁死，与"机器批量产候选"目标冲突。
- **C — 整批闸门**（按 lineage / source 分组整批通过 / 退回）：拒绝——近似重复会淹没审阅者，去重问题反而更尖锐。
- **完全自动放行**：拒绝——直接违背 W2；机器被排除在价值判断之外是 B1 的核心边界（AD-2 / AD-3）。

## Consequences

- **正面**：吞吐与 W2 兼容；机器预筛可观测可审计（reason_code 可聚合）；人工判断集中于研究治理。
- **代价**：新增 draft 层状态（ReviewState）+ DraftBatch / GateVerdict 数据结构；A2 M4 store.remove 行为修改（操作层）；approval CLI 需批量视图（B1 Issue Breakdown 细化）。
- **风险**：Gate 演进（WARNING / SOFT_FAIL）可能改变队列构成——已冻结"队列只收 PASS"为不变量，引入新状态需单独 ADR；Memory Collision 依赖快照引用，快照版本策略需在 B1 计划阶段明确。

## Migration Boundary

- **B1 范围内**：Draft 层改造（ReviewState、DraftBatch、GateVerdict、G1–G5 预筛、批内去重、批量审批 CLI）；Validation 引擎零改动。
- **明确不做**：语义去重 / 图谱（B2）；排程 / 预算执行语义 / 频率并发（B3，`budget` 是 directive 字段，执行语义归 B3）；continuous learning（B4）；自动审批（永不）。
- **与 A2 关系**：W2 = interpretation refinement（AD-4）；A2 M4 store 行为 = 操作层修改（AD-9）；其余 A2 决策不变。

## B1 验收标准（冻结）

1. **契约稳定率**：同一 directive（固定 hash）连续 3 轮，批内通过 G1–G3 的比例 ≥ 90%（记录 generator_version + seed）。
2. **Gate soundness**：Human Review Queue 只含 GateStatus=PASS 的草稿（AD-6 不变量）；ELIMINATED 占比与 reason_code 分布可聚合。
3. **人工治理不变量**：100% 的 creation event 由人类审批产生；每轮存在可触发的人工 REJECTED / 整批否决路径（证明权力不是摆设）。
4. **Validation 零改动**：M1 定向测试全绿；`approve_draft → registry → validate` 路径与 A2 parity 一致。
## Approval Record

- **Status:** Approved (with amendments) — v0.2，2026-08-03
- **评审:** Principal Engineer 架构评审（批准流程是最终用户放行的前置步骤；用户保留对 Implementation Plan 的否决权）
- **证据（代码核验，2026-08-03）：**
  - F1 核验：`validate_draft_contract` + `check_draft_against_memory` 在 CLI 草稿路径先于批准执行；`approve_draft` 自身仍对 V1 / 死因做 blocking 检查（`src/sigforge/layer7_evolution/alpha/draft.py`、`src/sigforge/cli/alpha.py`）。
  - F2 核验：`approve_draft` → `registry.register(creation_evidence=...)` 携带 author_of_record + provenance；`reject_draft` 仅返回 `DraftDecision`，不写 Ledger（draft.py:13-15、229、297、338-341）。
  - F3 核验：`cmd_alpha_approve` / `cmd_alpha_reject` 处理后均 `store.remove`（cli/alpha.py:188、208）。
  - F4 核验：alpha 模块与 CLI 无 `ReviewState` / `DraftBatch` / batch 概念。
- **批准时修订（已并入正文 v0.2）：**
  - AD-1：Draft 是 pre-lifecycle artifact（ReviewState 不是 Hypothesis 状态）。
  - AD-5：DraftBatch 无持久化 status 字段（防第二状态真相）。
  - AD-6：冻结"队列只收 GateStatus=PASS"，不冻结"所有 Gate 都是 boolean"。
  - AD-7：GateVerdict 必含 `gate_version` + `created_at`（历史 verdict 可重放）。
  - AD-4：W2 interpretation refinement 措辞冻结（非 Override）。
- **遗留（不阻塞批准）：** ResearchLineage v0.1 字段级契约在 B1 Issue Breakdown I2/I3 落定；扩展（多维 contexts / V1.1）走 B2 单独 ADR。