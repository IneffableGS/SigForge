# SigForge 目标架构（Target Architecture）

> **类型:** 目标架构设计（AI Native Quant OS）  
> **日期:** 2026-07-18  
> **状态:** Design Draft（设计定稿；非实现承诺）  
> **依据:** `.cursor/rules/architecture.mdc`、`.cursor/rules/quant_os.mdc`、`docs/architecture/SigForge_Current_Architecture.md`  
> **方法:** 四平面 + 合同脊柱；强化 EventBus、Engine Contract、Orchestrator 边界；双叙事（逻辑引擎 + 目标包树 + 现状映射）  
> **约束:** 本文只定义目标态；不修改代码；实现须另走 ADR → Plan → 小步演进  
> **裁决顺序:** Accepted ADR > Constitution / spine / lifecycle > 本文 > Blueprint > 旧 docs  

---

## 0. 设计摘要

SigForge 演进为：

**AI Native Quantitative Trading Operating System**  
（AI 原生量化交易操作系统）

长期闭环：

```
Research → Prediction → Signal Generation → Risk → Portfolio
  → Execution → Optimization → AI Evolution
```

主干运行链：

```
Research → Prediction → AlphaAssessment → Signal → TradeIntent
  → Policy → OrderCommand → OMS/Execution → Outcome → Evolution
```

协作原则：

| 原则 | 含义 |
|------|------|
| Architecture First | 先边界与合同，后编码 |
| Module Boundary First | 明确职责/输入/输出/依赖 |
| Event Driven | Event / Message / State Transition |
| Plugin Everything | 新能力优先插件扩展 |
| SigForge 主体 | 只借鉴参考项目思想，禁止复制形态 |

参考（原则级）：NautilusTrader、TradingAgents、Qlib、FinRL、OpenBB、Nixtla、Ray。

---

## 1. 总体架构

### 1.1 四平面 + Control

```
┌─────────────────────────────────────────────────────────────┐
│ Control Plane                                               │
│ CLI / API / Orchestrator / Config                           │
│ = 系统入口与编排层，不属于业务决策平面                        │
└─────────────────────────────────────────────────────────────┘
┌──────────────────────────┐  ┌──────────────────────────────┐
│ Cognition Plane          │  │ Policy Plane                 │
│ Data · Research ·        │  │ Risk · Portfolio · Approval  │
│ Prediction · Alpha ·     │  │                              │
│ Signal · AI              │  │                              │
└──────────────────────────┘  └──────────────────────────────┘
┌──────────────────────────┐  ┌──────────────────────────────┐
│ Execution Plane          │  │ Evolution Plane              │
│ OMS · Execution Adapter  │  │ Optimization · AI Evolution  │
└──────────────────────────┘  └──────────────────────────────┘
         ▲ 跨平面通信优先经 EventBus + Engine Contract
┌─────────────────────────────────────────────────────────────┐
│ Cross-cutting: Contracts · Bus · Plugin Host · Persistence  │
│ Decision Ledger · Observability                             │
└─────────────────────────────────────────────────────────────┘
```

### 1.2 Control Plane 边界

**允许：** 触发用例、调度引擎、展示结果、绑定 Plugin/配置、等待事件。

**禁止：**

- 生成 Signal  
- 修改 Risk（规则/限额/否决结果）  
- 创建 Order / OrderCommand  
- 绕过 Policy  

### 1.3 合同脊柱（Contract Spine）

```
MarketSnapshot
  → ResearchEvidence
  → Prediction
  → AlphaAssessment
  → SignalBundle
  → TradeIntent
  → PolicyVerdict
  → OrderCommand
  → Order / Fill / Position
  → Outcome
  → EvolutionUpdate
```

Policy 段固定顺序：

```
TradeIntent
  → Risk Pre-check
  → Portfolio Sizing
  → Risk Post-check
  → Approval
  → OrderCommand
```

红线：

- AI 永不直达 Broker  
- Execution 不做市场预测  
- CLI 不绕过 Policy  
- OMS 是 Order/Position/Fill 唯一事实源  
- Execution 只做 Adapter/Routing/Exchange，不保存交易状态  

### 1.4 三个硬边界

#### A. Engine Contract

每个引擎必须声明：`responsible`、`inputs`/`outputs`、`commands`/`queries`/`events`、`forbidden`、`dependencies`。  
引擎之间禁止调用对方内部实现；只认 Contract + Event/Command。

#### B. EventBus

- 跨平面：**必须**经 EventBus（或等价 Message 边界）  
- 平面内：允许 Orchestrator 同步调度，但完成须发领域事件并落库  
- Bus 负责投递/订阅/审计/replay；**不做**业务决策  

#### C. Orchestrator

| 允许 | 禁止 |
|------|------|
| 解析用例（analyze / trade / backtest / replay） | 持有仓位/订单真相 |
| 按平面调度引擎、等待事件 | 实现风控公式、预测模型、下单 |
| 装载 Profile / Plugin 绑定 | 绕过 Policy 发 OrderCommand |
| 映射合同流转 | 成为 God Object |

**Orchestrator 是指挥家，不是乐队。**

### 1.5 TradeIntent 定义

`TradeIntent` 是 **统一交易意图合同**，**不属于 AI 专属产物**。

来源可包括：

- Signal Engine  
- AI Engine  
- Human Analyst  
- External Signal  

**所有**交易意图必须经过 **TradeIntent Builder** 标准化后进入 Policy。

### 1.6 Outcome（一级合同）

Outcome 不仅记录 PnL，至少包括：

- Prediction Accuracy  
- Alpha Quality  
- Risk Decision Quality  
- Execution Quality  
- Market Regime  

### 1.7 Domain State Machines（核心对象）

至少定义生命周期：

- TradeIntent State  
- PolicyVerdict State  
- Order State  
- Position State  
- Evolution State  
- （另见 Prediction / Agent 等引擎内 SM）

### 1.8 Persistence 与 Decision Ledger

- **Persistence（核心横切）：** 保存完整  
  `Research → Prediction → Signal → Decision → Execution → Outcome` 链路  
- **Decision Ledger：** 决策溯源、复盘、AI Evolution、模型优化；记录不可静默改写，更正用追加事件  

---

## 2. 模块划分

### 2.1 平面成员

| 平面 | 成员 |
|------|------|
| Control | CLI、API、Orchestrator、配置装载 |
| Cognition | Data、Research、Prediction、Alpha、Signal、AI |
| Policy | Risk、Portfolio、Approval |
| Execution | OMS、Execution |
| Evolution | Optimization、AI Evolution |
| Cross-cutting | EventBus、Contracts、Plugin Host/SDK、Persistence、Decision Ledger、Observability |

### 2.2 Policy 三件套职责

| 组件 | 职责 |
|------|------|
| **Risk** | 判断风险是否允许（否决权） |
| **Portfolio** | 决定资金分配和仓位大小 |
| **Approval** | 最终策略门禁 |

### 2.3 建议目标包树（物理叙事）

```
src/sigforge/
├── control/
│   └── orchestration/
├── contracts/
├── bus/
├── engines/
│   ├── data/
│   ├── research/
│   ├── prediction/
│   ├── alpha/
│   ├── signal/
│   ├── ai/
│   ├── risk/
│   ├── portfolio/
│   ├── approval/
│   ├── oms/
│   ├── execution/
│   ├── optimization/
│   └── evolution/
├── plugins/                 # Host + SDK + Catalog
├── persistence/             # 含 Decision Ledger 投影
└── cli/ · api/              # 控制面适配
```

迁移原则：**先合同与边界，后搬目录**；禁止为大改目录而一次修改多个核心模块。

### 2.4 现状 → 目标映射

| 现状 | 目标 |
|------|------|
| `layer0_universe` + `layer1_data` | Data Engine |
| `layer3_research` + `layer3_scenario` | Research Engine |
| `layer2_forecast` + `layer2_factor` + `layer2_graph` | Prediction Engine |
| `layer7_evolution/alpha/*`（评估侧） | Alpha Engine（Assessment only） |
| 信号映射 / `signal_store` | Signal Engine |
| `layer4_decision` + `intelligence` + `layer6_memory` | AI Engine |
| `layer5_execution/risk` | Risk Engine |
| Portfolio 碎片（PM Agent 等） | Portfolio Engine（一等） |
| `approval.py` | Approval |
| `oms.py` + store/position | OMS |
| `bridge/` + `exchange/` | Execution Engine |
| `layer7_evolution`（进化侧） | Optimization + AI Evolution |
| `application` + `cli` | Control（Orchestrator 瘦身） |
| `core/event_bus` | `bus/` |
| 多 `*registry*` | Plugin Host |

---

## 3. Engine 设计

### 3.1 统一模板

每个引擎：`responsible` / `inputs` / `outputs` / `commands` / `queries` / `events` / `forbidden` / `dependencies`。

### 3.2 Data Engine

- **负责：** 市场数据、另类数据、清洗、质量与血统  
- **输出：** `MarketSnapshot`  
- **禁止：** 交易决策、生成 Signal、下单  

### 3.3 Research Engine

- **负责：** 市场/基本面/技术/情绪/AI 辅助研究  
- **输出：** `ResearchEvidence`  
- **禁止：** 下单、发 TradeIntent、改 Risk  

### 3.4 Prediction Engine

见 **§5**（含 Feature 可演化、Model Registry、Fusion、RL 边界、Prediction SM）。

- **负责：** 预测、**Alpha Generation**、概率估计、模型融合  
- **输出：** `Prediction`（方向/概率/置信度/预期收益；**不是** BUY/SELL）  

### 3.5 Alpha Engine

- **负责：** **仅** `AlphaAssessment`  
- **不负责：** Alpha Generation（归属 Prediction）  
- **禁止：** 冒充 Hard Risk、创建 Order  

### 3.6 Signal Engine

- **负责：** Prediction + AlphaAssessment → `SignalBundle`  
- **禁止：** 散文替代合同、直连 Execution  

### 3.7 AI Engine

见 **§6**。

- **负责：** Multi-Agent Research、Reasoning、Reflection  
- **强制：** Agent → Supervisor → TradeIntent Builder  
- **禁止：** 绕过 Risk/Portfolio/Approval 直接交易  

### 3.8 Risk / Portfolio / Approval

见 **§7** 与 §2.2、§1.3 Policy 顺序。

### 3.9 OMS

- **负责：** Order / Position / Fill **生命周期唯一事实源**  
- **输入：** `OrderCommand`  
- **禁止：** 研究推理、改 Signal 权重、自行发明 Intent  

### 3.10 Execution Engine

- **负责：** Broker / Exchange / Routing / Adapter  
- **禁止：** 预测市场；保存交易状态真相；alpha 决策；绕过 OMS  

### 3.11 Optimization / AI Evolution

- 产出优化建议与演进更新  
- **不得** 直接下单；回写经受控变更流程  

---

## 4. Research-to-Execution 闭环

### 4.1 端到端主路径

```
[Control] Orchestrator
  → Data: MarketSnapshot
  → Research: ResearchEvidence
  → Prediction: Prediction                 (Alpha Generation)
  → Alpha: AlphaAssessment                 (Assessment only)
  → Signal: SignalBundle
  → Intent sources (Signal | AI | Human | External)
  → TradeIntent Builder                    (强制标准化)
  → TradeIntent
  → Risk Pre-check
  → Portfolio Sizing
  → Risk Post-check
  → Approval
  → OrderCommand
  → OMS (Order/Position 真相)
  → Execution (Adapter 回执 → Fill 事实由 OMS 收录)
  → Outcome (一级合同)
  → Evolution / Optimization
  → Decision Ledger + Persistence
```

分析-only 可在 Intent 后停止，仍写 Ledger 决策段。

### 4.2 AI 决策段

```
Agents（≤ AI Output Level 2 为 Proposal）
  → 仅 Level 3 候选进入 Supervisor + Builder
  → TradeIntent
```

Agent / Tool / MCP **不得** 直接产生 Order / OrderCommand / Exchange 调用。

### 4.3 双轨

| 轨 | 角色 |
|----|------|
| Analyze / Trade | 生产闭环 |
| Workflow DAG | 实验旁路；未达 parity 前不得写 live `OrderCommand` |

### 4.4 失败终止（摘要）

数据硬失败 / Supervisor 拒绝 / Risk pre·post 拒绝 / Approval 拒绝·过期 → 不产生或不再推进 OrderCommand；全程记 Ledger。

```mermaid
flowchart TD
  CTRL["Control: Orchestrator"] --> DATA["Data"]
  DATA --> RES["Research"]
  RES --> PRED["Prediction"]
  PRED --> ALPHA["Alpha Assessment"]
  ALPHA --> SIG["Signal"]
  SIG --> BUILD["TradeIntent Builder"]
  AI["AI / Human / External"] --> BUILD
  BUILD --> TI["TradeIntent"]
  TI --> RPRE["Risk Pre-check"]
  RPRE --> PF["Portfolio Sizing"]
  PF --> RPOST["Risk Post-check"]
  RPOST --> AP["Approval"]
  AP --> OC["OrderCommand"]
  OC --> OMS["OMS"]
  OMS --> EXE["Execution Adapter"]
  EXE --> OUT["Outcome"]
  OUT --> EVO["Evolution"]
  OUT --> LEDGER["Decision Ledger"]
```

---

## 5. Prediction Engine

### 5.1 定位

概率与 **Alpha Generation** 核心；不产出可下单指令；不负责 Alpha Assessment。

### 5.2 内部能力

```
Snapshot (+ Evidence)
  → Feature Pipeline
  → Model Ensemble (via Model Plugins)
  → Fusion & Calibrate
  → Prediction → Alpha Engine
```

### 5.3 Feature Pipeline（可演化）

当前属 Prediction 内部；设计为未来可独立为 **Feature Engine**。

必须支持：

- Feature Definition  
- Feature Versioning  
- Feature Lineage  

### 5.4 Model Registry

管理：`model_id`、`version`、`training dataset`、`feature version`、`metrics`、`deployment status`。

### 5.5 数据完整性约束

必须支持：

- Point-in-time Dataset  
- Walk-forward Validation  
- **No Future Leakage**  

### 5.6 Fusion 可扩展策略

- Weighted Ensemble  
- Bayesian Ensemble  
- Stacking  
- Dynamic Weighting  

### 5.7 Prediction 输出合同

最小字段：`direction`、`probability`、`confidence`、`expected_return`、成员模型明细、`model_health`、溯源引用。  
**不是** BUY/SELL。

### 5.8 RL 边界

RL 输出 **必须** 进入 Prediction Contract。  
**禁止** RL Agent 直接控制 Order/Execution。

### 5.9 Prediction State Machine

```
CREATED
  → FEATURE_READY
  → MODEL_RUNNING
  → CALIBRATED
  → PUBLISHED
  → EVALUATED
  → DEPRECATED
```

### 5.10 现状映射

`layer2_forecast` / `layer2_factor` / `layer2_graph` / 训练管道 → Prediction Engine + Model/Feature 插件化。

---

## 6. AI Agent 体系

### 6.1 分层

```
Tool/MCP
  → Agent Layer (plugins)
  → Council
  → Supervisor (强制)
  → TradeIntent Builder (强制)
  → Policy
```

### 6.2 Agent Runtime

负责：

- Agent 生命周期  
- Context 管理  
- Tool 调用  
- Timeout / Retry  
- Cost tracking  
- Execution trace  

### 6.3 Agent State Machine

```
CREATED
  → CONTEXT_LOADED
  → RUNNING
  → WAITING_TOOL
  → COMPLETED
  → FAILED
  → REFLECTED
```

### 6.4 AI Output 分级治理

| Level | 名称 | 是否进 Supervisor+Builder+Policy |
|------|------|----------------------------------|
| 0 | Observation | 否 |
| 1 | Evidence | 否 |
| 2 | Proposal | 否 |
| 3 | TradeIntent（候选） | **是**（经 Supervisor + Builder） |

### 6.5 Memory 三层

- Working Memory  
- Episodic Memory  
- Semantic Memory  

### 6.6 Agent Evaluation → Evolution

记录：Evidence 质量、Recommendation 贡献、Outcome 相关性、Cost 效率。

### 6.7 Tool 权限

默认 L0–L1 只读/研究；显式声明才 L2（触发候选 Intent 用例）；**无** AI 侧交易写权限。

### 6.8 软 vs 硬

AI Risk/Portfolio Advisor = 软建议；Hard 在 Risk/Portfolio Engine。

---

## 7. Risk 体系

### 7.1 定位

**判断风险是否允许**；Hard Reject 不可被 LLM/Agent/CLI 覆盖。

### 7.2 两阶段

```
TradeIntent → Risk Pre-check → Portfolio Sizing → Risk Post-check → Approval → OrderCommand
```

### 7.3 内部拆分

| 组件 | 职责 |
|------|------|
| Exposure Calculator | 计算暴露与风险度量输入 |
| Risk Rule Engine | 执行规则集 |
| Risk Decision Engine | 汇总为 `RiskVerdict`（PASS/REJECT） |

### 7.4 Risk Hierarchy

- Level 0 System Risk  
- Level 1 Account Risk  
- Level 2 Strategy Risk  
- Level 3 Position Risk  

### 7.5 Risk Plugin 类型

- Rule Plugin  
- Risk Model Plugin  
- Scenario Plugin  

### 7.6 Risk Explainability Contract

包含：`rule_id`、`rule_version`、`trigger_value`、`limit_value`、`severity`、`evidence_refs`。

### 7.7 Risk Simulation

支持执行前 **What-if** 风险评估（不产生真实 OrderCommand，除非显式进入交易用例）。

### 7.8 TradingState

`NORMAL` / `REDUCING` / `HALTED` 影响可接受 Intent 集合。

### 7.9 与 Approval

Hard Reject 后不得通过 Approval 放行出 OrderCommand。

---

## 8. Plugin 体系

### 8.1 原则

新增能力优先插件；**插件永不拥有放行权与成交真相**。

### 8.2 Plugin Host

统一：发现、注册、版本、权限、生命周期、健康、审计。  
收敛现状多 Registry（GAP-013）。

### 8.3 Plugin SDK

提供：

- BasePlugin  
- Manifest Schema  
- Contract Validator  
- Event Publisher  
- Logger / Metrics  
- Config Loader  
- Lifecycle Hook  

### 8.4 Compatibility

管理：Plugin Version、Engine Version、Contract Version、Dependency Compatibility。

### 8.5 Sandbox Tier

| Tier | 含义 |
|------|------|
| 0 | 计算插件 |
| 1 | 只读数据插件 |
| 2 | 外部系统 Adapter |
| 3 | **禁止交易决策权限**（策略声明：无决策/放行权） |

### 8.6 Dependency Resolver

- dependency graph  
- topology loading  
- cycle detection  

### 8.7 Plugin Catalog（预留）

记录：plugin metadata、risk level、usage metrics。

### 8.8 类型目录（摘要）

Data Provider、Feature、Model、Fusion Strategy、Research Cognition、Agent、Tool、Alpha Rule、Signal Mapper、Risk Rule/Model/Scenario、Portfolio Optimizer、Approval Policy、Execution Adapter、Notification、Evolution Metric 等。

### 8.9 红线

- 无覆盖 Hard Risk / 伪造 Approval  
- Execution Adapter 不保存 OMS 真相  
- 禁止 Plugin 直连 Broker 旁路  
- 禁止超级插件吞并多引擎职责  

---

## 9. Event Driven 架构

### 9.1 定位

跨模块默认 Event/Message/State Transition；合同驱动语义；Orchestrator 驱动用例；**不是**无边界 Swarm。

### 9.2 Command / Event Separation

| 类型 | 含义 |
|------|------|
| **Command** | 请求（意图执行某动作） |
| **Event** | 事实变化（已发生） |

流：

```
Command → Handler → State Change → Event
```

- **Event** 进入 Ledger / 可作为审计事实  
- **Command 不可作为事实**  

### 9.3 三层通信

| 层 | 规则 |
|----|------|
| 跨平面 | 必须经 EventBus |
| 平面内用例 | 允许同步调度；完成必发事件 |
| 引擎内部 | 实现细节 |

### 9.4 Domain Aggregate Boundary

核心 Aggregate：

- TradeIntent  
- PolicyVerdict  
- Order  
- Position  
- Prediction  

**Event 只能改变所属 Aggregate 状态**（跨聚合协作通过新 Command 或下游订阅，不直改他聚合私有状态）。

### 9.5 Event Envelope

`event_id`、`event_type`、`occurred_at`、`correlation_id`、`causation_id`、`producer`、`payload_ref`、`schema_version`、`plane`。

### 9.6 Event Schema Registry

管理：Event Type、Schema Version、Compatibility、Migration。

### 9.7 Event Failure Handling

```
Retry → Dead Letter Queue → Manual Review
```

Risk/OMS 关键路径失败偏 **安全拒绝**。

### 9.8 Hybrid Event Sourcing

| 模式 | 对象 |
|------|------|
| **Event Sourcing** | Order、Fill、Position、Decision |
| **Snapshot** | Feature、Model Cache、Metrics |

### 9.9 Replay Engine

```
Historical Event Stream → Decision Flow Replay
```

用于：Backtest、Debug、Audit。  
不要求比特级重放外部交易所；要求可重建决策叙事与关键状态。

### 9.10 Projector

Decision Ledger、Evolution 输入、Observability；OMS 冲突以 OMS 事实源为准。

### 9.11 反模式

- 引擎私调改他聚合状态  
- 只同步调用不发事件  
- Bus 上 Swarm 下单  
- Adapter 第二本账  
- AI 口头 BUY 事件冒充 Intent  

```mermaid
flowchart LR
  ORCH[Orchestrator] -->|Command| ENG[Engines]
  ENG -->|State Change| AGG[Aggregates]
  AGG -->|Event| EB[EventBus]
  EB --> ES[Event Store]
  EB --> LEDGER[Decision Ledger]
  EB --> REPLAY[Replay Engine]
  EB -->|notify| ORCH
```

---

## 10. 非目标与演进纪律

### 10.1 非目标（目标架构明确不做）

- 默认 Agent Swarm 无编排下单  
- AI / Plugin 直连 Broker  
- 以超低延迟撮合内核为产品中心  
- 把 Freqtrade 等外部系统当作 alpha brain  
- 为架构漂亮一次性搬迁全部 `layer*` 包  

### 10.2 演进纪律

遵循 `development.mdc`：

需求 → 架构 → 方案 → ADR → Implementation Plan → TDD → 编码 → 测试 → Review  

原则：Small Changes First、Incremental Evolution；范围明确、可回滚、可验证。

### 10.3 与现状文档关系

| 文档 | 角色 |
|------|------|
| `SigForge_Current_Architecture.md` | 现状事实 |
| **本文** | 目标设计 |
| `phase0-gap-backlog.md` / Phase1 Plan | 差距与阶段公民 |
| Accepted ADR | 冲突时最高裁决 |

---

## 11. 架构验收清单（目标态）

1. 任意 OrderCommand 可追溯完整脊柱 + Ledger  
2. 不存在 Agent/CLI/Plugin → Broker 旁路  
3. TradeIntent 多源归一且均经 Builder  
4. Risk Pre/Post + Portfolio + Approval 顺序不可跳  
5. OMS 为交易状态唯一事实源  
6. Prediction 无直接下单字段；RL 不控 Execution  
7. Alpha 只 Assessment，不 Generation  
8. 跨平面无直连内核；Command/Event 分离  
9. Plugin 经 Host/SDK；无放行权；依赖无环  
10. Replay Engine 可支撑审计级决策回放  

---

## 附录 A：术语速查

| 术语 | 含义 |
|------|------|
| Quant OS | AI Native 量化交易操作系统 |
| Contract Spine | 合同脊柱 |
| TradeIntent | 统一交易意图合同 |
| PolicyVerdict | Risk+Portfolio+Approval 聚合裁决 |
| OrderCommand | 执行指令合同 |
| Outcome | 一级结果合同（含多维质量） |
| Decision Ledger | 决策账本 |
| Plugin Host / SDK | 插件中枢与开发套件 |
| Aggregate | 领域聚合根 |

## 附录 B：设计过程记录

- 总体方案：四平面 + 合同脊柱（强化 EventBus / Engine Contract / Orchestrator）  
- 双叙事：逻辑引擎 + 目标包树 + 现状映射  
- §1–§9 经逐节确认与增强后汇总本文  
- **未修改任何业务代码**
