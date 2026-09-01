# SigForge 当前架构现状（Current Architecture）

> **类型:** 现状架构盘点（基于代码与已验收架构文档）  
> **日期:** 2026-07-18  
> **范围:** `src/sigforge` 主包 + CLI/配置/Freqtrade 适配；不含对目标态的臆测实现  
> **约束:** 只描述已存在事实；目标态仅作对照引用  
> **裁决顺序:** Accepted ADR > Constitution / spine / lifecycle > Language Pack > Blueprint > 本文  
> **相关:** `constitution.md`、`engine-boundary-map.md`、`phase0-gap-backlog.md`、`SigForge_Architecture_Audit.md`

---

## 1. 当前系统定位

### 1.1 代码与包元数据中的身份

| 来源 | 表述 |
|---|---|
| `src/sigforge/__init__.py` | “seven-layer gated trade intent pipeline” |
| `pyproject.toml` `description` | “gated multi-agent pipeline from market sense to trade intent” |
| 版本 | `0.6.0`（`__version__` / `pyproject.toml`） |
| 语言 / 构建 | Python `>=3.11`；Hatchling；包根 `src/sigforge` |
| CLI 入口 | `sig-forge` → `sigforge.cli:main`；`sf` → `sigforge.cli.sf:main` |

### 1.2 架构宪法中的产品身份（文档，已 Accepted ADR 对齐）

`docs/architecture/constitution.md` / ADR-0001：

- SigForge 是 **AI Native 的加密量化操作系统**（Crypto Quant Operating System / Alpha OS）
- 编排语义：感知 → 研究 → 信号 → 决策（TradeIntent）→ 治理（Policy）→ 受控执行 → 进化 → CLI 操作面
- **不是**单一策略脚本，也不是「LLM 自动交易按钮」
- 主体永远是 SigForge；外部执行器（含 Freqtrade）仅为可替换适配器

### 1.3 当前实现形态（事实归纳）

当前可运行形态是 **L0–L7 分层 + 门控 TradeIntent 流水线**，以 CLI/`application` 为控制面：

- **分析主路径：** `sig-forge analyze` → `AnalyzeService`（L1→L4，默认不挂执行）
- **交易路径：** `sig-forge trade` → `TradeService` → 分析 + L5 门控执行
- **执行后端：** paper（`FakeExchange` / OMS）、native（Binance）、freqtrade（`SignalBridge` + 外部 FT 策略）
- **实验旁路：** `workflow/` YAML DAG（ADR-0009：不替代 analyze/trade）

与 Cursor Rules / Quant OS 目标词对照时：**能力分散在 layer 包中**，尚未全部物化为独立的 Data/Research/Prediction/Signal/Risk/Portfolio/OMS/Execution 一等引擎目录（见 §3、§8）。

---

## 2. 当前目录结构

### 2.1 仓库顶层（存在性）

| 路径 | 角色（据存在与文档/README） |
|---|---|
| `src/sigforge/` | 主源码包 |
| `tests/` | 测试 |
| `docs/` | 架构、ADR、手册 |
| `config/` | YAML 配置（含 `sigforge.yaml`、workflows） |
| `scripts/` | 运维/流水线脚本 |
| `freqtrade/` | Freqtrade 集成（策略与用户数据） |
| `data/` | 运行时数据目录 |
| `TradingAgents/`、`ta_repo/` | 旁路/参考目录 |
| `Dockerfile` / `docker-compose.y*ml` | 容器部署 |
| `SigForge_Architecture_*.md`、`SigForge_Gap_Analysis.md`、`SigForge_Evolution_Roadmap.md` | 根级架构总册 |
| `pyproject.toml` / `README.md` | 项目定义与使用说明 |

### 2.2 `src/sigforge/` 包树（一等子包）

```
src/sigforge/
├── application/          # L1–L4 编排 + Trade/Ask 等用例
├── cli/                  # sig-forge / sf 入口与子命令
├── contracts/            # TradeIntent / Risk / OrderResult / Position
├── core/                 # config、event_bus、events、exchange 抽象、observability
├── layer0_universe/      # 交易宇宙 / symbol 解析
├── layer1_data/          # Market Data Hub
├── layer2_forecast/      # ForecastEngine（含 training）
├── layer2_factor/        # Factor Lab
├── layer2_graph/         # 图/特征相关（训练侧引用）
├── layer3_research/      # ResearchEngine + cognition plugins
├── layer3_scenario/      # ScenarioEngine
├── layer4_decision/      # Multi-Agent Council / DecisionOrchestrator
├── layer5_execution/     # Risk / OMS / Pipeline / Bridge / Exchange / Approval
├── layer6_memory/        # Memory Layer
├── layer7_evolution/     # Self-Evolution / Alpha gates
├── intelligence/         # News / Tools 等
├── workflow/             # YAML DAG 实验轨
├── persistence/          # event_store / signal_store / repository
├── api/                  # FastAPI
├── ui/ / tui/            # Web 静态仪表盘 / Textual TUI
├── audit/                # AuditLogger
└── notifications/        # 通知通道
```

### 2.3 文档树（架构相关）

`docs/architecture/`：`constitution.md`、`engine-boundary-map.md`、`trade-intent-spine.md`、`execution-lifecycle.md`、`policy-plane-charter.md`、`dual-track-policy.md`、`phase0-gap-backlog.md`、`Phase1_Runtime_Citizens_Plan.md` 等。

`docs/adr/`：ADR-0001–0012（Bootstrap，README 标明 Accepted）。

---

## 3. 当前模块划分

### 3.1 运行时分层（代码包名）

| 层 | 包 | 包级 docstring / 职责摘要 |
|---|---|---|
| L0 | `layer0_universe` | exchange markets, filters, symbol resolution |
| L1 | `layer1_data` | Market Data Hub |
| L2 | `layer2_forecast` | Foundation Model / ForecastEngine |
| L2.5 | `layer2_factor` | Factor Lab — cross-sectional factor compute, rank, IC |
| L2 辅 | `layer2_graph` | 无包级 docstring；导出 `compute_graph_factors` 等 |
| L3 | `layer3_research` | Financial Cognition / ResearchEngine |
| L3.5 | `layer3_scenario` | ScenarioEngine（情绪/情景模拟） |
| L4 | `layer4_decision` | Multi-Agent Decision Layer |
| L5 | `layer5_execution` | Risk、OMS、Pipeline、Bridge、Exchange、Approval |
| L6 | `layer6_memory` | Memory Layer |
| L7 | `layer7_evolution` | Self-Evolution |
| 编排 | `application` | orchestrates L1~L4 analyze and L5 trade flows |
| 控制面 | `cli` | analyze / trade / serve / workflow / admin 等 |

### 3.2 文档十一引擎 → 现状主包映射

来源：`docs/architecture/engine-boundary-map.md`（与代码目录对照一致）：

| Engine（目标词） | 现状主包 | 一等包是否独立存在 |
|---|---|---|
| CLI | `cli/`、`application/` | 是 |
| Data | `layer1_data/`、`layer0_universe/` | 是（layer 名） |
| Research | `layer3_research/`、`layer3_scenario/` | 是 |
| Signal | `layer2_factor/`、`layer2_forecast/`、`layer2_graph/` | **无** `signal/` 包 |
| AI | `layer4_decision/`、`intelligence/`、`layer6_memory/` | 是（分散） |
| Risk | `layer5_execution/risk/` | **无** 顶层 `risk/` 包 |
| Portfolio | 目标一等；现状碎片（如 `PortfolioManagerAgent`） | **否** |
| OMS + Execution | 同包 `layer5_execution/` | 同包未拆 |
| Policy | Soft/Hard/Approval 分散实现 | **无** `policy/` 包 |
| Plugin | 多处 `*registry*` / plugins | 未统一 Plugin Engine |
| Workflow（旁路） | `workflow/` | 是 |

### 3.3 合同包

`contracts/` 现存：

- `intent.py` — `TradeIntent`、`IntentType`、`EntrySpec`、`ExitSpec`
- `execution.py` — `RiskContext`、`RiskCheckResult`、`PendingApproval`、`OrderResult`
- `position.py` — `Position`

**未发现**独立 `OrderCommand` 代码合同（与 GAP-001 / spine 登记一致）。

---

## 4. 核心组件职责

### 4.1 数据与宇宙

| 组件 | 位置 | 职责（代码/文档证据） |
|---|---|---|
| `UniverseService` | `layer0_universe` | 刷新、过滤、解析可交易 symbol 宇宙 |
| `MarketDataHub` | `layer1_data/hub.py` | 统一行情访问；上层不应直接调 source |
| Data sources registry | `layer1_data/sources/registry.py` | 按配置装配 Binance Futures 等源并 `hub.register` |
| 数据质量 | `assess_data_quality` 等 | 写入 `MarketSnapshot` |

**不负责：** 交易决策 / 下单（边界图 Forbidden）。

### 4.2 预测与因子

| 组件 | 位置 | 职责 |
|---|---|---|
| `ForecastEngine` | `layer2_forecast` | 时序/基础模型预测；产出 `Forecast`（趋势、方向概率、置信度等） |
| Forecast model registry | `layer2_forecast/registry.py` | `register_forecast_models` |
| `FactorEngine` / Factor Lab | `layer2_factor` | 截面因子计算、排序、IC |
| `layer2_graph` | 图因子/特征 | 被 factor/forecast **训练/特征**路径引用；**不在** `AnalyzeService` 主调用链上直接调用 |

预测输出形态是概率/置信度类结构，**不是**直接 BUY/SELL 指令（与 Quant OS 规则方向一致；主链决策动作在 L4 `TradeDecision` / `TradeIntent`）。

### 4.3 研究与情景

| 组件 | 位置 | 职责 |
|---|---|---|
| `ResearchEngine` | `layer3_research` | 认知插件编排、研究报告 |
| Cognition plugins | `layer3_research/plugins/` + `plugin_registry.py` | hybrid / llm / crypto_sentiment / news_digest / rule_based 等 |
| `ScenarioEngine` | `layer3_scenario` | 结构化情绪/情景模拟（文档称 MiroFish-lite 风格） |

**不负责：** 直达 OMS / Broker。

### 4.4 决策（AI / Council）

| 组件 | 位置 | 职责 |
|---|---|---|
| `DecisionOrchestrator` | `layer4_decision/orchestrator.py` | L4 Council：分析师 → 辩论 → 软风控 → PM → Supervisor |
| Analyst / Debate / Schools | `layer4_decision/agents/` | 技术/资金流/宏观/情绪等（部分 agent 定义存在但主路径未全部挂载，见 §8） |
| `RiskAgent` | L4 agents | **软**风险评估，供 PM；**不是** Hard Policy |
| `PortfolioManagerAgent` | L4 agents | 单标决策/仓位建议 → `TradeDecision` |
| `ExecutionSupervisorAgent` | L4 | `validate_decision` + `to_trade_intent` → `TradeIntent` |
| Tools | `intelligence/tools/registry.py` | Agent 工具注册与调用 |
| Memory | `layer6_memory` | 记忆存储 |

**禁止（ADR-0002 / RiskEngine docstring）：** AI/Agent 不得绕过硬风控直连交易所。

### 4.5 策略面（Policy，非独立包）

| 层 | 组件 | 位置 |
|---|---|---|
| Soft: DataGate | `evaluate_data_gate` / verdict | `application/data_gate.py` |
| Soft: AlphaGate | `AlphaGate` | `layer7_evolution/alpha/gate.py` |
| Soft: OpsGate | `should_soft_block_open` 等 | `layer7_evolution/alpha/ops_gate.py` |
| Hard Risk | `RiskEngine` | `layer5_execution/risk/engine.py` — “Hard-coded risk gate. Rejections cannot be overridden by any LLM/agent.” |
| Approval / HITL | `ApprovalManager` | `layer5_execution/approval.py` |

### 4.6 执行面（OMS / Exchange / Bridge）

| 组件 | 位置 | 职责 |
|---|---|---|
| `ExecutionPipeline` | `layer5_execution/pipeline.py` | propose / confirm；`RiskEngine` 预检后路由 |
| `OrderManagementSystem` | `layer5_execution/oms.py` | `execute_intent`：TradeIntent → risk → `ExchangeClient` |
| `ExchangeClient` 实现 | `layer5_execution/exchange/` | `FakeExchange`、`Binance*` 等 |
| `SignalBridge` | `layer5_execution/bridge/` | Freqtrade 队列（`signal_intents`） |
| `ExecutionIntentHandler` | `application/execution_handler.py` | 订阅 `TRADE_INTENT` 事件并调用 Pipeline |
| Freqtrade 策略 | `freqtrade/user_data/strategies/SigForgeSignalStrategy.py` | 读 bridge pending intent，生成 entry/exit |

### 4.7 进化与持久化

| 组件 | 位置 | 职责 |
|---|---|---|
| `EvolutionService` / Alpha 子系统 | `layer7_evolution` | 进化闭环、alpha 门禁与报告相关 |
| `EventBus` / `InProcessEventBus` | `core/event_bus/` | 进程内 publish/subscribe；可选 store replay |
| `Event` / `EventType` | `core/events/` | 跨层事件信封与目录（含 `TRADE_INTENT`、`ORDER`、`OUTCOME` 等） |
| `EventStore` / `SignalStore` | `persistence/` | 事件与信号持久化 |

### 4.8 控制面与旁路

| 组件 | 位置 | 职责 |
|---|---|---|
| CLI `main` | `cli/main.py` | 注册 analyze/trade/serve/workflow/forecast/factor/admin 等 |
| `AnalyzeService` / `TradeService` | `application/factory.py`、`trade_service.py` | 生产主路径用例 |
| `WorkflowEngine` | `workflow/` | YAML DAG；节点包装 `decision_pipeline` |
| FastAPI `app` | `api/app.py` | HTTP + UI 静态资源（`sig-forge serve`） |

---

## 5. 数据流

### 5.1 Analyze 主路径（已接线）

```
CLI cmd_analyze
  → build_app(mode≈paper, with_execution=False)
  → AnalyzeService.analyze
       1. prepare_snapshot → MarketDataHub.get_snapshot → MarketSnapshot
          （可选 enrich：衍生历史 / News / PredictionMarket 等）
          + data_gate / layer_health 写入 metadata
       2. run_forecast → ForecastEngine → Forecast
       3. run_scenario → ScenarioEngine（profile 开关）
       4. run_research → ResearchEngine → Research
       5. run_council → DecisionOrchestrator.analyze
            → TradeDecision →（可选）TradeIntent 发布到 EventBus
       6. 报告组装 / SignalStore / ForecastStore / evaluation ledger
```

要点（代码行为）：

- `with_execution=False` 时 **不挂** `ExecutionIntentHandler`：即便发布 `TRADE_INTENT`，**无执行订阅者**
- 不跑交易专用的 AlphaGate / `_publish_trade_intent` 确认执行链路（该段依赖 `intent_handler is not None`）

### 5.2 Trade 路径（已接线）

```
CLI cmd_trade
  → build_app(paper|testnet|live, with_execution=True)
  → TradeService.trade
       → AnalyzeService.analyze(..., data_gate_path="trade_open")
       → AlphaGate + OpsGate + DataGate（发 intent 前）
       → EventBus TRADE_INTENT
       → ExecutionIntentHandler → ExecutionPipeline.propose
       → RiskEngine.pre_check
       →（审批）ApprovalManager
       → confirm_and_execute / dry_run
       → _route_execution:
            paper|native → OMS → ExchangeClient
            freqtrade → SignalBridge.insert_intent → FT 策略成交回灌
```

行情策略（README / ADR-0006）：

- `analyze` / 研究类命令使用 **mainnet** 市场真相
- `--env demo`（测试执行）/ `--live` **只改变执行路径**，不把分析行情切到假市场（Option A；classic testnet 已退役/fail-closed）

### 5.3 Workflow 旁路（已编码）

```
sig-forge workflow run …
  → WorkflowEngine + YAML（默认 config/workflows/analyze.yaml）
  → 节点：fetch_snapshot / forecast / research / scenario / council / alpha_gate / bridge_paper
  → 复用 application.decision_pipeline 同类函数
```

差异（有证据）：

- council 节点默认 `publish_intent=False`
- `bridge_paper` 可写 paper/shadow bridge；**不经**完整 `ExecutionPipeline`/`RiskEngine` 全链路
- CLI/文档声明：不替代 analyze/trade；未达 parity 前禁止 live OrderCommand（ADR-0009）

### 5.4 轻量旁路

| 命令 | 行为 |
|---|---|
| `sig-forge ask` | `AskService`：只读 L1 摘要，不跑满血 L2–L4 |
| `forecast-*` / `factor-*` / `scan` | 研究/训练/扫描旁路，不替代 analyze 主决策链 |

### 5.5 运行时数据流图（Trade）

```mermaid
flowchart LR
  CLI["cli/trade"] --> TS["TradeService"]
  TS --> AS["AnalyzeService"]
  AS --> L1["MarketDataHub"]
  AS --> L2["ForecastEngine"]
  AS --> L3["Research + Scenario"]
  AS --> L4["DecisionOrchestrator"]
  L4 --> TI["TradeIntent"]
  AS --> GATES["Alpha/Ops/Data Gate"]
  GATES --> BUS["EventBus TRADE_INTENT"]
  BUS --> EH["ExecutionIntentHandler"]
  EH --> EP["ExecutionPipeline"]
  EP --> RE["RiskEngine"]
  EP --> ROUTE{"execution.backend"}
  ROUTE -->|paper/native| OMS["OMS → Exchange"]
  ROUTE -->|freqtrade| BR["SignalBridge"]
  BR --> FT["SigForgeSignalStrategy"]
```

---

## 6. 调用关系

### 6.1 包级依赖方向（主边）

```
cli ──► application
application ──► layer1_data / layer2_forecast / layer3_* / layer4_decision
application ──► layer5_execution / layer7_evolution / core / contracts
workflow ──► application（+ 少量 layer5 bridge / layer7）
api / tui ──► application
layer4_decision ──► layer1 / layer2_forecast / layer3_* / contracts / intelligence
layer5_execution ──► contracts / persistence
layer2_forecast / layer2_factor ──► layer2_graph（特征/训练）
core（config/events/observability）← 广泛依赖
```

### 6.2 关键调用链（函数级）

| 链路 | 调用序列 |
|---|---|
| Analyze | `cli/analysis.cmd_analyze` → `AnalyzeService.analyze` → `prepare_snapshot` / `run_forecast` / `run_scenario` / `run_research` / `run_council` |
| Council | `DecisionOrchestrator.analyze` → analysts → debate → `RiskAgent.assess` → `PortfolioManagerAgent.decide` → `ExecutionSupervisorAgent.to_trade_intent` |
| Execute | `ExecutionIntentHandler.handle` → `ExecutionPipeline.propose` → `RiskEngine.pre_check` → `_route_execution` → `OMS.execute_intent` 或 `SignalBridge.insert_intent` |
| App 装配 | `application/factory.py`：`InProcessEventBus`、`register_forecast_models`、`register_research_plugins`、按需挂 `ExecutionIntentHandler` |

### 6.3 事件订阅关系

| 发布方（典型） | 事件 | 订阅方 |
|---|---|---|
| L4 / Analyze（交易路径） | `TRADE_INTENT` | `ExecutionIntentHandler`（仅 `with_execution=True` 时注册） |
| L2 等 | `FORECAST` 等 | 可观测/审计路径（总线存在；热路径仍以同步编排为主） |

### 6.4 已知耦合形态（审计/代码观察）

- `application ↔ layer5`、`application ↔ layer7` 存在互引；运行时多处以 lazy import 缓解
- OMS 与 Execution Adapter **同包**（`layer5_execution`），边界未在目录层硬化（GAP-008）

### 6.5 红线依赖（文档强制，代码主路径遵守意图）

来源：`engine-boundary-map.md` / ADR-0002：

- AI / Research / Signal → Broker（禁止）
- CLI → Broker 绕过 Policy（禁止）
- Research → OMS（禁止）
- Adapter 内 alpha / Policy 放行（禁止）

硬执行否决点在 `RiskEngine`（L5），而非 L4 `RiskAgent`。

---

## 7. 当前优势

以下条目均可在代码或已验收审计中找到对应证据（非口号）：

1. **AI Native 且有硬边界**  
   L4 多 Agent 合议 + Supervisor 合同化 `TradeIntent`；L5 `RiskEngine` 明确不可被 LLM 覆盖（Audit：AI Native Design 8.5）。

2. **TradeIntent 合同脊柱已物化**  
   `contracts/intent.py` 定义完整 Intent 模型；创建主路径在 `ExecutionSupervisorAgent.to_trade_intent`（相对「用评级文本下单」已形成边界）。

3. **分析与执行环境分离（Option A）**  
   README / ADR-0006：分析用 mainnet 真相；testnet/live 只切换执行适配。

4. **可替换执行后端**  
   paper / native / freqtrade 三路由在 `ExecutionPipeline._route_execution`；Freqtrade 为适配器而非大脑（ADR-0005）。

5. **CLI First 控制面完整**  
   `sig-forge` / `sf` 覆盖 analyze、trade、serve、watch、workflow、forecast、factor、admin、paper 等（Audit：CLI Design 8.0）。

6. **多层门禁**  
   DataGate、Layer health、live preflight、AlphaGate、OpsGate、Hard Risk、Approval、Freqtrade whitelist / native fallback —— 形成可叙述的防护纵深。

7. **扩展点丰富**  
   Research plugins、Forecast models、Data sources、Workflow nodes、ToolRegistry 均可注册（Audit：Extensibility 8.0）；符合 Plugin Everything 方向，尽管尚未统一 Plugin Engine。

8. **双轨可对照**  
   Analyze 线性服务 + Workflow YAML DAG + `workflow compare`，便于实验而不直接替换生产主路径（ADR-0009）。

9. **治理文档体系已落地（Phase 0）**  
   Constitution、ADR-0001–0012、engine-boundary-map、gap backlog、Phase1 plan —— 身份与红线可裁决，减少「做成 XX Plus」漂移。

10. **进化/Alpha 闭环具备代码入口**  
    `layer7_evolution`、admin alpha-report / ops-gate / fill-ingest、paper ledger 回灌路径在 README 与源码中存在。

---

## 8. 当前不足

仅列有代码缺失或官方 backlog 登记的项（`phase0-gap-backlog.md`、boundary map、源码结构）：

| 不足 | 证据 |
|---|---|
| **Portfolio 非一等引擎** | 无 `portfolio/` 包；语义分散在 PM Agent / factor portfolio_backtest / evolution alpha（GAP-004） |
| **OrderCommand 未物化** | `contracts/` 无该类型；Pipeline 直接 `TradeIntent` → `OrderResult`（GAP-001） |
| **OMS / Execution 同包** | 均在 `layer5_execution/`（GAP-008） |
| **Policy 无独立包** | Soft/Hard/Approval 分散；无 `src/sigforge/policy/` |
| **SignalBundle 等目标合同名未落地** | 边界图 Responsible 写 SignalBundle；代码为 `Forecast` / `StoredSignal` / bridge 行 |
| **TradingState 未一等** | 目标 NORMAL/REDUCING/HALTED；代码侧多见 `trading_halted: bool` 类标志（GAP-006） |
| **Plugin 生命周期未统一** | 多 Registry 并存（GAP-013） |
| **预交易拦截点未收敛** | 多 Soft/Hard 拦截点并存（GAP-009） |
| **OrderResult.success 语义偏窄** | 难表达六段生命周期（GAP-002） |
| **Intent 统一撤回 API** | 目标语义待确认/补齐（GAP-003） |
| **部分 Agent 定义未挂主路径** | 如 `FundamentalAgent` / `PsychologyAgent` 等存在于 agents 模块，主 orchestrator 未全部使用 |
| **EventBus 非热路径总线** | 主编排仍以 `AnalyzeService` 同步调用链为主；总线偏审计/执行订阅（Audit：Event Driven 6.5） |
| **RL 占位语义** | `layer7_evolution/rl/placeholder.py` 等明确非真实 RL |
| **编排面集中** | `application/factory.py` 承担装配与 AnalyzeService，体积与职责集中（Audit 称编排面过宽） |

---

## 9. 架构风险

| 风险 | 说明 | 相关依据 |
|---|---|---|
| **身份漂移** | 过度对齐 Nautilus/TradingAgents/Freqtrade 产品形态，稀释 Alpha OS 定位 | ADR-0001；GAP-015 |
| **AI 越权执行** | Tool/MCP/Workflow 节点若新增直连 Broker 路径，破坏宪法 | ADR-0002；`RiskEngine` 硬边界 |
| **执行器变大脑** | Freqtrade/适配器内嵌 alpha 或 Policy 放行 | ADR-0005；boundary 红线 |
| **双轨语义分叉** | Workflow `bridge_paper` 绕过完整 Pipeline/Risk；若误当生产路径会削弱门禁 | ADR-0009；GAP-011/012 |
| **合同链断层** | 缺少 OrderCommand / 生命周期六段，纸面与实盘成功语义易混用 | GAP-001/002/007 |
| **组合级能力真空** | Portfolio 非一等，系统偏单标 Intent，难支撑真正组合约束 | GAP-004；Phase1 plan |
| **拦截点过多且规则不一** | Soft→Hard 提升与 mode 规则未收敛，运维与审计成本上升 | GAP-009 |
| **概念同名多实现** | Signal/Risk/Portfolio 在 Agent、Hard Engine、Store、Bridge 多处语义重叠 | Audit「同名概念多实现」 |
| **application 环依赖与上帝装配** | 工厂/handler/worker 互引；后续改动易牵一发而动全身 | 代码 import 关系；Module Boundary First 规则 |
| **插件权限未统一** | Registry 分散可能导致扩展绕过声明式权限 | GAP-013 |
| **跨进程成交一致性** | Freqtrade 独立进程 + bridge + fill ingest；延迟/丢单/双写需严格运维纪律 | README live 流程；Audit Reliability 注释 |
| **大规模搬迁诱惑** | Phase 0 明确禁止为对齐目录而大重构；若忽视 ADR/小步演进，易引入回归 | `development.mdc`；ADR-0012；Phase1 非目标 |

---

## 附录 A：入口与命令速查（现状）

| 入口 | 目标 |
|---|---|
| `sig-forge analyze` | L1→L4 决策仪表盘（不执行） |
| `sig-forge trade … [--confirm]` | 分析 + L5 门控执行 |
| `sig-forge serve` | FastAPI + UI + 可选后台扫描 |
| `sig-forge workflow …` | YAML DAG 实验轨 |
| `sig-forge ask` / `news` / `brief` | 轻量只读 / 搜网 / 多币简报 |
| `uvicorn sigforge.api.app:app` | HTTP 替代启动 |
| Docker `sig-forge serve --host 0.0.0.0 --port 8000` | 容器默认 CMD |

## 附录 B：现状合同链 vs 目标合同链

| | 链 |
|---|---|
| **目标（spine）** | `TradeIntent → Policy → OrderCommand → OMS / Execution` |
| **现状（代码）** | `TradeIntent → (Data/Alpha/Ops Gate) → RiskEngine / Approval → OMS 或 SignalBridge → OrderResult` |

## 附录 C：证据索引

| 主题 | 路径 |
|---|---|
| 包版本/脚本 | `pyproject.toml` |
| 分层声明 | `src/sigforge/__init__.py`、各 `layer*/__init__.py` |
| Analyze/Trade 编排 | `src/sigforge/application/factory.py`、`trade_service.py` |
| TradeIntent | `src/sigforge/contracts/intent.py` |
| Hard Risk | `src/sigforge/layer5_execution/risk/engine.py` |
| OMS | `src/sigforge/layer5_execution/oms.py` |
| EventBus | `src/sigforge/core/event_bus/` |
| 引擎映射 | `docs/architecture/engine-boundary-map.md` |
| 差距登记 | `docs/architecture/phase0-gap-backlog.md` |
| 宪法 | `docs/architecture/constitution.md` |
| 审计评分 | `SigForge_Architecture_Audit.md` §评分表 |
| Phase 1 方向 | `docs/architecture/Phase1_Runtime_Citizens_Plan.md` |

---

## 附录 D：本文方法与边界

- **做了什么：** 基于 `src/sigforge` 包结构、关键类/入口、官方 boundary/gap/constitution/audit 交叉核对，描述**当前**架构。
- **没做什么：** 未修改任何业务代码；未把 Blueprint 目标态写成「已实现」；未对未引用符号做「将来会怎样」的推测。
- **更新建议：** 包结构或主调用链变更时，同步修订 §3–§6，并对照 `phase0-gap-backlog.md` 关闭/新增 GAP。
# SigForge Current Architecture

> **STATUS: SUPERSEDED / HISTORICAL（2026-09-01 注记）**
> 本文档描述 C1/C3/C4/C5 之前的架构快照，其中 `_route_execution`、`use_order_command`、`policy_spine_v1` 等符号与当前 master（`ef978c0`）**不一致**（见 §"执行"章节旧图）。
> 当前架构真相请以：
> - `docs/architecture/2026-08-25-current-architecture-guide.md`（C1 已更新，Policy Spine 唯一执行路径）
> - `docs/audits/2026-09-01-full-system-architecture-reassessment.md`（Full-System Re-Assessment）
> 为准。本文内容保留为历史记录，不重写；其内部表述不代表当前代码状态。
