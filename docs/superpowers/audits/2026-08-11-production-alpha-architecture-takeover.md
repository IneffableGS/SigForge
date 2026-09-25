# SigForge Production Alpha — Architecture Takeover

> **Type:** Read-only architecture takeover（未修改任何代码/配置/凭据/Frozen Zone；未下单；未 commit/push）
> **Date:** 2026-08-11
> **Branch / HEAD:** `codex/production-alpha-pipeline` @ `f8f9327`（2026-08-10 22:43 +0800，领先 master 20 commits，无 upstream）
> **Method:** 代码优先（CodeGraph 调用图 + 源码 + 配置 + 只读 DB + git/CI/soak 运行态），历史报告仅作线索
> **前置文档:** [2026-08-11-production-alpha-architecture-audit.md](./2026-08-11-production-alpha-architecture-audit.md)（详细证据）
> **产出:** 本接管审计 + [2026-08-11-production-alpha-p0-roadmap.md](../plans/2026-08-11-production-alpha-p0-roadmap.md)

---

## 1. 当前真实 Git / Worktree 状态

| 项 | 状态 |
| --- | --- |
| 当前分支 | `codex/production-alpha-pipeline`（HEAD `f8f9327`，2026-08-10） |
| 领先 master | 20 commits（Wave I/L/M/N 生产 alpha 管线） |
| upstream | 未配置 |
| 未提交（M） | `docs/ops/native-shadow-testnet-live-runbook.md`、`native-soak-daily-checklist.md`、`native-soak-incident-log.md`、`native-soak-metrics.md`、`native-soak-restart-drill.md`、`src/sigforge/application/decision_pipeline.py`、`src/sigforge/layer7_evolution/alpha/runtime_factory.py` |
| 未跟踪（??） | `docs/superpowers/audits/`（含前一份审计 + 本接管）、`docs/superpowers/plans/2026-08-08-small-capital-live-safety-closure.md`、`layer7_evolution/alpha/authority.py`、`authority_comparison.py`、`readiness_authority.py`、`tests/test_alpha_authority*.py`（5 个）、`tests/test_alpha_gate_authority.py` |
| Worktrees | 14 个（多为陈旧研究/实验分支；`triage-master` detached；`phase13-long-running` 为 orderbook 研究轨道） |
| 运行态 | small_live `serve-trading --env demo` 运行中（heartbeat：demo env、truth=true、f8f9327）；soak Cycle #2 Day0=2026-08-08，Day14 target=2026-08-22，RD-1 钻定于 2026-08-11 |

**结论**：工作区未提交的是 Wave K authority 接线（代码+测试+文档）。P0-B 之前必须先独立落 commit；本接管文档不提交。

---

## 2. 当前真实 L0–L7 架构

| 层 | 目录 | 职责（已验证） |
| --- | --- | --- |
| L0 | `core/config` `application/factory.py` `core/secrets` `runtime` `layer0_universe` | 配置/settings/profile_router；factory 手动装配（无容器）；凭据隔离（`binance_env.py` demo/mainnet；testnet fail-closed）；single-instance；universe 服务 |
| L1 | `layer1_data` | hub + sources（OHLCV/funding/OI/liq WS/orderbook REST 快照/onchain/news/macro/ETF/DeFi/social）；`data_gate.py` + `layer_health.py` 质量门；snapshot_guard |
| L2 | `layer2_factor` `layer2_forecast` | factor engine + 7 类 factor set（orderbook 未启用）；IC/panel/decay/leaderboard；forecast 多模型 + multi-horizon term structure；regime_router 单标签；regime_v2 概率化默认 OFF（small_live OFF）；prediction v2 字段已通、R/R gate OFF |
| L3 | `layer3_research` `layer3_scenario` | research plugins（hybrid/news_digest）+ news LLM；scenario 仿真 |
| L4 | `layer4_decision` | analyst reports → debate → supervisor → PM TradeDecision → TradeIntentBuilder；output-level governance；portfolio advisory（只读）；decision ledger 投影 |
| L5 | `layer5_execution` | ExecutionPipeline（propose→HITL→RiskGuard pre/size/post→Safety→OMS）；RiskStateService（周期 HALT）；Kill/Flatten/SafetyMachine；Protector；Submission Ledger；Fill Immutability；Truth/Recovery/Reconciliation；Binance adapter（demo/mainnet）；native fallback（close-only）；Freqtrade bridge（次要） |
| L6 | `layer6_memory` | chroma/in-memory/RAG/embeddings |
| L7 | `layer7_evolution` | alpha 生命周期治理（H1/S26/S27/scorecard/decay/pruning/claim gate/knowledge graph）；production provider→resolver→authority（接线但休眠）；attribution；learning loop（advisory）；strategy selection + bandit（observe-only）；optimizer（dry-run）；shadow evaluation/portfolio/feedback |

---

## 3. 当前真实 E2E data/dependency/call graph

### 3.1 主交易链路（CodeGraph 验证）

```text
POST /trade (api/app.py:851) 或 CLI trade / scripts/native_soak_trade.py
  → TradeService.trade (application/trade_service.py:195)
      → AnalyzeService.analyze (factory.py): L1 snapshot → L2 forecast → L3.5 → L3 → L4 council
          → (profile alpha_runtime_enabled 时) production provider → resolver(shadow) → alpha_ref 影子
          → run_alpha_gate（edge 默认 forecast 启发式）→ run_alpha_decision（audit_only）→ bandit 观察(OFF)
      → _record_analysis_decisions → DecisionLedger(PREDICTION/TRADE_INTENT)
      → pipeline.propose(intent) → HITL approval
      → confirm_and_execute (pipeline.py:1227)
          → run_protector → approval.confirm → _guard_pre_size_post (RiskGuard.pre → PositionSizer → RiskGuard.post)
          → _route_execution → OMS.execute_command → Binance adapter → OrderResult
      → _record_fill → oms.record_fill → native_alpha_projection → EvaluationLedger(live_alpha)
      → DecisionLedger(ORDER_RESULT/OUTCOME)
```

### 3.2 关键依赖（CodeGraph 实测）

- `TradeService` callers：`api/app.py`、`cli/trade.py`、`scripts/native_soak_trade.py`、测试（11 处）。
- `confirm_and_execute` callers：31 处（backtest_spine、confirm_outcome、trade_service + 集成测试）。
- `UniverseService.load_filtered_symbols` callers：`layer2_factor/engine.py`（factor panel 构建）、`api/app.py`、`universe_helpers.py`——**不进入 trade 路径**（结构性断链确认）。
- `AlphaRuntimeResolver.resolve` callers：61 处（admin CLI + runtime_factory + 治理）——resolver 已充分接线，缺的是上游 provider 激活与下游 authority 生产调用。
- `evaluate_authority_from_resolved` callers：**仅 `factory.py` 1 处，无覆盖测试**（未提交 seam）——P0-B 必须先补测试。
- `assess_learning_loop` → `build_alpha_attribution` → `AlphaTraceResolver`（决策账本链）；`run_production_learning_closure` → `assess_learning_loop`（learning_triggers）。
- `bandit.recorder`：仅 `record_observation`（写 `bandit_pending`，不 update policy）；`settle_from_outcome` 只在 CLI/测试调用。

### 3.3 数据流

```text
Binance(demo/mainnet) → L1 hub → snapshot → L2 factor/forecast → L3 → L4 → TradeIntent
  → DecisionLedger（PREDICTION/TRADE_INTENT/ORDER_RESULT/OUTCOME 链）
  → L5 OMS → sigforge.db(orders/fills/positions) + submission_ledger.db
  → EvaluationLedger（forecast/signal/live_alpha/paper_alpha/alpha_validation）
  → Attribution（alpha_ref → trace resolver）→ Learning Loop（advisory）→ 治理建议
```

---

## 4. Frozen Zone 清单

**代码/配置（不得修改语义）**：

- `src/sigforge/layer5_execution/`：`oms.py`、`approval.py`、`approval_policy.py`、`submission/ledger.py`、`safety/`（kill/flatten/machine/state/store/gate）、`risk/`（guard/engine/rules/actions/capital_guard）、`risk_state/`、`truth/`、`recovery/`、`exchange/binance.py`、`execution_quotes.py`、`portfolio/engine.py`（sizing 唯一真相）
- `src/sigforge/core/config/binance_env.py`、`core/secrets/`
- `src/sigforge/application/live_preflight.py`（既有 Gate 只增不减）
- `config/small_live/`、`config/soak_demo/`（safety 语义）
- 凭据 / `.env` / NSSM / Scheduled Tasks / `data/soak_testnet_v2`

**语义（无论文件）**：approval 语义、capital limits、risk thresholds、kill/flatten、order lifecycle、fill accounting、position truth、recovery 语义、`auto_confirm_modes=[]`、`force_open=false`（small_live）、HITL 强制、`soft_block_modes=[live]`。

> 若 P0 实施中必须触碰 Frozen Zone：**STOP，先报告**，不得自行修改。

---

## 5. 已有 Capability vs 缺失 Capability

### 已有（可信）

执行内核（OMS/HITL/Risk/Safety/Truth/Recovery/SubLedger/FillImmutable）、多环境隔离、L1 数据平面+质量门、L2 factor/forecast 研究链、L4 council、L7 alpha 治理（H1/S26/S27/scorecard/decay/claim gate）、attribution、learning loop（advisory）、universe 服务、factor rank/scan CLI、CI 5 jobs + 616 测试文件。

### 缺失 / 未激活

| Capability | 状态 | 证据 |
| --- | --- | --- |
| 生产 alpha 运行时 | 接线但休眠 | 无 shipped profile 开启 `alpha_runtime_enabled`；small_live 无 `alpha_registry.db`、无 `factor_panel.db` |
| 实测 edge | 无 | `production_provider` 恒产出 `expected_edge_bps=None`；无 S27 实测 edge 回填 |
| authority 生产调用 | 未接线 | `evaluate_authority_from_resolved` 仅 factory 调用、无测试；`alpha_authority_approved` 仅测试用 |
| Universe→Ranking→Candidate→Intent | 断链 | universe 只服务 factor engine/API；trade 单 symbol |
| Cross-asset ranking 进决策 | 缺失 | factor rank 是研究 CLI；组合 advisory-only |
| Risk-based sizing | 部分 | PortfolioEngine 只 equity-pct；intent size 来自 PM 启发式；无 rationale 记录 |
| 完整 provenance | 缺失 | alpha_ref/decision_id/edge/rank 不进 TradeIntent |
| Attribution 闭环 | 断链 | 当前 live_alpha 无 alpha_ref → unmatched |
| Learning 闭环 | advisory | bandit OFF；feedback loop 需 CLI 人工调用；optimizer dry-run |
| 实时 orderbook / OFI/CVD | 缺失 | 仅 REST 快照 + 静态 5 因子 |

---

## 6. 审计结论验证 / 修正

### 被源码证实

1. L5 冻结且完整（OMS/HITL/Risk/HALT/Kill/Flatten/Truth/Recovery/SubLedger/FillImmutable）。
2. Alpha seam 休眠（`alpha_runtime_enabled=false`、`integration_mode=audit_only`、无 registry、edge=None）。
3. force-open 被隔离：API `force_open` demo-only（`app.py:863`）；small_live=false；preflight 强制 false。
4. preflight 强制单标的（`symbols==["BTC/USDT"]`）+ 18 项 safety flags + risk_rule_limits。
5. R/R gate OFF、regime_v2 small_live OFF、bandit runtime OFF。
6. soak 样本（21 live_alpha）无 alpha_ref，不可作 alpha 证据。
7. Attribution/Learning 是只读 advisory。

### 需要修正/细化

1. **force-open 的两个机制要区分**：`_force_open_intent`（wp08f-f5-force-open 固定 LONG/2%）只由 API `force_open=true`（demo-only）或测试触发，`scripts/native_soak_trade.py` 并不传 `force_open`；soak 配置 `alpha.ops_gate.force_open: true` 的作用是**绕过 ops_gate no_go soft-block**。两者叠加构成 soak 的“固定测试仓位”来源，且都只在 demo/soak 生效。
2. **`alpha.ops_gate.force_open` 默认已改回 false**（Sprint 2A 完成），当前仅 `config/soak_demo` 为 true。
3. **Risk halting 已实现**：`trading_runtime.py` 的 `should_run_risk_halting` / `run_risk_halting_check` / `run_periodic_risk_halting` + `api/app.py` 周期任务已存在，small_live/soak_demo 均已开启 `risk_halting_v0`——修正 2026-08-08 roadmap 中“P1-2 设计延后”的旧结论。
4. **Universe 过滤缺口精确化**：`min_listing_days` 配置存在但 `apply_universe_filters` 未实现该过滤；排序仅按 24h quote volume。
5. **`evaluate_authority_from_resolved` 无覆盖测试**（未提交）——P0-B 落地时第一个 RED 测试应覆盖它。
6. **当前运行态已进入 Cycle #2 Day3**：soak Day14=2026-08-22，RD-1 定于 2026-08-11；按 runbook，Stage 3（live）在 Day14 review + 全部钻通过之前不可达——这与“先补齐 P0 alpha 链”的时间窗口吻合。

---

## 7. P0-A → P0-H 依赖 DAG

```text
P0-A Measured Edge（H1→IC→OOS→S27→edge）
  │
  ▼
P0-B Alpha Runtime + Authority（provider→registry→resolver→authority→gate）
  │
  ├──────► P0-E Provenance Contract（intent 字段契约；B/C/D 都写它）
  │              ▲
  ▼              │
P0-C Universe→Ranking→Candidate（filters→panel→cross-section→候选）
  │              │
  ▼              │
P0-D Decision Fusion + Risk-based Sizing（alpha+forecast+regime+rank→方向；edge+vol+risk budget→size）
  └──────────────┤
                 ▼
P0-F DEMO Real-Decision E2E（真实链路 venue=demo，禁 force-open/固定 LONG）
                 │（≥N 单 provenance 全字段 + attribution coverage）
                 ▼
P0-G Attribution / Learning Evidence（coverage 门槛；advisory 保持）
                 │
                 ▼
P0-H MAINNET Preflight（既有 Gate 不动 + 新增 alpha provenance 检查）
                 │
                 ▼
        Final Human Authorization → First MAINNET Order（≤200 USDT，HITL）
```

依赖约束：P0-A 无依赖（但需先选定 hypothesis）；P0-B 依赖 A；P0-C 依赖 universe/factor 既有能力（可与 B 并行，但 candidate 字段依赖 E 契约）；P0-D 依赖 B+C；P0-E 是契约先行（可与 B/C/D 并行设计，实施在其后）；P0-F 依赖 A–E；P0-G 依赖 F 的真实样本；P0-H 依赖 B/E/F/G。P1/P2 一律不进入。

---

## 8. 每个 Capability 卡片

### P0-A Measured Edge

- **Objective**：选定 1 个真实 hypothesis，走完 H1 注册 → factor panel → IC → walk-forward OOS → S27 closure → measured edge 回填；edge 只来自实测证据。
- **Current modules**：`alpha/hypothesis_registry.py`、`alpha/validation_pipeline.py`、`alpha/validation_runner.py`、`alpha/factor_closure.py`（S27）、`alpha/claim_evidence.py`、`alpha/experiment.py`、`layer2_factor/*`（panel/IC/decay）、`cli/alpha.py`（validate/experiment/claim）、`cli/factor.py`。
- **Target modules**：新增/补齐“measured edge 回填”入口（如 `alpha-produce --edge-from-evidence` 或 claim 流程扩展）；`production_provider` 消费实测 edge。
- **Interface**：`provider(symbol, horizon, regime) -> list[ProductionAlphaSignal]`，`signal.expected_edge_bps` 来自 S27 closure 证据；新增 `resolve_measured_edge(hypothesis_id, alpha_ref, data_dir) -> float|None`。
- **Data Contract**：`ProductionAlphaSignal` 扩展 provenance（edge_source/evidence_fingerprint/validation_envelope）；EvaluationLedger `alpha_validation` 必须含 `ic_mean/ic_ir/stability/walk_forward_passed/sample_n/timestamp`。
- **Tests**：`test_alpha_measured_edge.py`（edge 只接受实测来源；禁止 confidence/probability/IC/factor score 推导）；现有 `test_production_provider.py` 扩展。
- **Gate**：治理门——H1 live + S27 closure 存在 + measured edge ≥ min_edge_bps；authority readiness `edge_provenance=real_validated`。
- **Expected Evidence**：`alpha-produce` 输出带非 None edge 的 signal；S26/S27 记录；walk-forward OOS 报告。
- **Commit Boundary**：独立 commit，前缀 `feat(alpha): measured edge production`；不触碰 Frozen Zone。

### P0-B Alpha Runtime + Authority

- **Objective**：先落 Wave K 未提交代码（authority seam + 测试），再激活 profile 级 shadow runtime，最后治理批准进入 enhance。
- **Current modules**：`alpha/runtime_factory.py`（未提交 `evaluate_authority_from_resolved`）、`alpha/authority.py`（未提交）、`alpha/lifecycle_governance/*`（registry/health/decay/runtime_resolver）、`alpha/production_provider.py`、`factory.py:1716-1866`、`tests/test_alpha_authority*.py`（未提交）。
- **Target modules**：`settings.py`（确认 `alpha_runtime_enabled` 接入 profile）、`config/small_live`（先 shadow 开启）、新 preflight 检查；人工批准 CLI（`alpha authority approve`）。
- **Interface**：`evaluate_alpha_authority(...) -> AlphaAuthorityDecision`；`bind_authority_to_intent(intent, authority)`；`alpha_authority_approved` 由人工 CLI 提供（不来自测试）。
- **Data Contract**：`strategy_source.alpha_authority`（state/alpha_ref/edge_bps/integration_mode/approved/reasons）。
- **Tests**：先提交并跑 `test_alpha_authority*.py` + `test_alpha_gate_authority.py`；新增 `evaluate_authority_from_resolved` 覆盖测试；fail-closed 矩阵（registry 缺失/evidence 缺失/edge 缺失/health 不足/未批准 → BLOCK）。
- **Gate**：权威性硬门——ENHANCE_ACTIVE 必须 registry=live + 实测 edge + 人工批准；默认仍 audit_only。
- **Expected Evidence**：shadow 运行日志（resolver eligible/rejected）；authority 状态报告；intent 在 enhance 后携带 alpha_authority 元数据。
- **Commit Boundary**：先提交 Wave K（独立 commit），再提交 P0-B 激活（独立 commit）。

### P0-C Universe → Ranking → Candidate

- **Objective**：打通 universe → 质量/流动性过滤 → factor panel → cross-sectional ranking → regime/quality 过滤 → candidate 选择；即使首笔单标的，也必须产出全市场扫描依据。
- **Current modules**：`layer0_universe/service.py`、`layer0_universe/filters.py`（`min_listing_days` 未实现）、`layer2_factor/engine.py`、`layer2_factor/rank`（研究）、`layer2_factor/profiles.py`、`cli/scan.py`、`cli/universe.py`。
- **Target modules**：`opportunity_selector.py`（新，复用 universe+f actor rank）；`filters.py` 补齐；candidate 结果写入分析 state/intent 字段。
- **Interface**：`select_candidates(settings, factor_panel, universe, regime) -> list[CandidateOpportunity]`。
- **Data Contract**：`CandidateOpportunity{symbol, candidate_rank, selection_reason, liquidity/volume/oi/funding/volatility 快照, universe_provenance}`；intent `strategy_source.candidate_rank/selection_reason`。
- **Tests**：`test_opportunity_selection_e2e.py`（universe→panel→rank→candidate 全链）；`test_universe_filters_min_listing_days.py`。
- **Gate**：首笔 live 前置——`candidate_rank` 字段必填；universe 扫描时间戳新鲜（≤ refresh_hours）。
- **Expected Evidence**：一次全市场扫描的 candidates 快照（含 BTC/USDT 在其中的 rank 与入选/落选原因）。
- **Commit Boundary**：独立 commit `feat(alpha): universe-to-candidate selection`。

### P0-D Decision Fusion + Risk-based Sizing

- **Objective**：方向 = alpha + forecast + regime + risk + cross-sectional rank 融合（LONG/SHORT/FLAT）；仓位 = measured edge + volatility + risk budget + portfolio 约束 + hard cap，经 PortfolioEngine 硬算。
- **Current modules**：`layer4_decision/agents/portfolio_manager.py`（加权阈值 + 0.03+conf*0.02）、`layer5_execution/portfolio/engine.py`（equity_pct）、`layer7_evolution/alpha/decision_*.py`、`strategy_selection.py`。
- **Target modules**：决策融合器（读 alpha_scores/forecast/regime/rank 输出方向与置信度）；sizing 规则模块（edge/vol/risk budget → 目标 size_pct）；**不改 PortfolioEngine**，仅在其上增加 rationale 记录。
- **Interface**：`fusion_decision(...) -> {direction, confidence, direction_reason}`；`sizing_rule(...) -> {size_pct, method, rationale}`；intent 新增 `strategy_source.direction_reason/sizing_rationale/risk_budget/volatility/edge/hard_cap`。
- **Data Contract**：TradeIntent 语义扩展（见 P0-E）；`direction_reason` 必须包含 alpha_ref/edge/regime/rank 依据；`sizing_rationale` 必须包含 method/risk_budget/volatility/edge/hard_cap。
- **Tests**：`test_decision_fusion.py`（方向融合矩阵）；`test_sizing_rationale_contract.py`；既有 `test_risk_guard*`/`test_pew*` 回归（Frozen Zone 语义不变）。
- **Gate**：preflight 校验 `direction_reason`/`sizing_rationale` 存在且非空；PortfolioEngine 输出仍为唯一硬真相。
- **Expected Evidence**：一次 analyze 输出完整 fusion + sizing rationale；PortfolioEngine 计算一致。
- **Commit Boundary**：独立 commit `feat(alpha): decision fusion and risk-based sizing`。

### P0-E Provenance Contract

- **Objective**：TradeIntent 成为审计锚点：alpha→decision→intent→approval→order→fill→evaluation→attribution 全程可反向追踪。
- **Current modules**：`contracts/intent.py`（已有 alpha_ref/strategy_source 字段）、`runtime_factory.propagate_alpha_ref`、`bind_authority_to_intent`（未提交）、`persistence/decision_ledger.py`。
- **Target modules**：intent 契约扩展（新增字段或 strategy_source 子结构：decision_id/strategy_id/hypothesis_id/edge/regime/candidate_rank/selection_reason/direction_reason/sizing_rationale/data_provenance/model_version）；`propagate_*` 组装；ledger 投影保持。
- **Interface**：`build_provenance(intent, ...) -> TradeIntent`；`validate_provenance(intent) -> list[str]`（缺失即报错）。
- **Data Contract**：TRADE_INTENT ledger payload 全字段；Outcome 携带 intent 的 provenance 引用（alpha_ref/decision_id）。
- **Tests**：`test_provenance_contract.py`（全字段往返 + 缺失 fail）；`test_alpha_traceability_hardening.py`（已有）回归。
- **Gate**：生产门——`validate_provenance` 失败 → intent 不进 L5；preflight `alpha_ref_present/decision_id_present/...` 全 PASS。
- **Expected Evidence**：ledger 中一条 TRADE_INTENT 记录含全部字段；从 outcome 反向解析出完整决策链。
- **Commit Boundary**：独立 commit `feat(alpha): tradeintent provenance contract`。

### P0-F DEMO Real-Decision E2E

- **Objective**：与 MAINNET 完全相同的决策路径在 venue=DEMO 跑通，禁 force-open/固定 LONG/固定 size/fake alpha。
- **Current modules**：`scripts/native_soak_trade.py`（soak 入口）、`TradeService`、`api/app.py /trade`、soak 配置。
- **Target modules**：新 `scripts/p0_demo_e2e.py`（真实决策链驱动，禁 force_open）；运行记录写入 ops evidence。
- **Interface**：复用 `TradeService.trade`（force_open=False 强制）；新增 `--require-provenance` 校验模式。
- **Data Contract**：每笔 intent 必须通过 `validate_provenance`；live_alpha 记录必须携带 alpha_ref。
- **Tests**：`test_p0_demo_e2e.py`（mock venue 或 demo 只读校验）；soak 日检增加“provenance 全字段”检查项。
- **Gate**：DEMO E2E 门——N 笔真实决策订单全部 provenance 完整、无 force_open、attribution 可解析。
- **Expected Evidence**：N 笔 demo 订单的 trace/ledger/attribution 报告；与 MAINNET 路径 diff 仅 venue。
- **Commit Boundary**：独立 commit `feat(alpha): demo real-decision e2e`。

### P0-G Attribution / Learning Evidence

- **Objective**：证明 fill→live_alpha(alpha_ref)→attribution→scorecard→learning recommendation 闭环；`alpha_ref coverage > 治理阈值`，unmatched 在允许范围；保持 advisory/observe-only/dry-run。
- **Current modules**：`alpha/attribution.py`、`alpha/learning_loop.py`、`alpha/learning_driver.py`、`bandit/*`（OFF）、`alpha/optimizer_run.py`（dry-run）、`cli/alpha.py`。
- **Target modules**：attribution 覆盖率报告；learning action items（H4）展示；无新自动机制。
- **Interface**：`build_alpha_attribution(records, resolver)`；`assess_learning_loop(...)`；`alpha learning` CLI。
- **Data Contract**：live_alpha 必带 alpha_ref；attribution report 含 coverage_ratio/unmatched；learning assessment 含 health/decay/recommendations。
- **Tests**：`test_p0_g_attribution_coverage.py`；现有 `test_learning_loop.py`/`test_alpha_outcome_closure.py` 回归。
- **Gate**：coverage 阈值（如 ≥95% 或治理明确允许范围）；unmatched=0 或记录在案。
- **Expected Evidence**：覆盖报告 + learning 建议快照。
- **Commit Boundary**：独立 commit `feat(alpha): attribution coverage gate`。

### P0-H MAINNET Preflight

- **Objective**：扩展 preflight，不破坏既有 Gate；新增 alpha 决策链检查。
- **Current modules**：`application/live_preflight.py`（FROZEN 既有逻辑只增不减）。
- **Target modules**：`live_preflight.py` 新增检查块（或独立 `alpha_preflight.py` 被其调用）。
- **Interface**：`run_alpha_preflight(...) -> PreflightResult`；与既有 `run_live_preflight` 组合。
- **Data Contract**：新增检查项：alpha_runtime_ready / alpha_registry_ready / measured_edge_present / authority=ENHANCE_ACTIVE / alpha_ref_present / decision_id_present / strategy_id_present / hypothesis_id_present / candidate_rank_present / direction_reason_present / sizing_rationale_present / data_provenance_present / force_open=false / universe_scan_completed / candidate_selection_completed / decision_provenance_completed / sizing_provenance_completed / attribution_readiness_completed。
- **Tests**：`test_alpha_preflight.py`（逐项 FAIL/PASS 矩阵）。
- **Gate**：P0-A..H 全 PASS + 既有 safety gates PASS + P0-E2 PASS。
- **Expected Evidence**：`admin live-preflight --alpha` 输出全项 PASS。
- **Commit Boundary**：独立 commit `feat(alpha): mainnet alpha preflight`。

---

## 9. P1/P2 边界（防 scope creep）

**P1（首笔后）**：实时 orderbook 流 + OFI/CVD/slope；regime 收敛 + v2 启用；bandit production selection（先离线 replay）；R/R gate 校准启用；multi-asset 组合优化硬化（HRP/相关性）；drift detection；model versioning/rollback；`_fill_seq` 持久化；自动备份；universe filter 补齐 funding/OI/spread/vol。

**P2**：Monte Carlo/stress；online learning（river/FTRL，按 ADR-0303）；news PIT；council 正式仲裁指标；whale-wallet；stablecoin 特征；FinRL runtime；notification 整合；factory DI 容器化。

**明确不进入 P0**：任何 L5 语义改动、任何 gate 放宽、bandit/online learning 自动生效、force-open 接入生产、多资产并行持仓、杠杆放大。

---

## 10. 第一笔 MAINNET 最终成功标准

首笔 TradeIntent 必须能回答：

**为什么选这个币**：candidate_pool / 入选原因 / cross-sectional rank / 流动性-成交额-OI-funding-volatility 过滤结果 / universe 扫描时间戳。

**为什么做多/做空**：hypothesis+strategy / alpha_ref / measured edge（来源=OOS/S27 evidence）/ regime / prediction-confidence-expected_return-risk / LONG vs SHORT vs FLAT 理由。

**为什么这个仓位**：risk_budget / volatility / edge / sizing method / hard cap / PortfolioEngine 最终结果 / sizing rationale。

**TradeIntent 至少携带**（字段名可按现有 contract 调整，语义不能缺）：`decision_id / strategy_id / hypothesis_id / alpha_ref / expected_edge_bps / regime / candidate_rank / selection_reason / direction_reason / sizing_rationale / data_provenance / model_version`。

**Gate 全绿**：P0-A..P0-H PASS + 既有安全 Gates PASS + P0-E2（重启/S3 钻）PASS。

**执行形态**：≤200 USDT、HITL、无 force-open、无硬编码方向/仓位；venue=MAINNET 仅在用户明确授权后。

---

## 11. 当前距离首笔可信 MAINNET 的阻塞项

### 技术阻塞

1. 无实测 edge（P0-A 未开始；`expected_edge_bps` 恒 None）。
2. 生产 alpha 运行时休眠（无 profile 开启、无 registry、无 factor_panel 在 small_live）。
3. authority 生产调用未接线且无测试（未提交 Wave K）。
4. Universe→Ranking→Candidate 断链。
5. sizing 非 risk/edge/vol 驱动且无 rationale。
6. TradeIntent provenance 不完整。
7. Attribution 因 alpha_ref 缺失断链。
8. 无 alpha 类 preflight 检查。

### 运行/治理阻塞

9. soak Cycle #2 未到 Day14（2026-08-22），RD-1 未完成（今日）。
10. P0-E2（重启/S3 钻）尚未执行。
11. 首笔 MAINNET 需用户显式授权（本任务不自动下单）。

### 非阻塞（但需纪律）

12. 工作区未提交 Wave K——P0-B 开始前先落 commit。
13. 14 个陈旧 worktree 与 20 个未合入 master 的 commit——不影响 mainline 推进，但需在最终 push 前核对。
