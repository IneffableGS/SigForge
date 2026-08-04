# B3 ADR 自审（逐条评审）记录

> **评审对象:** `docs/adr/0503-automated-experimentation.md`（v0.1 → 修订后 v0.2）
> **评审日期:** 2026-08-04
> **评审方式:** 逐条核对（Context / F1–F6 / BE-1–8 / Alternatives / Consequences / 验收 / Trigger）+ 代码事实复核
> **结论:** 建议放行进入 Issue Breakdown（必须修复 3、应该修复 4 已并入 v0.2；记录 4 不阻塞）

## 1. 结构与房规

| 检查项 | 结果 | 说明 |
|---|---|---|
| 编号 / 命名 | OK | `0503-automated-experimentation.md`（Phase 5 = 0501+，0501/0502 已占用，0503 正确） |
| 必含章节（README） | OK | Context / Decision / Consequences / Alternatives / Review Trigger 齐备；Phase Applicability 由 Migration Boundary 承担（与 0401/0501/0502 先例一致，记录） |
| 前置依赖声明 | OK | A2 退出标准（`A2_exit_gate_report.md`）/ B1 ADR-0501 / B2 ADR-0502 / B 蓝图 §4 B3、§7 开放参数引用正确 |
| 只冻结架构决策 | OK | 无代码实现描述；`ExperimentConfig` 为 contract-level；验收为行为级断言 |
| 范围纪律 | OK | 明确不做 B4（周期自动推进 / 相关性护栏 / 成本调度）与 B5（outcome wiring / Bandit 回注）；未引入 A2 之外新方向 |

## 2. Current Architecture Findings（逐条复核代码）

| # | 结论 | 核验证据 |
|---|---|---|
| F1 | 属实（v0.1 表述已修正） | `research_directive.py:34` `budget: int = 20  # machine draft cap per round`；生成端已消费 budget 截断候选：规则路径 `selected = params[:budget]`（`research_agent.py:293`）、LLM 路径 `payload[:budget]`（`:461`）。B3 缺口 = 跨轮次记账与调度语义（round 摘要 / 预算累计 / 频率与并发门），非"无消费方"（M1） |
| F2 | 属实 | 完整编排序列只在 `scripts/a2_exit_gate.py:63 validate()`（`build_scorecard` :80 / `evaluate_hypothesis_gate` :83 / `record_validation_evidence` :92 / `update_status` :94-107）与 M1 单测；`cli/alpha.py:572-676` 子命令 draft/list/approve/reject/agent(draft)/cycle(check)/graph(deaths/trace/exhausted/neighbors/collisions)，无批量自动验证命令 |
| F3 | 属实 | 进入 Lifecycle Ledger 的唯一通道 = `draft.py:446 approve_draft`（B1：机器不写 Ledger）；验证写入 = `memory.py:124 record_validation_evidence`（EvaluationLedger）+ `hypothesis_registry.py:171 update_status`（LifecycleLedger），A2 既有 |
| F4 | 属实 | `lifecycle.py:73-80` `HypothesisTransitionEvent` 无 cycle 字段；`lifecycle_events` schema（:44-52）无 cycle 列；`cycle_start` 由 terminal event 时间戳派生先例 `b2_exit_gate.py:140`；`reference_cycle` 现为自由字符串（`b1_exit_gate.py:63/71/200` "B1-EXIT"） |
| F5 | 属实 | `research_agent.py` `inject_memory` + `generate_drafts(directive, memories=...)`（:284-293）；B2 查询基元 deaths / trace / exhausted / neighbors / collisions 可作下一轮注入源（`cli/alpha.py:643-669`）——B-E3 相关性观测基础 |
| F6 | 属实 | 全仓无 `min_interval` / `max_concurrent_cycles` / `max_rounds` 实现（仅 ADR 声明）；Registry / Ledger 为共享投影，无锁、无间隔门、无隔离语义 |

## 3. Architectural Decisions（逐条评审）

| # | 结论 | 发现与处置 |
|---|---|---|
| BE-1 | OK | 编排器组合的原语全部为既有资产（F2/F3）；"不复制 M1 实现"延续 A2 冻结与双路径原则；与 B 蓝图 §4 B3 定义一致（B3 不是新引擎） |
| BE-2 | OK（应修 S1 并入） | round 摘要三字段（生成数 / G1–G5 过滤数 / 入队数）已补——G5 去重为 B1 I9 既有实现（`__init__.py:121 G5_GATE`；gates.py 头注释 G1-G4 + G5 去重）；派生记账不持久化与双路径一致 |
| BE-3 | OK（应修 S2 并入） | `ExperimentConfig(min_interval_seconds, max_concurrent_cycles=1, max_rounds)`；**冻结串行**；"超频 / 超并发请求在产生任何副作用前被幂等拒绝"已补；并发 >1 属 B4 前置，与蓝图 §7 开放参数对齐 |
| BE-4 | OK（必须修复 M2 并入） | cycle id 冻结为 operator 声明的 `B3C-<n>`（n 正整数）+ 格式校验（`B3C-\d+`）+ 单调递增（上限从既有 Ledger 证据 `reference_cycle` 派生，无新存储）；`cycle_start` 从 Ledger 最后终端事件时间戳派生（F4 先例）；不新增状态位 |
| BE-5 | OK | W2 不取消（ADR-0501 精化不变）；自动验证只作用于已批准假设，审批仍是进入 Ledger 的唯一通道；B-E1"无人干预"= 研究作者自动化，非取消审批（M3 措辞明确） |
| BE-6 | OK（应修 S3 并入） | 幂等 / 可中断 / 可重放；相同 directive + seed → 相同 batch 与 B1 Q6 契约一致；`--dry-run` 冻结为只读推演零写入；`--max-rounds` 手动上限 |
| BE-7 | OK | 零新存储，唯一写入 = `approve_draft` / `record_validation_evidence` / `update_status` / DraftStore；schedule / limits 为 frozen `ExperimentConfig`（代码级），不持久化 |
| BE-8 | OK | `research_directive.py:8` docstring："Planner / priority / cost scheduling are B4 concerns and deliberately absent"；budget 条数语义与 token 成本解耦成立，B3 只执行条数预算 |

## 4. Alternatives / Consequences / 验收 / Trigger

| 检查项 | 结论 | 说明 |
|---|---|---|
| Alternatives A–D | OK | A 新表持久化拒绝（第二真相）/ B 无 queue 断点拒绝（破坏 W2 治理断点）/ C 连续自动推进拒绝（B-E3 护栏缺失，归 B4）/ D token 成本并入 budget 拒绝（budget 冻结为条数语义）——均与冻结约束一致 |
| Consequences | OK | 正面 / 代价 / 风险与 BE 决策呼应；parity 断言（approve→validate 与 `a2_exit_gate` 固定种子一致）与零写入 `--dry-run` 断言成对覆盖"封装改变 M1 语义 / 副作用遗漏"两类风险 |
| 验收 1 | OK（必须修复 M3 并入） | `approve_draft(author_of_record=...)` 模拟人类审批；机器不自动批准；全部状态迁移来自 Ledger append；无新存储文件 |
| 验收 2 | OK（应修 S1 并入） | budget=N 的 round 产出 ≤ N 条入队草稿；round 摘要记录生成数 / 过滤数 / 入队数 |
| 验收 3 | OK（应修 S3 并入） | 幂等重放（相同 directive + seed 相同 batch）+ 中断续跑不重复写（Ledger 行数断言）+ `--dry-run` 零写入（Ledger / DraftStore 行数不变） |
| 验收 4 | OK（应修 S2 并入） | `min_interval` / `max_concurrent_cycles` / `max_rounds` 生效；超限请求无副作用拒绝 |
| 验收 5 | OK | M1 定向全绿 / B1/B2 退出门全绿 / approve→validate 固定种子 parity 与 A2 一致 |
| Review Trigger | OK | 并发 >1 → B4 前置 ADR；token 成本 → B4 成本调度 ADR；自动暂停 → B4 相关性护栏 ADR；B-E1 退出标准修订 → 修订本 ADR，四项齐备 |

## 5. 三层汇总

**必须修复（3，已并入 v0.2）**
- M1: F1 事实修正——budget 生成端已截断（`research_agent.py:293` 规则路径 / `:461` LLM 路径），B3 缺口是跨轮次记账与调度语义，非"无消费方"
- M2: BE-4 cycle id 派生冻结——`B3C-<n>` 声明式 + 格式校验（`B3C-\d+`）+ 单调递增（上限从既有 Ledger 证据 `reference_cycle` 派生，无新存储）
- M3: B3-E1 模拟人类审批措辞明确——`approve_draft(author_of_record=...)` 代表人类审批，机器绝不自动批准

**应该修复（4，已并入 v0.2）**
- S1: 验收 2 补 round 摘要三字段（生成数 / G1–G5 过滤数 / 入队数）
- S2: BE-3 补"超频 / 超并发请求在产生任何副作用前被幂等拒绝"
- S3: BE-6 补 `--dry-run` 冻结为只读推演（零写入断言）
- S4: 待评审问题"频率与并发上限"改"频率默认值（min_interval 默认）"——避免与 BE-3 配置门重复表述

**记录即可（4，不阻塞）**
- R1: `min_interval_seconds` 默认值留计划阶段定（ExperimentConfig 数值开放参数，部署配置决定）
- R2: round 摘要落盘形态（派生视图 vs 报告文件）留计划阶段定
- R3: Approval Record"待评审问题"中的 cycle id 命名与 BE-4 冻结重复——应理解为外部确认项（是否采纳 `B3C-<n>` 惯例），不构成架构未决
- R4: 单调递增校验边界 = 实验内序列；既有非 `B3C-` 前缀 `reference_cycle`（"B1-EXIT" 先例）不做全局统一强制，跨脚本前缀唯一性留 B4

## 6. 复验

- ADR v0.2 修订后关键标记全部命中（F1 事实 / BE-4 cycle id 派生 / B3-E1 措辞 / 验收 2/3/4 / 待评审问题）。
- 修订仅涉及 ADR 文档；未改动任何代码；未触碰 A2 冻结验证引擎与 M5 断言语义；未引入 A2 之外新方向。
- 下一步：B3 Issue Breakdown（基于 v0.2），先审 issue 颗粒度，再进入 Implementation Plan。