# ADR-0203: Event Driven Architecture

- Status: Accepted
- Date: 2026-07-18
- Phase: 2
- Relates: ADR-0008, ADR-0201, ADR-0202
- Source: `docs/architecture/SigForge_Target_Architecture.md` §1.4, §9

## Context

引擎增多后，若仅靠同步直接调用，会导致紧耦合、难审计、难回放；若做成无中�?Event Swarm，又与「中心化 Orchestrator、拒绝默�?Swarm」（ADR-0008）冲突，且易出现「谁先到谁下单」的不可治理路径。需要明确事件在 Quant OS 中的位置�?
## Decision

采用�?
**Contract + Event + Orchestrator**

具体规则�?
1. **Command / Event 分离�?* Command = 请求；Event = 事实变化。流�?`Command �?Handler �?State Change �?Event`。Event 进入 Ledger�?*Command 不可当作事实**�? 
2. **跨平�?* 通信必须�?EventBus（或等价 Message 边界）�? 
3. **平面�?* 允许 Orchestrator 同步调度以支�?CLI 用例，但阶段完成必须发布领域事件并写�?Persistence/Decision Ledger�? 
4. **Orchestrator** 负责用例编排与等待关键事件；**�?*持有 OMS 真相�?*�?*做风�?预测/下单�? 
5. Event 只能改变�?**所�?Aggregate** 状态（核心：TradeIntent、PolicyVerdict、Order、Position、Prediction）�? 
6. 配套：Event Schema Registry、失败路�?`Retry �?DLQ �?Manual Review`、Hybrid Event Sourcing（Order/Fill/Position/Decision 事件溯源；Feature/Model Cache/Metrics 可快照）、Replay Engine（回�?调试/审计）�?
## Alternatives Considered

| 选项 | 结论 | 原因 |
|---|---|---|
| **纯同步调�?*（引擎互相持服务引用�?| 拒绝作为跨平面默�?| 紧耦合、难审计、难 Replay；易循环依赖 |
| **Event Swarm**（无 Orchestrator，订阅即执行�?| 拒绝 | 违反 ADR-0008；下单路径不可治理；调试成本�?|
| 仅日志、无领域事件 | 拒绝 | 无法支撑 Decision Ledger 与状态机一致�?|
| 分布式消息总线一步到�?| 推迟 | 目标语义先成立；传输实现可替换，默认可从进程�?Bus 演进 |

## Consequences

- **正面�?* �?Module Boundary / Event Driven 规则对齐；OrderCommand 可追溯事件链；支�?Replay/Audit�? 
- **负面�?* 需信封、幂等、顺序与 Schema 治理；同�?事件双路径若纪律不严会漏发事件（须用验收/测试约束）�? 
- **与现状：** 保留并演�?`InProcessEventBus`；补�?Policy/Outcome 等事件，而非推倒重来�?
## Phase Applicability

Proposed 起约束目标协作模型；Accepted 后作�?Phase 2+ 跨平面依赖审查标准�?
## Review Trigger

- 提案「去�?Orchestrator，全面事件自治下单�?- 跨平面新增直�?import 调用并改他聚合状�?- Replay/审计需求与事件目录不匹�?