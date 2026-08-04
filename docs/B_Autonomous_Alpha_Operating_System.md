# B — Autonomous Alpha Operating System（蓝图 v0.1 草案）

> **Status: Draft for Implementation Review — 访谈冻结中（Q1–Q7 已冻结；B v0.1 未批准实施）**
> **Architecture Freeze: B v0.1（访谈冻结 Q1–Q7；`docs/adr/0501-research-generator-draft-approval.md` 评审版已落盘，待批准）**
> **前置:** A2 退出标准 A/B/C/D 已跑通（见 `docs/audit/A2_exit_gate_report.md`）
> **关联:** `docs/A2_Alpha_Research_Infrastructure.md`（A2 v0.1 蓝图，本蓝图是其战略终态）、`docs/adr/0401-generic-hypothesis-validation.md`

## 1. 定位

A2 把 SigForge 推进到"人类作者闭环"：草拟（薄）→ 验证（深）→ Memory（深）→ 分配（薄）。B 阶段把同一闭环的**草拟环节**从"人类作者手动产出"扩展到 **Research Agent 机器产候选、人类审批保留**，最终形成持续发现、验证、记忆、分配 Alpha 的操作系统。

参考 QuantML AxiomQ Model 的理念（AI-native Quant Research、Research Agent、Alpha Hypothesis Generation、Knowledge Graph、Automated Experimentation、Continuous Learning Loop），**但不复制其实现**：B 不引入平行存储，不脱离 SigForge 已有的 Ledger/Memory 架构。

## 2. 与 A2 的边界（不重复建设）

A2 已交付并跑通：

- Lifecycle Ledger（真相源，event-sourced）+ Registry 投影 + `restore_from_ledger`
- ValidationSpec / SourceSpec / IcMethod + 通用 IC 测量引擎（M1）
- 三值 Gate（falsified/validated/insufficient_evidence）+ 方向归一（raw 证据保留）
- Alpha Memory：Evidence View + Death Ledger + cycle digest（M2）
- Draft Pipeline + V1 契约 + 死因规避 + 人类批准 + Legacy Adapter（M4）
- Research Loop：passed → candidate → eligible pool（M3，Hypothesis ≠ Strategy ≠ Arm）
- Cycle Validation 退出断言 A/B/C/D（M5，`sf alpha cycle check`）

**B 新增（本蓝图范围）：**

- Research Agent：数据注入 + Memory 注入 + 自动假设生成（规则 + LLM），输出符合 M4 契约的候选草稿
- Alpha Knowledge Graph：把 hypothesis / source / regime / reason / death 的关联投影成可查询图谱
- Automated Experimentation：自动排程"草拟 → 验证 → Gate → Memory 回写 → 下一轮"
- Continuous Learning Loop：周期自动推进 + 相关性护栏（复用 M5 断言做回归监控）
- 真实结果接线：`OutcomeRewardHook → Bandit weight re-injection`（A2 蓝图 M3 明确留到 B）

## 3. 核心闭环（延续 A2 分层）

```
Research Agent（机器候选）
      │  Memory 注入 + 数据注入 + V1 契约 + 死因规避
      ▼
Draft Pipeline（人类审批 · W2 保留，机器是 draft-author）
      ▼
Validation Engine（M1 自动：IC 测量 → Gate → 状态迁移）
      ▼
Alpha Memory（自动：证据链 + 死因账本 + cycle digest）
      ▼
Knowledge Graph（投影：为什么活 / 为什么死 / 哪些源已耗尽）
      ▼
Research Agent（下一轮，Memory + 图谱注入）
```

- **Hypothesis ≠ Strategy ≠ Bandit Arm** 分层不变；B 不把假设直接变成 arm。
- **W2 不取消（ADR-0501 精化，非 Override）**：人类仍是 author of record；机器产出候选 + 确定性预筛（G1–G5），人的批准是进入 Ledger 的唯一通道。审批职责 = 研究治理签名，不是字段确认。
- **Ledger 是真相，图谱是投影**：Knowledge Graph 不建平行存储，与 Memory 一样从 Ledger/Evidence Ledger 投影。

## 4. 里程碑草案（冻结顺序，待访谈/ADR 冻结）

- **B1 — Research Agent 骨架**：数据注入（snapshot/factor panel）+ Memory 注入（death ledger + 图谱查询）+ 假设生成器（规则 + LLM），输出 `DraftHypothesis`（复用 M4 契约、死因规避、V1 校验）。产物：`research_agent` 模块 + `sf alpha agent draft` 命令。**Draft Approval Model 已冻结**：`docs/adr/0501-research-generator-draft-approval.md`（评审版）；`DraftHypothesis` 携带 lineage（ResearchLineage v0.1）+ `context`。
- **B2 — Alpha Knowledge Graph**：图谱化关联（hypothesis-source-regime-reason-death-extends）；查询接口（"killed 源按 reason 分组"、"H06 由 H02 衍生"、"哪些 source 已耗尽"）。产物：`knowledge_graph` 投影模块 + 查询 CLI。
- **B3 — Automated Experimentation**：自动排程器——批量草拟 → 批量验证 → Memory 回写 → 周期推进；预算/频率/并发控制；所有写操作仍走 Ledger append。产物：`experimenter` 编排模块。
- **B4 — Continuous Learning Loop**：周期自动推进 + 相关性护栏（复用 M5 断言 A/B/C/D 做回归监控，相关性退化即告警/暂停）；产物：`sf alpha cycle advance` + 监控钩子。
- **B5 — Outcome Wiring（分配深化，A2 明确留到 B）**：`OutcomeRewardHook` 把真实结果接入 Bandit 分配；Strategy Implementation / Execution Policy 层评估。**独立 ADR，v0.1 不展开。**

## 5. 明确不做（双路径原则延续）

- **不自动交易**：B5 之前不触碰执行层；Reward 保持 counterfactual（A2 M3 约束）。
- **不取消人类审批**：机器不直接写 Ledger；候选草稿必须经 `approve_draft`（author-of-record）。
- **机器不判定研究价值**：机器 gate 只做低价值筛除（契约 / 可证伪 / lineage / 死因 / 结构重复）；intent / novelty / 是否值得消耗验证资源是人的专属权力（ADR-0501 AD-2 / AD-3）。
- **不引入平行存储**：Knowledge Graph / Memory 均为 Ledger 投影；唯一写入是 Ledger/Evidence Ledger append。
- **不做 AxiomQ 复制**：不引入其专有组件（memory graph 服务等）；复用 SigForge 自有 M0-M5 资产。
- **不放宽死因规避**：killed 源自动重试仍被 M4 记忆检查拦截，除非 extends/override。

## 6. 退出标准（B 草案，待访谈冻结）

- **B-E1 无人干预 cycle**：一个完整周期由机器草拟 ≥N 条 → 人类审批通过 ≥1 → 自动验证 → Memory 回写 → 下一周期草拟与上一周期 Memory 可观测相关（复用 M5 断言 A）。
- **B-E2 图谱可用**：killed 假设可按 source / regime / reason 检索并追溯 extends 链。
- **B-E3 相关性护栏**：连续两个周期的 M5 A 断言保持通过（无解释重复零容忍）。
- **B-E4 分配深化（B5）**：真实结果 → Bandit 权重回注可查询、可回滚。

## 7. 开放参数（访谈/计划阶段定）

- LLM 提供方与模型（开放）；~~每周期机器草拟预算（条数/成本上限）~~ → 已冻结：`budget` 是 ResearchDirective 字段，执行 / 调度语义归 B3。
- ~~批量审批模型~~ → 已冻结：ADR-0501（机器预筛 + 人类治理，异常审批）。
- ~~生成可复现性~~ → 已冻结：契约级确定性（generator_version + directive hash + seed 进 provenance）。
- ~~去重策略~~ → 已冻结：L1 claim key hash + L2 lineage collision，无 embedding；语义去重归 B2。
- 图谱投影形态（SQLite 视图 vs 内存投影）与更新时机。
- 自动实验频率与并发上限；相关性退化时的暂停策略。
- B5 的 Strategy Implementation / Execution Policy 层范围。

## 8. 流程

```
B_Autonomous_Alpha_Operating_System.md（v0.1 草案）
      │
      ▼
架构访谈（Principal Quant Architect · 一次一个关键问题）
      │
      ▼
Architecture Freeze（B v0.x）
      │
      ▼
ADR Review（按里程碑 B1..B5 拆分）
      │
      ▼
Issue Breakdown → Implementation Plan → Coding
```

> 按 A2 教训：**本蓝图不直接进入 Coding**。先访谈冻结方向（含 B1 是否应以 Research Agent 骨架起步、图谱投影形态、机器草拟预算），再按里程碑逐个 ADR Review。
