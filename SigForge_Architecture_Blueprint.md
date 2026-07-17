# SigForge Architecture Blueprint

> **文档类型**：目标架构蓝图（Target Architecture）  
> **身份**：Principal Quant Trading System Architect  
> **日期**：2026-07-17  
> **输入**：NautilusTrader / TradingAgents（Architecture Benchmark only）、`SigForge_Architecture_Audit.md`、`SigForge_Gap_Analysis.md`  
> **约束**：不输出代码；不修改项目；不进行实现；不把 SigForge 设计成任何现有平台的 Plus 版。

---

## 设计立意（先读）

SigForge 的目标架构不是「把 Nautilus 的引擎图贴上来」或「把 TradingAgents 的 Agent 图贴上来」。

它是：

> **以 SigForge 既有护城河（TradeIntent 门控、双脑认知、Policy Shell、Alpha 进化闭环、CLI First）为主体，  
> 吸收 Benchmark 的原则级能力（交易运行时严谨性、多 Agent 编排精致度），  
> 演进为一个 AI Native 的 Quant Operating System。**

三条硬边界：

1. **AI 永不直达下单**  
2. **外部执行器永不成为大脑**  
3. **研究行情与执行环境分离**

---

# 第一部分：SigForge 定位

## 1. SigForge 是什么？

**SigForge 是 AI Native 的加密量化操作系统（Crypto Quant Operating System / Alpha OS）。**

它把以下能力编排在同一产品语义下：

| 能力面 | 含义 |
|---|---|
| **感知** | 市场数据 + 另类数据 + 质量门禁 |
| **研究** | 多角色 Agent 叙事与证据 |
| **信号** | 因子 / ML / RL / LLM / Ensemble 的可评分信号 |
| **决策** | 合议、辩论、意图合同（TradeIntent） |
| **治理** | 软硬风控、组合约束、审批、运维门禁 |
| **执行** | 可替换经纪/交易所适配（含纸面与实盘） |
| **进化** | 成交回灌、反思、调权、重训、Alpha 归因 |
| **操作** | CLI First 控制面 + 可观测性 + 插件扩展 |

一句话：

> SigForge 是「会研究、会评分、会门控、会执行、会学习」的量化操作系统，而不是单一策略脚本或单一 LLM 聊天机器人。

## 2. SigForge 不是什么？

| 不是 | 原因 |
|---|---|
| **不是 NautilusTrader Plus** | 不以超低延迟撮合内核为产品中心 |
| **不是 TradingAgents Plus** | 不以「五档评级文本」为终点；必须能进入受控执行与进化 |
| **不是 Lean / Zipline Plus** | 不以传统股票回测库形态定义自己 |
| **不是 Freqtrade Plus** | Freqtrade（或同类）只可作执行适配器，不可作 alpha brain |
| **不是通用多 Agent 平台** | 不做无边界 Swarm；交易域约束优先 |
| **不是券商/交易所** | 不自建撮合所；对接外部 venue |
| **不是「LLM 自动交易按钮」** | AI 只产出研究/分析/建议/信号，不拥有执行权 |

## 3. SigForge 解决什么问题？

它解决的是机构与专业个人在加密市场中的核心矛盾：

1. **研究与执行断裂**：分析很好，但无法安全、可审计地落到交易。  
2. **AI 与风控断裂**：模型/Agent 很强，但缺乏机构级门禁。  
3. **信号与叙事断裂**：量化信号与新闻/链上/宏观叙事各自为政。  
4. **回测与实盘断裂**：研究路径与生产路径行为不一致。  
5. **学习闭环缺失**：成交之后无法系统化反思、调权、重训。  
6. **操作面碎片化**：工具很多，但缺少统一的 Quant OS 控制面。

## 4. 为什么需要 SigForge？

因为加密市场同时具备：

- 高噪声、强叙事、链上微观结构  
- 24×7 交易与快速制度切换  
- 执行生态碎片（CEX/DEX/策略机器人）  
- AI 能力快速进入投研，但缺少 Policy Shell  

既有工具通常只覆盖其中一段：

- 交易引擎强执行，弱 AI 认知  
- Agent 框架强解释，弱执行治理  
- 策略机器人强下单，弱研究操作系统  

**SigForge 的存在理由：把 AI 认知、量化信号、机构门禁、可替换执行、进化闭环，统一成一个可运营的操作系统。**

## 5. 与传统量化平台的区别？

| 维度 | 传统量化平台 | SigForge |
|---|---|---|
| 核心对象 | Strategy / Order | TradeIntent + Signal + Evidence |
| AI 角色 | 可选外挂 | 一等公民，但无执行权 |
| 研究形态 | 因子/回测为主 | 双脑：数值信号 ⊕ 多 Agent 研究 |
| 风控 | 多为预交易限额 | 语义风险 + 组合风险 + 硬风控 + 运维门禁 |
| 执行 | 常与研究同进程强绑定 | 执行可替换；外部引擎是适配器 |
| 学习 | 多为线下再训练 | 在线进化面（Outcome → Reflection → Weights） |
| 控制面 | GUI/IDE 或库 API | **CLI First**，API/UI 为辅 |
| 扩展 | 策略插件为主 | **Plugin Everything**（数据/经纪/Agent/风控/策略） |

## 6. 最终目标是什么？

**五年目标态：**

> SigForge 成为加密领域默认的 **AI Native Quant Operating System**：  
> 专业交易员、量化研究员、小型交易团队用它完成「研究 → 信号 → 门控意图 → 受控执行 → 进化」，  
> 并在机构级治理约束下可持续扩展。

目标方向关键词（必须同时成立）：

- **AI Native**  
- **CLI First**  
- **Event Driven**  
- **Plugin Everything**  
- **Research-to-Execution**  
- **Institution Grade**  
- **Quant Operating System**

---

# 第二部分：总体架构设计

## 2.1 系统分层架构（目标态）

目标架构采用 **四平面 + 十一引擎 + 一合同脊柱**：

```text
┌─────────────────────────────────────────────────────────────┐
│                     Control Plane（控制面）                   │
│              CLI Engine · API · TUI · Ops Gate                │
└─────────────────────────────┬───────────────────────────────┘
                              │
┌─────────────────────────────▼───────────────────────────────┐
│                   Cognition Plane（认知面）                   │
│     Data Engine · Research Engine · AI Engine · Signal Engine│
└─────────────────────────────┬───────────────────────────────┘
                              │ TradeIntent / Signal Contract
┌─────────────────────────────▼───────────────────────────────┐
│                   Policy Plane（治理面）                      │
│          Risk Engine · Portfolio Engine · Approval            │
└─────────────────────────────┬───────────────────────────────┘
                              │ Authorized Order Command
┌─────────────────────────────▼───────────────────────────────┐
│                   Execution Plane（执行面）                   │
│        OMS Engine · Execution Engine · Broker Plugins         │
└─────────────────────────────┬───────────────────────────────┘
                              │ Fills / Positions / Outcomes
┌─────────────────────────────▼───────────────────────────────┐
│                   Evolution Plane（进化面）                   │
│     Backtest Engine · Evaluation · Reflection · Retrain       │
└─────────────────────────────────────────────────────────────┘

横切：EventBus · Message · Clock · Scheduler · Cache · Plugin Engine · Config · Observability
```

与现有 L0–L7 的映射关系（演进兼容，不推倒重来）：

| 现有分层 | 目标引擎/平面 |
|---|---|
| L0 Universe | Data Engine（标的宇宙子域） |
| L1 Data | Data Engine |
| L2 Forecast / Factor / Graph | Signal Engine |
| L3 Research / L3.5 Scenario | Research Engine + AI Engine |
| L4 Decision Council | AI Engine（决策编排）→ 产出 Intent |
| 软门禁 | Policy Plane（Alpha/Data/Ops Gate） |
| L5 Execution | Risk + Portfolio + OMS + Execution |
| L6 Memory | AI Engine（Memory 子域，横切） |
| L7 Evolution | Evolution Plane + Backtest/Evaluation |

## 2.2 核心 Engine 划分

| Engine | 平面 | 一句话职责 |
|---|---|---|
| CLI Engine | Control | 人机入口与命令编排 |
| Data Engine | Cognition | 市场/另类数据与质量 |
| Research Engine | Cognition | 角色化投研证据生产 |
| AI Engine | Cognition | 多 Agent 编排、记忆、反思（无执行权） |
| Signal Engine | Cognition | 数值/模型信号融合打分 |
| Risk Engine | Policy | 预交易与组合硬约束 |
| Portfolio Engine | Policy | 配置、再平衡、优化建议→约束 |
| OMS Engine | Execution | 订单/成交/持仓/账户真相 |
| Execution Engine | Execution | 路由、经纪适配、滑点与成交 |
| Backtest Engine | Evolution | 历史仿真与事件重放 |
| Plugin Engine | Cross-cutting | 插件生命周期与契约 |

## 2.3 模块职责（总表）

见第六部分边界原则；此处强调关系：

- **Research / AI / Signal** 只生产证据、分析、建议、信号。  
- **Risk / Portfolio** 把意图变成「允许的暴露」。  
- **OMS / Execution** 才接触真实或仿真市场。  
- **Backtest** 复用同一合同与策略语义，替换 Clock/Data/Broker。  
- **CLI** 不拥有业务真相，只触发用例。  
- **Plugin** 不拥有策略主权，只提供可替换能力。

## 2.4 模块之间关系

依赖方向（允许向下，禁止业务层反向依赖控制面）：

```text
CLI / API
  → Application Orchestration（用例编排，薄层）
    → Research / AI / Signal / Data
    → Risk / Portfolio
    → OMS / Execution
    → Backtest / Evolution
  → Core（EventBus, Clock, Cache, Config, Plugin）
```

合同脊柱：

```text
MarketSnapshot  →  ResearchReport / AgentEvidence
                →  SignalBundle（score/confidence/reason）
                →  TradeIntent（决策合同）
                →  RiskDecision / PortfolioAllocation
                →  OrderCommand
                →  FillEvent / PositionState
                →  Outcome / Reflection
```

## 2.5 数据流（文字）

```text
外部数据源
  → Data Plugins
  → Data Engine（标准化、质量、缓存、快照）
  → MarketSnapshot / Feature Panels
      ├─→ Signal Engine（因子/ML/RL/LLM特征）
      ├─→ Research Engine（Agent 证据）
      └─→ AI Engine（合议输入）
  → TradeIntent
  → Policy（Risk/Portfolio/Approval）
  → OMS/Execution
  → Positions/Fills
  → Evolution（Ledger/Reflection/Retrain）
  → 反馈 Signal 权重 / Agent 评估 / 风控参数（受治理）
```

## 2.6 事件流（文字）

```text
MarketDataEvent / DataQualityEvent
SignalEvent
ResearchEvent / DebateEvent
IntentProposedEvent
RiskCheckedEvent / PortfolioConstrainedEvent
OrderCommandEvent
OrderAccepted / Fill / PositionChanged
OutcomeEvent / ReflectionEvent
AlertEvent / TradingStateChanged
```

原则：  
- **认知事件**：可异步、可审计、允许最终一致。  
- **执行命令事件**：必须可幂等、可拦截、可对账。  
- **成交真相**：以 OMS/Execution 状态为准，不以讨论事件为准。

## 2.7 交易生命周期（文字）

1. 选标的（Universe）  
2. 取快照（Data）  
3. 生成信号（Signal）  
4. 生成研究证据（Research/AI）  
5. 合议形成 TradeIntent（AI Decision，仍非订单）  
6. Policy 校验（Risk + Portfolio + 软门禁 + 审批）  
7. 授权后进入 OMS  
8. Execution 路由到 Broker/Exchange Adapter  
9. Fill 回写 Position/Account  
10. Outcome 进入进化面  
11. Reflection / 调权 / 重训（受治理，不自动绕过风控）

---

## Mermaid：Overall Architecture Diagram

```mermaid
flowchart TB
  subgraph Control["Control Plane"]
    CLI[CLI Engine]
    API[API / TUI]
  end

  subgraph Cognition["Cognition Plane"]
    DATA[Data Engine]
    RES[Research Engine]
    AI[AI Engine]
    SIG[Signal Engine]
  end

  subgraph Policy["Policy Plane"]
    RISK[Risk Engine]
    PF[Portfolio Engine]
    APPR[Approval]
  end

  subgraph Exec["Execution Plane"]
    OMS[OMS Engine]
    EX[Execution Engine]
    BR[(Broker / Exchange Plugins)]
  end

  subgraph Evo["Evolution Plane"]
    BT[Backtest Engine]
    EV[Evaluation / Reflection / Retrain]
  end

  subgraph Cross["Cross-Cutting"]
    BUS[EventBus]
    CACHE[Cache]
    CLOCK[Clock / Scheduler]
    PLUG[Plugin Engine]
  end

  CLI --> DATA
  CLI --> AI
  CLI --> SIG
  API --> AI

  DATA --> SIG
  DATA --> RES
  RES --> AI
  SIG --> AI
  AI -->|TradeIntent| RISK
  RISK --> PF
  PF --> APPR
  APPR -->|OrderCommand| OMS
  OMS --> EX
  EX --> BR
  BR -->|Fills| OMS
  OMS --> EV
  EV --> SIG
  EV --> AI

  BT -.replays.-> DATA
  BT -.same contracts.-> RISK
  BT -.same contracts.-> OMS

  BUS --- DATA
  BUS --- AI
  BUS --- OMS
  CACHE --- DATA
  CACHE --- OMS
  CLOCK --- BT
  CLOCK --- EX
  PLUG --- DATA
  PLUG --- EX
  PLUG --- AI
  PLUG --- RISK
```

## Mermaid：Data Flow Diagram

```mermaid
flowchart LR
  SRC[External Sources] --> DP[Data Plugins]
  DP --> DE[Data Engine]
  DE --> QS[Quality / Snapshot / Cache]
  QS --> MS[MarketSnapshot]
  MS --> SE[Signal Engine]
  MS --> RE[Research Engine]
  SE --> SB[SignalBundle]
  RE --> RR[ResearchReport]
  SB --> AI[AI Engine]
  RR --> AI
  AI --> TI[TradeIntent]
  TI --> POL[Risk + Portfolio]
  POL --> OC[OrderCommand]
  OC --> OMS[OMS]
  OMS --> FILL[Fills / Positions]
  FILL --> OUT[Outcome Ledger]
  OUT --> FB[Weights / Retrain / Memory]
  FB --> SE
  FB --> AI
```

## Mermaid：Trading Lifecycle Diagram

```mermaid
stateDiagram-v2
  [*] --> UniverseSelected
  UniverseSelected --> SnapshotReady
  SnapshotReady --> SignalReady
  SnapshotReady --> ResearchReady
  SignalReady --> IntentDraft
  ResearchReady --> IntentDraft
  IntentDraft --> PolicyCheck
  PolicyCheck --> Rejected: deny
  PolicyCheck --> PendingApproval: needs HITL
  PolicyCheck --> Authorized: pass
  PendingApproval --> Authorized: approved
  PendingApproval --> Rejected: rejected
  Authorized --> OrderSubmitted
  OrderSubmitted --> PartiallyFilled
  OrderSubmitted --> Filled
  OrderSubmitted --> Canceled
  PartiallyFilled --> Filled
  Filled --> PositionUpdated
  PositionUpdated --> OutcomeRecorded
  OutcomeRecorded --> Reflection
  Reflection --> [*]
  Rejected --> [*]
  Canceled --> OutcomeRecorded
```

## Mermaid：AI Decision Flow Diagram

```mermaid
flowchart TB
  MS[MarketSnapshot] --> TECH[Technical Agent]
  MS --> FUND[Fundamental Agent]
  MS --> MACRO[Macro Agent]
  MS --> SENT[Sentiment Agent]
  MS --> ONC[On-chain Agent]
  TECH --> RM[Research Manager]
  FUND --> RM
  MACRO --> RM
  SENT --> RM
  ONC --> RM
  SIG[SignalBundle] --> DEBATE[Debate / Dual-Brain Fusion]
  RM --> DEBATE
  DEBATE --> RAGENT[Risk Agent - semantic]
  RAGENT --> PM[Portfolio Agent - sizing advice]
  PM --> SUP[Supervisor / Intent Builder]
  SUP --> TI[TradeIntent ONLY]
  TI --> HARD[Hard Risk / Portfolio / Approval]
  HARD --> EXEC[OMS / Execution]
  NOTE[AI cannot call Execution directly] -.-> SUP
  NOTE -.-> HARD
```

---

# 第三部分：核心 Engine 设计

## 1. CLI Engine

### 职责

- 用户交互与命令管理  
- Agent / 分析 / 交易 / 运维入口  
- 人类模式与机器模式（JSON）输出纪律  
- 将用户意图映射到用例，而非直接操作交易所

### 为什么存在？

Quant OS 必须以 **可脚本化、可审计、可远程** 的控制面为一等公民。CLI First 保证：

- 所有能力可被自动化  
- 行为可进入 CI / cron / 运维手册  
- 避免 GUI 私有状态成为真相

### 解决什么问题？

- 能力分散、入口不一致  
- 人机与机器消费同一用例困难  
- 运维动作无法标准化

### 如何扩展？

- 命令按域分组：`analyze` / `signal` / `research` / `trade` / `portfolio` / `risk` / `plugin` / `admin`  
- 新能力先以插件能力出现，再提升为稳定命令  
- CLI 只依赖 Application 用例接口，不直连 Broker

### 禁止

- 在 CLI 内实现风控或撮合  
- 用交互 `y/N` 取代 Approval 权威（交互只是前台，权威在 Policy）

---

## 2. Data Engine

### 职责

- Market Data（OHLCV、盘口、成交、资金费率、持仓量等）  
- Alternative Data（新闻、社交、宏观、链上、ETF 流等）  
- Data Pipeline（拉取、对齐、归一、落库、主题扇出）  
- Data Quality（完整性、新鲜度、异常、降级标记）

### 为什么存在？

没有可信数据平面，AI 与信号都是噪声放大器。

### 关键设计原则

- **单一市场真相入口**：上层消费 Snapshot，不散落直连源  
- **显式血统**：允许降级，但必须标记 `degraded` 与来源链  
- **研究/执行分离**：分析默认主网市场真相；执行环境不污染研究行情  
- Universe 作为 Data Engine 子域：可交易集合筛选

### 扩展

- Data Plugin 按 DataKind 注册  
- Quality Gate 作为 Policy 软门禁输入

### 禁止

- 在 Data Engine 内做交易决策  
- 静默换源而不留审计标记

---

## 3. Research Engine

> 参考 TradingAgents 的「角色化投研」，但终点不是评级文本，而是 **可被 AI/Signal 消费的证据对象**。

### 角色设计

| Agent | 产出 |
|---|---|
| Fundamental Agent | 基本面/协议基本面证据 |
| Technical Agent | 结构/趋势/动量证据 |
| Macro Agent | 宏观与流动性证据 |
| Sentiment Agent | 新闻/社交情绪证据 |
| On-chain Agent | 链上流量/持仓/清算等证据 |
| Research Manager | 汇总、冲突标注、研究结论包 |

### 为什么需要？

加密 alpha 大量来自叙事与微观结构，纯数值信号不足以解释「为什么现在可交易」。

### 如何避免 AI 直接交易？

1. Research Engine **只写 ResearchReport / Evidence**  
2. 不持有 Broker/OMS 端口  
3. 不发布 OrderCommand  
4. 其结论必须经过 Signal/AI 合议 → TradeIntent → Policy  

### 与 TradingAgents 的差异

| TradingAgents | SigForge Research Engine |
|---|---|
| 终点：最终评级文本 | 终点：结构化证据 + 冲突清单 |
| 无硬执行 | 证据进入 Intent 合同后才可能执行 |
| 串行长链为主 | 允许并行角色，受成本策略约束 |

---

## 4. AI Engine

### 设计

- Multi Agent 编排（中心化 Orchestrator，非 Swarm）  
- Agent Memory（短记忆 / 情景记忆 / 反思记忆）  
- Agent Communication（受控通道，见第五部分）  
- Agent Evaluation（贡献度、一致性、事后命中）  
- Reflection（与进化面协同）

### AI 只能提供

- Research  
- Analysis  
- Recommendation  
- （经 Supervisor 形成的）**TradeIntent 草稿**

### AI 不能直接

- Execute Order  
- 修改风控硬限额绕过  
- 静默升格为 live 执行

### 为什么这样设计？

AI 的价值是认知带宽；AI 的风险是不可控执行。  
**能力最大化 × 权限最小化** 是机构级 AI 交易系统的核心公式。

### 扩展

- Agent Plugin（新角色）  
- 双档推理成本策略（quick/deep）  
- 作业级 checkpoint（长分析可恢复）

---

## 5. Signal Engine

### 融合来源

| 来源 | 角色 |
|---|---|
| Factor Model | 横截面/时序因子 |
| ML Model | 监督学习方向/收益/波动 |
| RL Model | 序贯决策实验信号（默认研究级） |
| LLM Model | 叙事特征或弱监督信号（不可单独拥有执行权） |
| Ensemble | 权重融合、regime 路由、校准 |

### 标准输出（合同）

- **Signal Score**（方向与强度）  
- **Confidence**（校准后置信）  
- **Reason**（可审计归因：哪些模型/因子贡献）  
- 元数据：horizon、regime、model health、data quality

### 为什么独立于 Research / AI？

信号是可回测、可校准的数值对象；研究是解释与证据。  
分开后才能做真正的 Research-to-Execution 与模型治理。

### 禁止

- Signal Engine 直接下单  
- 用 LLM 散文替代 SignalBundle 合同

---

## 6. Risk Engine

> 参考机构预交易风控原则（Nautilus 等），但属于 SigForge Policy Plane。

### 能力设计

| 类别 | 内容 |
|---|---|
| Position Risk | 单标的、杠杆、名义本金、持仓数量 |
| Portfolio Risk | 净敞口、相关性近似、集中度 |
| Exposure | 方向暴露、稳定币/BTC beta、交易所敞口 |
| Drawdown | 日/周/峰值回撤熔断 |
| VaR | 参数/历史 VaR（机构级增强，可分阶段） |
| Kelly | 仅作 sizing 建议输入，不可单独突破硬限额 |
| TradingState | NORMAL / REDUCING / HALTED |

### 原则

- **硬风控无例外**：AI/Signal/CLI 都不能绕过  
- **风控尽量无状态**：暴露从 Portfolio/OMS/Cache 读取  
- **语义风险 ≠ 硬风控**：前者在 AI/Research，后者在 Risk Engine

### 禁止

- 在 Risk Engine 内生成 alpha  
- 用对话式安慰替代拒绝

---

## 7. Portfolio Engine

### 职责

- Asset Allocation（目标权重/风险预算）  
- Rebalance（触发与约束）  
- Optimization（均值方差/风险平价等，可插件化）  
- 将「单笔 Intent」升级为「组合约束下的可执行集合」

### 为什么需要一等公民？

审计已指出：SigForge 当前偏单标的 Intent。  
没有 Portfolio Engine，就无法机构级扩展。

### 输出

- 约束后的目标仓位 / 允许的 Intent 调整  
- 再平衡订单计划（仍须经 Risk + OMS）

### 禁止

- 把「Portfolio Agent 的自然语言建议」当成已执行配置  
- 在 Portfolio Engine 内直连交易所

---

## 8. OMS Engine

> 参考 Nautilus 的订单生命周期严谨性（原则），表达为 SigForge 自己的 OMS。

### 职责

- Order 状态机（本地 → 已提交 → 部分成交 → 完结）  
- Fill 处理与幂等  
- Position 维护（netting/hedging 策略可配置）  
- Account 余额/保证金视图（与 Cache 协同）

### 关键语义

必须区分：

1. Intent 已提出  
2. 风控已授权  
3. 订单已提交  
4. 经纪已确认  
5. 成交已发生  

**禁止用一个 “success” 覆盖以上五段。**

### 禁止

- OMS 做研究推理  
- OMS 修改 Signal 权重

---

## 9. Execution Engine

### 职责

- Broker Adapter / Exchange Gateway（插件）  
- Order Routing（含 Dual-Engine：主路径 + 应急回退）  
- Slippage / 成交质量估计与记录  
- 与外部执行生态的防腐层（Anti-Corruption）

### 设计原则

- **可替换执行后端**：纸面、原生 CEX、外部策略运行时等均为 Adapter  
- **外部系统不是大脑**：只接受已授权 OrderCommand  
- **Fallback 必须更保守**：默认偏向减仓/平仓能力，而非扩大开仓

### 禁止

- Execution 回写时绕过 OMS 真相  
- 在 Adapter 内做 alpha 决策

---

## 10. Backtest Engine

### 职责

- Historical Simulation  
- Event Replay（按 Clock 重放）  
- Performance Analysis（收益、回撤、暴露、换手、成本）  
- Research-to-Execution 对齐验证

### 核心原则（Benchmark 对齐点）

> 同一套 Signal / Intent / Risk / Portfolio / OMS 合同；  
> 仅替换 Clock、Data Replay、Broker Simulator。

### 分模式

| 模式 | 目的 |
|---|---|
| Signal Backtest | 评估信号质量 |
| Intent Backtest | 评估决策合同 |
| Execution Backtest | 含滑点/拒单/部分成交 |
| Portfolio Backtest | 组合约束下的多标的 |

### 禁止

- 为每个模式发明互不相通的「私有成功指标」而不映射统一合同  
- 用未来函数数据

---

## 11. Plugin Engine

### 插件体系

| Plugin 类型 | 扩展对象 |
|---|---|
| Strategy Plugin | 信号/意图生成策略包（仍经 Policy） |
| Data Plugin | 数据源与 DataKind |
| Broker Plugin | 执行后端 |
| Agent Plugin | Research/AI 角色 |
| Risk Plugin | 额外风控规则/模型 |

### 为什么需要统一 Plugin Engine？

审计显示多 Registry 并存。目标不是消灭分平面，而是：

- 统一 **发现 / 注册 / 版本 / 权限 / 健康检查** 生命周期  
- 保留各平面专业契约

### 权限模型（概念）

- Data/Agent 插件：默认无执行权限  
- Broker 插件：只接受授权命令  
- Risk 插件：只能收紧，不能擅自放宽核心硬限额（除非治理流程）

---

# 第四部分：事件驱动架构

> 参考 Nautilus 的事件驱动原则，但按 SigForge 目标域做取舍：  
> **执行面强事件驱动；认知面可 Pipeline + 事件审计双轨。**

## 4.1 EventBus

### 作用

- 解耦生产者/消费者  
- 统一审计与旁路监控  
- 为 Risk 拦截、Alert、Evolution 提供订阅点

### 分层可靠性

| 通道 | 可靠性 | 用途 |
|---|---|---|
| Cognition Bus | 尽最大努力 + 审计落库 | 研究/信号/辩论 |
| Execution Bus | 可幂等、可重放、可拦截 | 订单命令与执行事件 |
| Outbox（可选演进） | 跨进程至少一次 | Bridge/多进程 |

## 4.2 Message

消息家族：

1. **Data Messages**：行情/质量/主题  
2. **Cognition Messages**：研究、信号、辩论  
3. **Intent Messages**：TradeIntent 提出/撤回  
4. **Trading Commands**：Submit/Modify/Cancel…  
5. **Execution Events**：Accepted/Fill/Reject…  
6. **Control Messages**：TradingStateChanged、Alert

每条消息具备：`message_id`、`trace_id`、`timestamp`、`source`、`payload_schema_version`。

## 4.3 Event Model

- 命令与事件分离  
- 订单/持仓变更以事件溯源为优先原则  
- Intent 是决策事件，不等于 Order

## 4.4 Clock

| 模式 | Clock |
|---|---|
| Live | 墙上时钟 |
| Backtest / Replay | 可控历史时钟 |
| Paper | 墙上时钟 + 仿真撮合 |

**同一策略逻辑不应依赖隐式 now() 散落调用，应请求 Clock。**

## 4.5 Scheduler

- 周期扫描、再训练、对账、报告、风控巡检  
- Scheduler 触发 CLI/用例，不直接下单  
- 与告警守护、重训调度统一语义

## 4.6 Cache

Cache 是 **交易运行时真相的低延迟只读视图**：

- 最新订单、持仓、账户、仪器规格、风控所需暴露  
- 与 Data Snapshot 分层：Snapshot 服务认知；Cache 服务交易

## 4.7 为什么这样设计？解决什么？取舍是什么？

| 问题 | 设计选择 | 取舍 |
|---|---|---|
| 组件耦合 | EventBus + 合同 | 增加消息设计成本 |
| AI 链路难调试 | 认知面保留显式 Pipeline/状态字段 | 不是纯事件风暴 |
| 跨进程执行 | Execution Outbox / Bridge | 双真相需严格语义 |
| 回测对齐 | 可替换 Clock | 实现与测试更复杂 |
| 性能 | 中低频优先，不做内核级超低延迟优化 | 不与 HFT 引擎竞争 |

**结论：SigForge 的事件驱动是「机构可审计的操作系统事件驱动」，不是「交易所撮合内核事件驱动」。**

---

# 第五部分：AI Multi-Agent 架构

> 参考 TradingAgents 的组织方式，改造为 SigForge 的受控认知系统。

## 5.1 Agent Organization

```text
Research Pod
  Technical / Fundamental / Macro / Sentiment / On-chain
        ↓
Research Manager
        ↓
Analysis Fusion（与 SignalBundle 对齐）
        ↓
Debate Pod（Bull / Bear / Neutral 或 Dual-Brain）
        ↓
Risk Agent（语义压力测试）
        ↓
Portfolio Agent（仓位与约束建议）
        ↓
Supervisor（TradeIntent Builder）
        ↓
STOP：不得进入 Execution API
        ↓
Policy Plane（Hard Risk / Portfolio / Approval）
```

## 5.2 Agent 之间如何通信？

采用 **三通道模型**：

| 通道 | 内容 | 用途 |
|---|---|---|
| **Evidence Channel** | 结构化证据字段 | 跨角色交接主通道 |
| **Debate Channel** | 受限轮次辩论记录 | 可解释冲突 |
| **Tool Channel** | 临时 tool messages | 用完即清理，防污染 |

原则来自 Benchmark，但升级为：

- 关键交接必须结构化（不只是超长字符串）  
- 每个阶段有 **完成契约**（必填字段）  
- Orchestrator 中心路由，禁止 Agent 互相任意调用执行工具

## 5.3 如何避免失控 / 幻觉 / 无效讨论 / 决策偏差？

### 防 Agent 失控

- 无 Execution 工具权限  
- 工具鉴权分级（只读数据 / 禁止下单）  
- 超时、最大轮次、最大 token 预算  
- Supervisor 之后硬停止

### 防幻觉

- 强制引用 Data Engine 证据与 Signal 数值  
- 无证据字段不得进入高置信结论  
- DataQuality degraded 时自动降权或转 hold  
- 结构化输出优先，散文只作解释层

### 防无效讨论

- `max_debate_rounds`  
- 冲突已消解则早停  
- 重复论点检测（语义近似）  
- Research Manager 先做冲突清单，再辩论

### 防决策偏差

- 多空/中立角色压力测试  
- 与 SignalEngine 数值互相校验（双脑）  
- Agent Evaluation：事后命中、校准误差、贡献度  
- Reflection 进入记忆，但调权需治理（不可一次性自我授权）

## 5.4 AI 与交易权的宪法条款

1. AI 可建议，不可成交。  
2. TradeIntent 是 AI 的最高权限产物。  
3. 任何 Broker 调用必须来自授权 OrderCommand。  
4. HITL 权威在 Approval，不在聊天。  
5. 进化面可改权重，不可私自关闭硬风控。

---

# 第六部分：模块边界原则

## 6.1 总则

- 一个模块一个主权真相  
- 跨模块只传合同对象  
- 禁止循环依赖：Control → Cognition → Policy → Execution → Evolution →（反馈到 Cognition/Policy 的受控接口）  
- 组合优于继承；新能力先插件后核心

## 6.2 分模块：负责 / 禁止

### AI Engine

| 负责 | 禁止 |
|---|---|
| 编排 Agent、记忆、辩论、意图草稿 | 下单、改硬限额、直连 Broker |
| Agent 评估与反思触发 | 成为唯一信号来源 |

### Research Engine

| 负责 | 禁止 |
|---|---|
| 角色证据与研究汇总 | 组合优化执行、订单管理 |
| 标注冲突与证据缺口 | 发布“已成交”叙事 |

### Signal Engine

| 负责 | 禁止 |
|---|---|
| 模型融合、打分、校准、归因 | 叙事长文替代分数合同 |
| 模型健康与 horizon | 执行与持仓管理 |

### Risk Engine

| 负责 | 禁止 |
|---|---|
| 预交易硬校验、熔断、限额 | 生成 alpha、调用 LLM 做主观放行 |
| TradingState | 静默吞掉拒单不审计 |

### Portfolio Engine

| 负责 | 禁止 |
|---|---|
| 配置、约束、再平衡计划 | 绕过 Risk、直接 Execution |
| 优化器插件 | 与 OMS 抢持仓真相 |

### OMS

| 负责 | 禁止 |
|---|---|
| 订单/成交/持仓/账户生命周期 | 研究推理、信号融合 |
| 幂等与状态机 | 定义 alpha 权重 |

## 6.3 反模式清单

| 反模式 | 治理原则 |
|---|---|
| God Object | 引擎职责拆分；编排层保持薄 |
| Circular Dependency | 依赖只指向合同与下层；反馈走事件/受控 API |
| Tight Coupling | Plugin + Port/Adapter；禁止上层依赖 Adapter 细节 |
| Success 词义污染 | 生命周期分段命名 |
| AI 权限膨胀 | 宪法条款 + 工具鉴权 |

---

# 第七部分：技术原则

SigForge 必须遵守的 Architecture Principles：

## 7.1 SOLID

- 单引擎单主权  
- 对扩展开放（Plugin），对核心执行权关闭  
- 替换 Broker/Data/Agent 不应破坏合同  
- 接口按消费者拆分（读写分离、命令/查询分离倾向）  
- 依赖合同与抽象，不依赖具体经纪实现

## 7.2 Clean Architecture

- 内环：Domain Contracts（Intent/Signal/Order/Position）  
- 中环：Engines（业务规则）  
- 外环：Plugins / CLI / API / DB / Broker  
- 依赖方向朝内

## 7.3 DDD

- 限界上下文：Data / Research / Signal / Policy / Trading / Evolution  
- 统一语言：坚决区分 Intent、Signal、Order、Fill、Outcome  
- 聚合：Order、Position、PortfolioState、SignalBundle

## 7.4 Dependency Injection

- 组合根装配引擎与插件  
- 用例层注入端口，不 new 具体经纪

## 7.5 Composition over Inheritance

- 引擎由可替换组件组成  
- 策略包、风险规则、Agent 角色以组合装配

## 7.6 Event Driven

- 执行面命令/事件化  
- 认知面可管道化但必须可审计事件化  
- 支持重放与追踪

## 7.7 Plugin Architecture

- Plugin Everything  
- 分平面契约 + 统一生命周期  
- 权限最小化

## 7.8 ADR（Architecture Decision Records）

重大决策必须记 ADR，至少覆盖：

- 为何不让 AI 执行  
- 为何保留 CLI First  
- 为何 Dual-Engine / 可替换执行  
- 为何认知面不完全总线化  
- 为何 Portfolio/Risk 一等公民化  

ADR 是治理工具，防止五年内身份漂移成「某某 Plus」。

---

# 第八部分：未来演进路线

> 路线服务「路径 A：坚持 Alpha OS」——见 Gap Analysis。  
> 不把 SigForge 迁成交易内核厂或纯 Agent 玩具。

## Phase 0 — 身份冻结与合同硬化

| 项 | 内容 |
|---|---|
| **目标** | 冻结宪法：AI 无执行权；Intent 脊柱；执行语义分段；Benchmark 仅原则借用 |
| **原因** | 防止演进过程中身份漂移 |
| **收益** | 后续所有 Phase 有裁判标准 |
| **风险** | 短期看起来「规范多于功能」 |
| **依赖** | Audit + Gap + 本 Blueprint 共识 |

## Phase 1 — 运行时一等公民补齐（概念落地期）

| 项 | 内容 |
|---|---|
| **目标** | Portfolio / Cache / 清晰 OMS 生命周期 / TradingState 成为一等叙事与边界 |
| **原因** | 组合级与机构治理的前置条件 |
| **收益** | 多标的、可熔断、可对账的基础 |
| **风险** | 与现有单标的路径并存时的迁移摩擦 |
| **依赖** | Phase 0；现有 L5/L7 能力 |

## Phase 2 — Research-to-Execution 同构

| 项 | 内容 |
|---|---|
| **目标** | Backtest / Paper / Live 共享 Signal→Intent→Risk→OMS 合同；Clock/Data/Broker 可替换 |
| **原因** | 消除回测族分叉与上线意外 |
| **收益** | 研究可信度与资金方/自我审计信心 |
| **风险** | 短期回测数量“变少但更真”引发不适应 |
| **依赖** | Phase 1 的 OMS/Portfolio/Cache 边界 |

## Phase 3 — AI 编排工业化

| 项 | 内容 |
|---|---|
| **目标** | 研究角色完成契约、成本分层、checkpoint、Agent Evaluation、证据强制引用 |
| **原因** | AI 要从“能跑”到“可运营” |
| **收益** | 更低幻觉、可控成本、可恢复长作业 |
| **风险** | 过度流程化降低探索速度 |
| **依赖** | Data Quality；Signal 合同稳定 |

## Phase 4 — 平台化与生态

| 项 | 内容 |
|---|---|
| **目标** | 多账户/团队、统一 Scheduler、插件生态、跨进程执行可靠性、组合级风险（含 VaR 等） |
| **原因** | 从个人 Alpha 工作站到小机构 Quant OS |
| **收益** | 生态与护城河 |
| **风险** | 复杂度跃迁；若治理失败会滑向错误 Benchmark 形态 |
| **依赖** | Phase 1–3 完成；ADR 纪律 |

---

# 第九部分：明确不采用的设计

## 9.1 不直接采用自 NautilusTrader 的

| 设计 | 不采用原因 |
|---|---|
| **超低延迟单线程撮合内核作为产品中心** | 与 AI Native / 认知密集定位不符；复杂度与收益不匹配 |
| **让全部认知链路强制走高频 MessageBus 热路径** | 增加调试成本；LLM 流水线更适合显式状态契约 |
| **Rc/单线程共享可变状态模型** | 技术栈与团队模型不匹配；非目标瓶颈 |
| **以策略回调为唯一 alpha 表达** | SigForge 需要 Research + Signal + Agent 多表达 |
| **把外部 Python 策略生态降级为唯一扩展方式** | SigForge 要 Plugin Everything 跨数据/Agent/风控 |

**可借原则，不借形态：** 事件溯源订单、预交易风控、Portfolio/Cache 一等、research-live 同构、TradingState。

## 9.2 不直接采用自 TradingAgents 的

| 设计 | 不采用原因 |
|---|---|
| **以最终评级文本为系统终点** | 无法支撑 Research-to-Execution |
| **无硬风控、无 OMS 的“交易叙事”** | 机构级不可接受 |
| **默认分析师串行导致成本线性爆炸且无 OS 级治理** | Universe 扫描不可扩展 |
| **共享大字符串状态作为唯一合同** | 难校准、难回测、难权限控制 |
| **无执行权限模型的 Tool 自由** | 易滑向 Agent 失控 |
| **用 Reflector 日记替代 Ledger/评估体系** | 进化面需要可计量 alpha |

**可借原则，不借形态：** 角色组织、辩论轮次、上下文清理、quick/deep、checkpoint、显式数据厂商链。

## 9.3 明确拒绝的融合方式

| 拒绝 | 原因 |
|---|---|
| Nautilus 内核 + TradingAgents 外壳 | 两套主权冲突，维护成本爆炸 |
| Freqtrade 策略仓库 + LLM 直接写策略下单 | 失去 Policy Shell |
| “全都要”的超级单体 | God Object，必失败 |

---

# 第十部分：最终总结

## 如果未来 5 年持续演进，SigForge 应该成为什么系统？

> **AI Native、CLI First、事件可审计、插件可扩展、研究到执行同构、具备机构级门禁的 Crypto Quant Operating System。**

它不是更快的撮合所，也不是更会聊天的研究员，而是：

**把智能、信号、治理、执行、进化，运行在同一操作系统上的专业交易基础设施。**

## 服务什么用户？

| 用户 | 用法 |
|---|---|
| 专业个人量化交易者 | 研究→纸面→实盘的闭环工作站 |
| 小型交易团队 | 共享信号、门禁、审计与复盘 |
| 量化研究员 | 因子/ML/Agent 研究与可迁移执行合同 |
| 系统架构/风控负责人 | 权限、限额、熔断、对账与 ADR 治理 |

## 解决什么问题？

- 让 AI 的认知能力进入交易，但不失去控制  
- 让信号与叙事融合，但可评分、可回测、可归因  
- 让执行可替换，但不让外部工具夺走大脑  
- 让研究与实盘同构，降低上线意外  
- 让每次成交进入进化，而不是一次性冲动

## 核心竞争力是什么？

1. **TradeIntent 宪法**：认知与执行的硬边界  
2. **双脑 + 多 Agent 受控编排**：解释性与数值性并存  
3. **Policy Shell**：机构级 Risk / Portfolio / Approval / TradingState  
4. **Research-to-Execution 同构**：同一合同跨回测/纸面/实盘  
5. **进化面**：Outcome → Reflection → 受治理调权  
6. **CLI First + Plugin Everything**：可运营、可扩展、可自动化  
7. **身份清晰**：永远是 SigForge，不是任何 Benchmark 的 Plus 版

---

## 蓝图收束声明

本 Blueprint 定义的是 **目标架构与治理边界**。  
它继承 SigForge 已验证的护城河，吸收 Benchmark 的原则，拒绝身份漂移。

**SigForge 的北极星：**

```text
Evidence → Signal → Intent → Policy → Execution → Outcome → Evolution
                ↑_________________________________________|
                         (受治理反馈，永不绕过 Policy)
```

---

**文档结束。**  
交付物：`SigForge_Architecture_Blueprint.md`
