# B2 Issue Breakdown

> **Status: Draft for Review — v0.1（颗粒度待评审）**
> **Freeze:** B v0.1 · ADR-B2 v0.2（自审修订，待外部评审）
> **前置材料:** `docs/B_Autonomous_Alpha_Operating_System.md`（B2）、`docs/adr/0502-alpha-knowledge-graph.md`、`docs/audit/B2_adr_self_review.md`
> **范围:** 仅 B2（Alpha Knowledge Graph 投影 + 查询面 + CLI + B-E2 退出门）。Validation 引擎零改动；V1.1 contexts / B3 排程 / B4 学习循环 / B5 Outcome Wiring / embedding 模型与向量存储明确不在本 breakdown 内。
> **契约来源:** ADR-B2 v0.2 的 BD-1 ~ BD-9（含自审修订 M1–M3 / S1–S4 / S6）+ B-E2 验收 1–5。

## 1. 目标

把 ADR-B2 v0.2 的 9 项冻结契约拆成可执行 issue。每个 issue 含：关联契约、范围（引用文件）、验收标准（可测）、新增/受影响测试、依赖。硬约束：**零写入**（图投影不写任何 Ledger / Registry / 新存储）、**零复制**（`death_ledger_by_*` 等既有投影只复用不重建）、**断言语义零变化**（M5 A/C、G4）。

## 2. Issue 列表

### Track A — 图投影核心（Graph Core）

#### B2-I1: knowledge_graph 只读投影模块骨架
- **契约:** BD-1 / BD-2 / BD-9（v0.2：只读投影模块，不扩展 memory.py 投影函数集）
- **范围:** 新模块 `src/sigforge/layer7_evolution/alpha/knowledge_graph.py`（纯函数、无状态、无写路径）。装配复用 `build_memory_view`（registry + LifecycleLedger + EvaluationLedger）+ creation evidence lineage 重建（复用 `cycle._lineage_from_evidence` 同族逻辑，禁止复制粘贴）。提供只读入口：输入 = registry / ledgers / 可配参数；输出 = 图查询面。
- **验收:** 模块无任何写路径（DB 连接只读或以内存装配传入）；同一真相源两次装配输出一致（确定性）；不新增持久化 / 缓存。
- **测试:** `test_knowledge_graph_module`（零写入断言：装配/查询前后 ledger 行数不变）。
- **依赖:** 无（消费既有模块）。
- **风险:** 装配成本随假设数线性增长——当前规模可接受（Review Trigger 记录）。

#### B2-I2: 节点 / 边构建（BD-4 全量）
- **契约:** BD-4（v0.2：7 类边 + lineage code→边映射 + 边出处）
- **范围:** 节点 = hypothesis / source / context / reason；边 = `HAS_SOURCE` / `VALID_IN` / `DIED_WITH` / `EXTENDS` / `COUNTERS` / `CONDITIONS` / `OVERRIDES`。映射规则：NEW_SOURCE → HAS_SOURCE；NEW_CONTEXT / CONDITIONING → VALID_IN；EXTENDS_PRIOR / COUNTER_HYPOTHESIS / CONDITIONING / OVERRIDE_PRIOR → 四类 lineage 边。显式 context 事实来源 = creation evidence 的 `context` 字段（`AlphaHypothesis` 无此字段）。A2-era 无 lineage 的 evidence 回退 flat `extends_prior` / `human_override`（与 `check_exit_a` 语义一致）。每条边携带出处（creation evidence JSON 为主 + ledger 行引用 / timestamp 为辅；不承诺 dataclass 级 event_id）。
- **验收:** H06（extends H02）建出 EXTENDS 边且出处可回溯；H01–H05（builtin，无 lineage）无边但节点存在；DIED_WITH 的 reason 全部 ∈ `REASON_PRIMARY_CODES`；context 节点按 `(regime | context)` 集合归一。
- **测试:** `test_knowledge_graph_edges`（映射矩阵 + A2-era 回退 + 出处字段）。
- **依赖:** I1。
- **风险:** 出处字段实现与 ADR 措辞偏差——验收锁定 evidence JSON 字段存在性。

#### B2-I3: deaths 查询基元（收敛 death_ledger_by_*）
- **契约:** BD-8 #1；B-E2 验收 1
- **范围:** `deaths(group_by=source|regime|reason)` 统一"killed 分组"查询面；内部复用 `death_ledger` / `death_ledger_by_source` / `death_ledger_by_regime` / `death_ledger_by_reason`（memory.py）为同一实现，**禁止复制实现**。
- **验收:** group_by 三键结果与既有 `death_ledger_by_*` 逐条一致（parity 断言）；空 memory 返回空分组（稳定）。
- **测试:** `test_knowledge_graph_deaths`（三键 parity + 空集）。
- **依赖:** I1。
- **风险:** 低（纯收敛）。

#### B2-I4: lineage_trace 查询基元
- **契约:** BD-8 #2；B-E2 验收 1（extends 链追溯）
- **范围:** `lineage_trace(hypothesis_id)` 返回 upstream / downstream（EXTENDS / COUNTERS / CONDITIONS / OVERRIDES 链）+ 每条边的依据（basis + ref + 出处）。A2-era 无 lineage 的节点：返回空链并标记 `provenance="unknown"`（CLI 明示，ADR Consequences 要求）。
- **验收:** H06 → upstream 含 H02（边依据 = EXTENDS_PRIOR + evidence ref）；H01 → 空 + unknown 标记；多跳链（A→B→C）可遍历。
- **测试:** `test_knowledge_graph_trace`（单跳 / 多跳 / unknown / 环防护——若出现环需报告而非死循环）。
- **依赖:** I2。
- **风险:** 环（lineage 引用循环）——验收含环检测报告。

#### B2-I5: sources_exhausted 查询基元
- **契约:** BD-7；BD-8 #3；B-E2 验收 1（v0.2 补充）
- **范围:** `sources_exhausted(min_deaths=2)` 查询派生：source 下 killed 数 ≥ min_deaths 且无存活（status ∈ passed / shadow / small_capital / production）→ exhausted。**不持久化、不进 Ledger / Registry**；G3 / G4 语义不变（耗尽不自动放行）。
- **验收:** 构造 killed×2 且无存活的 source → exhausted=True；同 source 存在 passed → False；min_deaths 可配（1/3 生效）；无副作用（查询后 ledger 行数不变）。
- **测试:** `test_knowledge_graph_exhausted`（阈值矩阵 + 存活豁免 + 零写入）。
- **依赖:** I1。
- **风险:** 低；min_deaths 默认值 2 为评审问题，实现时以参数化暴露。

### Track B — 语义与周期（Semantic & Cycle）

#### B2-I6: semantic_neighbors advisory 基元
- **契约:** BD-5（advisory 非 Gate）；BD-8 #4（claim 定义）；B-E2 验收 4
- **范围:** `semantic_neighbors(claim)` 返回 `[{hypothesis_id, score}]`（降序）；claim = DraftHypothesis 语义化描述（source / direction / context / name / description）。matcher 版本化（matcher_version 进 provenance）；**默认实现 = 确定性、离线可复现的算法**（具体算法在 Implementation Plan 冻结，本 issue 冻结边界）；embedding 仅作可插拔实现，不引入向量存储；**结果不写入 GateVerdict、不产生消除性 verdict**（G5 仍只做 L1/L2 结构去重）。
- **验收:** 同一 claim 两次查询结果一致（确定性）；分数不入 GateVerdict 链（断言 gate verdicts 不受影响）；语义相近但 context 不同的假设不标记为重复（CONDITIONING 演化保护）。
- **测试:** `test_knowledge_graph_neighbors`（确定性 / 边界 / 不写 verdict）。
- **依赖:** I2（需节点）。
- **风险:** 默认 matcher 质量需计划阶段校准；若引入外部模型 → Review Trigger 单独 ADR。

#### B2-I7: collision_view 基元（M5 A/C + G4 复用）
- **契约:** BD-8 #5；B-E2 验收 3（parity）
- **范围:** `collision_view(cycle)` 输出 (source, regime) 碰撞 + lineage justification 的图谱化视图，供 M5 `check_exit_a` / `check_exit_c` 与 G4 复用；**断言语义零变化**（不改变 `check_exit_a` 签名与判定）。
- **验收:** `collision_view` 的碰撞/豁免判定与 `check_exit_a` 内部计算逐条一致（parity 断言）；cycle 1/2 分割行为与 `split_cycles` 一致。
- **测试:** `test_knowledge_graph_collisions`（与 check_exit_a parity + 空 cycle）。
- **依赖:** I2 / I4。
- **风险:** 实现偏差改变 M5 语义——parity 断言锁定。

### Track C — 界面与退出门（Surface & Gate）

#### B2-I8: sf alpha graph CLI（只读查询面）
- **契约:** BD-8（子命令名冻结）；B-E2 验收 2（零写入）
- **范围:** `sf alpha graph <query>` 子命令：`deaths` / `trace` / `exhausted` / `neighbors` / `collisions`（名字冻结，勿改）。只读；输出 JSON/表格；`trace` 对 unknown provenance 明示。
- **验收:** 5 个子命令可调用且输出与图投影一致；CLI 无写路径（运行前后 ledger 不变）。
- **测试:** `test_cli_graph_*`（5 命令冒烟 + 零写入）。
- **依赖:** I3–I7。
- **风险:** 低。

#### B2-I9: B-E2 退出门脚本 + 基线
- **契约:** B-E2 验收 1–5；Migration Boundary（确定性、固定种子 / 固定输入，与 `b1_p0_baseline.py` 同构）
- **范围:** `scripts/b2_exit_gate.py`：固定输入 fixture（复用 A2/B1：H01–H05 builtin + H06/H07 approved lineage 假设）→ 断言：deaths 分组可用（source/regime/reason）；trace 可追溯（H06→H02）；sources_exhausted 符合 BD-7；semantic_neighbors 不写 verdict；零写入；M1 定向测试全绿；parity 与 `check_exit_a` 一致。输出报告 `docs/audit/B2_exit_gate_report.md` + JSON。
- **验收:** 脚本确定性（两次运行输出一致）；全部断言 PASS 才退出码 0。
- **测试:** 脚本自检（固定 seed）。
- **依赖:** I3–I7 / I10。
- **风险:** fixture 漂移——复用既有基线，不新建合成数据。

#### B2-I10: 测试套件贯穿
- **契约:** 全部 BD；B-E2 验收 2/3/5
- **范围:** 各基元单测 + 零写入断言 + parity 断言（deaths ↔ death_ledger_by_*；collision_view ↔ check_exit_a）+ 双路径断言（无新存储文件产生、无复制实现——代码审查清单）。
- **验收:** 定向测试全绿；无新增持久化文件。
- **测试:** 本 issue 即测试编排。
- **依赖:** I1–I9。
- **风险:** 低。

#### B2-I11: 文档与 CLI 帮助
- **契约:** 全部
- **范围:** `sf alpha graph --help` 文案；ADR-B2 Approval Record 补评审结论；B2 实施记录（对齐 `docs/implementation/B1_Implementation_Plan.md` 风格）。
- **验收:** 帮助文本与实际子命令一致；ADR 状态流转正确。
- **依赖:** I8。
- **风险:** 低。

## 3. 依赖与执行顺序

```
P0（复用既有基线，不新建）
  ↓
I1（模块骨架）
  ↓
I2（节点/边）→ I3（deaths）· I4（trace）· I5（exhausted）
  ↓
I6（semantic_neighbors，可与 I3–I5 并行）
I7（collision_view，依赖 I2/I4）
  ↓
I8（CLI）· I9（B-E2 退出门，依赖 I10 断言）
  ↓
I10（测试贯穿）· I11（文档）
```

建议批次：**P0**（基线确认）→ **P1**（I1 + I2）→ **P2**（I3 + I4 + I5 + I6 + I7）→ **P3**（I8 + I9 + I10 + I11）→ B-E2 退出门。

## 4. B-E2 退出门判定（对齐 ADR 验收 1–5）

1. 图谱可用性：deaths 三键分组 + trace 追溯 + sources_exhausted（ADR 验收 1）。
2. 零写入：图投影/查询不写 Ledger / Registry / 新存储（验收 2）。
3. Parity：M1 定向全绿 + collision_view ↔ check_exit_a 一致（验收 3）。
4. Advisory 边界：semantic_neighbors 无消除性 verdict、不写 GateVerdict（验收 4）。
5. 双路径：无平行存储、无复制实现（验收 5）。

## 5. B2 范围外（后续工作项）

- **V1.1 contexts 契约升级**（多维 `contexts`）：单独 ADR；图仅需扩展 context 节点来源（BD-6）。
- **B3 Automated Experimentation**：排程 / 预算执行语义 / 频率并发 / 成本调度（`budget` 仍是 directive 字段）。
- **B4 Continuous Learning Loop**：周期自动推进 + 相关性护栏（M5 A–D 回归监控）。
- **B5 Outcome Wiring**：真实结果 → Bandit 回注；Strategy Implementation / Execution Policy。
- **embedding 模型选择 / 向量存储**：Review Trigger 触发时单独 ADR。
- **图谱物化（SQLite 视图）**：仅当查询延迟超阈值（Review Trigger）。
- **自动审批**：永不。