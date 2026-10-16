# ADR-0201: Four Plane Architecture

- Status: Accepted
- Date: 2026-07-18
- Phase: 2
- Relates: ADR-0001, ADR-0007, ADR-0008
- Source: `docs/architecture/SigForge_Target_Architecture.md` §1–�?

## Context

现状�?`layer0`–`layer7` 包组织门控流水线，能力可用但平面边界不清：Policy 碎片分散、Control 易被当成业务层、编排与风控/执行职责纠缠。目标态需�?SigForge 演进�?**AI Native Quant OS**，在不照搬外部产品形态的前提下，给出长期可演进的系统分区�?
## Decision

采用 **四业务平�?+ Control 入口平面 + 横切能力**�?
| 平面 | 成员（逻辑�?| 性质 |
|---|---|---|
| **Control** | CLI、API、Orchestrator、配�?| 系统入口与编排；**不属�?*业务决策平面 |
| **Cognition** | Data、Research、Prediction、Alpha、Signal、AI | 感知与认�?|
| **Policy** | Risk、Portfolio、Approval | 治理与门�?|
| **Execution** | OMS、Execution Adapter | 交易真相与路�?|
| **Evolution** | Optimization、AI Evolution | 学习与优�?|
| **Cross-cutting** | Contracts、EventBus、Plugin Host、Persistence、Decision Ledger | 横切 |

Control **禁止**：生�?Signal、修�?Risk、创�?Order/OrderCommand、绕�?Policy�?
跨平面协作优先经 **Engine Contract + EventBus**；平面内可由 Orchestrator 同步调度，但完成须落合同事件�?
## Alternatives Considered

| 选项 | 结论 | 原因 |
|---|---|---|
| 保持�?L0–L7 叙事、不引入平面 | 拒绝作为目标�?| 无法一等化 Portfolio/Policy/OMS 边界，编排面持续膨胀 |
| 纯线性引擎链（无平面�?| 拒绝 | 难表�?Risk 否决、AI 横切、Control 非业务属�?|
| �?Control、引擎互相直�?| 拒绝 | 破坏 Module Boundary，易形成 God Object / 循环依赖 |
| 复制 Nautilus/TradingAgents 产品分层 | 拒绝 | 违反 ADR-0001 / ADR-0011；SigForge 永远是主�?|

## Consequences

- **正面�?* �?Target Architecture 对齐；Control/Cognition/Policy/Execution/Evolution 职责可审查；利于分期迁移（先合同后搬包）�?- **负面�?* 文档与代码暂时双叙事（layer vs plane）；迁移期需映射表，短期认知成本上升�?- **约束�?* 不因�?ADR 在未 Accepted 相关实现 ADR 前大规模搬迁包结构�?
## Phase Applicability

Proposed 起作为目标架构裁决候选；Accepted 后约�?Phase 2+ 模块归属与依赖审查。Phase 1 Runtime Citizens 工作不得与本平面划分矛盾�?
## Review Trigger

- 提案将业务决策放�?CLI/Orchestrator
- 新增引擎无法归入任一平面
- 跨平面直接调用内核绕�?Bus/Contract
