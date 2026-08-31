# SigForge 当前架构全览（2026-08-25）

- 基线：`origin/master` @ `71eff76`（+ 本地 `a0a7244` 等，均为 docs/CI 变更）
- 目的：在大量迭代后，给出一份「当前系统到底长什么样、谁负责什么、怎么运转」的
  完整认知地图。不讨论目标态，只讲现状。
- 方法：实测模块统计 + CodeGraph 调用图 + 全部审计/收口证据交叉核对。

## 0. 一句话

SigForge 是一个「AI Native 的加密量化 Alpha 操作系统」：左边大脑做预测，右边大脑做
研究，多 Agent 议事产出 TradeIntent，然后经过策略/风险/审批/OMS 的**门控执行链**
真实下单，最后把成交/结果/归因回灌进化层。它**不是**单一策略脚本，**不是** LLM
自动交易按钮——AI 永远不能直接下单（ADR-0002/0205）。

## 1. 分层（L0–L7）

代码包按「层」组织，层间依赖方向严格向下：

| 层 | 包 | 干什么 |
| --- | --- | --- |
| L0 | `core` / `runtime` / `layer0_universe` | 配置/密钥/事件/观测/单实例锁/交易宇宙 |
| L1 | `layer1_data` | 行情数据 Hub（ohlcv/funding/OI/bookTicker/新闻/宏观） |
| L2 | `layer2_forecast` / `layer2_factor` / `layer2_graph` | 预测引擎、因子实验室、图特征 |
| L3 | `layer3_research` / `layer3_scenario` | 认知研究、情景模拟 |
| L4 | `layer4_decision` / `intelligence` / `layer6_memory` | 多 Agent 议事、工具、记忆 |
| L5 | `layer5_execution` | **冻结区**：风险/组合/审批/OMS/安全/真相/恢复/适配器 |
| L7 | `layer7_evolution` | Alpha 生命周期、认证、进化、归因 |
| 编排 | `application` | TradeService/AnalyzeService/factory/strategy_engine/pilot |
| 控制 | `cli` / `api` / `ui` / `tui` / `workflow` / `notifications` | 命令/HTTP/面板/旁路 |
| 横切 | `contracts` / `persistence` / `audit` / `plugins` | 契约、存储、审计、插件 |

实测规模（2026-08-25）：约 790 个 `.py`，最大三个包是 `layer7_evolution`（188 文件 /
29K LOC）、`application`（86/13.7K）、`layer5_execution`（73/10.7K）。

## 2. 四平面（治理视角）

除分层外，系统还按「平面」约束谁不能干什么：

| 平面 | 成员 | 约束 |
| --- | --- | --- |
| Control | cli/api/application/workflow/tui/ui | 只能编排，不得生成 Signal/下单 |
| Cognition | layer0–4 + memory | 只做数据/预测/研究/议事，不得碰 OMS |
| Policy | layer5 risk/portfolio/approval | 风控/组合/审批，不得直连交易所 |
| Execution | layer5 oms/exchange/bridge | 下单，不得预测市场/做第二本账 |
| Evolution | layer7 | 优化/进化，不得下单 |
| Cross-cutting | contracts/core/persistence/audit/plugins | 横切，不得拥有 Alpha 决策权 |

红线（违反即违规）：AI/研究/信号→Broker、CLI 绕过 Policy、研究→OMS、适配器内嵌
alpha 决策。

## 3. 契约脊（数据怎么流动）

核心对象按一条契约链流动：

```text
MarketSnapshot → ResearchEvidence → Prediction → AlphaAssessment → SignalBundle
  → TradeIntent → PolicyVerdict → OrderCommand → Order/Fill/Position
  → Outcome → EvolutionUpdate
```

实际落地时 TradeIntent 是核心：它携带 entry（市价/限价、比例/notional）、exit
（stop/take）、leverage、alpha_ref/signal_ref（归因）、有效期等完整字段。L5 之后
才有真实下单。

## 4. 权威模型（同一事实谁说了算）

系统强调「单一权威」：

| 事实 | 唯一权威 | 位置 |
| --- | --- | --- |
| 仓位大小（Hard Sizing Truth） | PortfolioEngine | layer5/portfolio |
| 订单/成交/持仓真相 | OrderManagementSystem | layer5/oms |
| venue 真相 | Binance adapter | layer5/exchange |
| 提交单飞行 | IntentSubmissionLedger | layer5/submission |
| 审批授权 | ApprovalManager（单胜者防重放） | layer5/approval |
| 安全状态 | SafetyStateMachine + KillSwitch + EmergencyFlatten | layer5/safety |
| 最终 flat | reconcile_execution（持仓+订单+成交三方） | layer5/truth |
| 账本/证据 | decision/submission/evaluation ledger | persistence |

「重复权威」是被审计反复排查过的点：执行事实无重复；只有 candidate 双 DTO
（FirstOrderCandidate vs StrategyCandidate）是已知治理债（post-freeze）。

## 5. 冻结区（Frozen Zone）

以下语义已冻结、不可随意修改（除非出现真实 correctness/safety defect 并经单独批准）：

- `layer5_execution/**`（risk/portfolio/approval/oms/safety/truth/recovery/exchange/
  bridge/fallback/submission）
- `core/config/binance_env.py`、`core/secrets`、`application/live_preflight.py`
- `config/small_live/`、`config/soak_demo/`
- 全部认证 Gate：22bps / 50 samples / confidence / regime / horizon / evidence scope
- `REAL_TRADING_ELIGIBLE` / `CERTIFIED_CANDIDATE` / R3 语义
- Pilot/HUMAN 与 Alpha evidence 的隔离（`is_strategy_alpha`）

## 6. 运行时入口

| 入口 | 干什么 | 能否交易 |
| --- | --- | --- |
| `sig-forge serve` | API/观测 runtime（/health /metrics /ui + 可选 alert watch） | 否（无交易循环，仅显式 POST /trade） |
| `sig-forge serve-trading --env mainnet --confirm-live` | 执行 runtime：live_preflight → single-instance → startup recovery → uvicorn | 仅显式入口，无自动下单 |
| `sig-forge trade SOL/USDT --live --confirm` | 单发分析+门控执行 | 是（HITL） |
| `sig-forge pilot request/confirm/exit --consent-real` | 人工执行测试挂载器（HUMAN intent） | 是（已 Mainnet 验证） |
| `sig-forge admin kill/flatten/ledger-reconcile` | 应急/对账操作 | 应急 |
| `sig-forge workflow run` | YAML DAG 实验旁路 | 仅 paper/shadow |

环境选择 fail-closed：无默认环境；demo/testnet 不读 mainnet key；classic testnet
已退役（rc=3）。

## 7. Alpha 生命周期（研究→候选→认证→…→进化）

```text
Research（R2/R3 窗口，真实 Binance 数据）
  → StrategyCandidate（evidence-gated）
  → certify_candidate（net CI low >= 22bps + >=50 OOS samples + positive net edge）
  → CERTIFIED_CANDIDATE（当前 = NONE）
  → P0-B evidence_provider（symbol→hypothesis binding + validate_alpha_evidence）
  → FirstOrderCandidate → candidate authorization（READY 才放行）
  → StrategyEngine.decide（认证/方向/仓位）
  → strategy_decision_to_intent → TradeIntent(market)
  → HITL → OMS → Binance → protection → exit → reconciliation
  → Outcome → Attribution → Evolution → 治理（advisory 人工门控）
```

关键现实：

- R3 = COMPLETED-NO-CANDIDATE；R4（动量族）也全负。
- 因此 Alpha 链在 `candidate_mainline_blocks_execution` 处正确 fail-closed。
- Pilot/HUMAN 路径是**执行层**的受控验证，不走 Alpha 链，不能被当作 Alpha evidence。

## 8. 真实交易执行路径（谁调用谁）

```text
TradeService.trade
  → AnalyzeService.analyze（L1→L4，产出 advisory intent）
  → candidate selection / authorization（certified 才继续）
  → StrategyIntentResolver → StrategyEngine → strategy_decision_to_intent（Alpha）
    或 PilotHarness → build_pilot_intent（HUMAN）
  → venue_gate / data_gate / ops_gate
  → ExecutionPipeline.propose → RiskGuard.pre → ApprovalManager（HITL）
  → confirm_and_execute → RiskGuard pre/size/post → Policy Spine（C1 后无条件）
  → PolicyVerdict → OrderCommand → OMS.execute_command（native）
  │   ├─ freqtrade backend → bridge enqueue（_queue_freqtrade_intent）
  │   └─ native fallback → NativeFallbackController → OMS.execute_intent（close-only）
  → Binance（client_order_id 幂等）
  → fill → position → protection（STOP+TP reduceOnly）→ reduce-only exit
  → reconcile_execution → ledger → outcome → attribution
```

> C1（2026-08-31，C1-FZ-001/002/003）：Policy Spine 是唯一 Pipeline 执行路径；
> legacy `_route_execution` / `use_order_command` / `policy_spine_v1` / `risk_split_v0` /
> `trading_state_v0` 旗标已退役；TradingState 恒携带；guard+spine 组合语义不变。
> `strategy_port_v0`（backtest-only）保留为独立实验生命周期，不随 C1 强制退役。

## 9. 数据与研究管道

```text
Binance（klines 月度归档 / FAPI funding / official bookTicker）
  → data/r3_window、data/ohlcv_history_phase13.db、S:/sigforge/r2_l1（L1 book ticker）
  → snapshot + sha256 指纹（防篡改）
  → build_causal_frame（backward-looking 特征：RSI/MOM/VOLB/FUND/regime）
  → evaluate_signal_array（purged OOS + embargo；t+1 open 进、t+1+horizon 出）
  → 18.1bps 成本 + per-bar funding + venue-verified spread
  → time-block bootstrap CI
  → alpha_validation（measurement_source="measured" 才进 evidence）
  → validate_alpha_evidence → AlphaEvidence → candidate → certification
```

已被 Reality Audit 确认：无 look-ahead、无 synthetic 混入、无 OOS 污染、cost 语义正确。

## 10. 关键状态机

- Approval：pending → confirmed/rejected/expired（单胜者，防重放）
- Order：pending → submitted → filled / partial / failed / cancelled / expired
- Safety：normal → halted（kill/flatten 驱动）
- Submission：pending → submitting → submitted / failed / unknown
- Alpha lifecycle：backlog → validating → passed → shadow → small_capital → production

## 11. 最近演化（为什么系统变成现在这样）

- **P0-B（57dfe58）**：production evidence provider 接入 trade 路径，symbol→hypothesis
  显式绑定，fail-closed。
- **entry 修复（e17c64d）**：Alpha 入场从「limit @ probability」修正为「market」，
  否则真实 Alpha 会下错价错量。
- **R3/R4 研究**：确认当前信号空间无 certified candidate；瓶颈是信噪比+成本。
- **收口**：SAFE_TO_FREEZE=YES；Frozen Zone 0 diff；执行面已 Mainnet 验证。

## 12. 当前系统状态（2026-08-25）

```text
SAFE_TO_FREEZE            = YES
EXECUTION_OS              = REAL_MAINNET_VERIFIED（Pilot）
CERTIFIED_CANDIDATE       = NONE（外部研究条件）
REAL_TRADING_ELIGIBLE     = FALSE
ALPHA_ENTRY_STATUS        = FIXED_AND_TEST_VERIFIED
FROZEN_ZONE               = INTACT
KNOWN_MUST_FIX            = NONE
```

## 13. CI / 部署

- GitHub Actions：test (3.11/3.12)、test-windows、live-mvp-hard-gate、gitleaks、
  dependency-audit。
- test 3.11/3.12 通过；dependency-audit 曾因 chromadb 1.5.9 的 3 个新 CVE 失败，
  已按既有豁免机制修复（server-only、SigForge 只用嵌入式客户端）。
- Docker：`docker compose up sigforge --build`；生产 overlay 非 root、只读 rootfs。

## 14. 概念速查

| 术语 | 含义 |
| --- | --- |
| TradeIntent | 决策层产出的唯一可执行意图（带 entry/exit/leverage/归因） |
| HITL | 每笔真实单需人工确认（approval 单胜者） |
| Frozen Zone | 已冻结的执行/安全/真相语义，不可随意改 |
| CERTIFIED_CANDIDATE | 通过 22bps+50+正净边缘认证的候选（当前无） |
| Pilot | 人工执行测试挂载器（HUMAN intent，不走 Alpha 链） |
| Alpha-driven | 认证候选驱动的完整认知→执行路径（当前阻塞于无候选） |
| OMS | 订单管理系统（下单/成交/持仓真相） |
| Reconciliation | 对账（OMS vs venue 三方，final flat 权威） |
| P0-B | 生产 evidence provider 接线（已完成） |

## 15. 如果你想快速上手

1. 读 `docs/architecture/constitution.md`（宪章）与 `docs/adr/README.md`（ADR 索引）。
2. 读 `README.md`（命令）与本文件（地图）。
3. 关键代码入口：`cli/main.py` → `application/factory.py`（装配）→
   `application/trade_service.py`（交易）→ `layer5_execution/pipeline.py`（执行）。
4. 冻结区只看不改；要加能力走 `layer7_evolution` 或 plugins/registry。
