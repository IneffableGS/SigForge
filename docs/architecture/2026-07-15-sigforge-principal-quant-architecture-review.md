# SigForge Principal Quant Architecture Review

日期：2026-07-15

角色视角：Principal Quant Trading Architect

审阅范围：`src/sigforge`、`config`、`docs`、`freqtrade`、`tests`、CLI/API/Workflow/Execution Bridge 等项目主干。本文为架构审阅文档，不包含代码修改建议的实现细节。

## 1. 系统总体架构

SigForge 是一个分层 Crypto Alpha OS，而不是单一策略脚本或 Freqtrade 策略。整体目标是把市场感知、预测、叙事研究、多 Agent 决策、执行风控和事后进化闭环串成一个可审计、可回放、可扩展的交易系统。

主链路可以概括为：

```text
L0 Universe
  -> L1 MarketDataHub
  -> L2 Forecast
  -> L3 Research
  -> L3.5 Scenario
  -> L4 Council
  -> L5 Execution
  -> L7 Evolution
```

外围能力包括 CLI、HTTP API、Web UI、TUI、Workflow DAG、Freqtrade SignalBridge、Factor Lab、Memory/RAG、Observability、Notifications、Audit、配置中心和持久化存储。

系统组合根集中在 `application.factory.SigForgeApp` 和 `AnalyzeService`。`SigForgeApp` 组装 bus、hub、forecast engine、research engine、decision orchestrator、execution pipeline、memory、event store、repository、signal store、forecast store、evaluation ledger 和 alpha gate。`AnalyzeService` 则是主用例编排器，串联 L1 到 L4，并在具备执行 handler 时把 `TradeIntent` 交给 L5。

架构意图非常清楚：分析与执行解耦，主网行情用于分析，paper/testnet/live 只改变执行路径。

## 2. 模块划分

### L0 Universe

目录：`layer0_universe`

职责是交易标的池管理，支持 single、watchlist、universe 三种模式。它通过交易所市场列表、quote、market type、成交量和过滤规则生成可交易 symbols，并为 Factor Scan、Watch、Analyze 提供入口。

### L1 Data

目录：`layer1_data`

核心是 `MarketDataHub`。它统一封装 OHLCV、funding、open interest、social、news、onchain、derivatives、defi、macro、orderbook、orderflow 等数据源。Hub 内部处理 cache、in-flight coalescing、fallback source、topic publish 和 snapshot quality metadata。

上层不应该直接访问底层 source，而应通过 `MarketDataHub.get_snapshot` 或 `fetch_kind`。

### L2 Forecast

目录：`layer2_forecast`

核心是 `ForecastEngine`。它注册多种模型，输出 `RawForecast`，再 ensemble 成 `Forecast`。支持 heuristic、structural、ml-direction、macro/event model、Kronos、TimesFM、Chronos、multi-horizon term structure、regime router 和 model health。

L2 回答的问题是：价格、方向概率、波动和风险大概率怎么走。

### L2 Factor Lab

目录：`layer2_factor`

这是横截面 alpha 层，负责 technical、derivatives、onchain、news、graph、volume ping 等因子的计算、存储、rank、IC、leaderboard 和 portfolio backtest。它也承担 universe scan 和 Freqtrade whitelist 同步。

### L3 Research

目录：`layer3_research`

核心是 `ResearchEngine` 和 cognition plugins。插件包括 rule based、LLM、news digest、crypto sentiment、hybrid stack。L3 消费 snapshot、news、RAG context，输出 `Research`，包括 sentiment score、key events、event impact、summary 等。

L3 回答的问题是：市场叙事和事件含义是什么。

### L3.5 Scenario

目录：`layer3_scenario`

这是轻量 MiroFish-lite 思路的情景推演层。它用新闻、宏观和市场状态生成 `ScenarioForecast`，与 L2 形成“左脑时间序列预测 + 右脑叙事情景推演”的双脑结构。

### L4 Decision

目录：`layer4_decision`

核心是 `DecisionOrchestrator`。流程为 analyst reports、JSON seats、regime detection、dual brain、debate、risk assessment、memory recall、PM decision、supervisor validation、TradeIntent conversion。

L4 回答的问题是：综合所有证据后，是否行动、方向是什么、仓位多大、理由是什么。

### L5 Execution

目录：`layer5_execution`

核心是 `ExecutionPipeline`、`RiskEngine`、`OrderManagementSystem`、`Protector`、`ApprovalManager`、`SignalBridge`、exchange adapters 和 fallback controller。

L5 是唯一真正可以执行交易的层。它承担硬风控、审批、订单路由、持仓落库、保护单维护、Freqtrade bridge、native fallback、paper fill mirror 和 execution audit。

### L6 Memory

目录：`layer6_memory`

提供 InMemory/Chroma memory store、embedding client、RAG retrieval。L3 写 research memory，L4 写 experience/short memory，L7 写 outcome/reflection memory。

### L7 Evolution

目录：`layer7_evolution`

负责评估与进化闭环，包括 EvaluationLedger、forecast outcome、signal outcome、fill ingest、alpha report、ops gate、execution gap、weight optimizer、quality monitor、retrain scheduler、RL/offline sizing 实验等。

L7 回答的问题是：过去哪里做对了，哪里错了，应该如何调权、降权或重训。

### Application / API / CLI / Workflow

`application` 是用例编排层，`api` 和 `cli` 是入口层，`workflow` 是 YAML DAG 旁路执行框架。Workflow 当前是 analyze 主链的镜像/实验路径，不替代 `AnalyzeService`。

## 3. 职责边界

当前最重要的边界是：

```text
L1 只描述市场
L2 只给预测
L3/L3.5 只给叙事和情景
L4 只生成决策和 TradeIntent
L5 才能执行
L7 只做评估、学习和调权
```

这个边界总体是健康的。

`TradeIntent` 是关键合同对象。它把“想交易”与“能交易/已交易”分开，使 L4 决策可以审计、回放、转 paper、转 native、转 Freqtrade。

`RiskEngine` 位于 L5，是硬风控门禁。这个位置正确，因为任何 LLM、Agent、预测模型都不应该绕过执行风控。

Freqtrade 被放在 L5 bridge/adaptor 位置，而不是替代 L4 或整个系统。这是正确抽象：Freqtrade 是执行与回测生态，不是 SigForge 的 alpha brain。

## 4. 依赖关系

主要依赖方向：

```text
application
  -> core/config, event_bus, observability
  -> L1 hub
  -> L2 forecast
  -> L3 research
  -> L4 decision
  -> L5 execution
  -> L6 memory
  -> L7 evolution
  -> persistence
```

业务层依赖大致如下：

```text
L4 Decision
  -> L1 MarketSnapshot
  -> L2 Forecast
  -> L3 Research
  -> L3.5 Scenario
  -> L6 Memory
  -> contracts.TradeIntent

L5 Execution
  -> contracts.TradeIntent / RiskContext / OrderResult / Position
  -> RiskEngine
  -> OMS
  -> ExchangeClient
  -> Repository
  -> SignalBridge
  -> EvaluationLedger

L7 Evolution
  -> OUTCOME events
  -> EvaluationLedger / SignalStore / ForecastStore
  -> L6 Memory
  -> regime weights / optimizer
```

存在一些需要关注的横向依赖：

- `decision_pipeline` 读取 `forecast_engine._models` 私有字段，说明 L2 对外缺少正式 registry/status API。
- L1 derivative enrichment 会使用 L2 training feature utilities，层边界有轻微回穿。
- Factor scan 可以调用 AnalyzeService 做 deep analysis，实用但需要注意吞吐和职责膨胀。
- `application.factory` 作为组合根承担了过多配置分支和构造细节。

## 5. 事件流

事件系统由 `InProcessEventBus` 和 `SQLiteEventStore` 组成。它是单进程 async event bus，带按 trace replay 的审计能力。

核心事件类型：

```text
market_data
forecast
research
analyst_report
debate
debate_conclusion
risk_assessment
portfolio_decision
trade_intent
order
outcome
reflection
alert
data_topic
```

典型事件流：

```text
MarketDataHub.get_snapshot
  -> MARKET_DATA

ForecastEngine.forecast
  -> FORECAST

ResearchEngine.research
  -> RESEARCH

DecisionOrchestrator.analyze
  -> ANALYST_REPORT
  -> DEBATE
  -> DEBATE_CONCLUSION
  -> RISK_ASSESSMENT
  -> PORTFOLIO_DECISION
  -> TRADE_INTENT

ExecutionIntentHandler
  subscribes TRADE_INTENT
  -> ExecutionPipeline.propose
  -> optional OUTCOME

FillIngestService
  -> OUTCOME

EvolutionService
  subscribes OUTCOME
  -> REFLECTION
  -> optional ALERT
```

这个事件流非常适合本地审计、trace replay、报告构建和闭环学习。但它目前不是分布式可靠事件系统，不具备跨进程 durable queue、ack、retry、dead-letter、backpressure 等能力。

## 6. 数据流

### 分析数据流

```text
DataSource
  -> SourceProducer
  -> MarketDataHub cache/coalesce/fallback
  -> MarketSnapshot
  -> data_quality metadata
  -> Forecast / Research / Scenario
  -> DecisionState
  -> AnalysisReport
```

### 执行数据流

```text
TradeDecision
  -> ExecutionSupervisorAgent
  -> TradeIntent
  -> AlphaGate / OpsGate / DataGate
  -> RiskEngine
  -> ApprovalManager or auto route
  -> OMS native/paper exchange
     or SignalBridge for Freqtrade
  -> Repository positions/fills
  -> SignalBridge fill_events
  -> EvaluationLedger
```

### 闭环数据流

```text
ForecastStore
SignalStore
EvaluationLedger
SignalBridge fill_events
  -> FillIngestService
  -> OUTCOME event
  -> EvolutionService
  -> Memory reflection
  -> RegimeWeightOptimizer
  -> alpha reports / ops gate
```

### Factor 数据流

```text
UniverseService
  -> symbols
  -> FactorEngine
  -> FactorPanelStore
  -> rank / IC / leaderboard / scan
  -> optional deep AnalyzeService
  -> optional Freqtrade whitelist sync
```

## 7. 交易生命周期

一次完整交易生命周期如下：

1. 标的解析：从 single、watchlist、universe 或 factor scan 得到 symbol。
2. L1 拉取主网行情和多源市场状态，生成 `MarketSnapshot`。
3. Snapshot 附带 source metadata、data quality、execution mode、data market mode。
4. L2 多模型预测，生成 `Forecast`，包含 trend、forecast return、direction probability、confidence、risk score、model health。
5. L3.5 可选执行情景推演，生成 scenario bull/bear probability 和触发因素。
6. L3 执行研究插件，生成 `Research`。
7. L4 Council 生成 analyst reports，进行 debate，做 risk assessment。
8. PM 根据 reports、debate、risk、regime、dual brain、memory context 做 `TradeDecision`。
9. Supervisor 校验 decision，并把非 hold 决策转换为 `TradeIntent`。
10. AlphaGate 计算 expected edge，OpsGate 和 DataGate 判断是否允许开仓。
11. L5 收到 `TRADE_INTENT`，运行 Protector 和 RiskEngine。
12. 需要审批的 intent 进入 pending approval；不需要审批的 intent 自动路由。
13. paper/native 走 OMS 和 exchange adapter；freqtrade 走 SignalBridge SQLite 队列。
14. Freqtrade bridge 失联时 native fallback 可接管，默认 close-only。
15. 成交后写 Repository、SignalBridge fill、EvaluationLedger。
16. FillIngestService 生成 paper/live alpha、execution gap，并发布 OUTCOME。
17. L7 EvolutionService 消费 OUTCOME，写 memory reflection，提出 regime weight patch。

## 8. 设计优秀的地方

### 分层清晰，适合交易系统演进

L1 到 L7 的编号不是装饰，而是实际反映了职责分离。预测、叙事、决策、执行、回灌都被拆开，这是量化交易系统能长期演进的基础。

### TradeIntent 合同设计优秀

`TradeIntent` 是系统最重要的架构抽象之一。它让 L4 决策输出不直接碰交易所，也让 L5 可以统一处理 paper、native、Freqtrade、approval、risk、audit。

### 风控位置正确

`RiskEngine` 是 L5 硬门禁，不受 LLM 或 Agent 覆盖。它检查仓位比例、杠杆、止损、爆仓缓冲、持仓数、日内亏损、live capital、过期 intent 等硬条件。

### Freqtrade 集成方式合理

Freqtrade 被当作执行后端，通过 SignalBridge 消费 intent、回写 fill。这保留了 SigForge 的 alpha brain，同时利用 Freqtrade 执行生态。

### Alpha 闭环完整

ForecastStore、SignalStore、EvaluationLedger、FillIngestService、EvolutionService、alpha report、ops gate、weight optimizer 形成了从预测到信号到成交到反思的闭环。

### 测试覆盖面广

项目测试文件数量和覆盖面很强，覆盖 risk、execution、bridge、workflow、api、data gate、forecast、factor、evolution 等关键路径。这对交易系统尤其重要。

### Data quality 和 fallback 意识强

L1 source metadata、fallback source、data quality、layer health、data gate、model health 等设计，说明系统已经意识到真实市场数据不可稳定假设。

## 9. 技术债

### `application.factory` 职责过重

`factory.py` 同时承担配置加载、app 构造、环境选择、memory 构造、forecast/research/decision/evolution 装配、execution pipeline 构造、alpha gate、store 初始化等职责。短期效率高，长期会成为变更热点。

### `ExecutionPipeline` 职责偏重

它同时处理 Protector、risk、approval、OMS、Freqtrade queue、native fallback、paper mirror、fill record、ledger ingest。L5 是正确的聚合层，但内部还可以进一步拆成 router、bridge adapter、fill recorder、execution state service。

### 事件总线不是可靠交易消息系统

`InProcessEventBus` 对本地分析和测试足够好，但对于 live trading，多进程可靠性不足。崩溃恢复、重试、幂等、死信、ack 和 backpressure 都需要更明确的机制。

### SQLite 多库并存带来一致性问题

项目使用 event store、repository、signal bridge、evaluation ledger、forecast store、signal store、factor panel store 等多个 SQLite 文件。开发体验好，但 live 运行时需要明确事务边界、锁竞争、备份策略和 schema migration。

### 入队成功与成交成功语义容易混淆

Freqtrade path 中 queued result 返回 success，语义上表示“成功入队”，不是“成功成交”。这在报告、API 或上层 automation 中可能造成误读。

### 降级策略分散

系统存在 source fallback、model fallback、layer health、data gate、alpha gate、ops gate、native fallback。它们都合理，但策略散在多处，未来需要统一“降级状态 -> 是否允许开仓/加仓/减仓/只读”的 policy matrix。

### 存在少量跨层访问

例如读取 `forecast_engine._models` 私有字段，或 L1 enrichment 使用 L2 training utility。这类依赖短期可接受，长期会削弱模块可替换性。

### 配置面较宽

`sigforge.yaml` 覆盖 forecast、memory、evolution、alpha、execution、universe、scenario、factor lab 等多个维度。能力强，但新增 profile/provider/model/gate 后，认知负担会上升。

## 10. 未来扩展瓶颈

### 多标的多周期吞吐

Factor scan、watch、multi-horizon forecast、news/LLM enrichment、graph factors 同时运行时，单进程 async + SQLite + 本地 cache 会成为吞吐瓶颈。

### 实盘执行可靠性

下一阶段瓶颈不在“会不会生成信号”，而在“信号到订单到成交到仓位同步是否可靠”。需要更强的 order state machine、idempotency key、reconciliation loop、durable queue 和 exchange truth sync。

### 组合级风险

当前风控更偏单 intent、单 symbol、单仓位。未来需要组合净敞口、相关性、同主题拥挤度、跨交易所余额、保证金占用、portfolio VaR、风险预算和 kill switch。

### 模型治理

多模型、多 horizon、多 regime、多 fallback 后，需要更正式的 model registry、版本管理、训练数据 lineage、OOS 证据、自动降权和回滚机制。

### Memory 和 L7 的因果归因

当前可以记录 outcome 和 reflection，但从“哪类 agent 在哪类 regime 下有效”到“可操作的权重/策略调整”仍需要更强 attribution 体系。

### Workflow 与 AnalyzeService 双轨维护

Workflow DAG 是很好的实验通道，但如果长期与 AnalyzeService 并存，需要防止行为漂移。当前已有 compare 机制，这是正确方向，但仍会增加维护负担。

## 总体判断

SigForge 已经具备交易系统骨架，不是普通策略仓库。最强的设计点是分层职责、`TradeIntent` 合同、L5 硬风控、Freqtrade bridge 位置、L7 alpha 闭环和较广测试覆盖。

下一阶段最值得优先硬化的方向是：

1. L5 执行状态机与幂等语义。
2. 事件投递从 in-process audit bus 走向可靠执行消息。
3. 组合级风险与账户级 reconciliation。
4. 统一降级 policy matrix。
5. 拆薄 `application.factory` 和 `ExecutionPipeline`。
6. 建立正式 model registry 与 OOS 证据管理。

如果只选一个近期架构重点，应优先选择 L5 执行可靠性。Alpha 可以逐步变聪明，但执行层必须先变得可恢复、可核对、可解释。
