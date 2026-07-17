# SigForge Architecture Audit

> **审计身份**：Principal Quant Trading System Architect / Principal Software Architect / AI Native System Architect  
> **审计日期**：2026-07-17  
> **审计范围**：整个 SigForge 项目（以 `src/sigforge` 为主干，覆盖 `config/`、`docs/`、`tests/`、`freqtrade/` 集成面；不含 `_vendor/` 作为产品主体）  
> **版本基线**：SigForge `0.6.0`  
> **Architecture Benchmark**：NautilusTrader 架构原则（研究-实盘语义对等、事件驱动组件图、清晰引擎边界、命令/事件合同）——**仅作标杆，不比较实现**  
> **约束声明**：本文为只读 Architecture Audit；不讨论实现细节、不比较第三方源码、不提出重构方案、不修改任何代码或项目结构。

---

## 审计摘要

SigForge 是一个以 **L0–L7 门控交易意图流水线（Gated Trade Intent Pipeline）** 为核心的 **Crypto Alpha OS**，而非单一策略脚本或交易所执行器。系统把市场感知、时序预测、叙事研究、多 Agent 合议、执行风控、记忆与进化闭环编排为一条可审计、可回放、可扩展的认知—决策—执行链路。

以 NautilusTrader 所代表的成熟量化交易架构标杆来衡量：

| Benchmark 原则 | SigForge 对齐度（定性） |
|---|---|
| Research / Live 语义分离但合同统一 | 高：分析固定主网行情，执行模式可替换；`TradeIntent` 为统一合同 |
| 事件驱动组件解耦 | 中高：有规范 EventBus + Event Store，但是本地进程内审计总线 |
| 明确的 Data / Risk / Portfolio / Execution 引擎边界 | 中高：名义分层清晰；Risk/Portfolio/Backtest 存在多语义并存 |
| 策略逻辑与基础设施分离 | 中：策略语义分散在 L4 Agents、L2 因子/预测与外部 Freqtrade |
| 组合根清晰、依赖单向 | 中：组合根明确，但存在若干层向 `application` 的反向依赖 |

**一句话结论**：SigForge 的宏观架构叙事完整、边界哲学正确、AI Native 与 Plugin 意识强；其主要架构张力来自「编排面过宽 + 同名概念多实现 + 分层纯度被应用层吸引」。

---

# 第一部分：系统架构分析

## 1. SigForge 的整体架构是什么？

### 1.1 系统定位

SigForge 定位为 **Crypto Alpha Operating System**：

- **左脑**：L2 时序/结构/ML/TSFM 预测引擎  
- **右脑**：L3 叙事研究插件 + L3.5 情景推演  
- **合议中枢**：L4 多 Agent Council  
- **Policy Shell**：L5 硬风控 + OMS + 审批 + Dual-Engine 执行  
- **进化闭环**：L7 评估、反思、调权、重训、Alpha Gate  

外围是 CLI / HTTP API / Web UI / TUI / Workflow DAG / Factor Lab / Memory / Observability / Notifications / Audit / Config。

### 1.2 逻辑分层（主链路）

```text
L0 Universe
  → L1 MarketDataHub
  → L2 Forecast  ⊕  L2 Factor  ⊕  L2 Graph
  → L3 Research  ⊕  L3.5 Scenario
  → L4 Decision Council
  → （软门禁：AlphaGate / OpsGate / DataGate）
  → L5 Execution（Risk / OMS / Approval / Bridge / Fallback）
  → L7 Evolution（Ledger / Reflection / Optimizer / Retrain）

L6 Memory —— 横切能力（RAG / Embedding），非严格顺序层
```

### 1.3 物理包结构（主干）

| 包 | 角色 |
|---|---|
| `layer0_universe` … `layer7_evolution` | 领域分层流水线 |
| `application` | 用例编排与组合根（`SigForgeApp` / `AnalyzeService` / `TradeService` 等） |
| `cli` / `api` / `tui` / `ui` | 人机与服务入口 |
| `workflow` | YAML DAG 旁路编排实验通道 |
| `core` | 配置、事件总线、事件目录、可观测性、交易所工厂 |
| `contracts` | 跨层合同（Intent / Execution / Position） |
| `persistence` | SQLite 仓储、Event Store、Signal Store |
| `intelligence` | LLM、新闻智能、Tool Registry |
| `notifications` / `audit` | 出站通知与执行审计 |

### 1.4 控制面与数据面

| 面 | 组成 | 职责 |
|---|---|---|
| **控制面** | CLI、API、Workflow、Admin、Alerts | 触发用例、运维门禁、对照实验 |
| **认知面** | L1→L4 + Intelligence + Memory | 感知、预测、叙事、决策 |
| **执行面** | L5 + Freqtrade SignalBridge + Native Fallback | 风控、审批、下单、回写 |
| **进化面** | L7 + Forecast/Signal Store + Ledger | 结果归因、调权、重训 |
| **配置面** | `core/config` + `config/*.yaml` | 系统行为参数化 |

### 1.5 架构风格归类

SigForge 是以下风格的混合体：

1. **分层架构（Layered）**：L0–L7 名义主链  
2. **管道/流水线（Pipeline）**：Analyze / Decision / Execution 管线  
3. **事件驱动（Event-Driven，进程内）**：EventBus + EventStore  
4. **插件式扩展（Plugin / Registry）**：研究插件、预测模型、数据源、工作流节点、Agent Tools  
5. **端口—适配器（Ports & Adapters）**：Exchange / DataSource / ForecastModel / CognitionPlugin 等协议边界  
6. **双轨执行（Dual-Engine）**：Freqtrade 主执行 + Native 应急回退；Paper/Shadow/Testnet/Live 模式矩阵  
7. **AI Agent Orchestration**：中心化 Council Orchestrator（非分布式 Swarm）

---

## 2. 采用了什么设计模式？

| 模式 | 在系统中的体现 | 架构意义 |
|---|---|---|
| **Composition Root / Factory** | `application` 组装 `SigForgeApp` | 运行时组件图集中装配 |
| **Pipeline** | Decision Pipeline / Execution Pipeline | 阶段化处理、门控插入点明确 |
| **Mediator / Orchestrator** | L4 Decision Orchestrator | 多 Agent 协作中心化调度 |
| **Pub/Sub Event Bus** | `core/event_bus` + `EventType` 目录 | 跨组件解耦与审计轨迹 |
| **Repository / Store** | Persistence、ExecutionStore、MemoryStore、Ledger | 状态持久化边界 |
| **Strategy / Plugin Registry** | L3 plugins、L2 models、L1 sources、Workflow nodes、Tools | 扩展点标准化 |
| **Ports & Adapters** | ExchangeClient、DataSource、ForecastModel、EmbeddingClient | 基础设施可替换 |
| **Anti-Corruption Layer / Bridge** | SignalBridge ↔ Freqtrade | 外部执行生态隔离 |
| **Circuit Breaker / Guard** | Protector、Capital Guard、Ops/Data Gate | 故障与风险隔离 |
| **Dual Path / Fallback** | Freqtrade 主路径 + Native Fallback | 可用性与安全权衡 |
| **Contract Object** | `TradeIntent` / RiskContext / OrderResult / Position | 层间稳定合同 |
| **DAG Workflow** | Workflow YAML + 拓扑排序引擎 | 可配置编排实验 |
| **CQRS-lite（弱）** | Analyze/Report 与 Execution/Ledger 读写路径分离倾向 | 分析与执行解耦 |

---

## 3. 整体设计是否合理？

### 3.1 合理之处（高置信）

1. **「意图」与「执行」分离**：`TradeIntent` 把“想交易”和“能/已交易”切开，符合量化系统长期可审计、可回放、可多后端路由的要求。  
2. **分析行情与执行环境解耦**：分析始终主网；paper/testnet/live 只改执行面——这是正确的研究—生产边界。  
3. **硬风控落在执行层**：LLM/Agent/预测不能绕过 L5 RiskEngine，符合交易系统安全基线。  
4. **Freqtrade 作为执行适配器而非大脑**：外部执行生态不吞噬 alpha brain，边界清晰。  
5. **双脑认知结构**：L2 预测 ⊕ L3/L3.5 叙事/情景，再进入 L4 合议，产品叙事与架构叙事一致。  
6. **进化闭环存在**：Fill → Outcome → Reflection / Weights / Retrain，具备 Alpha OS 闭环形态。  
7. **多入口但有主用例**：`AnalyzeService` / `TradeService` 是主路径；Workflow 明确为旁路实验。

### 3.2 合理性张力（架构事实，非改造建议）

1. **编排面过宽**：`application` 同时承载组合根、多类回测、告警、运维辅助、门禁与用例。  
2. **分层序号与横切能力不完全同构**：L6 Memory 更像共享能力层，而非流水线第 6 步。  
3. **同名领域概念多语义并存**：Risk / Portfolio / Backtest / Leaderboard / Report / Registry 在多包中各有定义。  
4. **事件系统定位是审计而非交易热路径真相源**：跨进程执行真相在 SignalBridge，不在 EventBus。  
5. **Strategy 无一等公民包**：策略语义分散，与 Benchmark「Strategy 作为一等组件」存在形态差异。

### 3.3 总判

**整体设计合理，且对「AI + 量化决策 + 受控执行」这一目标是匹配的。**  
它不是低延迟撮合内核型架构（Benchmark 中那类），而是 **认知密集型 Alpha OS + Policy Shell**。在该目标域内，宏观设计成立；主要风险在于边界纯度与概念同名歧义带来的长期演化成本。

---

## 4. 是否符合关键架构原则？

评分说明：符合 / 部分符合 / 弱符合。判断基于系统结构与职责分配，不基于单文件实现。

### 4.1 SOLID

| 原则 | 判定 | 说明 |
|---|---|---|
| **S**ingle Responsibility | **部分符合** | 层职责叙事清晰，但组合根、CLI admin、API 面、多套回测使部分组件职责过宽 |
| **O**pen/Closed | **较符合** | 多处 Registry/Plugin/Protocol 支持扩展；Workflow 节点与 CognitionPlugin 尤明显 |
| **L**iskov Substitution | **较符合** | Exchange / Model / Plugin / Source 的协议替换是设计意图 |
| **I**nterface Segregation | **部分符合** | 合同对象较聚焦；但 `SigForgeApp` 暴露宽句柄面，消费者易依赖大接口 |
| **D**ependency Inversion | **部分符合** | 底层依赖协议；存在层向 `application` 的反向依赖，削弱倒置纯度 |

**总评：部分符合到较符合。**

### 4.2 KISS

**部分符合。**  
单条 analyze→intent→execute 主路径可理解；但系统同时拥有：满血分析、ask/brief 轻量路径、Workflow DAG、Factor Lab、多套回测、Dual-Engine、多 Agent/JSON seats、多数据源与多模型，整体认知负荷偏高。KISS 在「单意图主链」成立，在「产品全集」上偏复杂。

### 4.3 YAGNI

**弱到部分符合。**  
系统能力面广（TSFM、RL、GP 挖因子、情景引擎、JSON Agent、Workflow 双轨、多种 Alpha 分层），其中部分属于前瞻能力与实验通道。对 Alpha OS 愿景而言不完全是浪费，但对当前主路径必要集而言，能力表面积超过最小可用交易闭环。

### 4.4 Clean Architecture

**部分符合。**  
存在：

- 领域层（L0–L7）  
- 应用层（application）  
- 接口层（cli/api）  
- 基础设施（persistence/core/exchange/bridge）  
- 跨层合同（contracts）

但 Clean Architecture 要求的「依赖只指向内层」被以下现象削弱：若干 layer 依赖 `application`；L1/L2 间存在回穿；编排层读取下层内部状态面。**外形接近 Clean，纯度中等。**

### 4.5 Event Driven

**部分符合到较符合。**  
具备规范事件类型目录、进程内总线、按 trace 的事件存储与回放、以及 TRADE_INTENT→执行、OUTCOME→进化的订阅链。  
相对 Benchmark 的「全组件以 MessageBus 为中枢、命令/事件热路径统一」而言，SigForge 的总线更偏 **审计与编排旁路**，交易跨进程真相在 Bridge Store。故为 **审计型事件驱动**，而非 **引擎内核型事件驱动**。

### 4.6 DDD

**部分符合。**  
有明确限界上下文倾向：Universe、Market Data、Forecast、Research、Decision、Execution、Evolution。  
有聚合式合同：`TradeIntent`、`MarketSnapshot`、`Forecast`、`Research`。  
但统一语言存在多义（Risk/Portfolio/Alpha/Signal），Bounded Context 边界在文档叙事上清晰、在包映射上偶发重叠。**战术 DDD 弱，战略 DDD 中等。**

### 4.7 Composition over Inheritance

**较符合。**  
系统以组合根装配引擎、以 Registry 组合插件/模型/节点为主；继承树不是主导扩展方式。

### 4.8 Low Coupling

**部分符合。**  
合同对象与协议降低了部分耦合；EventBus 降低了部分同步耦合。  
但 `application` 成为引力中心、多入口编排并存、层间反向依赖，使整体耦合高于名义分层所暗示的水平。

### 4.9 High Cohesion

**层内较符合，跨层概念中等。**  
单层（如 L5 Execution、L1 Hub）内聚较高；跨系统同名概念（Risk/Portfolio/Backtest）内聚被分散实现稀释。

---

## 5. 项目最大的优点是什么？

**最大优点：把「AI 认知决策」与「受控交易执行」用清晰的门控合同串联成可运营的 Alpha OS，而不是把 LLM 直接接到下单按钮上。**

展开为可验证的架构优点：

1. **意图合同中心化**：`TradeIntent` 成为决策与执行的防腐边界。  
2. **多层门禁哲学正确**：语义风险（L4）→ 期望边/运维/数据软门禁 → L5 硬风控 → HITL 审批。  
3. **执行后端可替换且有降级策略**：Paper / Native / Freqtrade / Fallback 矩阵完整。  
4. **研究到进化的闭环形态完整**：预测/信号/纸面/实盘 Alpha 分层与 fill 回灌存在。  
5. **扩展点意识强**：数据源、预测模型、研究插件、工作流节点、Agent 工具均有注册机制。  
6. **产品入口与架构叙事一致**：CLI 主命令直接映射 analyze / trade / forecast / paper / admin。

---

## 6. 项目最大的缺点是什么？

**最大缺点：架构叙事是「严格分层流水线」，运行现实是「application 引力核 + 多编排通道 + 同名概念多实现」，导致长期心智模型与真实依赖图不完全同构。**

具体表现：

1. 组合根与用例层过重，成为事实上的共享内核。  
2. Strategy / Portfolio / Scheduler / Cache 等交易系统常见一等概念缺少统一落位。  
3. Analyze 主路径与 Workflow 旁路并存，存在语义漂移风险（系统已有 compare，说明该风险已被意识到）。  
4. EventBus 与 SignalBridge 双真相面：理解成本高，新人易误判「事件即成交」。

---

## 7. 目前最大的技术债是什么？

**最大技术债：分层纯度债务 + 概念同名歧义债务（Risk / Portfolio / Backtest / Registry / Report）叠加在过宽的应用编排面上。**

其特征不是「缺功能」，而是：

1. **依赖方向债务**：领域层偶发依赖应用层。  
2. **语义分叉债务**：同一业务词汇在不同层代表不同决策对象。  
3. **编排分叉债务**：CLI / API / AnalyzeService / Workflow 多通道表达相近用例。  
4. **能力表面积债务**：实验能力与生产主路径并存，边界靠约定与文档维持。

这类债务的危害是演进速度下降与误用风险上升，而非短期功能缺失。

---

## 8. 未来最大的扩展瓶颈是什么？

按扩展维度：

| 扩展方向 | 主要瓶颈 |
|---|---|
| **多标的 / 组合级交易** | 当前偏单 symbol / 单 intent；组合净敞口、相关性、组合级 Portfolio 引擎尚未成为一等公民 |
| **多进程 / 分布式运行** | EventBus 为进程内审计总线；跨进程可靠队列、背压、ack/DLQ 不在当前事件面 |
| **高频 / 低延迟执行** | 架构目标是认知密集 Alpha OS，不是超低延迟撮合内核；热路径不在总线 typed fan-out |
| **多 venue 统一执行** | Exchange 适配存在，但执行真相与运营工具链深度绑定 Freqtrade Bridge 路径 |
| **策略资产规模化** | Strategy 无一等模块；策略生命周期（研究—参数—版本—上线—退役）缺少统一载体 |
| **编排一致性** | Analyze 与 Workflow 双轨长期并存时，合同漂移是扩展税 |
| **配置与运维复杂度** | 配置面大、模式矩阵多，扩展新模式会放大运维门禁与心智成本 |

**最大单一瓶颈：从「单标的意图系统」走向「组合级、多策略、多进程生产交易平台」时，缺少与 Benchmark 同级的统一 Portfolio / Cache / Strategy 运行时组件图。**

---

# 第二部分：模块分析

说明：下列模块按审计要求列出。若物理包名不同，给出映射关系。每个模块按 8 个维度评估。

图例：● 强 / ◐ 中 / ○ 弱

---

## CLI

**映射**：`cli/`（`main`、`sf`、analysis/trade/forecast/factor/workflow/paper/admin/universe/…）

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 人机操作中枢；命令分组对应产品用例 |
| 2 边界清晰 | ◐ | 与 application 紧密；admin 面很宽 |
| 3 职责重复 | ◐ | 与 API/Workflow 在 analyze/trade 语义上有重叠入口 |
| 4 循环依赖 | ○ | 少量与 application 互涉风险，主方向仍是 cli→application |
| 5 God Object | ● | `admin` 等大命令面呈现运维上帝入口倾向 |
| 6 过度抽象 | ○ | 抽象不多，偏命令编排 |
| 7 易扩展 | ● | 子命令可继续增加 |
| 8 易测试 | ◐ | 可通过服务层测，但 CLI 面本身偏集成 |

---

## Core

**映射**：`core/`（config、event_bus、events、observability、exchange factory）

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 基础设施与横切基础能力 |
| 2 边界清晰 | ● | 被广泛依赖，自身较少依赖上层 |
| 3 职责重复 | ◐ | 配置中心与 YAML 文件、可观测性与告警通道需区分 |
| 4 循环依赖 | ○ | 基本作为底层 |
| 5 God Object | ◐ | settings 配置面很大 |
| 6 过度抽象 | ○ | 事件与配置抽象适度 |
| 7 易扩展 | ● | 新事件类型/配置段可增长 |
| 8 易测试 | ● | 总线与配置相对可单测 |

---

## Strategy

**映射**：无一等 `strategy` 包；语义分散在 L4 Agents、L2 Factor/Forecast、外部 Freqtrade 策略、JSON Agent seats

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ○ | 缺少统一 Strategy 限界上下文 |
| 2 边界清晰 | ○ | 决策/因子/外部策略边界模糊 |
| 3 职责重复 | ● | 多处都在表达“交易逻辑” |
| 4 循环依赖 | ◐ | 因分散而间接耦合增多 |
| 5 God Object | ○ | 无单一上帝策略对象，但是分散上帝 |
| 6 过度抽象 | ○ | 问题是抽象不足而非过度 |
| 7 易扩展 | ◐ | 可加 Agent/因子，但生命周期管理弱 |
| 8 易测试 | ◐ | 局部可测，策略资产难统一测 |

---

## Research

**映射**：`layer3_research`（+ 情景 `layer3_scenario` 作为叙事姊妹能力）

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 叙事/事件含义；插件产出 Research |
| 2 边界清晰 | ● | 不执行交易；供 L4 消费 |
| 3 职责重复 | ◐ | 与 intelligence 新闻、L4 分析师叙事有重叠可能 |
| 4 循环依赖 | ◐ | 与 Memory/部分上层有触达 |
| 5 God Object | ○ | Engine + Plugin 结构健康 |
| 6 过度抽象 | ○ | CognitionPlugin 协议适度 |
| 7 易扩展 | ● | 插件注册是强扩展点 |
| 8 易测试 | ● | 插件可替换假数据测试 |

---

## Data

**映射**：`layer1_data`（+ `layer0_universe` 作为标的选择前置）

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | Hub 统一市场真相入口 |
| 2 边界清晰 | ◐ | 理想上上层不直连 source；存在少量回穿 |
| 3 职责重复 | ◐ | Source 与 Provider 两套端口抽象 |
| 4 循环依赖 | ◐ | 与 forecast 特征工具存在回穿迹象 |
| 5 God Object | ● | MarketDataHub / sources registry 中心性强 |
| 6 过度抽象 | ◐ | 双协议（Source/Provider）略叠 |
| 7 易扩展 | ● | 新 DataKind/Source 可挂载 |
| 8 易测试 | ◐ | 多源集成测试成本高，单元可测 |

---

## Risk

**映射**：  
- 语义风险：`layer4_decision` Risk Agent  
- 硬风控：`layer5_execution/risk/*`  
- 运维/期望边门禁：L7 AlphaGate / OpsGate + Application DataGate  

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ◐ | 三层门禁哲学正确，但“Risk”一词多义 |
| 2 边界清晰 | ◐ | 硬风控边界清楚；软门禁分散 |
| 3 职责重复 | ● | 最典型的概念重复区之一 |
| 4 循环依赖 | ○ | 主要单向消费 Intent |
| 5 God Object | ○ | RiskEngine 聚焦硬规则 |
| 6 过度抽象 | ○ | 不多 |
| 7 易扩展 | ● | 限额/熔断可增 |
| 8 易测试 | ● | 规则引擎天然可测 |

---

## Portfolio

**映射**：  
- L4 Portfolio Manager Agent（意图级仓位决策）  
- L2 Factor `portfolio_backtest`（因子组合研究）  
- L7 `alpha/portfolio`（Alpha 组合归因视角）  
- L5 Position/Repository（执行后持仓）

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ○→◐ | 多语义并存，缺统一 Portfolio Engine |
| 2 边界清晰 | ○ | 研究组合 / 决策仓位 / 实盘持仓未统一 |
| 3 职责重复 | ● | 同名多实现 |
| 4 循环依赖 | ○ | 分散导致间接耦合 |
| 5 God Object | ○ | 无单一上帝，缺中枢 |
| 6 过度抽象 | ○ | 抽象不足 |
| 7 易扩展 | ○ | 组合级扩展受限 |
| 8 易测试 | ◐ | 各片段可测，系统级难 |

---

## OMS

**映射**：`layer5_execution` OMS + Repository/ExecutionStore

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 订单生命周期与仓位落库 |
| 2 边界清晰 | ● | 位于 L5，不参与认知决策 |
| 3 职责重复 | ◐ | 与 Bridge 队列状态机需区分「入队成功 vs 成交成功」 |
| 4 循环依赖 | ○ | 基本向下依赖 contracts/persistence |
| 5 God Object | ○ | 相对聚焦 |
| 6 过度抽象 | ○ | 适度 |
| 7 易扩展 | ◐ | 多后端路由已存在，组合级/多账户仍受限 |
| 8 易测试 | ● | FakeExchange / paper 路径利于测试 |

---

## Execution

**映射**：`layer5_execution`（Pipeline、Protector、Approval、Bridge、Fallback、Exchange）

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 唯一可交易层；Policy Shell |
| 2 边界清晰 | ● | 与 L4 通过 Intent 解耦 |
| 3 职责重复 | ◐ | Native 与 Freqtrade 双路径是设计，不是无意义重复 |
| 4 循环依赖 | ◐ | 存在对 application 辅助能力的触达 |
| 5 God Object | ● | ExecutionPipeline 编排面宽 |
| 6 过度抽象 | ○ | Dual-Engine 复杂度来自需求 |
| 7 易扩展 | ● | 新后端/模式可挂 |
| 8 易测试 | ● | paper/fake/shadow 提高可测性 |

---

## AI

**映射**：`intelligence/` + L3 LLM 插件 + L4 agents/json_agents + L2 news_llm + AskService

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ◐ | 智能能力分散但有层次：工具层 / 研究层 / 决策层 |
| 2 边界清晰 | ● | 明确 LLM 不可绕过 L5；Ask 不升格交易 |
| 3 职责重复 | ◐ | 新闻/叙事能力多入口 |
| 4 循环依赖 | ○ | 主要为被上层调用 |
| 5 God Object | ○ | Orchestrator 是决策中枢但非全部 AI |
| 6 过度抽象 | ◐ | JSON Agent + Tool + Plugin 多层，复杂度上升 |
| 7 易扩展 | ● | seats/tools/plugins 可扩展 |
| 8 易测试 | ◐ | 需 mock LLM；结构化席位相对更好测 |

---

## Plugin

**映射**：多注册表系统  
- L3 CognitionPlugin  
- L2 ForecastModel Registry  
- L1 DataSource Registry  
- Workflow NodeRegistry  
- Intelligence ToolRegistry  

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 各注册表目标清楚 |
| 2 边界清晰 | ◐ | 「Plugin」概念跨平面，需分类理解 |
| 3 职责重复 | ● | 多套 Registry 模式重复，无统一插件内核 |
| 4 循环依赖 | ○ | 注册通常在组装期 |
| 5 God Object | ○ | 分散注册，非单一上帝 |
| 6 过度抽象 | ◐ | 模式重复可被视为轻度过度/缺失统一 |
| 7 易扩展 | ● | 扩展友好是优点 |
| 8 易测试 | ● | 可替换实现利于测试 |

---

## Cache

**映射**：无一等 Cache 包；存在于 L1 Hub 缓存、Universe 缓存、各源磁盘缓存、模型内存缓存等

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ◐ | 各点缓存目标明确，缺统一 Cache 服务 |
| 2 边界清晰 | ○ | 缓存策略分散 |
| 3 职责重复 | ● | 多套缓存实现 |
| 4 循环依赖 | ○ | 局部 |
| 5 God Object | ○ | 无 |
| 6 过度抽象 | ○ | 抽象不足 |
| 7 易扩展 | ○ | 新缓存易再增一套 |
| 8 易测试 | ◐ | 局部可测 |

---

## Config

**映射**：`core/config` + `config/sigforge.yaml` 及卫星配置（risk、regime、agents、workflows、integrations）

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 系统行为参数化 |
| 2 边界清晰 | ◐ | 配置文件多，中心与卫星并存 |
| 3 职责重复 | ◐ | 示例/云/风险/权重多文件 |
| 4 循环依赖 | ○ | 底层 |
| 5 God Object | ● | 主配置面很大 |
| 6 过度抽象 | ○ | 以数据驱动为主 |
| 7 易扩展 | ● | 加段即可 |
| 8 易测试 | ● | 配置加载可测 |

---

## Scheduler

**映射**：无一等通用调度框架；存在 `layer7_evolution/retrain_scheduler`、alerts watch 轮询、ops cron 文档面

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ◐ | 再训练/告警调度各自明确 |
| 2 边界清晰 | ○ | 非统一 Scheduler 模块 |
| 3 职责重复 | ◐ | 多处“定时触发”语义 |
| 4 循环依赖 | ◐ | retrain 触达 application |
| 5 God Object | ○ | 无 |
| 6 过度抽象 | ○ | 抽象不足 |
| 7 易扩展 | ○ | 新调度任务易散落 |
| 8 易测试 | ◐ | tick/once 模式可测 |

---

## Monitoring

**映射**：`core/observability`（metrics/trace/analysis_trace）、`application/layer_health`、L7 quality monitor、admin doctor、Freqtrade health

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 健康、指标、追踪、模型健康 |
| 2 边界清晰 | ◐ | 观测与运维门禁/告警相邻 |
| 3 职责重复 | ◐ | doctor / health / quality / ops-gate 多面 |
| 4 循环依赖 | ○ | 多为读取 |
| 5 God Object | ○ | 分散能力 |
| 6 过度抽象 | ○ | 适度 |
| 7 易扩展 | ● | 新探针可加 |
| 8 易测试 | ◐ | 依赖环境的探针偏集成 |

---

## Report

**映射**：`layer4_decision/reports`（决策/分析报告）+ `layer7_evolution/alpha/report`（Alpha 报告）+ admin alpha-report / paper 报告面

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ◐ | 决策报告与 Alpha 报告目标不同 |
| 2 边界清晰 | ◐ | 需按域区分 |
| 3 职责重复 | ● | Report 多出口 |
| 4 循环依赖 | ○ | 通常只读聚合 |
| 5 God Object | ○ | 无 |
| 6 过度抽象 | ○ | 不多 |
| 7 易扩展 | ● | 新报告视图可加 |
| 8 易测试 | ● | 聚合逻辑可测 |

---

## Backtest

**映射**：`application` 多类 backtest 服务 + L2 forecast walkforward + L2 factor portfolio_backtest + Freqtrade backtest 包装 + replay/pnl/execution backtest

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ○→◐ | 每套回测有局部目标，缺统一 Backtest Engine 叙事 |
| 2 边界清晰 | ○ | 研究回测 / 执行回测 / 预测评估并存 |
| 3 职责重复 | ● | 最显著重复区之一 |
| 4 循环依赖 | ◐ | 与 application/forecast 交织 |
| 5 God Object | ○ | 多入口而非单上帝 |
| 6 过度抽象 | ○ | 抽象不足导致分叉 |
| 7 易扩展 | ◐ | 易再加一种回测 |
| 8 易测试 | ◐ | 单类可测，全谱难对齐 |

---

## Live Trading

**映射**：L5 live/testnet + TradeService + Freqtrade worker/bridge + Approval + Protector + OpsGate + fill-ingest + native fallback

| 维度 | 判定 | 分析 |
|---|---|---|
| 1 职责明确 | ● | 实盘路径与研究路径分离意图清楚 |
| 2 边界清晰 | ● | 软硬门禁 + HITL 权威在 Approval |
| 3 职责重复 | ◐ | Dual-Engine 是有意冗余以换可用性 |
| 4 循环依赖 | ◐ | Bridge/运维辅助与 application 有交织 |
| 5 God Object | ◐ | Pipeline + Admin 运维面偏重 |
| 6 过度抽象 | ○ | 复杂度来自生产约束 |
| 7 易扩展 | ◐ | 新 venue/模式成本不低 |
| 8 易测试 | ◐ | paper/testnet 可部分测；真 live 依赖环境 |

---

## 附加主干模块（审计覆盖完整性）

虽不在用户清单标题中，但属于系统主体，补记结论：

| 模块 | 结论摘要 |
|---|---|
| **Application** | 组合根 + 用例中枢；职责过宽是架构张力源 |
| **Workflow** | 旁路 DAG；边界声明清楚；与主路径并存 |
| **API / UI / TUI** | 入口与只读看板；API 面有单体化倾向 |
| **Contracts** | 高价值薄层；Intent/Position/Execution 合同是架构锚点 |
| **Persistence** | 本地 SQLite 真相面之一；与 Bridge DB 并列 |
| **L2 Factor / Graph** | 横截面与图特征旁路；与主链并行 |
| **L6 Memory** | 横切 RAG；序号层命名易误导 |
| **L7 Evolution** | 闭环完整；与 application 有回调耦合 |
| **Notifications / Audit** | 出站与审计通道清晰 |

---

# 第三部分：数据流分析

## 1. Data Flow

```text
外部市场/另类数据源
  → DataSource / Producer（按 DataKind）
  → MarketDataHub（缓存、合并、降级、质量元数据、可选 topic 扇出）
  → MarketSnapshot
  → 消费者：
       L2 Forecast / L2 Factor / L2 Graph
       L3 Research / L3.5 Scenario
       L4 Council
       Watch/Alerts / API / Factor Lab
```

**关键交接物**：`DataQuery` / `MarketSnapshot` / DataKind（ohlcv、funding、OI、news、social、macro、onchain、derivatives、defi、orderbook…）  
**架构原则**：分析面使用主网市场真相；执行模式不污染 L1 市场描述。

---

## 2. Event Flow

```text
MARKET_DATA / DATA_TOPIC
FORECAST
RESEARCH
ANALYST_REPORT → DEBATE → DEBATE_CONCLUSION
RISK_ASSESSMENT → PORTFOLIO_DECISION
TRADE_INTENT  → ExecutionIntentHandler →（可选）ORDER / OUTCOME
OUTCOME       → EvolutionService → REFLECTION / ALERT
```

**组件**：InProcess EventBus + SQLite EventStore + Analysis Trace（并行冷热审计）  
**性质**：本地异步发布订阅，强调审计与回放，不是跨进程交易队列。

---

## 3. Trading Flow

完整生命周期：

1. 标的解析（single / watchlist / universe / factor scan）  
2. L1 生成 Snapshot  
3. L2/L3/L3.5 生成认知证据  
4. L4 合议 → TradeDecision → TradeIntent  
5. 软门禁（Alpha / Ops / Data）  
6. 发布 TRADE_INTENT  
7. L5 Protector → RiskEngine → Approval/自动路由  
8. Paper/Native OMS 或 SignalBridge→Freqtrade  
9. Fill 回写 → Repository / fill_events → FillIngest → OUTCOME → L7  

**关键语义**：Freqtrade 路径的“成功”常表示意图入队成功，不等于成交完成。

---

## 4. Signal Flow

```text
L1 Snapshot
   ├─ L2 Forecast ──────────────┐
   ├─ L3 Research Plugins ──────┼─→ L4 Council → TradeIntent / Hold
   └─ L3.5 Scenario ────────────┘
                 │
                 ▼
     SignalStore / ForecastStore → L7 评估（hit/IC/decay/alpha layers）
```

L4 内部信号阶梯：分析师报告 → 辩论 → 风险评估 → 组合决策 → 监督者意图。

---

## 5. Execution Flow

```text
TradeIntent
  → Protector
  → RiskEngine（硬门禁）
  → ApprovalManager 或自动路由
  → backend:
       paper/native → OMS → ExchangeClient
       freqtrade    → SignalBridge 队列
       fallback     → NativeFallbackController（默认可偏向 close-only）
  → Repository / Audit / Ledger
```

模式矩阵：paper / research / testnet / live；Dual-Engine 以 Freqtrade 为主、Native 为应急。

---

## 6. Portfolio Flow

```text
意图级 size_pct_equity（L4 PM）
  → L5 按权益换算下单量
  → OMS/Bridge Fill
  → Position 构建与 Repository
  → RiskContext（equity、open positions、daily PnL）反馈下次风控
  → Ledger / paper pnl / API positions 与 alpha 报告
```

研究侧另有因子组合回测流，与实盘持仓流分离。

---

## 7. AI Flow

```text
intelligence（LLM / News / Tools）
    ↓
L3 Cognition Plugins（规则/LLM/情绪/hybrid/news_digest）
    ↓
L4 Agents + JSON seats + Dual Brain + Debate
    ↓
TradeIntent（唯一可进入执行面的 AI 产出合同）
```

约束：中心化 Orchestrator；禁止 LLM 绕过硬风控；Ask 为只读轻量路径。

---

## 8. Plugin Flow

| 插件平面 | 装配 | 运行 |
|---|---|---|
| L3 Cognition | 配置 `research.plugins` → Registry → ResearchEngine.register | `analyze(...) → PartialResearch` |
| L2 Forecast Models | Forecast Registry | ensemble → Forecast |
| L1 Data Sources | Hub.register | fetch_kind / snapshot |
| Workflow Nodes | NodeRegistry | YAML type → handler(ctx) |
| Agent Tools | ToolRegistry | JSON seats / CLI tools |

**要点**：同叫 Plugin，分属数据/研究/编排/工具四个平面，扩展时需按平面理解。

---

# 第四部分：架构评分（10 分制）

> 评分口径：以「Crypto Alpha OS + 受控执行」目标域为准，并以 NautilusTrader 类生产交易内核作为能力天花板参考（非实现对比）。  
> 6 = 可用且方向正确；8 = 同域优秀；9–10 = 标杆级完备。

| 维度 | 分数 | 简要依据 |
|---|---:|---|
| **Scalability** | **6.0** | 单进程编排与本地存储友好；组合级/多进程扩展受限 |
| **Extensibility** | **8.0** | 多 Registry/协议/双引擎/YAML DAG，扩展点丰富 |
| **Maintainability** | **6.5** | 层叙事好；同名概念与编排分叉提高维护税 |
| **Performance** | **6.0** | 匹配中低频认知决策；非超低延迟内核定位 |
| **Readability** | **7.0** | 包名与主链路可读性强；双轨与多语义处需经验 |
| **Reliability** | **7.0** | 门禁、审批、fallback、ops-gate 提升可靠性；跨进程成交语义需严谨理解 |
| **Testability** | **7.5** | Fake/paper/协议替换友好；全链路与外部依赖仍重 |
| **Architecture Design** | **7.5** | 宏观设计匹配目标；纯度与一等组件完备性中等 |
| **API Design** | **6.5** | 合同对象好；HTTP 面偏单体，能力广 |
| **Plugin Design** | **7.5** | 各平面插件清晰；缺统一插件内核 |
| **AI Native Design** | **8.5** | AI 能力深度嵌入且有硬边界，属突出优势 |
| **CLI Design** | **8.0** | 主命令映射产品心智清晰，运维面完整 |
| **Event Driven Design** | **6.5** | 审计事件体系完整；非引擎热路径总线 |
| **Long-term Evolution** | **6.5** | 闭环与扩展点支持演进；技术债形态会 levying 扩展税 |

### 综合指数（算术均分）

**7.14 / 10**

### 分数雷达解读

- **最高分**：**AI Native Design（8.5）** —— 双脑 + Council + 工具/插件 + 硬风控边界。  
- **次高分**：Extensibility / CLI Design —— 产品与扩展友好。  
- **相对短板**：Scalability、Performance（目标域选择导致）、以及长期演进税（概念分叉与编排分叉）。

---

# 第五部分：审计边界与注意事项（遵从）

本文已遵守：

1. **未修改任何代码**  
2. **未修改项目结构**  
3. **未提供代码实现**  
4. **未与 NautilusTrader 比较代码**（仅作 Architecture Benchmark）  
5. **未与 TradingAgents 比较代码**  
6. **未提出重构建议**  
7. **未讨论代码实现细节作为审计主体**  
8. **覆盖用户要求的全部模块**（并补记 Application/Workflow/Contracts 等主干）

---

# 附录 A：与 Architecture Benchmark 的原则对齐表（非实现对比）

| Benchmark 原则 | SigForge 现状（架构层） |
|---|---|
| Research-to-live 语义对等 | 通过统一 Intent 合同 + 可替换执行后端接近；回测族多语义，完全对等未达标杆级 |
| 单一组件图（Data/Exec/Risk/Portfolio/Cache） | Data/Exec/Risk 明显；Portfolio/Cache/Strategy 未同等一等公民化 |
| 事件总线作为系统中枢 | 有总线，但定位偏审计；执行跨进程真相在 Bridge |
| 清晰依赖方向 | 名义清晰，存在 application 引力与反向依赖 |
| 策略与基础设施分离 | 部分分离；策略载体分散 |

---

# 附录 B：系统上下文图（逻辑）

```text
                    ┌──────── CLI / API / TUI / UI ────────┐
                    │              控制面入口               │
                    └─────────────────┬────────────────────┘
                                      │
                    ┌─────────────────▼────────────────────┐
                    │     Application（组合根 / 用例）       │
                    │  AnalyzeService · TradeService · …   │
                    └─────────────────┬────────────────────┘
                                      │
     ┌──────────────┬─────────────────┼─────────────────┬──────────────┐
     ▼              ▼                 ▼                 ▼              ▼
  L0 Universe    L1 Data Hub     L2 Forecast/Factor   L3/L3.5      L4 Council
                                                      Research
     │              │                 │                 │              │
     └──────────────┴─────────────────┴─────────────────┴──────┬───────┘
                                                               │ TradeIntent
                                                    ┌──────────▼──────────┐
                                                    │   L5 Execution      │
                                                    │ Risk·OMS·Bridge·FB  │
                                                    └──────────┬──────────┘
                                                               │ Outcome
                                                    ┌──────────▼──────────┐
                                                    │   L7 Evolution      │
                                                    └──────────┬──────────┘
                                                               │
                         L6 Memory（横切） ←─────────── RAG / Reflection
                         Core EventBus / Config / Observability
                         Persistence / Contracts / Intelligence
```

---

# 附录 C：模块完备性核对清单

| 要求模块 | 是否覆盖 | 物理落位 |
|---|---|---|
| CLI | 是 | `cli/` |
| Core | 是 | `core/` |
| Strategy | 是（弱一等公民） | 分散映射 |
| Research | 是 | `layer3_research` |
| Data | 是 | `layer1_data` (+ L0) |
| Risk | 是 | L4/L5/L7 多语义 |
| Portfolio | 是 | L4/L2/L7/L5 多语义 |
| OMS | 是 | `layer5_execution` OMS |
| Execution | 是 | `layer5_execution` |
| AI | 是 | `intelligence` + L3/L4 |
| Plugin | 是 | 多 Registry |
| Cache | 是（无一等包） | 分散缓存 |
| Config | 是 | `core/config` + `config/` |
| Scheduler | 是（弱一等公民） | retrain/watch/ops |
| Monitoring | 是 | observability + doctor/health |
| Report | 是 | L4 reports + L7 alpha report |
| Backtest | 是 | 多套回测面 |
| Live Trading | 是 | L5 + FT Bridge + TradeService |

---

**审计结束。**  
交付物：`SigForge_Architecture_Audit.md`
