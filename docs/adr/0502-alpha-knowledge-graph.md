# ADR Review: B2 Alpha Knowledge Graph

> **ADR-B2: Alpha Knowledge Graph（评审版）**
> **Status: Draft for Implementation Review — v0.2**
> **Architecture Freeze: B v0.1**
> **Date: 2026-08-04**
> **Related:** `docs/B_Autonomous_Alpha_Operating_System.md`（B2 定位与约束）、`docs/adr/0501-research-generator-draft-approval.md`（AD-8：语义去重归 B2）、`docs/adr/0401-generic-hypothesis-validation.md`（Validation 契约）、`docs/implementation/A2_M2b_Evidence_Memory_View.md`（Memory 投影）

## Context

B1 已冻结结构去重边界（ADR-0501 AD-8）：L1 = claim key hash、L2 = lineage collision；**语义相似明确留给 B2 Knowledge Graph**。B 蓝图 §4 定义 B2 产物：图谱化关联（hypothesis-source-regime-reason-death-extends）+ 查询接口（"killed 源按 reason 分组"、"H06 由 H02 衍生"、"哪些 source 已耗尽"）+ `knowledge_graph` 投影模块 + 查询 CLI。

本 ADR 冻结 B2 的架构契约：**图谱是什么（关联投影）、不是什么（存储）、边的事实来源、语义去重边界、contexts V1.1 关系、查询基元、删除纪律**。只冻结架构决策，不描述代码实现。

冻结输入约束（延续）：
- 不引入平行存储：Knowledge Graph / Memory 均为 Ledger 投影；唯一写入是 Ledger / Evidence Ledger append（B 蓝图 §5）。
- 机器不判定研究价值（ADR-0501 AD-2 / AD-3）；语义去重不得变成机器自动消除的 Gate。
- V1.1（多维 contexts）单独 ADR；B1 不升级 V1 契约。
- 退出标准 B-E2：killed 假设可按 source / regime / reason 检索并追溯 extends 链。

开放参数（本 ADR 冻结）：图谱投影形态（SQLite 视图 vs 内存投影）与更新时机；语义去重形态（是否 embedding）；contexts V1.1 与图的关系。

## Current Architecture Findings

代码事实（2026-08-04 核验）：

- **F1. Memory 已是逐假设证据链投影**：`HypothesisMemory` 聚合 hypothesis + current_status + lifecycle events + validation evidence + gate snapshots + pruning + decay + death_cause；`build_memory_view` 统一装配（`src/sigforge/layer7_evolution/alpha/memory.py`）。
- **F2. 跨假设分组投影已有雏形**：`death_ledger` / `death_ledger_by_source` / `death_ledger_by_regime` / `death_ledger_by_reason`（memory.py）与 `known_sources` / `known_contexts`（memory.py）已经能回答"killed 按 reason 分组"等部分 B-E2 查询——B2 不得重建，只能收敛 / 泛化。**补充**：creation evidence 的构造（draft.py `_approval_evidence`）与解析（cycle.py `_approval_evidence`）已是双实现（同名不同签名），B2 收敛时不得再复制第三个。
- **F3. Lineage 已随 creation event 持久化为结构化字段**：`_approval_evidence` 序列化 `lineage.to_dict()` + `context` + `extends_prior` + `human_override`（`src/sigforge/layer7_evolution/alpha/draft.py`）；`src/sigforge/layer7_evolution/alpha/cycle.py` 已有 `_lineage_from_evidence` 重建模式（A2-era 无 lineage 的 evidence 回退 flat `extends_prior` / `human_override`）。→ **图边可无损重建，零新写入、零 Ledger schema 变更**。
- **F4. 真相分层已完整**：LifecycleLedger = append-only 生命周期事实（from/to status + reason.primary + evidence）；EvaluationLedger = 验证证据（kind='alpha_validation'）+ gate snapshots；Registry = 运行时投影。Graph 只需在既有真相上投影。
- **F5. 词表已冻结**：reason.primary 词表 = `REASON_PRIMARY_CODES`（9 码，lifecycle.py）；regime 词表 = `RegimeLabel`（5 值）；context 单维预留（`known_contexts` 的 getattr 未来兼容模式）。图的 reason / context 节点必须复用这些词表，不新增。
- **F6. M5 cycle 校验已实现**：`check_exit_a` 已按 (source, regime) 碰撞 + lineage justification 判定（cycle.py）——B2 图查询必须回喂这些断言（collision view 基元），断言语义零变化。
- **F7. AlphaHypothesis 无 lineage 字段**（V1 五要素只有 source / direction / regime / ic_range / invalidation）；lineage 只存在于 draft 层 + creation evidence。→ 图边事实来源只能是 creation evidence（F3），不能从 Registry 对象读。
- **F8. 无 graph 查询 CLI**：alpha CLI 只有 draft / list / approve / reject / agent / cycle 子命令。

## Architectural Decisions

- **BD-1 — Graph 是派生查询面，不是存储**：Alpha Knowledge Graph = 纯函数关联投影（association projection），从既有真相源实时构造（Registry 当前状态 + LifecycleLedger 生命周期与 creation evidence + EvaluationLedger 验证证据）。**不新增持久化、不新增 Ledger、不新增缓存**；查询时投影，无更新时机 / 失效语义。冻结开放参数：选内存纯投影（不物化）；仅当假设规模增长到纯投影查询不可接受时，由 Review Trigger 重新评估 SQLite 物化视图。
- **BD-2 — 投影分层四元组**：Ledger = truth source；Registry = hypothesis projection；Memory = evidence projection（逐假设）；Graph = association projection（跨假设）。Graph 不是 Memory 的替代，是 Memory 之上的关联层；与 Memory 共享同一真相源与同一装配入口（`build_memory_view` 同源）。Graph 不产生任何新权威。
- **BD-3 — 图只覆盖生命周期实体，Draft 不入图**（延续 ADR-0501 AD-1）：只有 approved 的 hypothesis 成为图节点；draft 层（DraftBatch / DraftItem / G5 去重关系）是 pre-lifecycle 材料，由 draft store 承担，不入图。ELIMINATED draft 永不成为节点。
- **BD-4 — 边类型受控词表（3 类属性边 + 4 类 lineage 边，语义均取自已冻结词表）**：
  - `HAS_SOURCE`：hypothesis → source（与 `known_sources` 的 NEW_SOURCE 校验同源；**NEW_SOURCE lineage 映射此边**）
  - `VALID_IN`：hypothesis → context（有效 regime 或显式 context；**NEW_CONTEXT / CONDITIONING lineage 映射此边**。显式 context 的事实来源 = creation evidence 的 `context` 字段——`AlphaHypothesis` 无 context 字段（与 F7 同源逻辑）；按集合语义归一 `(regime | context)`，V1.1 多维化只扩展节点来源，图结构不变）
  - `DIED_WITH`：killed hypothesis → reason（terminal transition 的 reason.primary，词表 = `REASON_PRIMARY_CODES`）
  - `EXTENDS / COUNTERS / CONDITIONS / OVERRIDES`：hypothesis → hypothesis（creation evidence 的 lineage：basis + ref_hypothesis_id；**EXTENDS_PRIOR / COUNTER_HYPOTHESIS / CONDITIONING / OVERRIDE_PRIOR 分别映射这四类边；其中 CONDITIONING / OVERRIDE_PRIOR 仅在携带 `ref_hypothesis_id` 时建 hypothesis→hypothesis 边（G3 不要求这两者带 ref），无 ref 时经 VALID_IN context 边表达**；A2-era flat 回退语义与 `cycle._lineage_from_evidence` 一致）
  - 每条边携带事实出处：creation event 的 evidence JSON（draft_approved，含 lineage / context / contract）为主、ledger 行引用或 timestamp 为辅；**不承诺 dataclass 级 event_id**（`HypothesisTransitionEvent` 不含 DB 行 id）。图必须能回答"这条边为什么存在"——与验证引擎可审计原则一致。
- **BD-5 — 语义相似 = 建议信号，不是 Gate**：B2 语义去重是 Human Review Queue 的 advisory 标记（如 "semantically close to H07 (0.87)"），**不是消除性 Gate**。语义相近但 context 不同 = CONDITIONING / EXTENDS 的有意演化（ADR-0501 AD-8：包络差异是演化素材，不是重复）；机器不得据此判定重复或研究价值（AD-2 延续）。匹配器版本化（matcher_version 进 provenance）；默认实现必须是确定性、离线可复现的算法；embedding 只作为可插拔 matcher 实现，不冻结具体模型、不引入向量存储（向量为查询期派生）。
- **BD-6 — V1.1 contexts 边界**：B2 **不升级 V1 契约**。图对 context 维度无感：context 节点为集合语义（BD-4 VALID_IN），天然容纳 V1.1 多维多 context；V1.1 契约升级走单独 ADR，且该 ADR 不得要求图改变关联语义（只扩展节点来源）。
- **BD-7 — Source 耗尽判定（查询派生，非状态）**：操作定义 = source 下 killed 数 ≥ `min_deaths`（默认 2，可配）且无存活 hypothesis（status ∈ passed / shadow / small_capital / production）→ exhausted。exhausted 是查询派生结果：**不持久化、不进 Ledger、不进 Registry**（双路径：不新增状态位）。G3 NEW_SOURCE 校验与 G4 Memory Collision 语义不变——耗尽不自动放行，研究价值判断归人。
- **BD-8 — 查询基元契约（B-E2 对齐，contract-level）**：
  1. `deaths(group_by=source|regime|reason)` — 统一"killed 分组"查询面（吸收 `death_ledger_by_*` 为同一实现，不复制）
  2. `lineage_trace(hypothesis_id)` — upstream / downstream（EXTENDS / COUNTERS / CONDITIONS / OVERRIDES 链，含 A2-era flat 回退）
  3. `sources_exhausted()` — BD-7 定义
  4. `semantic_neighbors(claim)` — advisory 标记（BD-5）；claim = DraftHypothesis 的语义化描述（source / direction / context / name / description），返回 `[{hypothesis_id, score}]`，分数**不进入 GateVerdict 链**
  5. `collision_view(cycle)` — 供 M5 断言 A/C 与 G4 的图谱化基元（断言语义零变化）
  - 查询只读真相源；不要求新 schema；CLI 形态 = `sf alpha graph <query>`（新子命令），查询子命令名冻结：`deaths` / `trace` / `exhausted` / `neighbors` / `collisions`。
- **BD-9 — 删除纪律（双路径）**：不新增平行数据对象；`death_ledger_by_*` / `known_sources` / `known_contexts` / `cycle._lineage_from_evidence` 与图查询是同一实现家族——B2 以单一**只读投影模块**（`knowledge_graph`）承载图查询面（不扩展现有 memory.py 的投影函数集），内部复用 `build_memory_view` 装配与既有投影函数族（`death_ledger_by_*` / `known_sources` / `known_contexts` / `cycle._lineage_from_evidence`），禁止复制粘贴实现。

## Alternatives Considered

- **A — SQLite 物化图谱表（视图 / 快照）**：拒绝——引入第二真相与刷新 / 失效语义，违背"Graph 是投影"冻结约束；当前数据规模（数十假设 / 千级事件）无需持久化索引。
- **B — 引入第三方内存图库（networkx 等）**：拒绝——新增运行时依赖与序列化边界；7 类受控边 + 纯投影足够表达，图库算法能力当前无需求。
- **C — B2 就把 embedding 语义去重做成 Gate**：拒绝——机器不得判定"语义重复"为研究价值问题（AD-2）；外部模型默认实现破坏契约级确定性（Q6），且引入向量存储违背"不引入平行存储"。
- **D — 从 Registry 对象读 lineage 建边**：拒绝——`AlphaHypothesis` 无 lineage 字段（F7），且 Registry 是运行时投影；边事实来源必须是 Ledger creation evidence（F3）。
- **E — 不做 B2，保持 memory 投影函数**：拒绝——`death_ledger_by_*` 只能按单键分组，无法回答 lineage 追溯 / source 耗尽 / 语义近邻 / 周期碰撞视图，B-E2 无法达成。

## Consequences

- **正面**：B-E2 可测；图查询零写入风险；lineage 追溯首次成为一等查询（基于已持久化事实）；语义 advisory 提升人工审阅吞吐且不越机器边界。
- **代价**：图是派生视图，查询成本随假设规模线性增长（当前可接受，超限走 Review Trigger）；语义 matcher 的确定性质量需要 B2 内单独校准，不得悄悄引入外部模型；A2-era 假设无边 / 缺 lineage，追溯结果含"未知"语义，CLI 必须明示。
- **风险**：V1.1 contexts 落地时 context 节点来源需同步扩展（单独 ADR）；`collision_view` 若实现偏差可能改变 M5 断言语义——用 parity 断言锁定（验收 3）。

## Migration Boundary

- **B2 范围内**：`knowledge_graph` 投影模块（复用 `build_memory_view` 装配 + creation evidence lineage 重建）；`sf alpha graph` CLI（查询面）；B-E2 退出门脚本（确定性、固定种子 / 固定输入，与 `b1_p0_baseline.py` 同构）。
- **明确不做**：V1.1 contexts 契约升级（单独 ADR）；B3 排程 / 预算执行（`budget` 仍是 directive 字段）；B4 相关性护栏 / 周期自动推进；B5 outcome wiring / Bandit 回注；embedding 模型选择与向量存储；自动审批（永不）。
- **验证引擎零改动**（延续 A2 冻结）；M5 断言语义零变化；Memory / Registry / Ledger 无新字段。

## B2 验收标准（评审版，待冻结）

1. **图谱可用性（B-E2）**：killed 假设可按 source / regime / reason 分组检索；extends 链可追溯（H06 → H02 返回上游 + 边依据）；`sources_exhausted()` 结果符合 BD-7 定义。
2. **零写入**：图投影与查询不写任何 Ledger / Registry / 新存储（脚本断言无写路径）。
3. **Parity**：M1 定向测试全绿；`approve → registry → validate → graph` 与既有 memory / cycle 结果一致（lineage_trace 与 `check_exit_a` 的 justification 判定一致）。
4. **Advisory 边界**：semantic_neighbors 不产生任何消除性 verdict、不写入 GateVerdict（G5 仍只做 L1/L2 结构去重）；Human Review Queue 构成不变（ADR-0501 AD-6 不变量延续）。
5. **双路径**：无新增平行存储；`death_ledger_by_*` 等既有投影被复用或收敛，无复制实现。

## Review Trigger

- 假设规模增长使纯投影查询超过可接受延迟（阈值 B2 计划阶段定）→ 重新评估物化。
- V1.1 contexts ADR 提出与图关联语义冲突的要求 → 修订本 ADR。
- 语义 matcher 需要引入外部模型 / 向量存储 → 单独 ADR。
- B-E2 退出标准修订 → 修订本 ADR。

## Approval Record

- **Status:** Draft for Implementation Review — v0.2（自审修订，待外部评审）
- **评审证据（代码核验，2026-08-04）：** F1–F8 见 Current Architecture Findings。
- **待评审问题：** BD-7 `min_deaths` 默认值；BD-5 语义 matcher 的默认算法（确定性、离线可复现）；物化阈值（Review Trigger）。
- **自审（2026-08-04）：** 逐条评审见 `docs/audit/B2_adr_self_review.md`；必须修复 3 项（BD-4 lineage 边映射 / context 事实来源 / 边出处精确化）与应该修复 5 项已并入 v0.2。
- **实施（2026-08-04, B2 Exit Gate PASS）：** I1–I11 全量落地；`scripts/b2_exit_gate.py` 10 项验收全绿（含 A2/B1 完整退出门回归）（deaths 三键 parity / trace 链 / exhausted BD-7 / neighbors advisory / 零写入 / collision_view↔check_exit_a parity / 确定性 / M1 定向 / B2 定向 57 passed）；报告见 `docs/audit/B2_exit_gate_report.md`，实施记录见 `docs/implementation/B2_Implementation_Log.md`。
- **合入前 code review 对账（BD-4 措辞精确化，2026-08-04）：** 本 ADR BD-4 的 lineage 边描述补充为——CONDITIONING / OVERRIDE_PRIOR 仅在携带 `ref_hypothesis_id` 时建 hypothesis→hypothesis 边（G3 不要求这两者带 ref；无 ref 时经 VALID_IN context 边表达）；已由 `test_knowledge_graph_edges.py::test_conditioning_edge_rule` 钉扎，实现与文本一致。