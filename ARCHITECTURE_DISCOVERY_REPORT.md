# SigForge Architecture & Codebase Discovery Report

> 阶段: 只读架构侦察 (Phase 1: 认知与证据收集)
> 日期: 2026-08-12
> 基线: master @ 8f93593 (= origin/master, PR #13 合并后)
> 范围: 全仓库只读分析; 未修改任何源码/配置/数据库; 未 commit/push/merge
> 方法: 文档宪法 + Git 历史 + CodeGraph (20,277 节点 / 57,986 边, 索引最新) + Vulture + Semgrep + ast-grep + 引用核验 + pytest 收集

## 0. 执行摘要

SigForge 是一个 AI Native 加密量化交易操作系统 (Crypto Alpha OS): L0-L4 认知决策 (数据 → 因子/预测 → 研究 → 多 Agent 合议 → TradeIntent) → L5 受控执行 (Frozen Zone) → L7 进化闭环。当前真实状态是 MVP → Production Candidate 过渡期, 正在执行 P0-A..H 生产 alpha 管线 (最新合并 PR #13 已落地 P0-C/D/E/F)。

核心结论:

1. 生产关键路径清晰且受保护: TradeService → AnalyzeService → L4 Council → TradeIntent → ExecutionPipeline (propose→HITL→RiskGuard pre/size/post→OMS→Binance) → Fill → EvaluationLedger。L5 全部属于 Frozen Zone, 证据表明未被绕过 (create_entry_order 只存在于 protector/safety flatten/OMS/exchange 内部)。
2. 最大的架构问题是体积与职责膨胀, 不是功能缺失: layer7_evolution 从 M0 (2026-07-18) 的 3,648 行膨胀到 26,279 行 (约 100 个 alpha 模块); application/factory.py 1,993 行, cli/admin.py 4,460 行; layer5_execution/pipeline.py 1,286 行并累积约 20 个 *_v0 迁移旗标。
3. 包级循环依赖没有收敛, 反而扩大: M0 记录 16 包 SCC, 本次复测为 20 包 SCC; contracts (本应零外链的 cross-cutting 层) 现在反向依赖 layer1/2/3/7。
4. 死代码真实存在但被 whitelist 屏蔽: Vulture 裸扫 295 条, 其中约 245 条进了 vulture_whitelist.py; 核验后发现若干真死代码 (alpha/memory.py::death_ledger_by_measured_regime、training/artifact.py::patch_artifact_metadata、layer1_data/sources/macro_market.py::GlobalMacroSource、9 个无引用的 settings 字段), 另有若干 Frozen Zone 内疑似未用方法 (approval.ensure_confirmable、exchange/binance.py::client_order_id_for 等) — 这些只能标记, 删除前必须单独举证。
5. 重复实现集中在三类: 通知栈 (3 套)、风控/组合面 (L4 软风控 + L5 硬风控 + 6+ 个 risk 子模块 + L7 portfolio 体系)、SQLite 存储 (26 处手写 row_factory, 约 15+ 个独立 DB)。
6. 安全面干净: Semgrep p/security-audit 仅 5 条且全部在非生产脚本/工具路径; 自定义交易安全规则未发现 L5 外下单、kill switch 绕过、approval 绕过。CI 有 gitleaks + pip-audit 硬门。
7. code-review-graph 工具在本机未安装 (无命令、无 pip/npm 包、无 MCP); 本次以 CodeGraph impact/affected + 引用核验替代其"变更影响面"职能, 已在 §21 说明。

---

## 1. Project Constitution (项目宪法)

依据 docs/architecture/constitution.md (2026-07-17 硬性摘录)、docs/architecture/Architecture_Baseline.md (M0 Freeze)、Production_Architecture_Specification.md (2026-07-25 FROZEN)、CONTEXT.md、docs/adr/ (54 个 ADR) 与 README.md 整理。

### 1.1 身份声明

SigForge = AI Native 的加密量化操作系统。编排: 感知 → 研究 → 信号 → 决策 (TradeIntent) → 治理 (Policy) → 受控执行 → 进化 → CLI 操作面。一句话: 会研究、会评分、会门控、会执行、会学习的量化操作系统 — 不是单一策略脚本, 也不是 LM 自动交易按钮。

### 1.2 三条硬边界

1. AI 永不直接下单 (ADR-0002 / 0205)
2. 外部执行器永不成为大脑 (Freqtrade 等仅为可替换执行适配器, ADR-0005 / 0006)
3. 研究/分析行情与执行环境分离 (分析默认 mainnet 真相; paper/testnet/live 只改执行路径)

### 1.3 契约脊柱与政策序

TradeIntent → Policy → OMS / Execution

- TradeIntent 是认知侧可提交的最高决策契约, 不是 Order; 禁止用评级文本、聊天结论或 Signal 散文替代。
- 政策三层: Soft / Hard / Approval (ADR-0007); Policy 序 (目标态冻结): TradeIntent → Risk Pre → Portfolio Sizing → Risk Post → Approval → OrderCommand。
- 目标态 Contract Spine: MarketSnapshot → ResearchEvidence → Prediction → AlphaAssessment → SignalBundle → TradeIntent → PolicyVerdict → OrderCommand → Order/Fill/Position → Outcome → EvolutionUpdate。

### 1.4 双轨纪律 (ADR-0009)

- Analyze 路径 = 生产主路径; Workflow = 实验旁路; 未达 parity 前 Workflow 不得写 live OrderCommand。
- workflow/nodes/bridge_paper.py (mode=paper) 是文档化的旁路: 跳过完整 ExecutionPipeline/RiskEngine, live 在节点内禁止。

### 1.5 权威序

Accepted ADR > Constitution / trade-intent-spine & execution-lifecycle > Language Pack > Blueprint > 旧 docs

### 1.6 红线 (Forbidden)

| 红线 | 说明 |
|---|---|
| AI / Research / Signal → Broker | 绕过 Policy, 宪法禁止 |
| CLI → Broker | 控制面不可旁路 |
| 评级散文替代 TradeIntent | 决策契约不可降级 |
| 默认分布式 Agent Swarm | 拒绝无边界协作网 |
| 超低延迟撮合内核为产品中心 | 非产品定位 |
| Phase 0 大规模模块搬移式重构 | 本阶段禁止 |
| 外部执行器拥有 alpha 决策权 | 适配器不是大脑 |

### 1.7 成熟度阶梯 (FROZEN)

MVP → Production Candidate → Personal Production Grade → Small Prop Desk Grade → Institution Grade (Out of Scope)。冻结评估: MVP → Production Candidate 过渡; 尚未达到 Personal Production Grade; 首笔真实资金需 P0-A..H 全绿 + 用户显式授权。

### 1.8 领域语言 (CONTEXT.md 摘录)

- Alpha Hypothesis: 可证伪 Alpha 主张, 五要素 (来源/方向/regime/可证伪 IC 区间/失效条件)
- AlphaScorecard: Alpha 验证单一真相面 (IC/IC_IR/Sharpe/MaxDD/Calmar/Stability/Decay)
- Governance Gate: backlog → validating → passed → shadow → small_capital → production (任一不过 killed)
- Regime: event_risk / high_volatility / trending / ranging; 三处检测实现须收敛为单一真相源 (ADR-0302/0308)
- Hard Sizing Truth: PortfolioEngine (L5 Policy 段) 是仓位唯一真相面 (ADR-0304)
- Frozen Zone: Execution Truth / OMS Contract / Risk Gate / Safety State Machine / Fill-Outcome 链路, AAE Phase 不得改写语义
- strategy_source: TradeIntent/Outcome 的策略归因标签 (ADR-0305)
- AAE Phase: Adaptive Alpha Engine Phase (原 Phase 3), 目标是裁判与记分牌

---

## 2. Git / Branch / Baseline

| 项 | 状态 |
|---|---|
| 当前分支 | master (与 origin/master 同步) |
| HEAD | 8f93593 — Merge PR #13 (codex/production-alpha-pipeline → master) |
| 最近合并 | 123 文件 / +15,026 行: Wave I/L/M/N 生产 alpha 管线 + P0-C/D/E/F |
| 工作区 | 无已跟踪修改; 仅未跟踪: docs/superpowers/audits/, 5 份 plans, global-packages.txt |
| stash | 3 条 (soak docs WIP / ops status / M1-M5 PEW wiring 冻结金链) |
| 本地分支 | master + 14 条 feature 分支 (codex/e0-p1-hardening、codex/production-alpha-pipeline 等) |
| 远端分支 | 10 条 (soak、b3b4、wave-g-a/i/j、feature/data-gate-open-quality 等) |
| worktrees | .worktrees/ 下 24 个 (多为陈旧实验分支: m2-event-*, wave-*, sprint-* 等) |
| CI | .github/workflows/ci.yml: test (3.11/3.12)、test-windows、live-mvp-hard-gate (T0/T1/T3 硬门)、gitleaks、dependency-audit (pip-audit, 豁免 PYSEC-2026-311) |

### 2.1 最近主要 Wave / Phase 轨迹

Wave G-A (universe/factor) → Wave I/J (生产 alpha 治理) → Wave K (authority/runtime 接缝) → Wave L/M/N (combination/readiness/learning loop) → P0-A..H (production alpha P0 路线图, DRAFT)

已有**一轮架构精简先例**: 6b82c09 "refactor(p4): remove dead code per architecture simplification plan" (删除 onchain_composite.py、feature_drift.py、plugins/sdk/{config,events,logging,metrics}.py、plugins/tiers.py); 37d571e 把 regime wrappers 收敛进 engine_v2、通知收敛进 tools/ops; 47aeb1b 删除 placeholder 存根; 0d18527 删除 Coinglass/Glassnode。

---

## 3. Repository Map

| 目录 | 文件数 | 规模 | 说明 |
|---|---|---|---|
| src/sigforge/ | 691 个 .py | 88,026 行 | 产品代码 (单一包) |
| tests/ | 635 个 .py | 69,958 行 | 测试; .venv 下收集 3,947 个测试 (3 个 deselected, 0 收集错误) |
| config/ | 27 个文件 | ~0.1 MB | 主配置 + 3 组 profile 副本 (small_live/soak_demo) + cloud + 2 个 example |
| docs/ | 400 个文件 | 7.6 MB | 宪法/ADR/架构规格/ops runbook/superpowers 计划与审计 |
| scripts/ | 75 个文件 | 0.8 MB | exit-gate 脚本、cron、soak/ops 驱动、p0 脚本 |
| tools/ | 12 个文件 | 0.2 MB | ops 工具 (notify/health/dashboard) |
| data/ | 25,344 个文件 | 423 MB | gitignored; 模型/特征/DB/exit-gate 历史目录 |
| freqtrade/ | 5 个文件 | 2.5 MB | 外部执行器适配 (strategy + bridge lib + config) |
| .github/ | 1 个工作流 | — | CI (5 jobs) |
| 根目录杂项 | — | — | 3 份架构大文档、Dockerfile、docker-compose (yaml/yml)、vulture_whitelist.py、3 个 sqlite/db 工件 (gitignored) |

入口点:

- sig-forge → sigforge.cli.main (argparse 根命令: analyze/trade/forecast/factor/scan/candidate/universe/workflow/paper/tools/agent/trace/decision-replay/alpha/admin)
- sf → sigforge.cli.sf:main (兼容别名)
- Dockerfile CMD → sig-forge serve --host 0.0.0.0 --port 8000
- API → sigforge.api.app (FastAPI, CodeGraph 索引 51 条 route)

---

## 4. Module Map (当前实测 LOC)

复跑 scripts/_m0_dep_scan.py (2026-08-12), 与 M0 基线 (2026-07-18) 对比:

| 包 | 当前 LOC | M0 LOC | 变化 | 分配平面 |
|---|---:|---:|---:|---|
| layer7_evolution | 26,279 | 3,648 | x7.2 | Evolution |
| application | 12,149 | 5,667 | x2.1 | Control |
| cli | 12,012 | 4,975 | x2.4 | Control |
| layer5_execution | 11,082 | 2,772 | x4.0 | Execution+Policy (Frozen) |
| layer2_forecast | 7,737 | 4,272 | x1.8 | Cognition |
| layer1_data | 7,627 | 6,537 | x1.2 | Cognition |
| layer4_decision | 6,086 | 3,730 | x1.6 | Cognition |
| layer2_factor | 3,553 | 2,273 | x1.6 | Cognition |
| core | 3,502 | 2,351 | x1.5 | Cross-cutting |
| persistence | 1,874 | 598 | x3.1 | Cross-cutting |
| api | 1,517 | 1,079 | x1.4 | Control |
| contracts | 1,447 | 129 | x11.2 | Cross-cutting (脊柱已成型) |
| workflow | 1,105 | 1,068 | = | Control (实验旁路) |
| intelligence | 958 | 958 | = | Cognition |
| layer3_research | 897 | 831 | = | Cognition |
| layer6_memory | 792 | 535 | x1.5 | Cognition |
| plugins | 681 | — | 新 | ? (未分配) |
| notifications | 541 | 215 | x2.5 | Control |
| layer0_universe | 427 | 407 | = | Cognition |
| runtime | 326 | — | 新 | Control (WP-02 服务) |
| layer2_graph | 254 | 254 | = | Cognition |
| tui | 189 | 189 | = | Control |
| layer3_scenario | 177 | 177 | = | Cognition |
| audit | 171 | 71 | x2.4 | Cross-cutting |
| ui | 8 | 8 | = | Control |

信号: 增长集中在 layer7_evolution (alpha 治理 sprawl)、layer5_execution (Frozen Zone 硬能力扩充, 合理但需控复杂度)、contracts (脊柱类型补齐, 健康)、application/cli (God Object 恶化)。

---

## 5. Architecture Layers (实际分层)

以代码事实为准 (2026-08-11 接管审计 + 本次 CodeGraph/源码核验), 实际包结构与目标四平面+Cross-cutting 的映射:

```text
L0  Infrastructure / Runtime
    core/config (settings/binance_env/bootstrap/center/proxy) · core/secrets
    application/factory.py (装配) · application/profile_router · runtime/ (single-instance/NSSM)
    layer0_universe (universe 服务)

L1  Data / Ingestion
    layer1_data (hub + 12+ 数据源: ohlcv/funding/OI/liq WS/orderbook/onchain/news/macro/ETF/DeFi/social)
    application/data_gate.py · layer_health.py · snapshot_guard · feature_store

L2  Feature / Factor / Prediction
    layer2_factor (factor lab: engine/ic/panel/decay/leaderboard/mining/orderbook)
    layer2_forecast (ForecastEngine: heuristic/structural/ml-direction/kronos/timesfm/chronos2 + regime + ensemble)
    layer2_graph (graph factors)

L3  Research / Scenario
    layer3_research (ResearchEngine + plugins) · layer3_scenario · intelligence (news/tools)

L4  Decision / Council
    layer4_decision (analyst → debate → supervisor → PM → TradeIntentBuilder; JsonAgentRunner + M5 runtime facade)
    layer6_memory (chroma/RAG) · layer7 alpha 决策接入 (gate/decision_service/fusion/sizing/provenance)

L5  Risk / Portfolio / Execution (FROZEN ZONE)
    layer5_execution: risk/ (engine/guard/limits/rules/actions/capital_guard/circuit_breaker) · risk_state/
    portfolio/engine.py (PortfolioEngine+PositionSizer = Hard Sizing Truth)
    approval.py + approval_policy.py · oms.py · order_command_factory.py
    safety/ (kill/flatten/machine/state/store/gate) · truth/ (startup/reconciliation/verified)
    recovery/ (fill_recovery/position_sync/ledger_recovery/fill_correction)
    exchange/ (binance/fake/base/execution_quotes) · bridge/ (freqtrade/paper) · fallback/ (native close-only)
    submission/ledger.py · ops/ (service/runner/health/incident/escalation/notifier)

L6  OMS / Venue / Truth (Frozen 语义)
    layer5_execution/oms.py + truth/ + persistence (sigforge.db, submission ledger)

L7  Evidence / Audit / Governance
    layer7_evolution (26K LOC): alpha/ (gate/scorecard/cycle/hypothesis/claim/authority/combination/learning)
    promotion/ · bandit/ (observe-only) · rl/ (占位) · shadow_* · optimizer · attribution
    persistence/ (decision_ledger/event_store/repository/signal_store/replay) · audit/ · notifications/
```

平面归属 (M0 Freeze + 复测):

| 平面 | 包 | 职责 | 约束 |
|---|---|---|---|
| Control | cli/ api/ application/ tui/ ui/ workflow/ runtime/ | 入口+编排 | 不得生成 Signal、不得改 Risk、不得建 Order/绕过 Policy |
| Cognition | layer0-4/ intelligence/ layer6_memory/ | 数据、研究、预测、alpha、信号、AI | 不得调 Broker、不得持有 OMS 真相 |
| Policy | layer5_execution/risk/ risk_state/ portfolio/ approval | 风控、组合、审批 | 不得直连 Exchange |
| Execution | layer5_execution/oms.py exchange/ bridge/ fallback/ | OMS+适配器 | 不得预测市场、不得做第二本账 |
| Evolution | layer7_evolution/ | 优化、进化 | 不得下单 |
| Cross-cutting | contracts/ core/ persistence/ audit/ plugins/ | 契约、总线、存储、审计 | 不得拥有 alpha 决策权 |

---

## 6. Production Critical Path (生产关键路径)

### 6.1 主交易链路 (代码验证)

```text
POST /trade (api/app.py) | CLI `sig-forge trade` | scripts/native_soak_trade.py
   ↓
TradeService.trade (application/trade_service.py)
   ↓
AnalyzeService.analyze (application/factory.py 内):
   L1 snapshot → L2 forecast/factor → L3 research → L4 council (analyst→debate→supervisor→PM)
   → (profile alpha_runtime_enabled 时) production provider → resolver (shadow) → authority
   → run_alpha_gate (edge 默认 forecast 发起式) → run_alpha_decision (audit_only)
   ↓
_record_analysis_decisions → DecisionLedger (PREDICTION / TRADE_INTENT)
   ↓
ExecutionPipeline.propose (pipeline.py:1079) → HITL approval (PendingApproval)
   ↓
confirm_and_execute (pipeline.py:1227)
   → run_protector → approval.confirm → _guard_pre_size_post
       (RiskGuard.pre → PositionSizer → RiskGuard.post)
   → _route_execution → OMS.execute_command → Binance adapter → OrderResult
   ↓
_record_fill → oms.record_fill → native_alpha_projection → EvaluationLedger (live_alpha)
   ↓
DecisionLedger (ORDER_RESULT / OUTCOME)
```

CodeGraph 佐证: TradeService callers = api/app.py + cli/trade.py + native_soak_trade.py + 测试 (11 处); confirm_and_execute callers = backtest_spine + confirm_outcome + trade_service + 集成测试; RiskEngine callers = 20 (guard + 大量测试); OMS.create_order callers = 9 (全部在 layer5 内部 + 测试); 改 ExecutionPipeline 影响 205 个符号。

### 6.2 运行时入口

| 入口 | 行为 | 证据 |
|---|---|---|
| sig-forge serve | API/观测 runtime: /health /metrics /ui /docs + 心跳文件 + 可选 alert watch (只发分析/告警) + freqtrade fill-ingest; 无 trading loop、无自动 TradeIntent、无自动下单、不启动 Startup Recovery | runtime-status.md + api/app.py |
| sig-forge serve-trading --env demo/testnet/mainnet | 执行 runtime: trading profile 校验 → 环境解析 (fail-closed) → single-instance 锁 → ExecutionTruthStartup (fill recovery → position sync → reconciliation) → 周期 reconciliation/fill recovery/truth healing/risk halting; 显式 HITL | cli/analysis.py:252-384 + trading_runtime.py |
| sig-forge trade --confirm | 分析 + L5 门控执行 (TTY 可交互 y/N; 权威仍是 approval_id) | README |
| workflow run / bridge_paper | 实验旁路; mode=paper 允许, live 禁止 | ADR-0009 + workflow/nodes/bridge_paper.py |

### 6.3 生产主路径 vs 旁路/能力

| 路径 | 状态 | 备注 |
|---|---|---|
| analyze/trade 主链 | authoritative | 唯一可写 live 的路径 |
| Freqtrade bridge | supporting | 外部策略读 bridge 信号; fill 回灌 ledger; 第二账本风险已文档化 |
| Native fallback | supporting (close-only) | native_fallback.allow_open=false 默认; 新开仓拒绝写 audit |
| workflow bridge_paper | optional / legacy track | 实验; 不得 live |
| Startup Recovery / ExecutionTruthStartup | capability (未接入 serve; serve-trading 已接入) | 生产能力, 保留 |
| kill switch / emergency flatten / protector | capability (Frozen) | 应急路径, 必须保留 |
| alpha runtime (provider→resolver→authority) | 接线但休眠 | small_live 无 alpha_registry.db; expected_edge_bps=None; P0-B 待激活 |
| bandit / rl / shadow_* | optional (observe-only / OFF) | ADR-0303; bandit_enabled 默认 OFF |
| optimizer | optional (dry-run) | optimizer_auto_apply 默认 false |
| M2 event backbone (command_bus/ledger_projector/schema_registry) | 接线但默认 OFF | 三个旗标默认 False; 生产仍是同步 import 调用 |
| strategy_port_v0 | optional (experimental) | 唯一消费者 BacktestSpineRunner; 默认 OFF |

---

## 7. Symbol / Call / Dependency Graph

CodeGraph 索引: 1,396 文件 / 20,277 节点 / 57,986 边 / 7,035 import / 6,867 function / 2,631 method / 1,276 class / 51 route。索引与磁盘一致 (Index is up to date)。

包级 import 边 (复测 _m0_dep_scan.py, 节选):

| 源包 | 目标包 (顶层) |
|---|---|
| application | cli, contracts, core, intelligence, layer0..7, notifications, persistence, plugins |
| cli | api, application, audit, contracts, core, intelligence, layer0-7, notifications, persistence, runtime, tui, workflow |
| layer4_decision | contracts, core, intelligence, layer1_data, layer2_forecast, layer3_*, layer6_memory, layer7_evolution, persistence, plugins |
| layer5_execution | application, audit, contracts, core, layer2_factor, layer7_evolution, persistence |
| layer7_evolution | application, contracts, core, intelligence, layer1_data, layer2_*, layer3_research, layer4_decision, layer5_execution, layer6_memory, notifications, persistence |
| contracts | layer1_data, layer2_forecast, layer3_research, layer7_evolution (外链违规) |
| plugins | core, layer2_forecast, layer3_research, layer7_evolution |

关键调用链证据 (CodeGraph):

- ExecutionPipeline: 205 个受影响符号; 自身 1,286 行, 含 propose/confirm_and_execute/reject/list_pending/_route_execution/_execute_via_policy_spine/_execute_via_order_command/_queue_freqtrade_intent/_evaluate_fallback/_record_fill 等 40+ 方法。
- RiskEngine: 20 个 caller (guard.py + 测试); RiskGuard 是其外层。
- OMS.create_order: 9 个 caller, 全部在 layer5 内部 (binance adapter 的 create_entry_order/create_stop_loss/create_take_profit + oms 内部 execute_intent/_execute_reverse/_submit_exit_order/execute_reduce_only_close)。
- TradeIntent: 178 个 caller — 全库最高 fan-in 契约类型。

---

## 8. High Fan-in / Fan-out 模块

顶层包 fan-in (被谁导入):

| 包 | fan-in | 判断 |
|---|---:|---|
| core | 16 | 基础设施核心骨架, 最高 fan-in, 绝对核心 |
| layer1_data | 10 | 数据平面核心 |
| layer2_forecast | 9 | 预测核心 |
| layer7_evolution | 9 | 进化/治理核心 (且 LOC 最大) |
| application | 8 | 控制面中枢 |
| contracts | 8 | 契约脊柱 (应保持零外链) |
| layer4_decision | 7 | 决策核心 |

顶层包 fan-out (导入谁):

| 包 | fan-out | 判断 |
|---|---:|---|
| layer4_decision | 11 | 决策层依赖面最宽 (含 layer7) |
| layer3_research | 7 | 研究依赖面宽 |
| layer2_factor | 7 | 因子层含 layer5_execution (平面违规) |
| cli/application | 18-20 | God 装配/入口 |

文件级: application/factory.py (1,993 行, ~20 个顶层 import) 是全库装配 hub; cli/admin.py (4,460 行) 是运维命令 hub; layer7_evolution/alpha/runtime_factory.py (334 行) 是 alpha 运行时装配 hub。

---

## 9. Circular Dependencies (循环依赖)

**20 包强连通分量 (SCC)** (M0 为 16 包, 未收敛反而扩大):

```text
api, application, audit, cli, contracts, intelligence, layer0_universe, layer1_data,
layer2_factor, layer2_forecast, layer3_research, layer3_scenario, layer4_decision,
layer5_execution, layer7_evolution, notifications, persistence, plugins, tui, workflow
```

新增违规:

- contracts → layer1_data / layer2_forecast / layer3_research / layer7_evolution: cross-cutting 层反向依赖认知/进化层 (M0 时 contracts 零外链)。根因: 适配器函数 (contracts/adapters/forecast_to_prediction.py 等) 直接 import 各层类型而非走协议。
- plugins → layer7_evolution: 插件宿主依赖进化层。
- 已知平面违规仍在: cli → layer5_execution (控制面拥有执行内部); layer2_factor → layer5_execution (whitelist 位置不当, M0 已记录)。
- 缓解: 大量 lazy import (factory.py、registry.py 等) 避免运行时炸裂, 但不消除架构环。

---

## 10. Dead-Code Candidates (死代码候选, 分级)

判定体系: Level 0 工具标记 → Level 1 无引用 → Level 2 运行时不可达 → Level 3 历史淘汰 → Level 4 可安全删除。以下仅为候选, 达到 Level 4 才建议删除。

### 10.1 已达 Level 1-2 (无引用, 不在生产/CLI/测试调用路径)

| 候选 | 位置 | 证据 | 级别 | 建议 |
|---|---|---|---|---|
| death_ledger_by_measured_regime | layer7_evolution/alpha/memory.py:400 | 全库无引用 | L1-2 | DELETE (可并入 death_ledger_by_regime) |
| patch_artifact_metadata | layer2_forecast/training/artifact.py:94 | 全库无引用; 且做 joblib 读改写往返 (元数据风险) | L1-2 | DELETE |
| write_universe | layer2_factor/universe.py:105 | 仅测试引用 | L1-2 | DELETE |
| iter_environments | core/config/binance_env.py:212 | 全库无引用 | L1-2 | DELETE (Frozen Zone 外) |
| GlobalMacroSource | layer1_data/sources/macro_market.py:10 | 仅自身定义; 已被 whitelist 屏蔽 | L1-2 | DELETE |
| IsolationReport | application/data_isolation.py:107 | 全库无引用 | L1-2 | DELETE |
| get_logger | core/observability/logging.py:16 | 仅自身+测试 | L1-2 | DELETE |
| runtime_score | layer7_evolution/alpha/runtime_score.py | src 内零引用 | L1-2 | DELETE 或 INVESTIGATE |
| authority_comparison | layer7_evolution/alpha/authority_comparison.py | 无生产消费者 (仅测试) | L1-2 | 影子接缝, 无消费者 → INVESTIGATE |
| combination_comparison | layer7_evolution/alpha/combination_comparison.py | 无生产消费者 (仅测试) | L1-2 | 影子接缝, 无消费者 → INVESTIGATE |

### 10.2 已确认的无引用 settings 字段 (死配置)

`legacy_blend_core`、`legacy_blend_context`、`walk_forward_min_win_rate`、`walk_forward_max_std`、`alerts_path`、`mine_ingest_default`、`council_enabled`、`ticker_cache_ttl_sec`、`joint_training_enabled`、`lag_confidence_floor` — 除 settings.py 定义外无任何引用 (rg 全库核验)。建议在架构精简阶段随 settings 清理一并删除, 并跑一次 pytest 确认无回归。

### 10.3 Frozen Zone 内疑似未用 (只标记, 不删)

| 候选 | 位置 | 说明 |
|---|---|---|
| ensure_confirmable | layer5_execution/approval.py:103 | Approval 语义方法; 可能被确认路径间接使用 |
| client_order_id_for | layer5_execution/exchange/binance.py:206 | 幂等 client order id 生成; 有专门测试 (test_binance_client_order_id_idempotency.py) |
| should_escalate | layer5_execution/risk/circuit_breaker.py:31 | 熔断升级判断 |
| SAFETY_STATE_KEY | layer5_execution/safety/store.py:13 | safety state 存储键 |
| SEV3 | layer5_execution/truth/reconciliation.py:22 | 对账严重级常量 |
| get_fill_correction | persistence/repository.py:492 | 修复关联查询; reconciliation 领域 |

以上全部位于 Frozen Zone, Vulture 标记仅作线索; 删除前必须逐条证明 (调用链+测试+运维 runbook 三重核验), 否则 KEEP。

### 10.4 whitelist 分析

- vulture_whitelist.py 共 245 条 (function 56 / variable 94 / method 45 / attribute 35 / class 13), 裸扫共 295 条。
- 多数是合理的框架误报: FastAPI route 装饰器 (app.py 35 条)、Textual (tui/app.py)、freqtrade IStrategy 钩子、sqlite row_factory、Pydantic 字段、pytest fixtures。
- 但 whitelist 同时屏蔽了真死代码 (GlobalMacroSource、PublicBinanceFundingSource、OpenBBMacroProvider、get_logger、iter_environments、backtest_derivative_series 等) — 建议把 whitelist 拆成 "framework-ok" 与 "suspect" 两类, suspect 类逐条核验。

---

## 11. Duplicate-Code Candidates (重复实现)

| 关注点 | 当前实现 | 目标所有者 | 冲突 |
|---|---|---|---|
| 通知 | notifications/feishu.py (FeishuNotifier) + layer5_execution/ops/notifier.py (Alert/Notifier Protocol/FileNotifier) + tools/ops/notify.py (OpsNotifier + SMTP) + scripts/ops/watchdog.py | 单一 channel 抽象 | 3+ 套通知栈, 语义与格式重复 |
| 风控 | L4 RiskAgent (软) + L5 risk/ (engine/guard/limits/rules/risk_rules/actions/capital_guard/exposure/circuit_breaker/sizing/decision) + risk_state/ + data_gate/ops_gate/alpha_gate | Policy 硬风控 + AI 软建议 | soft/hard 命名碰撞 + 多重门禁叠加 |
| 组合/仓位 | L5 portfolio/engine.py (PortfolioEngine+PositionSizer) + L4 portfolio_advisor + L7 portfolio_advisory.py / portfolio_governance.py / capital_allocator.py / shadow_portfolio.py / alpha/portfolio.py | PortfolioEngine (Hard Sizing Truth) | 软组合建议多套并存 |
| Alpha 决策 | alpha/decision_service.py + decision_gateway.py + decision_approval.py + 入口 fusion/sizing/provenance | Alpha 决策链 | 决策模块三分 |
| Alpha 循环 | alpha/loop.py + learning_loop.py + learning_driver.py + learning_triggers.py + layer7/alpha_feedback_loop.py | Learning Driver | 4-5 个 loop 语义 |
| Alpha readiness | readiness_authority / runtime_readiness / campaign_readiness / operational_readiness / production_readiness / combination_readiness + authority.py | 收敛为 1-2 个权威门 | 6+ 个 readiness 模块, 全部经 cli/admin 运维命令接入 |
| Alpha closure | alpha/closure.py + factor_closure.py + generation_closure.py (+ outcome_closure 语义) | Closure 统一链 | 3+ 个 closure |
| Scorecard | alpha/scorecard.py + bandit/scorecard.py + alpha/runtime_score.py | AlphaScorecard 单一真相 | 3 个 scorecard |
| SQLite 存储 | 26 个模块手写 row_factory=sqlite3.Row + 约 15+ 个独立 DB 文件 | persistence/ 共享 helper | 样板重复 + 真相碎片 |
| 契约适配 | contracts/adapters/ 6 个文件 (forecast_to_prediction/policy_partial/policy_verdict/risk_to_verdict/research_to_evidence/trade_outcome_to_outcome) | 脊柱类型直接流转 | 适配器层可选精简 |
| Replay | persistence/replay/ + analysis_trace replay + OHLCV replay-backtest + decision_replay | Decision Replay Engine | 4 种 "replay" 语义 (M0 已记录) |
| Regime | regime_engine_v2 + regime_router + regime_shadow + layer4 regime 接入 | Regime 单一真相 (ADR-0302/0308) | 三处检测实现 |

---

## 12. Legacy-Code Candidates (历史遗留)

| 候选 | 证据 | 建议 |
|---|---|---|
| docker-compose.yaml | 文件头自声明 DEPRECATED (2026-08-07), 用 docker-compose.yml | DEPRECATE/DELETE (确认无人用后) |
| config/sigforge_m2.example.yaml | M2 时代样例 (market_data: 结构已不存在), 无引用 | DELETE |
| config/sigforge.example.yaml | 仅 7 行骨架 vs sigforge.yaml 424 行, 严重漂移 | 重生成或删除 |
| BINANCE_API_KEY/SECRET 兼容键 | .env.example + integrations.yaml 标记 LEGACY mainnet-only compat; demo/testnet 不读 | 保留 (兼容), 但降级为明确 legacy |
| cli/main.py 向后兼容 re-export | register_admin_parsers/dispatch_admin 双别名 + register_admin_parsers(legacy=True) | SIMPLIFY (确认无外部消费者后) |
| config/soak_testnet | 已归档 data/archive (commit 1176e94) | 不恢复 |
| .worktrees/ 24 个 | 陈旧实验分支工作树 | 用户侧清理 (不属于代码) |
| 根目录 tradesv3.sqlite/liquidation_rollup.db/not_a_panel.db | 运行/测试残留 (gitignored) | 用户侧清理 |
| strategy_port_v0 | 实验接缝, 唯一消费者 BacktestSpineRunner, 默认 OFF | 保留 (实验轨道) 或收敛 |
| M2 event backbone (command_bus_v1/ledger_projector_v1/schema_registry_strict) | 三个旗标默认 False; 生产走同步 import | 保留待激活; 若长期不用则评估删除 |

---

## 13. Over-Engineering Candidates (过度工程化)

| 候选 | 位置 | 证据 | 删除是否降复杂度? | 是否损失真实能力? |
|---|---|---|---|---|
| God assembly | application/factory.py (1,993 行) | M0 927 行 → 现在 1,993; ~20 顶层 import | 是 (拆为组装器/工厂组) | 否 |
| God CLI | cli/admin.py (4,460 行) + cli/alpha.py (1,593) | 运维命令堆积 | 是 | 否 |
| 并行执行路径 | pipeline.py (1,286 行): _execute_via_policy_spine + _execute_via_order_command + _route_execution + _queue_freqtrade_intent + _evaluate_fallback | 5 条执行路径并存 | 是 (收敛路由) | 需谨慎 (均为能力) |
| v0 旗标堆积 | pipeline __init__ 约 20 个 *_v0 旗标 (use_order_command/policy_spine_v1/risk_split_v0/trading_state_v0/oms_lifecycle_v0/fill_immutable_v0/approval_expired_v0/kill_switch_v0/execution_quote_v0/recovery_v0/protector_stops_v0/risk_rules_v0/ops_block_open_v0/submission_ledger_v0 等) | 迁移旗标长期不收敛 | 是 | 需逐旗标证明默认关闭且无激活计划后删 |
| alpha readiness 家族 | 6 个 readiness 模块 | 全部只经 cli/admin 运维命令 | 是 | 需合并语义 |
| 插件 SDK 生命周期 | plugins/sdk/base.py + lifecycle.py (on_load/on_activate/on_deactivate/on_unload) | 空钩子 | 是 | 待确认插件生态 |
| L4 M5 runtime 子模块 | runtime/{drift_controls,version_pinning,tool_gateway,negative_paths,trace_sink} | 外部引用基本只有测试 | 是 | 需确认 facade/认知事件流是否依赖 |
| 双总线 | core/event_bus/ + core/events/commands + schema_registry + envelope 校验 | 默认 OFF | 是 (若长期不激活) | 需确认 |
| 手写 SQLite 样板 | 26 处 row_factory | 无共享 helper | 是 | 否 |

---

## 14. Configuration Duplication (配置重复)

| 组 | 文件 | 状态 |
|---|---|---|
| 主配置 | config/sigforge.yaml (424 行, testnet profile) | 权威 |
| Profile 副本 | config/small_live/ + config/soak_demo/ 各含 sigforge.yaml + regime_models + regime_weights + risk + 3 个 agent JSON | 整份复制, 漂移风险高; small_live 与 soak_demo 版本差异靠人工同步 |
| 云端推荐 | config/sigforge.cloud.yaml | 与主配置重复 (live_capital 100-500 等差异) |
| 样例 | sigforge.example.yaml (7 行) + sigforge_m2.example.yaml (M2 时代) | 严重漂移/过期 |
| 注册表 | config/integrations.yaml | 唯一元数据源 (好) |
| 死字段 | settings.py 中 10 个无引用字段 | 见 §10.2 |
| 环境键 | .env.example: BINANCE_API_KEY 等 legacy 键 + BINANCE_DEMO_*/MAINNET_* | 明确分层, 合规 |

建议: 以 integrations.yaml + sigforge.yaml 为单一真相; profile 差异用 overlay (仅差异文件) 而非整份副本; 删除过期样例。

---

## 15. Data / Truth Ownership Map (数据与真相归属)

| 真相域 | 权威所有者 | 存储 | 状态 |
|---|---|---|---|
| Execution Truth | layer5_execution/truth/ (startup/reconciliation/verified) + OMS | sigforge.db (orders/fills/positions) + submission_ledger | Frozen; serve-trading 已接入 |
| 仓位真相 | OMS (Position Manager) | sigforge.db | Frozen; PositionSync 校验 venue |
| 订单真相 | OMS + submission ledger | sigforge.db + submission ledger DB | Frozen; oms_lifecycle_v0 默认 OFF |
| 决策真相 | DecisionLedger | sigforge_decision_ledger.db | 生产主链投影 (PREDICTION/TRADE_INTENT/ORDER_RESULT/OUTCOME) |
| 评估真相 | EvaluationLedger | sigforge_evaluation.db (forecast/signal/live_alpha/paper_alpha/alpha_validation) | 生产闭环 |
| Alpha 治理真相 | hypothesis registry + lifecycle ledger + scorecard + gate 链 (G1-G5/S26/S27) | alpha_lifecycle.db + alpha 相关 DB | 生产治理 |
| 因子真相 | FactorPanelStore | factor_panel.db (+ phase10/phase13 变体) | 三份 panel DB 并存 (历史阶段) |
| OHLCV 真相 | ohlcv_history.db (+ phase13 变体) | ohlcv_history.db | 双份并存 |
| 事件真相 | SQLiteEventStore + analysis traces | sigforge_events.db + analysis_traces.db | 生产 |
| 信号真相 | SignalStore + SignalBridge | sigforge_signals.db (两套表共存) | 双 book 风险已文档化, oms_truth_strict 收敛中 |
| 风险状态 | RiskStateService + TradingState (kill/emergency) | risk state DB/内存 | Frozen |
| 记忆 | ChromaMemoryStore | sigforge_chroma/ | 支持面 |
| Universe | UniverseService | universe/*.json | 支持面 |

关键风险: **真相碎片化** — 约 15+ 个独立 DB 文件 (root: liquidation_rollup.db、tradesv3.sqlite; data/: sigforge.db、decision_ledger、evaluation、events、forecasts、market_cache、alpha_lifecycle、factor_panel x3、ohlcv_history x2、news_archive、orderbook_timeseries、outcome_compensation、phase13_*)。多数是能力隔离的合理结果, 但 factor/ohlcv 的历史阶段变体属于可合并项。

---

## 16. Security / Safety Findings (安全与交易安全)

### 16.1 交易安全边界 (Frozen Zone 语义)

- 下单 API 只存在于 layer5_execution 内部: exchange/binance.py + oms.py + protector.py + safety/flatten.py (rg 全库核验, create_entry_order/create_order 无 L5 外调用)。
- 认知/控制面无 Broker 直达: layer4_decision/intelligence/layer2_forecast 无 create_entry_order; layer4_decision/runtime/negative_paths.py 反而有正则禁止 create_entry_order 的守护测试。
- 计划内旁路 (文档化): workflow bridge_paper (live 禁止); protector/safety flatten 直接调 exchange (Frozen Zone 授权路径); freqtrade bridge (第二账本风险已由 oms_truth_strict/fill_ingest 收敛)。
- Kill switch / Emergency Flatten / Safety Machine / RiskGuard / HITL approval: 代码存在且 serve-trading 接入; 默认 auto_confirm_modes 不含 live; live 强制 HITL; soft_block_modes=[live]。
- 环境隔离: BINANCE_DEMO_* / BINANCE_MAINNET_* 绑定单环境; classic testnet 退役 fail-closed; live 需 --confirm-live + live gate。

### 16.2 常规安全

- gitleaks CI 硬门 + pip-audit CI (仅豁免 PYSEC-2026-311, 有文档 owner/expiry)。
- .env 不入库; 凭据按环境隔离; doctor --secrets 可核验。
- FastAPI 依赖 API key (SIGFORGE_API_KEY), Feishu callback signature/token 门控。
- 反序列化: 模型工件 joblib.load 属标准模型加载 (低风险, 但 patch_artifact_metadata 的 load+rewrite 已标记为死代码候选)。
- eval: 仅 layer2_factor/mining/gp.py 一处, 沙箱化 ({"__builtins__": {}} + allowlist), 输入来自因子面板而非外部; 保留但建议加注释/测试固化。

### 16.3 审计与治理

- audit/logger.py + 决策台账投影 + 提交台账 (submission ledger) + fill 不可变 (fill_immutable_v0) + OMS lifecycle (oms_lifecycle_v0) — 治理面完整但多个 v0 旗标默认 OFF。
- Alpha 治理链 (G1-G5 / S26 / S27 / claim gate / authority) 已实现且测试覆盖高。

---

## 17. Semgrep Findings

### 17.1 p/security-audit (5 条, 全部非生产路径)

| 文件 | 规则 | 说明 |
|---|---|---|
| scripts/ops/soak_driver.py:49,57 | dynamic-urllib-use | 运维脚本动态 URL (soak 驱动), 非交易路径 |
| tools/ops/notify.py:98,171 | dynamic-urllib-use | 通知工具, 非交易路径 |
| src/sigforge/layer2_factor/mining/gp.py:22 | eval-detected | 沙箱 eval, 因子挖掘实验轨道 |

### 17.2 p/python (1 条)

- layer4_decision/json_agents/llm_engine.py:38 — logger.info 消息含 "LLM API key detected..." 字样; 实际只打印 definition.id, 不打印 key; 建议改措辞避免误报/泄密疑虑。

### 17.3 自定义交易安全规则 (4 条命中, 均无真实违规)

- sigforge-eval-exec: 1 (同上 GP eval)
- sigforge-unsafe-deserialization: 3 (artifact.py joblib.load x3, 标准模型加载)
- 未命中: L5 外 create_order、subprocess shell=True、approval/kill-switch 绕过。

结论: **未发现生产交易路径的安全绕过或硬编码凭据。**

---

## 18. Vulture Findings

- 严格模式 (--min-confidence 80, 含 whitelist): 仅 13 条, 全是测试内未用变量 (fixture 误报)。
- 裸扫 (无 whitelist): 295 条, 其中 whitelist 吸收 245 条; 剩余 50 条中大部分仍为 row_factory/Pydantic 字段误报。
- 已核验的真死代码候选: 见 §10 (10.1 表 + 10.2 死配置字段 + 10.3 Frozen Zone 待证)。
- 工具局限: Vulture 不识别装饰器注册 (FastAPI route/Textual/freqtrade 钩子) 与动态引用; 全部结论需二次核验 (本报告已对每个高价值候选做 rg 引用核验)。

---

## 19. AST-grep Findings

ast-grep 0.44.1 对 Python 的结构模式在本仓库高信号场景有限, 主要作为模式计数工具:

- `except Exception:` 541 处 (异常吞噬面广, 是审计候选面, 非死代码证据)
- `@dataclass` 105 处
- 26 个模块重复 `row_factory = ...` 样板 (与 §11 SQLite 重复印证)
- 109 个文件含 `def to_*` / 81 个文件含 `def build_*` — 适配器与工厂命名面大, 佐证 factory/adapters 重复
- 自定义规则文件 (.scratch/sigforge_rules.yml) 已用于 Semgrep 自定义扫描

说明: 通用文本模式 (async def/class .*Service 等) 因语言解析限制计数失真, 未纳入结论; 结构级重复以 §11 引用核验为准。

---

## 20. CodeGraph Findings

- 索引: 1,396 文件 / 20,277 节点 / 57,986 边 / 索引最新。
- ExecutionPipeline 影响面 205 符号; RiskEngine 20 callers; OMS.create_order 9 callers; TradeIntent 178 callers (全库最高)。
- 包级 SCC 20 包 (见 §9); contracts 外链违规为新增。
- 核心骨架 (高 fan-in): core / layer1_data / layer2_forecast / contracts / layer5_execution。
- 外围/未入生产: workflow (实验)、plugins (宿主未定型)、bandit/rl/shadow (observe-only)、layer2_graph、layer3_scenario、tui。
- alpha runtime (provider→resolver→authority): 接线但休眠 (resolve 11 callers 全为 admin CLI/runtime_factory/治理; authority 生产调用仅 factory 1 处且无覆盖测试 — 与接管审计一致)。

---

## 21. code-review-graph Findings

**工具不可用说明**: 本机未安装 `code-review-graph` (无命令、无 pip/npm 包、无 MCP server; .mcp.json 仅注册 codegraph)。已在 .scratch 与报告内记录该缺口。

替代方案 (已执行):

- CodeGraph `impact` / `affected` — 变更影响面 (ExecutionPipeline 205 符号、RiskEngine/OMS 调用者集)。
- review-agent skill (read-only defect-first review) 方法论套用于 Frozen Zone 变更评估。
- 引用核验矩阵 (rg 全库) — 删除候选的影响路径。

结论: 变更影响面结论见 §7/§8/§20; 无独立 code-review-graph 输出, 需要时可在精简阶段安装该工具并复跑。

---

## 22. Cross-Tool Evidence Correlation (多工具交叉印证)

| 结论 | 证据链 |
|---|---|
| factory.py 是 God Object | Module_Baseline (927 LOC, M0) + 实测 1,993 LOC + CodeGraph fan-out 18 + Vulture (alpha_feedback_loop/command_bus 未用属性) + 接管审计 |
| layer7 alpha sprawl | LOC ×7.2 (3,648→26,279) + 100 文件 + readiness/closure/loop/comparison 家族 + authority_comparison/combination_comparison 无生产消费者 (rg) + 接管审计 |
| 20 包 SCC | _m0_dep_scan 复测 + CodeGraph import 边 + M0 基线对比 |
| 死代码被 whitelist 屏蔽 | Vulture 295 vs 245 whitelist + 逐候选 rg 核验 (GlobalMacroSource/get_logger/iter_environments 等) |
| 通知重复 | 3 套实现文件并立 (feishu/ops-notifier/tools-notify) + 各自测试存在 |
| 交易安全无绕过 | rg 下单 API 位置 + Semgrep 自定义规则 0 命中 + negative_paths 守护测试 |
| 事件背板休眠 | settings 三旗标默认 False + factory _maybe_command_bus 条件装配 + runtime-status 文档 |
| Frozen Zone 未退化 | 接管审计清单 + 本次 L5 文件结构核验 + live-mvp-hard-gate CI |

---

## 23. Architecture Simplification Ledger

> 分类: DELETE / MERGE / SIMPLIFY / DEPRECATE / KEEP / INVESTIGATE。风险按 影响范围+交易安全 综合评估。所有 DELETE 均须在后续阶段逐项做 Level 4 证明后执行。

| ID | 模块 | 类型 | 证据 | 影响范围 | 风险 | 建议 |
|---|---|---|---|---|---|---|
| D001 | alpha/memory.py::death_ledger_by_measured_regime | dead code | Vulture + 全库无引用 | low | low | DELETE |
| D002 | training/artifact.py::patch_artifact_metadata | dead code | Vulture + 无引用 + joblib 往返风险 | low | low | DELETE |
| D003 | layer2_factor/universe.py::write_universe | dead code | 仅测试引用 | low | low | DELETE |
| D004 | core/config/binance_env.py::iter_environments | dead code | 无引用 | low | low | DELETE |
| D005 | layer1_data/sources/macro_market.py::GlobalMacroSource | dead code | whitelist 屏蔽 + 无引用 | low | low | DELETE |
| D006 | application/data_isolation.py::IsolationReport | dead code | 无引用 | low | low | DELETE |
| D007 | core/observability/logging.py::get_logger | dead code | 仅自身+测试 | low | low | DELETE |
| D008 | settings.py 10 个死字段 | dead config | rg 无引用 | low | low | DELETE |
| D009 | docker-compose.yaml | legacy | 自声明 DEPRECATED | low | low | DELETE (确认无引用) |
| D010 | config/sigforge_m2.example.yaml + sigforge.example.yaml 漂移 | legacy/config | M2 时代结构; 样例 7 行 vs 424 行 | low | low | DELETE/重生成 |
| D011 | cli/main.py 兼容 re-export + legacy admin parser | legacy | 双别名 + legacy=True | medium | low | SIMPLIFY (先查外部消费者) |
| D012 | 通知栈 3 套 | duplicate | feishu/ops-notifier/tools-notify | medium | medium | MERGE (保留 channels 抽象, 不动告警语义) |
| D013 | risk 面 10+ 文件 + L4 软风控 | duplicate | Module_Baseline + 文件清单 | high | high | 逻辑收敛到 Policy, 物理不动 (Frozen) |
| D014 | L7 portfolio 多套建议 | duplicate | portfolio_advisor/advisory/governance/allocator/shadow | high | medium | 收敛为 PortfolioEngine + 单一 advisory |
| D015 | alpha readiness 6 模块 | duplicate | 全部只经 cli/admin | high | medium | MERGE (语义权威化, 保留 ops gate 行为) |
| D016 | alpha loop 4-5 模块 | duplicate | loop/learning_loop/learning_driver/triggers/feedback | high | medium | MERGE 到 learning_driver |
| D017 | alpha closure 3 模块 | duplicate | closure/factor_closure/generation_closure | medium | medium | MERGE |
| D018 | scorecard 3 模块 | duplicate | scorecard/bandit_scorecard/runtime_score | medium | medium | 收敛到 AlphaScorecard |
| D019 | authority_comparison / combination_comparison | unwired | 无生产消费者 | medium | low | INVESTIGATE (影子接缝无消费者→删或挂 runtime) |
| D020 | factory.py 1,993 行 | over-engineering | 全工具链印证 | high | medium | SIMPLIFY (拆装配组, 不碰行为) |
| D021 | cli/admin.py 4,460 行 | over-engineering | LOC + 命令堆积 | high | low | SIMPLIFY (按域拆模块) |
| D022 | pipeline.py v0 旗标 (~20 个) | over-engineering | 旗标清单 + 默认 OFF | high | high | INVESTIGATE 逐旗标; 确无激活计划的收敛 |
| D023 | pipeline 多执行路径 | over-engineering | policy_spine/order_command/route/bridge/fallback | high | high | 保留 (能力), 但收敛路由文档 |
| D024 | M2 event backbone 三旗标 | dormant | 默认 OFF | medium | medium | 保留待激活; 2026Q4 前无激活计划则评估删除 |
| D025 | L4 M5 runtime 子模块 (drift/version/tool_gateway/negative/trace) | dormant | 外部引用仅测试 | medium | medium | INVESTIGATE (facade 依赖确认) |
| D026 | SQLite 26 处样板 + DB 碎片 | duplicate | row_factory 清单 + 15 DB | medium | medium | SIMPLIFY (共享 helper; factor/ohlcv 阶段变体合并) |
| D027 | plugins sdk 空钩子 | over-engineering | on_load/activate/deactivate/unload | low | low | 待插件生态确认 |
| D028 | Frozen Zone 内 6 个疑似未用方法 | dead code (待证) | Vulture 仅标记 | high | high | KEEP (逐条证明后再评估) |
| D029 | workflow YAML DAG | legacy/experimental | ADR-0009 旁路 | medium | medium | KEEP (实验轨道) 或收敛 |
| D030 | bandit/rl/shadow_* | experimental | ADR-0303 observe-only | medium | low | KEEP (能力) |
| D031 | alpha runtime authority 接缝 | unwired | resolve 11 callers 无生产权威调用 | high | high | KEEP + P0-B 激活 (不可删) |
| D032 | live_preflight / soak / recovery / truth / reconciliation | capability | 无调用但生产安全意义 | high | high | KEEP (Frozen) |

---

## 24. Frozen Zone Assessment

### 24.1 清单 (代码/配置, 本次核验)

- layer5_execution/: oms.py、approval.py、approval_policy.py、submission/ledger.py、safety/ (kill/flatten/machine/state/store/gate)、risk/ (guard/engine/rules/actions/capital_guard)、risk_state/、truth/、recovery/、exchange/binance.py、execution_quotes.py、portfolio/engine.py — 全部存在且语义与接管审计一致。
- core/config/binance_env.py + core/secrets/ — 存在; demo/mainnet 隔离, testnet fail-closed。
- application/live_preflight.py — 存在; live gate 只增不减。
- config/small_live/ + config/soak_demo/ — 存在; safety 语义 (force_open=false, auto_confirm_modes=[] 等)。
- 凭据/.env/NSSM/Scheduled Tasks/data/soak_testnet_v2 — 用户侧数据, 未触碰。

### 24.2 语义核验

| 语义 | 核验结果 |
|---|---|
| approval 语义 | ApprovalManager + approval_policy (must-HITL 矩阵) 存在; live 强制 HITL |
| capital limits | live_capital_min/max + RiskLimits + capital_guard |
| kill/flatten | KillSwitch/EmergencyFlatten/SafetyMachine 接入 pipeline/serve-trading |
| order lifecycle | order_lifecycle can_transition + OMS lifecycle v0 (默认 OFF) |
| fill accounting | fill_immutable_v0 + truth startup + reconciliation |
| position truth | OMS + PositionSync 校验 venue |
| recovery 语义 | ledger_recovery + fill_recovery + position_sync + trading_runtime 状态机 |

结论: **Frozen Zone 未退化**; 本次分析未对任何 Frozen Zone 文件做修改建议之外的判断, D028 类候选一律 KEEP 待证。

---

## 25. Recommended Simplification Roadmap

> 原则: 按 Major Module / Capability 执行, 每步独立 commit + 定向测试 + 证据, 不碎片化 patch; 任何触碰 Frozen Zone 的计划先 STOP 上报。

### 阶段 1 — 低风险清理 (1-2 周)

- D001-D008: 真死代码函数/类 + 死配置字段删除; 跑全量 pytest (3,947) + coverage 基线。
- D009-D010: 过期配置/文档删除或重生成。
- 清理 whitelist: 拆分 framework-ok 与 suspect, suspect 逐条核验。

### 阶段 2 — 配置收敛 (1 周)

- D008/D010 + profile overlay 机制: small_live/soak_demo 只保留差异文件; sigforge.yaml 单一真相。

### 阶段 3 — 通知栈合并 (1 周)

- D012: 三套通知统一为 channels 抽象 (feishu app/webhook/SMTP/file), 保留现有告警格式与严重级语义。

### 阶段 4 — Control 面拆分 (2-3 周)

- D020/D021: factory.py 拆为可测试组装器 (hub/forecast/research/decision/execution 组); admin.py 按域拆模块。行为零变更, 由现有测试+CI 护航。

### 阶段 5 — L7 alpha 收敛 (3-4 周, 最高风险)

- D015-D018: readiness/closure/loop/scorecard 家族语义权威化, 先合并测试再合代码; authority_comparison/combination_comparison (D019) 决策: 无消费者 → 删除或挂 runtime。
- 约束: 只动治理/评分代码, 不碰 L5; alpha runtime (D031) 保持休眠或按 P0-B 激活。

### 阶段 6 — 执行面旗标收敛 (2-3 周, 需逐旗标论证)

- D022/D023: 对 ~20 个 *_v0 旗标做 "激活计划审计" (每个旗标: 默认值/测试/文档/生产 profile 引用); 确无激活计划的收敛为常量或删除; 有计划的保留并加到期时间。

### 阶段 7 — 存储与样板收敛 (2-3 周)

- D026: persistence 共享 SQLite helper (连接/row_factory/迁移); factor_panel/ohlcv_history 阶段变体合并 (需数据迁移脚本 + 只读校验)。

### 持续 — 架构护栏

- 恢复 M1+ 架构测试 (Architecture_Baseline §5 已设计): 平面 import 守卫、contracts 零外链守卫、SCC 上限守卫。
- SCC 目标: 20 包 → 目标态 4 平面 + cross-cutting 无环。

---

## 26. 明确不删除清单 (KEEP)

| 模块 | 理由 |
|---|---|
| layer5_execution 全部 | Frozen Zone, 生产安全 |
| core/config/binance_env.py + core/secrets | 凭据隔离, 环境安全 |
| application/live_preflight.py | live gate |
| truth/ recovery/ reconciliation/ submission ledger | 生产真相与恢复 |
| kill switch / emergency flatten / safety machine / protector | 应急路径 |
| alpha runtime (provider/resolver/authority) | P0-B 生产计划能力, 休眠不等于死 |
| bandit / rl / shadow_* / optimizer | ADR-0303 观察能力, 未来扩展 |
| workflow YAML DAG | 实验轨道 (ADR-0009) |
| 决策/评估台账 + 审计日志 | 治理真相 |
| scripts/ops/* + tools/ops/* | 运维能力 (虽非交易路径) |
| 测试 (3,947) | 行为契约与回归保护 |

---

## 27. Open Questions (需要用户决策/补充信息)

1. `code-review-graph` 是否应安装? 若需要, 请提供安装来源 (pip/npm/仓库地址), 下一阶段可复跑。
2. authority_comparison / combination_comparison (D019): 无生产消费者 — 是"待接线影子接缝"还是"可删"?
3. ~20 个 *_v0 旗标: 是否有官方激活时间表? 无时间表的建议按阶段 6 收敛。
4. M2 event backbone 三旗标: 2026 年内是否有激活计划? 没有则评估删除。
5. data/ 下 exit-gate 历史目录 (b1-b5/ep1/a2, 数百个) 与 .worktrees: 是否由用户侧清理 (gitignored, 不属于代码精简范围)?
6. factor_panel/ohlcv_history 阶段变体 DB 合并是否在本次范围? (涉及数据迁移, 需单独授权)

---

## 附录 A: 证据与复现

```text
git status / branch / log / stash        # 基线
python scripts/_m0_dep_scan.py           # 依赖图/SCC/平面违规 (输出 .scratch/depscan.txt)
codegraph status / explore / impact      # 索引统计/调用链/影响面
vulture src/ tests/ freqtrade/           # 裸扫 (输出 .scratch/vulture_all.txt)
semgrep scan --config p/security-audit   # 安全审计
semgrep scan --config .scratch/sigforge_rules.yml  # 自定义交易安全规则
pytest --collect-only -q                 # 3,947 tests (.venv)
rg <候选符号> src tests scripts tools    # 引用核验
```

## 附录 B: 工具缺口

- `code-review-graph`: 未安装 (见 §21)。
- ast-grep 通用文本模式计数失真, 已弃用该类结论; 结构级结论以引用核验为准。
- Semgrep `--config auto` 需 metrics, 改用显式规则集。

## 附录 C: 本阶段未做

- 未修改/删除/移动任何源码、配置、数据库、Frozen Zone 文件。
- 未 commit / push / merge。
- 未运行会写生产数据的命令; 全部临时产物位于 gitignored `.scratch/`。
