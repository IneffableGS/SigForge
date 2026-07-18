# SigForge 目标架构差距分析（Gap Analysis）

> **类型:** 现状 vs Target Architecture 差距盘点（基于源码）  
> **日期:** 2026-07-18（M2 WP10 更新 Event/Command/Registry/Projector 状态）  
> **对照:** `docs/architecture/SigForge_Target_Architecture.md`  
> **现状基线:** `docs/architecture/SigForge_Current_Architecture.md`  
> **范围:** `src/sigforge`（差距盘点；实现状态以 migration-board / 代码为准）  
> **相关:** `phase0-gap-backlog.md`、ADR-0001–0012（Accepted）、ADR-0201–0206（Accepted）  
> **说明:** 仓库根目录另有历史文件 `SigForge_Gap_Analysis.md`（Benchmark 差距）；**本文**为 Quant OS Target 差距专用文档。

---

## 1. 当前架构

### 1.1 一句话

SigForge `0.6.0` 是 **七层门控 TradeIntent 流水线**：CLI/`application` 编排 L1→L4 认知，交易时经软门禁 + Hard Risk + Approval，由 `layer5_execution` 内 OMS / Bridge / Exchange 执行；进化与评估在 L7。

### 1.2 运行时形态

| 维度 | 现状 |
|------|------|
| 身份（代码） | seven-layer gated trade intent pipeline |
| 身份（文档） | AI Native Crypto Quant OS（Constitution / ADR-0001） |
| 控制面 | `sig-forge` / `sf` CLI；`AnalyzeService` / `TradeService` |
| 协作 | 主编排同步调用 + 进程内 `InProcessEventBus`（部分事件） |
| 执行后端 | paper OMS、native Binance、freqtrade `SignalBridge` |
| 旁路 | `workflow/` YAML DAG |

### 1.3 与 Target 的结构差（摘要）

| Target | 现状 |
|--------|------|
| 四平面 + Control | layer0–7 + application（平面未一等化） |
| 完整合同脊柱 | 仅 `TradeIntent` + 部分近义类型 |
| Contract + Event + Orchestrator | 同步编排为主；M2 已补 Envelope/CommandBus/Registry/Projector（flag 默认关）；Policy 全序仍缺 |
| 一等 Portfolio / Alpha / Signal / Plugin Host | 缺失或碎片 |
| OMS 唯一真相 | OMS 存在，但 Bridge 形成第二本账风险 |
| Decision Ledger + Replay Engine | 分散存储；replay ≠ 事件流决策回放 |

---

## 2. 当前模块地图

```
src/sigforge/
├── cli/ · api/ · tui/ · ui/          # Control 适配
├── application/                       # 用例编排（Analyze/Trade/Ask/…）
├── contracts/                         # intent / execution / position
├── core/                              # config · event_bus · events · observability
├── layer0_universe/                   # Universe
├── layer1_data/                       # MarketDataHub + sources registry
├── layer2_forecast/                   # ForecastEngine + model register
├── layer2_factor/ · layer2_graph/     # Factor / graph features
├── layer3_research/ · layer3_scenario/# Research + Scenario
├── layer4_decision/                   # Council · Supervisor · PM/Risk agents
├── layer5_execution/                  # Risk · OMS · Pipeline · Bridge · Exchange · Approval
├── layer6_memory/                     # Memory store
├── layer7_evolution/                  # Evolution · alpha gates · EvaluationLedger
├── intelligence/                      # News · Tools
├── workflow/                          # 实验 DAG
├── persistence/                       # EventStore · SignalStore · Repository
├── audit/ · notifications/
└── …
```

关键装配点：`application/factory.py`（Bus、模型/研究插件注册、可选 ExecutionIntentHandler）。

---

## 3. 当前 layer0–layer7 对应关系

### 3.1 包职责（源码 docstring）

| Layer | 包 | 职责摘要 |
|-------|-----|----------|
| L0 | `layer0_universe` | exchange markets, filters, symbol resolution |
| L1 | `layer1_data` | Market Data Hub |
| L2 | `layer2_forecast` | Foundation Model / ForecastEngine |
| L2.5 | `layer2_factor` | Factor Lab（截面因子 / IC） |
| L2 辅 | `layer2_graph` | 图因子/特征（训练侧） |
| L3 | `layer3_research` | Financial Cognition / ResearchEngine |
| L3.5 | `layer3_scenario` | ScenarioEngine |
| L4 | `layer4_decision` | Multi-Agent Decision Layer |
| L5 | `layer5_execution` | Risk / OMS / Pipeline / Bridge / Exchange / Approval（包 docstring 空） |
| L6 | `layer6_memory` | Memory Layer |
| L7 | `layer7_evolution` | Self-Evolution |

### 3.2 Target Engine ↔ 现状 Layer 映射

| Target Engine | 现状主落点 | 对齐度 |
|---------------|------------|--------|
| Data | L0 + L1 | 高（能力在；非 engines 命名） |
| Research | L3 + L3.5 | 高 |
| Prediction | L2 + L2.5 + L2.graph | 中（Forecast≈Prediction；缺 SM/完整 Registry） |
| Alpha（Assessment） | L7 `alpha/*` 碎片 | 低（无 `AlphaAssessment` 合同） |
| Signal | SignalStore / bridge 行 | 低（无 `SignalBundle` 引擎） |
| AI | L4 + intelligence + L6 | 中（有 Council/Supervisor；缺 Runtime/分级） |
| Risk | L5 `risk/` | 中（有 Hard Risk；缺拆分与 Explainability） |
| Portfolio | L4 `PortfolioManagerAgent` + risk sizing | 低（无一等引擎） |
| Approval | L5 `approval.py` | 中 |
| OMS | L5 `oms.py` | 中（存在；非唯一真相） |
| Execution | L5 exchange/bridge | 中（与 OMS 同包） |
| Optimization / Evolution | L7 | 中 |
| Control / Orchestrator | application + cli | 中（编排偏重；边界未硬化） |
| Plugin Host | 多 registry | 低 |
| Persistence / Ledger | persistence + L7 ledger + traces | 中（分散） |

---

## 4. 已符合 Target Architecture 的部分

以下为源码可证实的对齐点（非口号）：

| 主题 | 证据 |
|------|------|
| **TradeIntent 合同存在** | `contracts/intent.py` |
| **AI 无硬执行权（意图）** | L4 产出 Intent；Hard Risk 在 L5；`RiskEngine` docstring：不可被 LLM 覆盖 |
| **Supervisor → Intent 映射** | `ExecutionSupervisorAgent.validate_decision` / `to_trade_intent` |
| **预测偏概率而非 BUY/SELL** | `Forecast`（direction/prob/confidence 等），决策动作在 L4 |
| **Data Hub 统一入口** | `MarketDataHub`；上层不直调 source（设计意图） |
| **Research 插件化雏形** | `plugin_registry` + Cognition plugins |
| **Forecast 模型注册雏形** | `register_forecast_models` |
| **Hard Risk + Approval** | `RiskEngine.pre_check/post_check`；`ApprovalManager` |
| **OMS 组件存在** | `OrderManagementSystem.execute_intent` |
| **可替换执行后端** | paper / native / freqtrade 路由 |
| **进程内 EventBus + EventStore** | `InProcessEventBus`；`SQLiteEventStore`；`bus.replay(trace_id)` |
| **分析 vs 执行环境分离（文档/主路径）** | ADR-0006 / README Option A；analyze 用 mainnet 真相 |
| **双轨 Workflow 旁路存在** | `workflow/`；文档禁止替代生产主路径 |
| **进化/评估入口** | `EvaluationLedger`、alpha-report、fill-ingest 等 |
| **CLI First 控制面** | 完整 `sig-forge` 命令族 |
| **治理文档与 ADR 基线** | Constitution、spine、ADR-0001–0012、Target、ADR-0201–0206 |

---

## 5. 缺失能力（重点检查）

图例：**EXISTS** / **PARTIAL** / **MISSING**

### 5.1 Contract

| 目标合同 | 状态 | 现状证据 |
|----------|------|----------|
| TradeIntent | EXISTS | `contracts/intent.py` |
| MarketSnapshot | EXISTS（近义） | L1 hub 快照类型 |
| ResearchEvidence | PARTIAL → **M1 landed** | `contracts/research.py` + adapter; layer wiring optional |
| Prediction | PARTIAL → **M1 landed** | `contracts/prediction.py` + `forecast_to_prediction`; Forecast still layer truth |
| AlphaAssessment | PARTIAL (M1 type only) | `contracts/alpha.py`; **unwired** — L7 alpha remains fragments |
| SignalBundle | PARTIAL (M1 type only) | `contracts/signal.py`; **unwired** — `StoredSignal` / bridge still runtime |
| PolicyVerdict | PARTIAL (M1) | `PolicyVerdictPartial` + adapters; full sequence → M3 |
| OrderCommand | PARTIAL (M1) | `contracts/order_command.py` + flag path (`use_order_command=false` default) |
| Order/Fill/Position | PARTIAL | `OrderResult` / `Position`；生命周期语义未完全一等化 |
| Outcome（多维质量） | PARTIAL → **M1 contract** | `contracts/outcome.py` + min-write tests; `TradeOutcome` bridge retained |
| EvolutionUpdate | PARTIAL | L7 有演进服务/权重优化，非脊柱一级合同名 |

### 5.2 EventBus

| 能力 | 状态 | 证据 |
|------|------|------|
| InProcessEventBus | EXISTS | `core/event_bus/inprocess.py` — M2：可选 Registry gate + Envelope 兼容 |
| 脊柱事件目录 | PARTIAL → **M2 v0** | 新增 prediction/risk/portfolio/approval/order_command/outcome past-tense 等；旧 `trade_intent`/`outcome` 保留；Alpha/Signal 仍缺主路径事件 |
| Envelope（correlation/causation/schema_version） | **EXISTS (M2)** | `EventEnvelope` + legacy `Event` Adapter；Store 新列/sequence |
| Command/Event 分离 | **EXISTS (M2)** | `CommandEnvelope` + `InProcessCommandBus`；Command 不入 EventStore/Ledger |
| Event Schema Registry | **EXISTS (M2 v0)** | `SchemaRegistry` type+version；`schema_registry_strict` 默认 false |
| Decision Ledger Projector | **EXISTS (M2 v0)** | `DecisionLedgerProjector`；intent/outcome/prediction；flag `ledger_projector_v1` 默认 false |
| Retry / DLQ / Manual Review | MISSING | publish 内联 await handlers；完整 DLQ 未宣称 |
| Hybrid Event Sourcing 声明落地 | PARTIAL | EventStore append-only + sequence；完整 Aggregate Runtime / ReplayEngine → 非 M2 |
| ReplayEngine（决策流） | MISSING | **M5**；M2 仅契约 |

### 5.3 OMS

| 能力 | 状态 | 证据 |
|------|------|------|
| OMS 组件 | EXISTS | `layer5_execution/oms.py` |
| 唯一事实源 | PARTIAL | native/paper 走 OMS；freqtrade `SignalBridge` 另账；与 ADR-0206 / Target 冲突风险 |
| 仅消费 OrderCommand | MISSING | `execute_intent(TradeIntent, …)` |
| 与 Execution 包级分离 | MISSING | 同包 `layer5_execution` |

### 5.4 Risk

| 能力 | 状态 | 证据 |
|------|------|------|
| Hard RiskEngine | EXISTS | `risk/engine.py` |
| Pre / Post 方法 | PARTIAL | 有 `pre_check`/`post_check`；**不是** Pre→Portfolio→Post 脊柱；post 多为 pre+漂移 |
| Exposure / Rule / Decision 三拆 | MISSING | 单体 RiskEngine |
| Risk Hierarchy L0–L3 | MISSING | — |
| Explainability Contract | MISSING | `RiskCheckResult` 仅 passed/reasons/phase |
| Risk Simulation (What-if) | MISSING | — |
| Risk Plugin 三类 | MISSING | 规则硬编码/配置为主 |

### 5.5 Portfolio

| 能力 | 状态 | 证据 |
|------|------|------|
| 一等 Portfolio Engine | MISSING | 无独立引擎包 |
| 资金分配真相 | PARTIAL | `PortfolioManagerAgent`（软）+ `compute_order_amount`（执行侧） |
| Policy 段中的 Sizing 位 | MISSING | 未插入 Risk Pre/Post 之间的一等步骤 |

### 5.6 Prediction

| 能力 | 状态 | 证据 |
|------|------|------|
| ForecastEngine | EXISTS | `layer2_forecast/engine.py` |
| Model Registry（版本/数据集/feature/部署态） | PARTIAL | 内存 `register`；训练产物有部分 schema 版本字段 |
| Feature Definition/Versioning/Lineage | PARTIAL | 特征构建存在；无一等 Feature 子系统 |
| Fusion 策略族 | PARTIAL | 加权 ensemble；无 Bayesian/Stacking/插件化策略 |
| Prediction State Machine | MISSING | — |
| RL→Prediction only | PARTIAL | RL 多为占位；需防止未来直连 Execution（规则已有、实现需守） |

### 5.7 AI Agent

| 能力 | 状态 | 证据 |
|------|------|------|
| Multi-Agent Council | EXISTS | `DecisionOrchestrator` |
| Supervisor | EXISTS | `ExecutionSupervisorAgent` |
| 独立 TradeIntent Builder | PARTIAL | 嵌在 Supervisor.`to_trade_intent` |
| Agent Runtime（超时/重试/成本/trace） | MISSING | — |
| AI Output L0–L3 | MISSING | — |
| Memory 三层（Working/Episodic/Semantic） | PARTIAL | `MemoryKind` 另一套分类 |
| Agent Evaluation 合同 | PARTIAL | attribution/leaderboard 碎片 |
| 多源 Intent + 统一 Builder | PARTIAL | 主路径偏 AI Council；Human/External/Signal 归一未完成 |

### 5.8 Plugin

| 能力 | 状态 | 证据 |
|------|------|------|
| 多点扩展 | EXISTS | research/forecast/data/tools/workflow registries |
| 统一 Plugin Host | PARTIAL | M4 v0 Host + Research·Forecast facade (flag); Data/Tools/Workflow cutover deferred — P1-08 Closed (v0) |
| Plugin SDK / Manifest / Validator | EXISTS | `sigforge.plugins.sdk` + validator; forever-denied gates |
| Compatibility / Sandbox Tier / Dep Resolver / Catalog | PARTIAL | Compatibility + Tier + Resolver + Catalog placeholder; usage metrics / Marketplace UI not landed — P2-09/10 Closed (v0) |

### 5.9 Persistence

| 能力 | 状态 | 证据 |
|------|------|------|
| EventStore / SignalStore / Repository | EXISTS | `persistence/*` |
| 全链 Research→…→Outcome 统一投影 | PARTIAL | 按 trace 散落事件+多库；无脊柱级统一视图 |
| 合同级持久化（Alpha/SignalBundle/OrderCommand/PolicyVerdict） | MISSING | 类型本身缺失 |

### 5.10 Replay

| 能力 | 状态 | 证据 |
|------|------|------|
| Bus `replay(trace_id)` 读事件 | PARTIAL | 加载已存事件，非完整 Decision Flow Replay Engine |
| Analysis Trace 冻结回放 | PARTIAL | `analysis_trace/replay.py`（研究轨迹，非全脊柱） |
| OHLCV 重跑 L2+L4 | PARTIAL | `replay_backtest` / `full_replay_backtest`（重算，非历史事件流回放） |
| Target Replay Engine | MISSING | Historical Event Stream → Decision Flow Replay |

### 5.11 Decision Ledger

| 能力 | 状态 | 证据 |
|------|------|------|
| Decision Ledger（目标一等） | PARTIAL (M1 v0) | `persistence/decision_ledger.py` append/get_chain — min projection only |
| EvaluationLedger | PARTIAL | L7 评估账本，非全决策溯源账本 |
| 分散替代物 | PARTIAL | EventStore + SignalStore + AnalysisTrace + Repository + EvaluationLedger |

---

## 6. Priority 清单

### P0 — 必须解决（阻塞 Quant OS 合同链 / 安全边界）

| ID | 差距 | 说明 | 关联 |
|----|------|------|------|
| P0-01 | **OrderCommand** | M1: type + flag path (default off); OMS default still `execute_intent` | ADR-0202/0206 |
| P0-02 | **Policy 脊柱顺序** | **Closed (M3)** — paper + `policy_spine_v1` Pre→Size→Post→Approval→Verdict→OrderCommand（flag default off；live force-off） | ADR-0202；§7 Target |
| P0-03 | **Portfolio 一等引擎** | **Closed (M3 v0)** — `PortfolioEngine` hard sizing；PM Agent 仍为软顾问 | ADR-0201；GAP-004 |
| P0-04 | **OMS 唯一事实源** | **Closed (M3 paper)** — adapter accept ≠ Filled；`oms_truth_strict`；**note:** live `fill_ingest` Position residual | ADR-0206；GAP-008 |
| P0-05 | **PolicyVerdict** | **Closed for wiring (M3)** — full `PolicyVerdict` on spine；Partial adapters retained | ADR-0202 |
| P0-06 | **AI 执行边界持续加固** | 缺 L0–L3 与独立 Builder；防 Tool/Workflow 旁路 | ADR-0002/0205 |
| P0-07 | **Outcome** | M1: contract + min-write tests; evolution-quality fields partial | ADR-0202 |
| P0-08 | **Decision Ledger** | M1 v0 + M2 projector v0 (flag off default); full Research→Outcome chain still incremental | Target §1.8 |

### P1 — 应该解决（目标架构完整性）

| ID | 差距 | 说明 | 关联 |
|----|------|------|------|
| P1-01 | AlphaAssessment | M1 type only; engine + main-path wiring → M5 | Target §3.5 |
| P1-02 | SignalBundle | M1 type only; Signal Engine → M5 | Target §3.6 |
| P1-03 | Prediction | M1 adapter landed; SM / Registry enhancement → M2+ | Target §5；ADR-0202 |
| P1-04 | ResearchEvidence | M1 contract + adapter landed | Target spine |
| P1-05 | Event 目录补齐 + Envelope 增强 | **M2 landed** — spine EventTypes + `EventEnvelope`；主路径双发仍 flag 控 | ADR-0203 |
| P1-06 | Command/Event 分离 | **M2 landed** — CommandBus；Command 不作事实 | ADR-0203 |
| P1-07 | Risk 内拆 + Explainability | **Closed (M3)** — Exposure/Rules/Decision behind flag；稳定 `rule_id` / reason codes | Target §7 |
| P1-08 | Plugin Host 收敛多 Registry | **Closed (M4 v0)** — Host/SDK/Resolver/Tier + Research·Forecast facade via Host (flag); Catalog placeholder; default flag off; Marketplace / Data·Tools cutover deferred | ADR-0204；GAP-013 |
| P1-09 | Agent Runtime + Memory 三层对齐 | timeout/retry/cost/trace | Target §6 |
| P1-10 | Persistence 全链投影 | **Partial (M2)** — Ledger projector v0 (intent/outcome/prediction)；全链 Research→Outcome 仍增量 | Target §4.6 |
| P1-11 | TradingState 一等 | **Closed (M3)** — NORMAL/REDUCING/HALTED behind flag | GAP-006 |
| P1-12 | OMS/Execution 边界硬化（可先逻辑后搬包） | **Closed (M3)** — tests + `engine-boundary-map`；逻辑边界（无 `engines/*` 搬迁） | ADR-0206 |

### P2 — 后续优化

| ID | 差距 | 说明 | 关联 |
|----|------|------|------|
| P2-01 | Event Schema Registry + Migration | **M2 v0 landed** — type+version validate；复杂 migration/跨集群未做 | ADR-0203 |
| P2-02 | Retry / DLQ / Manual Review | 事件失败治理 | ADR-0203 |
| P2-03 | Replay Engine（事件流决策回放） | **M5** — 区别于 OHLCV 重算回测；M2 未实现 | Target §9.9 |
| P2-04 | Hybrid Event Sourcing 全面化 | Order/Fill/Position/Decision | ADR-0203 |
| P2-05 | Fusion 策略插件族 | Bayesian/Stacking/Dynamic | Target §5.6 |
| P2-06 | Feature Engine 独立演化 | Definition/Versioning/Lineage | Target §5.3 |
| P2-07 | Risk Simulation What-if | 执行前模拟 | Target §7.7 |
| P2-08 | Risk Hierarchy / Scenario Plugins | L0–L3 + Scenario Plugin | Target §7 |
| P2-09 | Plugin Compatibility / Sandbox Tier / Catalog | **Closed (M4 v0)** — Compatibility + SandboxTier + Catalog placeholder (`host.list` / `docs/plugins/CATALOG.md`); usage/ops metrics **not** implemented; Marketplace UI out of scope | ADR-0204 |
| P2-10 | Dependency Resolver（环检测） | **Closed (M4 v0)** — topo sort + cycle detect on `activate_many` | ADR-0204 |
| P2-11 | Agent Evaluation 完整合同 | Evolution 输入产品化 | Target §6.6 |
| P2-12 | 物理包树 `engines/*` 迁移 | 双叙事下的目录演进 | Target §2.3 |
| P2-13 | Orchestrator 从 `application` 瘦身 | 去 God Factory | ADR-0201 |

---

## 7. 差距热力图（重点十域）

```
Contract .......... P0  (脊柱多节点 MISSING/PARTIAL)
EventBus .......... P1  (Bus EXISTS；Schema/Command/DLQ MISSING)
OMS ............... P0  (组件有；唯一真相/OrderCommand MISSING)
Risk .............. P1  (Hard 有；三拆/Explain/脊柱序 PARTIAL)
Portfolio ......... P0  (引擎 MISSING)
Prediction ........ P1  (引擎有；Registry/SM/Fusion PARTIAL)
AI Agent .......... P1  (Council/Supervisor 有；Runtime/L0-L3 MISSING)
Plugin ............ P1  (多点有；Host/SDK MISSING)
Persistence ....... P1  (多库有；统一链 PARTIAL)
Replay ............ P2  (多种“replay”有；目标 Replay Engine MISSING)
Decision Ledger ... P0  (M1 v0 PARTIAL；full projection → M2)
```

---

## 8. 建议推进顺序（文档级，非实现）

1. **P0 合同与 Policy 序：** OrderCommand、PolicyVerdict、Portfolio 边界、OMS 真相、Decision Ledger 最小投影、Outcome 字段。  
2. **P0/P1 安全加固：** AI Output 分级 + Builder 强制；堵住 Bridge/Tool 旁路叙事。  
3. **P1 认知链一等化：** Prediction/Alpha/Signal/ResearchEvidence 合同与事件。  
4. **P1 平台化：** Plugin Host 收敛；Event Envelope/目录。  
5. **P2 可运营性：** Schema Registry、DLQ、Replay Engine、Feature/Fusion 深化、包迁移。

纪律：遵循 `development.mdc`（ADR → Plan → 小步）；**不**为对齐目录一次性改多核心模块。

---

## 9. 证据索引

| 主题 | 路径 |
|------|------|
| Target | `docs/architecture/SigForge_Target_Architecture.md` |
| Current | `docs/architecture/SigForge_Current_Architecture.md` |
| TradeIntent | `src/sigforge/contracts/intent.py` |
| Risk/OrderResult | `src/sigforge/contracts/execution.py` |
| Event / Bus | `src/sigforge/core/events/*`、`core/event_bus/*` |
| OMS | `src/sigforge/layer5_execution/oms.py` |
| RiskEngine | `src/sigforge/layer5_execution/risk/engine.py` |
| Supervisor | `src/sigforge/layer4_decision/agents/supervisor.py` |
| Forecast | `src/sigforge/layer2_forecast/` |
| EvaluationLedger | `src/sigforge/layer7_evolution/ledger.py` |
| Phase0 GAP | `docs/architecture/phase0-gap-backlog.md` |
| Target ADRs | `docs/adr/0201`–`0206` |

---

## 附录：方法与边界

- **做了什么：** 对照 Target 检查 `src/sigforge` 类型、包、主路径组件是否存在。  
- **没做什么：** 未改代码；未把 Blueprint 旧十一引擎表当作已实现；未对未引用符号做「将来一定有」的推断。  
- **更新建议：** 关闭差距时同步改本表状态，并回写 `phase0-gap-backlog` / 实现 ADR。
