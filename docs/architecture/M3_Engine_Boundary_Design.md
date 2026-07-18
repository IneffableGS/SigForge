# M3 引擎边界设计（Engine Boundary Design）

> **阶段:** M3 Engine Boundary  
> **日期:** 2026-07-18  
> **状态:** **Implementation landed (S1–S5)** — 2026-07-18 Exit；flags default off；paper spine available；见 migration-board M3 Exit checklist  
> **依据:** `SigForge_Target_Architecture.md` §1–§3 / §7、`SigForge_Migration_Plan.md` Phase 3、`SigForge_Implementation_Plan.md` WP-M3.*、`M1_Contract_Design.md`、`M2_Event_Design.md`、`M2_Event_Implementation_Plan.md`、ADR-0201/0206/0005/0007（Accepted）、`policy-plane-charter.md`、`engine-boundary-map.md`  
> **实现:** 见 `docs/implementation/M3_Engine_Boundary_Implementation_Plan.md`（`feat/m3-engine-boundary` through Exit）  
> **代码变更:** 本文本身不改业务代码；实现已按 S1→S5 + TDD 落地  
> **裁决顺序:** Accepted ADR > Constitution / spine / lifecycle > Target > 本文 > 旧 docs  

---

## 0. 设计摘要与范围锁定

### 0.1 目标

将 Target Architecture 中的 **Engine Boundary** 在现有代码中落地为可执行边界设计，使运行时行为接近四平面职责（目录可仍为 `layer*`）：

1. **Policy Plane 成型** — Risk / Portfolio / Approval 一等边界  
2. **OMS 边界强化** — Order / Position / Fill 唯一事实源；Execution 仅 Adapter / Routing / Exchange  
3. **Risk Engine 拆分** — Exposure Calculator / Risk Rule Engine / Risk Decision Engine；支持 Pre-check → Portfolio Sizing → Post-check  
4. **链路固化** — `TradeIntent → PolicyVerdict → OrderCommand`  
5. **Engine Contract 落地** — 每引擎声明 responsible / inputs / outputs / commands / events / forbidden / dependencies  
6. **Event 驱动保持** — 不破坏 M2 EventBus；状态变化必发 Event；Ledger 可追溯  

### 0.2 总体方案（推荐）

**方案 B — 语义边界优先 + 同包逻辑分离（Small Changes First）**

| 方案 | 描述 | 结论 |
|------|------|------|
| A. 一次物理搬迁到 `engines/*` | 目录大迁 + 边界重写同 PR | **拒绝** — 违 `development.mdc`；M0/Migration 明文禁止 |
| **B. 同包逻辑分离 + Policy 序接线** | 在 `layer5_execution` 内切 Portfolio / Risk 子模块；Pipeline 编排 Policy 全序；OMS/Execution 接口边界硬化；flag 控制行为切换 | **采纳** |
| C. 仅文档边界、不改运行时序 | 只更新 boundary map | **拒绝作为 M3 Exit** — 无法关闭 P0-02/03/04 |

```
TradeIntent
  → Risk Pre-check          (Exposure → Rules → Decision)
  → Portfolio Sizing        (PortfolioEngine — 硬 sizing)
  → Risk Post-check         (基于 sizing 结果的暴露校验)
  → Approval                (门禁 / HITL)
  → PolicyVerdict           (聚合裁决，allowed 才继续)
  → OrderCommand            (授权执行指令)
  → OMS                     (Order/Position/Fill 真相)
  → Execution Adapter       (回执 → OMS 收录后才 Filled)
  → EventBus + Ledger 投影
```

### 0.3 范围锁定

| 决策 | 选择 |
|------|------|
| 物理目录大搬迁 `engines/*` | **不做**（可选薄 `__init__` 重导出，非强制） |
| 新基础设施（Kafka/NATS/新 DB） | **不做** |
| 重新设计 M1 合同 / M2 EventBus | **不做** — 只消费与补齐接线 |
| 完整 Aggregate Runtime / ES 框架 | **不做**（M2 已留契约；Runtime 仍延后） |
| Replay Engine | **不做**（M5） |
| Plugin Host | **不做**（M4） |
| Alpha Assessment 主路径接线 | **次要**（可 WP 末或独立切片；不阻塞 Policy/OMS Exit） |
| Risk What-if / 完整 Risk Hierarchy 插件化 | **延后**（M5 可选 / P2） |

### 0.4 与 M1 / M2 的关系（不破坏）

| 资产 | M3 立场 |
|------|---------|
| M1 脊柱合同（`PolicyVerdict`、`OrderCommand`、`PortfolioSizingResult`、`RiskVerdict`…） | **消费并填满**；不改字段语义红线（R-P1-1/R-P1-3） |
| M1 `PolicyVerdictPartial` + `use_order_command` | 过渡保留；`policy_spine_v1` 打开后优先走完整 `PolicyVerdict` |
| M2 EventBus / CommandBus / Envelope / Registry / Projector | **保持**；Policy 各阶段补发已有 EventType（`RISK_PRE_*`、`PORTFOLIO_SIZED`、`RISK_POST_*`、`APPROVAL_*`、`ORDER_COMMAND_ISSUED`、`POLICY_VERDICT_RECORDED`） |
| M2 AggregateTransitionCatalog | 可增 Policy/OMS 迁移行；**不**实现 Runtime |
| Decision Ledger | 继续只认 Event 投影；Policy 阶段写入靠 Projector |

### 0.5 永久红线（M3 不可削弱）

- AI / Agent / CLI / Plugin **不得**覆盖 Hard Reject  
- AI / Plugin **不得**直连 Broker  
- Execution Adapter 成功 **≠** Filled  
- Execution **不得**维护第二本 Order/Position 真相账  
- 无 Policy 的事件/命令 **不得**直达可执行下单  
- Soft Gate / 聊天确认 **不得**冒充 Approval 权威（`policy-plane-charter.md`）  

---

## 1. M3 目标状态

### 1.1 运行时目标态（行为）

M3 Exit 时，paper 主路径必须表现如下：

```
[Control] Orchestrator / TradeService
  → TradeIntent（已由 M1 Builder 标准化）
  → [Policy] Risk.pre_check → Event RISK_PRE_PASSED|REJECTED
  → [Policy] PortfolioEngine.size → Event PORTFOLIO_SIZED
  → [Policy] Risk.post_check(sizing) → Event RISK_POST_PASSED|REJECTED
  → [Policy] Approval → Event APPROVAL_APPROVED|DENIED（或 not_required）
  → PolicyVerdict(allowed=…) → Event POLICY_VERDICT_RECORDED
  → [若 allowed] OrderCommand → Event ORDER_COMMAND_ISSUED
  → [Execution Plane] OMS.accept(OrderCommand) → 下发 Adapter
  → Adapter 回执 → OMS 收录 Fill/Position → Order/Fill/Position Events
  → Ledger 可按 correlation_id 追溯 Intent→Policy→Command→Order/Fill
```

任一步 Hard Reject / Approval reject·expire → **不**产生或不再推进 `OrderCommand`；仍发拒绝类 Event 并投影。

### 1.2 Policy Plane 成型目标

| 组件 | M3 目标 |
|------|---------|
| **Risk Engine** | 否决权；Pre/Post 语义分离；内部三件套（Exposure / Rule / Decision）；Explainability 最小字段（`rule_id` 或稳定原因码） |
| **Portfolio Engine** | 一等硬边界：`size(intent, context) → PortfolioSizingResult`；最终 size **不以** PM Agent 为准 |
| **Approval Engine** | 最终策略门禁 / HITL；Hard Reject 后不得放行出 OrderCommand |

Soft Gate（DataGate / AlphaGate / OpsGate）保持 Charter 定位：默认非 Hard；**不**并入 M3 Portfolio/Risk 硬边界重写。

### 1.3 OMS / Execution 目标

| 角色 | M3 目标 |
|------|---------|
| **OMS** | Order / Position / Fill **唯一事实源**；唯一对外「交易状态真相」API |
| **Execution** | Broker / Exchange / Routing / Adapter；回执归一后交 OMS；**无**独立 Position 真相 API |

依赖方向（目标）：

```
OrderCommand → OMS → Execution Adapter →（回执）→ OMS 更新事实 → Event
```

禁止：

```
Adapter → 自建 Position 库并对外称真相
Bridge enqueue success → 叙述为 Filled
OMS 旁路直接改 Ledger 当成交真相
```

### 1.4 TradingState 目标

引入一等 `TradingState`：`NORMAL` / `REDUCING` / `HALTED`。

| 状态 | 可接受 Intent 集合（最小） |
|------|---------------------------|
| `NORMAL` | 开仓 / 加仓 / 减仓 / 平仓 / 反转（仍经 Risk） |
| `REDUCING` | 仅减仓 / 平仓 / force_reduce；拒绝新开仓类 |
| `HALTED` | 拒绝一切新风险动作（含开仓）；平仓策略由 Risk/Protector 配置决定，默认偏安全 |

现状 `circuit_breaker.trading_halted` 映射为 `HALTED` 的输入之一；M3 将其提升为显式枚举合同，而非仅布尔。

### 1.5 明确非目标（M3）

- 完整 Aggregate Runtime / Event Sourcing 执行框架  
- Replay Engine  
- Plugin Host / 多 Registry 收敛  
- Agent Runtime / AI Output L0–L3 强制执行（类型已在 M1）  
- `layer*` → `engines/*` 物理大搬迁  
- 完整 Risk Hierarchy 四级插件生态 / What-if 仿真平台  
- live 默认打开 `policy_spine_v1`（须 paper 稳定后再开）  

---

## 2. 当前代码映射

### 2.1 平面 → 现状包

| 目标引擎 | 平面 | 现状主路径 | M3 差距 |
|----------|------|------------|---------|
| Risk Engine | Policy | `layer5_execution/risk/engine.py` + limits/capital/circuit/routing | Pre/Post 语义弱分离；post≈再跑 pre + 漂移；无三件套拆分；无 `rule_id` |
| Portfolio Engine | Policy | **缺失一等包**；sizing 在 `risk/sizing.py::compute_order_amount`；软建议在 `layer4_decision/agents/portfolio_manager.py` | 硬 sizing 与 Risk/OMS 耦合；Agent 易被误认为真相 |
| Approval Engine | Policy | `layer5_execution/approval.py` + `ExecutionStore` pending | 存在；未聚合进完整 `PolicyVerdict`；事件埋点不全 |
| OMS | Execution | `layer5_execution/oms.py` + `Repository` Position + `pipeline._after_execution` | 仍以 `TradeIntent` 为主入口；`execute_command` 委托 `execute_intent`；与 Bridge 真相叙事纠缠 |
| Execution | Execution | `bridge/*`、`exchange/*`、`fallback/*` | Bridge/SignalBridge 可成第二本账叙事（D-M0-06）；enqueue≠Filled 未强制测试锁死 |
| Policy 编排 | Control/Policy | `layer5_execution/pipeline.py` | 序为 Risk→Approval→OMS；**无** Portfolio 段；无完整 `PolicyVerdict` |
| TradeIntent | Cognition→Policy | `contracts/intent.py` + `TradeIntentBuilder`（M1） | 已标准化；进入 Policy 后 sizing 语义仍混在 Intent/OMS |
| PolicyVerdict | Policy | `contracts/policy.py`（类型齐） | 运行时多用 `PolicyVerdictPartial`；完整对象未接线 |
| OrderCommand | Policy→OMS | `contracts/order_command.py` + `order_command_factory.py` | flag `use_order_command` 默认 false；live 强制关 |
| Events | Cross-cutting | M2 catalog 已含 Policy 事件类型 | Pipeline 未按全序稳定发射 Pre/Size/Post |

### 2.2 关键类型与模块对照

| 合同 / 概念 | 代码位置 | M3 动作 |
|-------------|----------|---------|
| `TradeIntent` | `contracts/intent.py` | 只读消费；`size_pct_equity` = **建议仓位**（R-P1-3） |
| `RiskCheckResult` / `RiskContext` | `contracts/execution.py` | 适配 → `RiskVerdict`；Context 增加 `trading_state` |
| `RiskVerdict` | `contracts/policy.py` | 扩展 explainability（`rule_id` / `reason_codes`） |
| `PortfolioSizingResult` | `contracts/policy.py` | PortfolioEngine 唯一权威产出 |
| `PolicyVerdictPartial` | `contracts/policy.py` | 过渡；完整序落地后降级为兼容 |
| `PolicyVerdict` | `contracts/policy.py` | **填满接线** |
| `OrderCommand` | `contracts/order_command.py` | 仅 `PolicyVerdict.allowed` 后生成 |
| `PendingApproval` | `contracts/execution.py` | Approval Engine 继续使用 |
| `Position` / OrderResult | `contracts/position.py` / `execution.py` | OMS 真相；Adapter 不得另建真相 API |
| EventTypes（Policy） | `core/events/catalog.py` | 接线发射；不改枚举语义 |
| Decision Ledger / Projector | `persistence/decision_ledger*.py` | 消费新阶段 Event；不改真相源角色 |

### 2.3 现状数据流（简化）

```
TradeIntent
  → Pipeline.propose / confirm
      → RiskEngine.pre_check
      → ApprovalManager（若需）
      → OMS.execute_intent  （内部再 pre/post + compute_order_amount）
          → ExchangeClient / SignalBridge
      → Repository.save_position（成功路径）
```

问题摘要：

1. **Portfolio 未独立** — sizing 藏在 OMS/factory  
2. **Policy 序不完整** — 无 Pre→Size→Post  
3. **PolicyVerdict 未聚合** — 分支布尔控制流  
4. **OMS 入口仍是 Intent** — OrderCommand 为旁路  
5. **Bridge 成功易被误读为成交** — 需边界测试与 API 收敛  

### 2.4 Gap 归属（M3 关闭项）

| Gap | M3 关闭方式 |
|-----|-------------|
| P0-02 Policy sequence | Pipeline + flag `policy_spine_v1` 接线全序 |
| P0-03 Portfolio engine | 新建 `portfolio/` 边界 + 测试 |
| P0-04 OMS sole truth | OMS API + Bridge 回执映射 + 测试「成功≠Filled」 |
| P0-05 PolicyVerdict（剩余） | 完整对象替代 Partial 主路径（flag 下） |
| P1-07 Risk split | exposure/rules/decision 模块 + facade |
| P1-11 TradingState | 合同枚举 + Risk 行为差异测试 |
| P1-12 OMS/Exec boundary | 接口 Forbidden + 无独立 Position 真相 API |

---

## 3. Engine 边界设计

> 统一模板字段：`responsible` / `inputs` / `outputs` / `commands` / `events` / `forbidden` / `dependencies`  
> `queries` 若无可省略；平面内同步调用允许，**完成必发 Event**（M2 规则不变）。

### 3.1 Risk Engine

| 字段 | 定义 |
|------|------|
| **responsible** | 判断风险是否允许；持有 Hard Reject 否决权；产出可解释 `RiskVerdict` |
| **inputs** | `TradeIntent`；`RiskContext`（含 equity/price/positions/TradingState）；Post 阶段另需 `PortfolioSizingResult`（及可选 `confirm_price`） |
| **outputs** | `RiskVerdict`（stage=PRE\|POST；passed；reason_codes；details/constraints） |
| **commands** | `RunRiskPreCheck`；`RunRiskPostCheck`（可由 Orchestrator/Pipeline 同步调用等价方法） |
| **events** | `risk_pre_passed` / `risk_pre_rejected`；`risk_post_passed` / `risk_post_rejected` |
| **forbidden** | 直连交易所；生成 OrderCommand；覆盖 Approval；被 LLM/Agent/CLI 覆盖 Hard Reject；做 Portfolio 最终 sizing |
| **dependencies** | RiskLimits；Exposure Calculator；Rule Engine；Decision Engine；TradingState；只读仓位计数/日亏（来自 OMS/Store 投影，非自建真相账） |

#### 3.1.1 内部三件套

| 组件 | 职责 | 建议路径（同包） |
|------|------|------------------|
| **Exposure Calculator** | 计算当前/假设暴露与风险度量输入（名义、杠杆暴露、持仓数、日亏等） | `layer5_execution/risk/exposure.py` |
| **Risk Rule Engine** | 执行规则集；产出触发列表（`rule_id`、trigger/limit、severity） | `layer5_execution/risk/rules.py` |
| **Risk Decision Engine** | 汇总为 `RiskVerdict` PASS/REJECT；不可被上层讨价还价 | `layer5_execution/risk/decision.py` |

门面：`RiskEngine.pre_check` / `post_check` **保留**，内部委托三件套（行为可先黄金样例对齐再演进规则）。

#### 3.1.2 Pre / Post 语义

| 阶段 | 时机 | 焦点 |
|------|------|------|
| **Pre-check** | Intent 进入 Policy 后、Sizing 前 | Intent 合法性、TradingState、杠杆/止损边界、持仓数/日亏、熔断、过期、pending 冲突、live capital |
| **Portfolio Sizing** | Pre PASS 后 | **不在 Risk 内** — 见 Portfolio Engine |
| **Post-check** | Sizing 后、Approval 前（确认价路径可含漂移） | **基于 authorized size** 的暴露是否越限；价格漂移；Sizing 约束冲突 |

**M3 纠正现状：** `post_check` 不得简单等价「再跑一遍 pre」而不消费 sizing；pre 已失败则短路。

#### 3.1.3 Explainability（最小）

`RiskVerdict.details` / `reason_codes` 至少稳定支持：

| 字段 | 说明 |
|------|------|
| `rule_id` 或等价原因码 | 稳定字符串（如 `MAX_POSITION_PCT`、`TRADING_HALTED`） |
| `trigger_value` / `limit_value` | 可选但推荐 |
| `severity` | 人可读；**审计以 code 为准** |
| `rule_version` | 可选；M3 可为常量 `"v0"` |

### 3.2 Portfolio Engine

| 字段 | 定义 |
|------|------|
| **responsible** | 决定资金分配与仓位大小（硬 sizing）；产出 `PortfolioSizingResult` |
| **inputs** | `TradeIntent`（含建议 `size_pct_equity`）；`RiskContext`；可选 Risk Pre 约束（leverage_cap 等） |
| **outputs** | `PortfolioSizingResult`（`target_size_pct` / `authorized_quantity` / `notional` / `leverage_cap` / `method`） |
| **commands** | `SizePortfolio` |
| **events** | `portfolio_sized` |
| **forbidden** | 直连交易所；覆盖 Hard Risk；把 Agent 建议直接当已执行配置；绕过 Risk Pre 自行放行交易 |
| **dependencies** | sizing 算法（迁入/包装 `compute_order_amount`）；只读账户权益与价格；**不**依赖 Approval |

#### 3.2.1 与 PM Agent 的边界

| 角色 | 权威 |
|------|------|
| `PortfolioManagerAgent` | **软顾问** — 可影响 Intent 建议仓位或附加意见 |
| `PortfolioEngine` | **硬真相** — Policy 段最终 size |

文档与代码边界测试必须锁定：最终 `authorized_*` 来自 PortfolioEngine。

### 3.3 Approval Engine

| 字段 | 定义 |
|------|------|
| **responsible** | 最终策略门禁 / HITL；确认或拒绝待批 Intent |
| **inputs** | 已通过 Risk Pre + Sizing + Risk Post 的 Intent（及上下文）；`PendingApproval` 生命周期 |
| **outputs** | `approval_status`：`not_required` \| `pending` \| `confirmed` \| `rejected` \| `expired` |
| **commands** | `RequestApproval`；`ConfirmApproval`；`RejectApproval` |
| **events** | `approval_approved`；`approval_denied`（expired 可映射 denied 或独立扩展，M3 最小：denied/expired 均阻断 OrderCommand） |
| **forbidden** | 覆盖 Hard Reject；被 Soft Gate/CLI y/N/Agent 聊天冒充；在 Approval 内做交易所下单 |
| **dependencies** | `ApprovalManager` / `ExecutionStore` pending；`requires_approval` 路由规则 |

Hard Reject 后：**禁止**进入 Approval 放行路径产出 `OrderCommand`。

### 3.4 OMS Engine

| 字段 | 定义 |
|------|------|
| **responsible** | Order / Position / Fill 生命周期**唯一事实源**；接收已授权 `OrderCommand` 并协调 Adapter |
| **inputs** | `OrderCommand`（主路径）；过渡期可适配自 Intent（flag 关闭时） |
| **outputs** | 订单/仓位/成交状态；`OrderResult`（执行回执对象，**不得**叙述为 Intent 成功或 Filled 语义滥用） |
| **commands** | `AcceptOrderCommand`；`RecordFill`；`UpdatePosition`（命名可映射现有方法） |
| **events** | `order` / 订单态事件；成交与仓位变更事件（沿用/扩展现有 catalog；冲突时 OMS 事实优先） |
| **forbidden** | 研究推理；改 Signal 权重；自行发明 Intent；在无 PolicyVerdict/OrderCommand 时对 live 开仓；把 Bridge 队列当成交真相 |
| **dependencies** | ExchangeClient / Bridge Adapter（出站）；Repository（仓位持久化）；**不再**在 OMS 内做 Portfolio 最终 sizing（改为消费 Command 已授权数量） |

#### 3.4.1 OMS 真相 API（逻辑）

对外唯一「交易状态真相」应收敛为 OMS（+ Repository 由其写入）能力，例如：

- 接受 / 拒绝 `OrderCommand`  
- 查询订单与持仓  
- 收录 Fill 并更新 Position  
- 发布对应领域 Event  

**禁止** Execution 模块暴露「权威 Position 列表」绕过 OMS。

### 3.5 Execution Engine（Adapter）

| 字段 | 定义 |
|------|------|
| **responsible** | Broker / Exchange / Routing / Adapter 交互；将外部回执归一为可被 OMS 收录的结构 |
| **inputs** | OMS 下发的执行请求（下单/撤单/查价/余额等） |
| **outputs** | 适配器回执（accepted / rejected / fill report / heartbeat）；**非**权威 Position 账 |
| **commands** | （由 OMS 发起）`PlaceOrder`、`CancelOrder`、`Fetch*` 等 — 不进入 Ledger 当业务事实 |
| **events** | 可发运输层/适配事件；**Fill 事实以 OMS 收录后事件为准** |
| **forbidden** | 预测市场；alpha 决策；Policy 放行；保存交易状态真相；绕过 OMS；enqueue 成功称 Filled |
| **dependencies** | `exchange/*`、`bridge/*`、fallback 控制器 |

Freqtrade / SignalBridge：最多映射为「已入队 / 已受理」生命周期语义；**Filled 仅 OMS 收录后**。

### 3.6 Policy 编排者（Pipeline / Orchestrator 薄层）

| 字段 | 定义 |
|------|------|
| **responsible** | 按强制顺序调度 Policy 三件套 → 合成 `PolicyVerdict` → 签发 `OrderCommand` → 交 OMS |
| **inputs** | `TradeIntent`、账户/行情上下文 |
| **outputs** | `PolicyVerdict`；可选 `OrderCommand`；下游 `OrderResult` |
| **commands** | 用例级：`ProposeTrade` / `ConfirmTrade`（映射现有 propose/confirm） |
| **events** | 确保各阶段完成事件 + `policy_verdict_recorded` + `order_command_issued` |
| **forbidden** | 实现风控公式；预测；持有仓位真相；跳过 Risk/Portfolio/Approval；God Object 膨胀业务逻辑 |
| **dependencies** | Risk / Portfolio / Approval / OMS；EventBus（发布）；Ledger 仅经投影 |

**Orchestrator 是指挥家，不是乐队**（Target §1.4）— M3 在 `ExecutionPipeline` 内收紧编排，不把公式搬进 Control。

### 3.7 引擎依赖图（目标）

```mermaid
flowchart LR
  TI[TradeIntent] --> RPRE[Risk Pre]
  RPRE --> PF[Portfolio Engine]
  PF --> RPOST[Risk Post]
  RPOST --> AP[Approval]
  AP --> PV[PolicyVerdict]
  PV -->|allowed| OC[OrderCommand]
  OC --> OMS[OMS]
  OMS --> EX[Execution Adapter]
  EX -->|回执| OMS
  RPRE --> EB[EventBus]
  PF --> EB
  RPOST --> EB
  AP --> EB
  PV --> EB
  OC --> EB
  OMS --> EB
  EB --> LEDGER[Decision Ledger Projector]
```

禁止边（继承 boundary map + ADR-0206）：

| 禁止边 | 原因 |
|--------|------|
| Portfolio/Approval → Exchange | 旁路 OMS |
| Execution → 改 Intent 并成交 | 执行器变大脑 |
| Agent → 覆盖 RiskVerdict | 宪法 |
| Bridge Store → 对外 Position 真相 | 第二本账 |

---

## 4. 模块迁移方案

### 4.1 原则

1. **先语义与接口，后文件拆分，最后才考虑目录别名**  
2. **一垂直切片一 PR**（Portfolio / Policy 序 / Risk 拆分 / TradingState / OMS 真相 可分 PR）  
3. **feature flag 默认保守**；paper 先、live 后  
4. **不**一次修改无关核心模块（禁止同 PR 大改 L4 Agent Runtime + L5 + L7）  

### 4.2 建议工作切片（设计序，非实现勾选）

| 切片 | 目标 | 主要触点 | 回滚单元 |
|------|------|----------|----------|
| **S1 Portfolio Engine v0** | 一等 `PortfolioEngine.size`；包装 `compute_order_amount`；PM Agent 标软顾问 | 新建 `layer5_execution/portfolio/`；弱改 `sizing.py` 调用方 | flag 回退直调 sizing |
| **S2 Policy 序接线** | Pre→Size→Post→Approval→`PolicyVerdict`→`OrderCommand`→OMS | `pipeline.py`；`order_command_factory`；事件埋点 | `policy_spine_v1=false` |
| **S3 Risk 拆分 + Explainability** | exposure/rules/decision；`rule_id`；post 消费 sizing | `risk/*`；`RiskVerdict` 适配 | facade 保持旧行为 |
| **S4 TradingState** | 枚举合同 + Risk 行为差异 | `contracts/trading_state.py`；`RiskContext`；circuit breaker 映射 | 回退仅用 `trading_halted` |
| **S5 OMS 真相 + Execution 边界** | Command 主入口（flag）；Adapter≠Filled；禁止 Execution Position 真相 API | `oms.py`；`bridge/*`；`fill_ingest` 收录路径；boundary 文档 | 严格断言 flag 关闭（债务） |
| **S6（可选）Alpha Assessment 边界** | 只 Assessment；不阻塞 S1–S5 Exit | `layer7_evolution/alpha` 或薄 assessment 门面 | 文档债务保留 |

### 4.3 物理包策略（双叙事）

**保持：**

```
src/sigforge/layer5_execution/
  risk/          # facade + exposure + rules + decision + …
  portfolio/     # NEW: PortfolioEngine
  approval.py
  oms.py
  pipeline.py    # Policy 编排
  bridge/        # Execution Adapter
  exchange/      # Execution Adapter
```

**不做：** 强制迁到 `src/sigforge/engines/{risk,portfolio,oms,execution}/`。  
**可选：** 后续薄重导出模块（非 M3 Exit 条件）。

### 4.4 Feature flags（建议）

| Flag | 默认 | 含义 |
|------|------|------|
| `policy_spine_v1` | paper 可 true / live false | 启用完整 Pre→Size→Post→Approval→PolicyVerdict→OrderCommand |
| `use_order_command` | 已存在；与 spine 协同 | spine 打开时建议联动 true（paper）；live 仍强制关直至稳定 |
| `oms_truth_strict` | false→paper true | 断言 Adapter 成功≠Filled；阻断第二本账 API |
| M2 事件 flags | 保持 M2 默认策略 | 不破坏；Policy 埋点可挂 `event_envelope_v2` / dual-publish |

### 4.5 与 Runtime Citizens / ADR-010x

| ADR / 主题 | M3 协同 |
|------------|---------|
| ADR-0101 Portfolio | S1 落地边界 |
| ADR-0103 OMS / OrderCommand | S2/S5；Command 为 OMS 主输入 |
| ADR-0104 TradingState | S4 |
| ADR-0106 唯一预交易入口 | Pipeline 收敛 Policy 序 |
| ADR-0206 OMS/Execution | S5 行为对齐 |

实现前确认相关 ADR 为 Accepted 或登记明示例外（Migration 跨阶段门禁）。

---

## 5. 接口 / Contract 变化

### 5.1 合同层（增量，非重设计）

| 合同 | 变化 | 兼容策略 |
|------|------|----------|
| `PortfolioSizingResult` | 无破坏；明确唯一由 PortfolioEngine 生产 | 已有类型 |
| `RiskVerdict` | 增加/规范 `reason_codes` 与 `details.rule_id`（及可选 trigger/limit） | 旧字符串 reasons → 适配映射 |
| `PolicyVerdict` | **运行时填满** `risk_pre` + `sizing` + `risk_post` + `approval_status` + `allowed` | Partial 路径保留至 flag 关闭过渡结束 |
| `PolicyVerdictPartial` | 降为兼容；禁止新代码当完整序 | 不变式测试保留 |
| `OrderCommand` | 生成条件改为完整 `PolicyVerdict.allowed`；`authorized_*` 来自 sizing | 字段不合并（R-P1-3） |
| `TradingState`（新） | `NORMAL` \| `REDUCING` \| `HALTED` | `RiskContext` 增可选字段；旧 `trading_halted` 映射 |
| `RiskContext` | 增 `trading_state`；暴露字段可供 Exposure 使用 | 旧调用方默认 NORMAL/由 halted 推导 |
| `TradeIntent` | **不改**建议仓位语义 | — |

### 5.2 引擎接口（逻辑签名）

```text
# Portfolio
PortfolioEngine.size(intent: TradeIntent, context: RiskContext, *, pre: RiskVerdict | None = None) -> PortfolioSizingResult

# Risk facade（内部委托三件套）
RiskEngine.pre_check(intent, context) -> RiskCheckResult | RiskVerdict   # 适配层统一
RiskEngine.post_check(intent, context, sizing: PortfolioSizingResult, confirm_price=None) -> …

# Approval（保持）
ApprovalManager.create_pending / confirm / reject

# Policy 合成
build_policy_verdict(intent_id, risk_pre, sizing, risk_post, approval_status) -> PolicyVerdict

# OrderCommand
from_intent_and_policy(intent, verdict: PolicyVerdict, *, equity, price) -> OrderCommand | None
# 仅当 verdict.allowed；禁止空 stub allowed=true（R-P1-1）

# OMS
OMS.execute_command(command, context, ...) -> OrderResult   # spine 主路径
OMS.execute_intent(...)   # 过渡保留；spine 打开后 paper 不再作为授权入口
OMS.record_fill(...)      # Bridge/Adapter 回执入口（逻辑；可映射 fill_ingest）
```

### 5.3 Event / Command 契约（沿用 M2）

| 类型 | M3 要求 |
|------|---------|
| Command | Policy 步骤可用 CommandBus（可选）；**不入** EventStore/Ledger |
| Event | 每阶段状态变化必发；同 `correlation_id` / `aggregate_id` 因果序 |
| Projector | 映射 Pre/Size/Post/Approval/Verdict/OrderCommand 阶段到 Ledger |
| Schema Registry | 新载荷字段走已有 Registry；不另建基础设施 |

### 5.4 明确不改的合同红线

- Prediction **无** BUY/SELL 动作枚举  
- OrderCommand **无** Broker 密钥 / LLM 原文权威  
- Command **永不**当 Ledger 事实  
- EventStore Event **不可变**；更正靠新 Event  

---

## 6. 数据流变化

### 6.1 目标 Policy 段数据流

```
TradeIntent
  │ size_pct_equity = 建议仓位
  ▼
Risk Pre-check
  │ RiskVerdict(PRE)
  │ Event: risk_pre_passed | risk_pre_rejected
  ├─ REJECT ──► PolicyVerdict(allowed=false) ──► stop（无 OrderCommand）
  ▼
Portfolio Sizing
  │ PortfolioSizingResult(authorized_*)
  │ Event: portfolio_sized
  ▼
Risk Post-check(sizing)
  │ RiskVerdict(POST)
  │ Event: risk_post_passed | risk_post_rejected
  ├─ REJECT ──► stop
  ▼
Approval
  │ approval_status
  │ Event: approval_approved | approval_denied
  ├─ pending/rejected/expired ──► stop（pending 可等待 confirm 用例）
  ▼
PolicyVerdict(allowed=true)
  │ Event: policy_verdict_recorded
  ▼
OrderCommand(requested_size_pct, authorized_*)
  │ Event: order_command_issued
  ▼
OMS.accept → Execution Adapter
  │ Adapter accepted / fill report
  ▼
OMS.record_fill / update Position   ◄── 唯一真相写入点
  │ Events: order / fill / position
  ▼
Decision Ledger（投影，非真相源）
```

### 6.2 与现状差异（要点）

| 点 | 现状 | M3 |
|----|------|-----|
| Sizing 位置 | OMS / factory 内 `compute_order_amount` | Policy 段 PortfolioEngine |
| Post-check | 近似重复 pre + 漂移 | 显式消费 sizing |
| 裁决对象 | 布尔 + Partial | 完整 `PolicyVerdict` |
| OMS 输入 | 主路径 `TradeIntent` | 主路径 `OrderCommand`（flag） |
| Bridge 成功 | 易与成交混淆 | 仅受理；Filled=OMS 收录 |
| 事件 | 类型已有、发射不全 | 全序阶段发射 |

### 6.3 双路径过渡

```
policy_spine_v1 = false（默认保守）
  → 现网 Risk→Approval→OMS(execute_intent)
  → 可继续 Partial + use_order_command 旁路（M1）

policy_spine_v1 = true（paper）
  → 完整序 + PolicyVerdict + OrderCommand + OMS.execute_command
  → 每阶段 Event → Projector
```

分析-only 用例可在 Intent 后停止；若进入 Policy 评估，拒绝也写 Ledger 决策段。

### 6.4 Ledger 可追溯最小链（M3）

给定 `correlation_id`，Ledger（经 Event 投影）至少可见：

1. TradeIntent（已有）  
2. Risk Pre 结果  
3. Portfolio Sizing  
4. Risk Post 结果  
5. Approval 状态  
6. PolicyVerdict  
7. OrderCommand（若签发）  
8. Order/Fill/Outcome（若执行）  

OMS 与 Ledger 冲突时：**以 OMS 事实为准**纠正读模型（M2 §0.4）。

---

## 7. 风险与回滚方案

### 7.1 风险登记

| ID | 风险 | 影响 | 缓解 |
|----|------|------|------|
| R1 | live/freqtrade 路径回归 | 成交/对账错误 | paper→testnet→live；对照 fill-ingest；live flag 默认关 |
| R2 | Portfolio 与 PM Agent 双真相 | 仓位不一致 | 文档+测试：Engine 为唯一 authorized 源 |
| R3 | Bridge 双写过渡 | 第二本账 | 单一写入者；`oms_truth_strict`；对账任务 |
| R4 | Risk 拆分引入行为漂移 | 误拒/误放 | 先 facade 委托、黄金样例对比；再抽规则 |
| R5 | Policy 序与旧 OMS 内重复风控 | 双重拒绝或语义混乱 | spine 打开后 OMS 信任 Command 已授权，仅做必要校验/幂等；过渡期文档标明 |
| R6 | 事件漏发导致 Ledger 空洞 | 审计缺口 | 契约测试锁阶段 EventType 集合 |
| R7 | 横跨多核心模块大 PR | 不可回滚 | 强制 S1–S5 分 PR |
| R8 | Hard Reject 被 Approval/CLI 绕过 | 宪法破坏 | 不变式测试 + 红线审查阻断合并 |

### 7.2 回滚策略

| 切片 | 回滚 |
|------|------|
| S1 Portfolio | flag/disabled → 直调 `compute_order_amount`（登记债务） |
| S2 Policy 序 | `policy_spine_v1=false` → 旧 Risk+Approval 序 |
| S3 Risk 拆分 | 保留 `RiskEngine` facade 同行为；新文件可闲置 |
| S4 TradingState | 忽略枚举，回退 `trading_halted` 布尔 |
| S5 OMS 严格真相 | `oms_truth_strict=false`；Bridge 旧读路径只读一个版本 |
| 事件埋点 | 关闭 dual-publish / 消费者忽略未知；不影响 OMS 真相 |
| 数据 | Ledger/EventStore append-only；停写投影即可；不删成交真相 |

### 7.3 安全默认

- live：`policy_spine_v1=false`，`use_order_command` 强制 false（保持 M1 约束）直至书面升档  
- Policy/OMS 关键路径失败 → **安全拒绝**（M2 可靠性分层）  
- Hard Reject 后任何 Approval confirm **不得**签发 OrderCommand  

---

## 8. 验收标准

### 8.1 功能 / 行为

- [ ] trade **paper** 路径日志与 Ledger 可见完整：`Pre → Size → Post → Approval → PolicyVerdict → OrderCommand`  
- [ ] `PortfolioEngine` 具备 Responsible/Forbidden 文档与代码边界测试；最终 size 不以 PM Agent 为准  
- [ ] Hard Reject 不可被 Agent/CLI/Approval 覆盖（测试锁定）  
- [ ] `RiskVerdict` Explainability 含稳定 `rule_id` 或等价原因码体系  
- [ ] Risk Pre/Post 语义分离；Post 消费 `PortfolioSizingResult`  
- [ ] Freqtrade/Adapter 成功 ≠ Filled；Filled 仅 OMS 收录后（测试锁定）  
- [ ] Execution 模块无独立 Position 真相 API  
- [ ] `TradingState` 三态有行为差异测试（NORMAL/REDUCING/HALTED）  
- [ ] `PolicyVerdict.allowed=true` 仅当 Pre+Post 通过且 Approval 允许（或 not_required）  

### 8.2 事件 / Ledger（不破坏 M2）

- [ ] Policy 各阶段状态变化发射对应 EventType（catalog 已有类型）  
- [ ] Command 仍不入 EventStore/Ledger 事实表  
- [ ] 给定 `correlation_id` 可追溯 Intent→Policy→OrderCommand→（若有）Fill/Outcome  
- [ ] 现有 M2 验收套件无回归（或仅有意扩展）  

### 8.3 工程纪律

- [ ] 无 `engines/*` 大搬迁；无新基础设施  
- [ ] 未重新设计 M1 合同语义 / M2 Bus 拓扑  
- [ ] 未实现 Replay Engine / 完整 Aggregate Runtime  
- [ ] 单 PR 不横跨无关核心模块；flag 可回滚  
- [ ] Gap / `migration-board.md` / `engine-boundary-map.md` 已更新  
- [ ] `analyze` / `trade --paper` 默认路径无明显回归  

### 8.4 Gap 关闭声明（Exit 时更新看板）

| Gap | Exit 期望 |
|-----|-----------|
| P0-02 | **Closed**（paper spine） |
| P0-03 | **Closed**（Portfolio Engine v0） |
| P0-04 | **Closed**（OMS 真相 + 测试） |
| P0-05 | **Closed**（完整 PolicyVerdict 接线；Partial 仅兼容） |
| P1-07 | **Closed**（三件套拆分 + explainability 最小） |
| P1-11 | **Closed**（TradingState 行为） |
| P1-12 | **Closed**（OMS/Exec 边界） |

### 8.5 明确不宣称

- ReplayEngine（M5）  
- Plugin Host（M4）  
- Agent Runtime / L0–L3 强制（M5）  
- 物理包树 Target 终态完成  
- live 默认 Policy 全序  

---

## 9. 实现交接

### 9.1 下一步

1. **评审本文** — 确认 §0 方案 B、切片 S1–S5、flag 策略  
2. **编写** `docs/implementation/M3_Engine_Boundary_Implementation_Plan.md`（文件级 WP + TDD 步骤）  
3. **按切片执行** — 推荐 subagent-driven；自 S1 Portfolio 起  
4. **更新** migration-board：M3 `READY` → `IN PROGRESS` → `DONE`  

### 9.2 权威输入（实现时）

| 文档 | 角色 |
|------|------|
| 本文 | M3 边界设计 |
| `SigForge_Implementation_Plan.md` WP-M3.* | 总控 WP 骨架 |
| `M1_Contract_Design.md` | 合同红线 R-P1-* |
| `M2_Event_Design.md` | Event/Command/Ledger 红线 |
| ADR-0206 / 0005 / 0007 | OMS/Adapter/分层 |

### 9.3 设计过程记录

- 方案对比：A 大搬迁 / **B 同包逻辑分离** / C 仅文档 → 采纳 B  
- 范围：对齐 Migration Phase 3 + 用户 M3 核心六项；Alpha 可选  
- **未修改任何业务代码**  

---

## 附录 A：Engine Contract 速查表

| Engine | responsible（一句话） | 关键输出 | 关键 forbidden |
|--------|----------------------|----------|----------------|
| Risk | 风险是否允许（否决权） | `RiskVerdict` | 下单、改 Approval、被 LLM 覆盖 |
| Portfolio | 仓位/资金分配（硬） | `PortfolioSizingResult` | 交易所、覆盖 Hard Risk |
| Approval | 最终门禁 / HITL | `approval_status` | 覆盖 Hard Reject、直接下单 |
| OMS | Order/Position/Fill 真相 | 状态 + Events | 发明 Intent、研究推理 |
| Execution | Adapter/Routing/Exchange | 回执 | 第二本账、预测、Policy 放行 |
| Pipeline | Policy 序编排 | `PolicyVerdict`→`OrderCommand` | 变上帝对象、跳过 Policy |

## 附录 B：术语

| 术语 | 含义 |
|------|------|
| Policy Plane | Risk + Portfolio + Approval |
| PolicyVerdict | 四段聚合裁决 |
| Hard Reject | Risk 否决；不可覆盖 |
| OMS 真相 | 唯一交易状态事实源 |
| Adapter 受理 | 入队/交易所接受 ≠ Filled |
| TradingState | NORMAL / REDUCING / HALTED |
| policy_spine_v1 | M3 Policy 全序 feature flag |
