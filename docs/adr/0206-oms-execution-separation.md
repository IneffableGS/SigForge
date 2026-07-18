# ADR-0206: OMS / Execution Separation

- Status: Accepted
- Date: 2026-07-18
- Phase: 2
- Relates: ADR-0004, ADR-0005, ADR-0202
- Source: `docs/architecture/SigForge_Target_Architecture.md` §1.3, §3.9–�?.10
- Addresses: GAP-008（OMS / Execution 同包边界�?
## Context

现状 OMS、Pipeline、Bridge、Exchange 同居 `layer5_execution`，叙述上易把「适配器入队成功」「本地假成交」「交易所回执」与「OMS 真相」混用。Target Architecture 要求 Order/Position/Fill 有唯一事实源，外部系统（含 Freqtrade）只能是可替换适配器（ADR-0005）。若边界不清，对账、生命周期六段语义与双引�?fallback 均不可靠�?
## Decision

**OMS = Truth Source；Execution = Adapter�?*

1. **OMS** �?Order / Position / Fill 生命周期�?**唯一事实�?*；负责接收已授权�?`OrderCommand`，维护状态机与持久化真相�? 
2. **Execution Engine** 只负�?Broker / Exchange / Routing / Adapter 交互；将外部回执归一后交 OMS 收录�? 
3. Execution **不保�?* 交易状态真相（不得维护第二�?Order/Position 账）�? 
4. Execution **禁止** 预测市场、做 alpha 决策、绕�?OMS、在 Adapter 内做 Policy 放行�? 
5. Adapter「接�?入队成功」最多映射为生命周期中的入队/已受理语义，**不得**称为 Filled，也不得称为 Intent/Policy 成功�? 
6. 目标依赖方向：`OrderCommand �?OMS �?Execution Adapter →（回执）→ OMS 更新事实 �?Event`�?
## Alternatives Considered

| 选项 | 结论 | 原因 |
|---|---|---|
| Adapter / FT 自建订单真相 | 拒绝 | 双真相，对账失败；违�?ADR-0005 |
| OMS �?Exchange 客户端混为上帝模�?| 拒绝 | God Object；无法替换执行后�?|
| Execution 内嵌风控放行 | 拒绝 | Policy 旁路；执行器变大�?|
| 继续长期同包且不声明边界 | 拒绝作为目标�?| GAP-008；语义持续污�?|
| 以超低延迟撮合内核为中心重写 OMS | 拒绝 | 身份与产品定位不符（ADR-0001/0011�?|

## Consequences

- **正面�?* 对账与审计叙述清晰；执行后端可替换；与合同脊�?OrderCommand 段对齐�? 
- **负面�?* 需显式回执映射与幂等；同包现状到分引擎有迁移成本（先硬化边界与合同，再搬目录）�? 
- **Phase 纪律�?* 不因�?ADR 立即大规模拆包；�?Accepted 语义，再小步演进�?
## Phase Applicability

目标态全阶段有效；目录拆分可�?Phase 1�? �?OMS 生命周期 ADR（如 ADR-0103）协同推进�?
## Review Trigger

- 引入新执行后�?- Bridge/fill-ingest/对账逻辑变更
- 提案�?Adapter 成功等价 Filled 或跳�?OMS
- Execution 组件写入独立 Position 库并对外宣称真相
