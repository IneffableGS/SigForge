# ADR Review: B3 Automated Experimentation（评审版）

> **Status: Draft for Implementation Review — v0.3（BF-1 决议修订，待外部评审）**
> **Architecture Freeze:** B3 v0.3（待外部评审）
> **前置:** A2 退出标准跑通（`docs/audit/A2_exit_gate_report.md`）；B1 Draft Approval Model 冻结（`docs/adr/0501-research-generator-draft-approval.md`）；B2 Knowledge Graph 合入（`docs/adr/0502-alpha-knowledge-graph.md`）
> **关联:** `docs/B_Autonomous_Alpha_Operating_System.md` §4 B3；`docs/A2_Alpha_Research_Infrastructure.md`

## Context

B3 = **Automated Experimentation**：把已可用的"草拟（B1）→ 审批（W2）→ 验证（M1）→ Memory（A2 M2）→ 图谱（B2）"串成可排程、有预算约束、可重放中断的自动化实验循环。产物 = `experimenter` 编排模块。

B3 **不是**：新验证引擎、新存储、自动审批、周期自动推进（B4）、Outcome Wiring（B5）。参考 QuantML AxiomQ 的理念但不复制实现——B3 只编排 SigForge 自有 M0–M5/B1/B2 资产。

蓝图开放参数（`B_Autonomous_Alpha_Operating_System.md` §7）：自动实验频率与并发上限；相关性退化时的暂停策略（归 B4）。

## Current Architecture Findings

- **F1 — budget 已截断、无排程记账**：`ResearchDirective.budget` 已冻结为"每轮机器草稿上限"（`research_directive.py`），生成端已消费它截断候选：规则路径 `selected = params[:budget]`（`research_agent.py:288-293`）、LLM 路径 `payload[:budget]`（`:461`）。**缺的是跨轮次记账与调度语义**：无 round 摘要、无预算累计/拒绝、无频率/并发门——执行 / 调度语义归 B3（docstring："Planner / priority / cost scheduling are B4 concerns and deliberately absent"）。
- **F2 — 验证组件已打包，编排序列只在脚本**：`scorecard.build_scorecard` / `governance.evaluate_hypothesis_gate` / `spec.ValidationSpec` / `memory.record_validation_evidence` 均已打包；完整编排序列（scorecard → spec → gate → evidence → 状态迁移）只在 `scripts/a2_exit_gate.py` 的 `validate()` 与 M1 单测中；CLI 无批量自动验证命令。实验循环需要把该序列封装为可调用步骤（复用，不复制）。
- **F3 — Ledger 写入通道冻结**：`approve_draft` 是进入 Lifecycle Ledger 的唯一通道（B1：机器不写 Ledger）；验证写入 = `record_validation_evidence`（EvaluationLedger）+ `update_status`（LifecycleLedger），A2 既有。
- **F4 — cycle identity 缺稳定引用**：Lifecycle Ledger schema 只有 hypothesis 维度事件（无 cycle 字段）；`cycle_start` 是 `split_cycles` / M5 断言的边界参数，可从 Ledger 事件时间戳派生；`reference_cycle`（memory_snapshot_ref 锚点）目前靠人工传入自由字符串。
- **F5 — 注入接口已就绪**：`research_agent.inject_memory` + `generate_drafts(directive, memories=...)`；B2 `knowledge_graph` 查询（deaths / sources_exhausted / collision_view）可作为下一轮注入源——B-E3 相关性观测的基础。
- **F6 — 频率/并发无现状约束**：多个周期并发推进时 Registry / Ledger 是共享投影，无锁、无间隔门、无隔离语义。

## Architectural Decisions

- **BE-1 — Experimenter 是编排器，不是新引擎**：`experimenter` 只组合既有原语——`generate_drafts → process_batch →（人工）approve → validate（M1 路径）→ record_validation_evidence → update_status → cycle digest`。不新增 Gate、不新增验证语义、不复制 M1 实现（双路径延续）。
- **BE-2 — 预算执行 = 派生记账，不持久化**：budget 是 directive 输入；生成端继续截断（F1 现状），B3 补 round 摘要（生成数 / G1–G5 过滤数 / 入队数），预算计数器不新增存储；超预算在产生任何写之前被拒绝。
- **BE-3 — 频率与并发 = 配置门，默认串行**：`ExperimentConfig(min_interval_seconds, max_concurrent_cycles=1, max_rounds)`。超频 / 超并发请求在产生任何副作用前被幂等拒绝。**冻结 `max_concurrent_cycles=1`**；并发 >1 需要 cycle 隔离语义，属 B4 周期自动推进的前置，B3 不启用。
- **BE-4 — 周期推进与 cycle identity**：cycle id 冻结为 operator 在 run 时声明的 `B3C-<n>`（n 为正整数），注入 `reference_cycle`（memory_snapshot_ref 锚点，沿用现有契约）；experimenter **始终强制格式校验**（`B3C-\d+`）；**跨 run 单调 = operator 治理项**——对低于会话内已见值的声明给出 warning，不硬阻断；run 内单调仅适用于多 round 模式，串行冻结下自然退化为格式校验。**BF-1 决议（v0.3）：** 原单调上限表述（从既有 Ledger 证据中的 `reference_cycle` 派生）不成立——`reference_cycle` 不在 Ledger creation evidence 中（`_approval_evidence` 无该字段；`memory_snapshot_ref` 仅存在于 draft 级 GateVerdict，审批后随 DraftStore 移除）；**全局 cycle cursor 归 B4**（B4 自有 ADR 定义持久化形态，不受 B3 零新存储约束）。`cycle_start` 从 Ledger 最后终端事件时间戳派生，不新增状态位。下一轮 Memory / 图谱注入来自上一轮 Ledger 事实。
- **BE-5 — 自动验证只作用于已批准假设**：机器的自动实验不产生批准（W2 不取消，ADR-0501 精化不变）；排程循环停在"草拟 → 队列"，人类审批通过后自动验证。B-E1"无人干预"指研究作者自动化，审批仍是进入 Ledger 的唯一通道。
- **BE-6 — 幂等 / 可中断 / 可重放**：相同 directive + seed → 相同 batch（B1 Q6 契约）；experimenter 每步可独立重放；中断后从 Ledger 派生状态续跑，不重复写。`--dry-run` = 只读装配 + 查询 + 排程推演，不执行任何写路径（断言零写入）；`--max-rounds` 提供手动上限。
- **BE-7 — 双路径延续（零新存储）**：唯一写入 = 既有 `approve_draft` / `record_validation_evidence` / `update_status` / DraftStore；不新增表、不新增 Ledger、不新增状态位。schedule / limits 是 frozen `ExperimentConfig`（代码级），不是持久化对象。
- **BE-8 — 成本调度边界冻结**：B3 只执行"预算条数"（BE-2）；LLM token 成本上限 / 优先级规划归 B4（`research_directive.py` docstring 已声明）。B3 开放参数 = 频率 / 并发上限数值，由部署配置决定。

## Alternatives Considered

- **A — 排程状态持久化为新表**：拒绝——引入第二真相，违背双路径；run 状态可从 Ledger + DraftStore 派生。
- **B — 生成 + 过滤内联（无独立 queue 断点）**：拒绝——破坏 W2 人工治理断点；排程必须停在队列。
- **C — B3 就做连续自动推进**：拒绝——相关性护栏（B-E3）与暂停策略未实现，无护栏的实验扩增不可接受；属 B4。
- **D — 把 token 成本并入 budget**：拒绝——budget 已冻结为条数语义（B1）；token 成本依赖 provider / 模型开放参数，归 B4 成本调度。

## Consequences

- **正面**：实验循环可排程、可预算、可重放；机器产出上限可控；人工治理断点保留；无新存储。
- **代价**：串行周期吞吐受人工审批节流（B3 范围可接受）；budget 条数 ≠ 计算成本（token 上限未覆盖）；cycle 隔离（并发 >1）未实现，多假设并行实验需 B4。
- **风险**：自动验证封装若出错会改变 M1 语义——parity 断言锁定（approve→validate 与 `a2_exit_gate` 固定种子一致）；experimenter 副作用遗漏——零写入 / 只读 `--dry-run` 断言。

## Migration Boundary

- **B3 范围内**：`experimenter` 编排模块 + `sf alpha experiment run` CLI + `ExperimentConfig` + 幂等 / 预算 / 频率断言 + B3 退出门脚本（复用 a2/b1/b2 退出门）。
- **明确不做**：B4 周期自动推进 / 相关性护栏 / 成本调度 / priority planner；B5 outcome wiring / Bandit 回注；自动审批（永不）；并发周期隔离（>1）；不自动交易。
- **验证引擎零改动**（延续 A2 冻结）；M5 断言语义零变化；Memory / Registry / Ledger 无新字段。

## B3 验收标准（评审版，待冻结）

1. **B3-E1 编排可用**：`sf alpha experiment run` 单轮跑通 directive → batch → queue →（以 `approve_draft(author_of_record=...)` 模拟人类审批；机器不自动批准）→ auto-validate → memory 回写 → cycle 摘要；全部状态迁移来自 Ledger append；无新存储文件。
2. **B3-E2 预算执行**：budget=N 的 round 产出 ≤ N 条入队草稿；round 摘要记录生成数 / 过滤数 / 入队数。
3. **B3-E3 幂等可重放**：相同 directive + seed 重放产出相同 batch；中断后续跑不重复写（Ledger 行数断言）；`--dry-run` 零写入（Ledger / DraftStore 行数不变）。
4. **B3-E4 频率 / 并发门**：`min_interval` / `max_concurrent_cycles` / `max_rounds` 生效；超限请求无副作用拒绝。
5. **B3-E5 零改动边界**：M1 定向全绿；B1/B2 退出门全绿；approve→validate 固定种子 parity 与 A2 一致。

## Review Trigger

- 需要并发周期（>1）或跨周期并行实验 → B4 前置 ADR。
- 需要 token 成本上限 / 优先级规划 → B4 成本调度 ADR。
- 相关性护栏需要"自动暂停"语义 → B4 相关性护栏 ADR（B3 只提供手动 `--max-rounds` 上限）。
- B-E1 退出标准修订 → 修订本 ADR。

## Approval Record

- **Status:** Draft for Implementation Review — v0.3（BF-1 决议修订，待外部评审）
- **自审（2026-08-04）：** 逐条评审见 `docs/audit/B3_adr_self_review.md`；必须修复 3 项（F1 事实修正 / BE-4 cycle id 派生 / B3-E1 措辞）与应该修复 4 项已并入 v0.2。
- **BF-1 决议（v0.3，2026-08-04）：** Issue Breakdown 颗粒度评审发现 BE-4 单调上限数据源不成立；采纳方案 A——格式校验始终强制 + 跨 run 单调 advisory（warning，不硬阻断）+ 全局 cycle cursor 归 B4。见 `docs/implementation/B3_Issue_Breakdown.md` §0。
- **待评审问题：** cycle id 命名已决议（BF-1 方案 A：格式保留 + 跨 run advisory，全局 cursor 归 B4）；round 摘要落盘形态已冻结为派生视图（Breakdown I3）；`--dry-run` 语义边界（已冻结为只读推演）；频率默认值（min_interval 默认，留 Implementation Plan 冻结）。
- **评审证据（代码核验，2026-08-04）：** F1–F6 见 Current Architecture Findings。
- **实施（2026-08-04, B3 Exit Gate PASS）：** I1–I10 全量落地。核心 = `experiment.py` 编排内核（`ExperimentConfig` / `validate_step` / `run_round` / `run_experiment` / `simulate_experiment` / 三门 + cycle id）+ CLI `sf alpha experiment run --dry-run`；`scripts/b3_exit_gate.py` 9 项验收全绿——E1 单轮全链路 + 审批注入（`approve_draft(author_of_record=...)`，机器零 `approve_draft`）/ E2 budget 截断 + 三字段摘要 / E3 重放同 batch + 续跑不重复写 + dry-run 零写入（含 CLI 子进程）/ E4 三门超限零副作用 / E5 M1+B3 定向测试 + B1/B2 退出门 subprocess 回归 + approve→validate 固定种子 parity 与 A2 一致 / 确定性（两次运行 checks 完全一致）。B3 定向测试 43 passed（7 文件，含 cycle_start 派生 2 例）；M1 定向 56 passed；B1/B2 定向回归 188 passed。报告见 `docs/audit/B3_exit_gate_report.md`，实施记录见 `docs/implementation/B3_Implementation_Log.md`；合入前 Code Review 已关闭（必须修复 1 项：cycle_start 派生，已修；复验全绿），见 `docs/audit/B3_code_review_closure.md`。