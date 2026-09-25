# SigForge Production Alpha Architecture Audit

> **Type:** Read-only architecture audit + design proposal（未修改任何代码 / 配置 / 凭据 / Frozen Zone / 未下单）
> **Date:** 2026-08-11
> **Branch / HEAD:** `codex/production-alpha-pipeline` @ `f8f9327`（2026-08-10 22:43 +0800；领先 master 20 commits；无 upstream）
> **Method:** 代码优先（CodeGraph + 源码阅读 + 配置核对 + 数据库只读查询 + git/CI/运行态证据），历史报告仅交叉参照
> **Scope:** 全仓库 L0–L7 + Alpha 生产管线 + L5 执行内核 + 配置/凭据/测试/CI/soak 运行态

---

## 0. Executive Summary（核心结论）

1. **执行内核（L5）真实可信且已冻结**：OMS / HITL / RiskGuard / RiskStateService 自动风控 HALT / Kill / Flatten / Protector / Submission Ledger / Fill Immutability / Truth / Recovery / 多环境凭据隔离全部实现并有 CI 与 soak 证据。这一层不是问题。
2. **Alpha 决策链已“接线但休眠”**：生产 provider → resolver → authority → gate → intent 的代码链路存在，但没有任何 shipped profile 开启 `alpha_runtime_enabled`；small_live 数据目录没有 `alpha_registry.db`（fail-closed）；`expected_edge_bps` 永远为 None（不虚构 edge）；`integration_mode` 默认 `audit_only`。因此当前真实运行时 **alpha_ref 不会进入 TradeIntent**，authority 恒为 BLOCKED/SHADOW。
3. **当前若执行第一笔 MAINNET**，决策来源将是 L4 council 的启发式加权（单标的 BTC/USDT、方向由阈值分数决定、仓位 = 0.03 + confidence×0.02 封顶），**不带 alpha_ref / decision_id / edge / sizing rationale / universe rank**——不满足“真实决策链”的成功标准。
4. **soak 的 42 笔 demo 成交 + 21 条 live_alpha 只是执行链稳定性样本**：全部来自 `wp08f-f5-force-open` 固定 LONG 驱动（soak_demo `force_open: true`），无 alpha provenance，**不得计为 Alpha 证据**。
5. **结论**：SigForge 距离“可信的第一笔 MAINNET”缺的不是执行安全，而是 **一条被真实数据/治理证据激活、能产出具完整 provenance 的 TradeIntent 的 Alpha 决策链**。补齐它属于 P0，但不需要触碰 Frozen Zone。

---

## A. 当前真实架构图

```text
┌──────────────────────────── L0 基座 ────────────────────────────┐
│ config/settings · factory（手动装配） · profile_router            │
│ serve / serve-trading / single-instance / mode-runtime           │
│ 凭据隔离（binance_env + secrets + .env，demo/mainnet/testnet）    │
│ observability（health/metrics/heartbeat/analysis_trace）          │
└──────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─ L1 数据平面（hub + sources + data_gate + layer_health）──────────┐
│ OHLCV · funding · OI · liquidation(WS) · orderbook(REST 快照)     │
│ onchain · news(RSS+LLM) · macro/ETF/DeFi · social                 │
│ 质量门：data_gate floors · snapshot_guard · quality               │
└──────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─ L2 因子 + 预测 ─────────────────────────────────────────────────┐
│ factor engine：technical/derivatives/orderbook/onchain/news/graph │
│ factor IC/panel/decay/leaderboard（研究轨道真实）                  │
│ forecast engine：heuristic/structural/ml-direction/kronos 集成    │
│ multi-horizon term structure · regime_router（单标签）            │
│ regime_v2 概率化：默认 profile 开，small_live 关（ADR-0302）       │
│ prediction v2 字段已通，R/R gate 关闭（rr_gate_enabled=false）     │
└──────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─ L3 研究 / L3.5 情景 ────────────────────────────────────────────┐
│ research plugins（hybrid/news_digest）· news LLM · scenario       │
└──────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─ L4 决策 ────────────────────────────────────────────────────────┐
│ analyst reports → debate → supervisor → PM TradeDecision          │
│ TradeIntentBuilder（direction/size/stop/tp）→ TRADE_INTENT         │
│ alpha_resolver(shadow) → alpha gate → alpha decision(audit_only)  │
│ → bandit observation(OFF) → portfolio advisory(只读)              │
└──────────────────────────────────────────────────────────────────┘
        │ TRADE_INTENT（含 approval 流程）
        ▼
┌─ L5 执行（FROZEN）───────────────────────────────────────────────┐
│ propose → HITL approval → RiskGuard pre/size/post → SafetyGate    │
│ → OMS（order lifecycle / fill immutable / submission ledger）     │
│ → Binance adapter（mainnet/demo；testnet fail-closed）→ fill      │
│ protector stops · RiskStateService 周期 HALT · truth/recovery     │
└──────────────────────────────────────────────────────────────────┘
        │ fill
        ▼
┌─ L6 记忆（chroma / RAG） ──── L7 进化（alpha 治理 + 学习）────────┐
│ H1 生命周期注册 · S26/S27 生成/closure · scorecard/decay/pruning   │
│ EvaluationLedger（live_alpha/paper_alpha/alpha_validation）       │
│ attribution（按 alpha_ref）· learning loop（advisory）· bandit(OFF)│
│ optimizer（批次 dry-run）· shadow evaluation/portfolio/feedback    │
└──────────────────────────────────────────────────────────────────┘
```

**真实运行时关系（已核实）**

- `serve` = 观察/API runtime：不产生 TradeIntent、不下单、不自动 recovery。
- `serve-trading` = 交易 runtime：启动时 ledger 对账 → ExecutionTruthStartup；周期任务 = ledger reconcile / fill recovery / truth healing / **risk halting（已接入）**；下单只经显式 `/trade` 或 CLI。
- 唯一下单入口：`TradeService.trade` → `pipeline.propose` → HITL `confirm_and_execute` → OMS。`force_open` 仅 demo 可用（API 强制 `mode != demo` 拒绝；soak 配置为 true；small_live 为 false；preflight 强制 false）。
- 数据/账本：`sigforge.db`（OMS/orders/fills/positions）、`submission_ledger.db`、`sigforge_decision_ledger.db`（PREDICTION/TRADE_INTENT/ORDER_RESULT/OUTCOME 链）、`sigforge_evaluation.db`（forecast/signal/live_alpha/paper_alpha/alpha_validation）、`sigforge_events.db`、`factor_panel*.db`、`model_governance/`（生命周期；small_live 目前只有 model_lifecycle.db，**无 alpha_registry.db**）。

---

## B. 当前真实 E2E 链路

```text
输入：单 symbol（CLI 默认 BTC/USDT；small_live symbols=[BTC/USDT]）
  ↓
谁分析：prepare_snapshot(L1 hub+data_gate+layer_health) → run_forecast(L2)
        → run_scenario(L3.5) → run_research(L3)
  ↓
谁决策：run_council(L4)：analyst 报告 → debate → supervisor 校验
        → PM TradeDecision（加权阈值定方向；event_risk 禁开仓；size=0.03+conf*0.02 封顶）
  ↓
谁生成 intent：TradeIntentBuilder → TradeIntent（OPEN_LONG/OPEN_SHORT/…，limit/market，SL/TP）
  ↓
谁批准：pipeline.propose → approval_manager（开仓类必 HITL；auto_confirm_modes=[]）
  ↓
谁执行：confirm_and_execute → RiskGuard pre → PositionSizer(equity_pct)
        → RiskGuard post → SafetyGate → OMS → Binance demo/mainnet
  ↓
谁记录：submission_ledger · oms.record_fill（fill immutable）
        → native_alpha_projection 写 EvaluationLedger(live_alpha)
        → decision_ledger OUTCOME（pew_v1 开启时）
  ↓
谁评估：attribution（按 alpha_ref 分组）· learning loop（health/decay/suspend/retire 建议）
        · ops_gate / benchmark / alpha-report（均只读或 CLI 触发）
  ↓
谁学习：bandit 观察记录（runtime OFF）· AlphaFeedbackLoop（CLI 调用，观察-only）
        · optimizer（批次 dry-run，apply 需人工）· retrain scheduler
```

**逐层真实状态**

| 层 | 真实实现 | Placeholder / 未接入 |
| --- | --- | --- |
| L0 | 配置/装配/运行时/凭据隔离/观测 | factory 手动装配（P2 技术债）；无容器 |
| L1 | OHLCV/funding/OI/liq/orderbook 快照/onchain/news/macro | 实时 orderbook 流（depth@）缺失；news PIT 缺失 |
| L2 | factor engine+IC+panel；forecast 多模型+multi-horizon；regime 单标签 | regime_v2 概率化（small_live OFF）；R/R gate OFF；orderbook factor set 无 profile 启用 |
| L3 | 研究插件 + news LLM + scenario | — |
| L4 | council/PM/supervisor/intent builder 全链路 | alpha decision 仅 audit_only；strategy selection 只用 shadow 分数；portfolio advisory 只读 |
| L5 | OMS/HITL/risk/safety/truth/recovery/protector 全冻结 | `_fill_seq` 内存序列（PARTIAL）；多资产组合优化 advisory-only |
| L6 | chroma/in-memory/RAG | ops CLI 懒加载缺失（doctor/serve 全量 app） |
| L7 | alpha 生命周期/scorecard/decay/pruning/claim gate/attribution/learning-loop | production provider+resolver+authority 全部休眠；bandit OFF；online learning 延后（ADR-0303）；drift/versioning 缺失 |

---

## C. Capability Matrix

| Capability | Exists | Production-ready | E2E Connected | Gap | Priority |
| --- | --- | --- | --- | --- | --- |
| Binance Futures universe 拉取/过滤/缓存 | Y | Y（研究级） | N→trade 路径未连 | 过滤只有 quote/volume/exclude；`min_listing_days` 未实现；无 funding/OI/spread/vol 筛选 | P1 |
| 多币扫描 / factor rank / scan CLI | Y | Y（研究级） | N | 结果不进决策链；trade 是单 symbol | P1 |
| Cross-asset ranking → 候选选择 | Y（factor rank/leaderboard） | N | N | 无 cross-sectional score 进入 intent；无“为什么选该资产”provenance | P0 |
| 数据质量门（data_gate/layer_health） | Y | Y | Y | — | P0（保留） |
| 特征工程（technical/derivatives） | Y | Y | Y（进 forecast 特征） | orderbook/onchain 特征未进生产决策 | P1 |
| Regime 检测 | Y（单标签） | Y（单标签） | Y（event_risk 禁开仓 + 权重） | 三处实现未收敛；v2 概率化 OFF | P1 |
| Alpha 生成（factor panel → signal） | Y（ob_alpha_v1） | N | N | 无 profile 启用；无 registry；edge=None | P0 |
| Prediction / Forecast | Y（多模型） | Y | Y | R/R gate OFF；magnitude 未参与 gating | P1 |
| 信号评分 / AlphaGate | Y | Y（edge 来自 forecast 启发式） | Y | edge 非实测；无 measured-edge 输入 | P0 |
| 策略选择（StrategySelection） | Y | N（advisory） | N | 只用 shadow_alpha 历史分数；不影响方向/仓位 | P1 |
| Portfolio 构建 / 组合优化 | Y（advisory-only） | N | N | ADR-0304：组合只产软建议；无 HRP/相关性/约束 | P2 |
| Position Sizing | Y（equity_pct + 硬上限） | Y（单标的硬 sizing） | Y | 无风险预算/波动率/Kelly；intent size 来自 PM 启发式；无 sizing rationale 记录 | P0 |
| Long/Short 决策 | Y（PM 加权阈值） | Y | Y | 无 expected return/risk-adjusted 依据进入决策 | P0 |
| Risk & Safety Gates | Y（FROZEN，全绿） | Y | Y | — | P0（保留） |
| HITL / 执行策略 | Y（approval 强制） | Y | Y | — | P0（保留） |
| OMS / Binance adapter | Y（FROZEN） | Y | Y（demo soak 42/42） | 真实 mainnet 首单未发生（设计如此） | P0 |
| Order/Fill/Position 账本 | Y | Y | Y | `_fill_seq` 持久化 PARTIAL | P2 |
| Submission ledger | Y | Y | Y | — | P0（保留） |
| Evaluation ledger（live/paper alpha） | Y | Y | Y | 样本来自 force-open（无 alpha_ref）→ 不可作 alpha 证据 | P0 |
| Alpha Attribution | Y | Y（组件） | 断链 | live_alpha 无 alpha_ref → unmatched/coverage 低 | P0 |
| Alpha provenance（alpha_ref/decision_id/edge） | Y（字段） | N | N | 生产路径休眠；intent 无 alpha_ref | P0 |
| 在线学习 / bandit 选择 | Y（LinUCB 观察-only） | N | N | runtime OFF；reward 未接入；ADR-0303 | P1 |
| 学习反馈（learning loop） | Y（advisory） | N | N | 只产建议；无人力执行闭环 | P1 |
| Recovery / Reconciliation / Truth | Y（FROZEN + 周期） | Y | Y | 备份自动化缺失；news PIT 缺失 | P2 |
| 多环境隔离（demo/mainnet/testnet） | Y（FROZEN） | Y | Y | testnet 已退役 fail-closed | P0（保留） |
| 配置/凭据体系 | Y | Y | Y | 默认 config 与 small_live 存在 `data/models` CWD 相对残留（P2） | P2 |
| 测试/CI | 616 测试文件；CI 5 jobs（含 live-mvp hard gate） | Y | Y | 生产 alpha 链无 shipped-config 集成测试（flag OFF 属预期） | P1 |
| Demo/soak 与 production 路径隔离 | Y（soak force_open；small_live false） | Y | Y | soak 样本不得计为 alpha 证据（需治理声明） | P0（流程） |

---

## D. Critical Gaps

### D1. 用户点名的当前暴露问题（已核实）

| 问题 | 位置 | 状态 |
| --- | --- | --- |
| `BTC/USDT` 单标的 | `config/small_live/sigforge.yaml` `symbols: [BTC/USDT]`；preflight 强制 `symbols == ["BTC/USDT"]`；`live_credible` profile `mode=single`；CLI 单 symbol 参数 | 设计约束（首笔资金小），但 **无 universe→trade 通路** |
| `OPEN_LONG` 硬编码 | `trade_service._force_open_intent()`：固定 LONG、2% equity、`thesis="wp08f-f5-force-open"` | 仅 demo/soak 驱动；API 限制 `mode != demo` 拒绝 |
| `wp08f-f5-force-open` | 同上 + `alpha.ops_gate.force_open`（soak_demo=true；默认/small_live=false） | soak 专用；preflight 强制 false |
| 固定测试仓位 | `size_pct_equity=0.02` 硬编码于 force-open intent；PM 启发式 size=0.03+conf*0.02 | 非风险/alpha 推导 |

### D2. 结构性缺口

1. **单标的**：preflight 甚至强制 `symbols==["BTC/USDT"]`。universe/factor-rank/scan 存在但零连接 trade。
2. **force-open / hard-coded direction**：存在于 soak 驱动；已被 demo-only + preflight 隔离。✅ 安全边界完好，但必须保持“仅执行链 soak”，且其产出不得作为 alpha 样本。
3. **缺 universe discovery E2E**：universe 拉取真实，但过滤不完整（`min_listing_days` 未实现；无 funding/OI/spread/volatility 筛选），且没有“universe→ranking→候选→intent”通路。
4. **缺 multi-asset ranking E2E**：factor rank/leaderboard/scan/portfolio-backtest 是研究 CLI；cross-sectional score 不进决策，组合 advisory 不写 intent（ADR-0304）。
5. **缺真正 alpha generation（生产态）**：`production_provider`（ob_alpha_v1）真实读取 factor panel，但 (a) 无 shipped profile 开启 `alpha_runtime_enabled`；(b) small_live 无 `alpha_registry.db` → resolver fail-closed；(c) 无 factor_panel.db 在 small_live data dir；(d) `expected_edge_bps` 恒 None → authority 恒 BLOCKED。
6. **prediction 不完整**：forecast 真实；`rr_gate_enabled=false`；expected_return/drawdown 已接线但不生效；edge 是 `(prob-0.5)*200 - 5bps` 的启发式换算，非实测。
7. **decision chain 断裂**：AlphaDecision/strategy selection 只 audit；`integration_mode=audit_only`；strategy_id/decision_id 只在 enhance 模式写 intent（关闭）；方向/仓位不由 alpha 决定。
8. **risk sizing 不完整**：PortfolioEngine 只做 equity-pct 换算；无风险预算/波动率/相关性/Kelly；size 由 PM 启发式给出；无 sizing rationale 记录。
9. **alpha provenance 缺失**：TradeIntent.alpha_ref 字段存在，但生产路径不填；soak live_alpha 记录无 alpha_ref。
10. **attribution 断裂**：attribution 引擎真实，但依赖 alpha_ref/TRADE_INTENT 链；当前 live_alpha 无 alpha_ref → unmatched 高，learning loop no_data。
11. **learning feedback 缺失**：bandit runtime OFF；learning loop/feedback 只读建议；optimizer dry-run；ADR-0303 在线学习延后；无 drift/versioning。
12. **recovery/reconciliation**：已实现且周期运行（好）；残留 `_fill_seq` 内存序列、无自动备份、news PIT。
13. **execution 与 research 耦合点**：`pipeline.expected_edge_bps` 由 analyze 写（gate 输出→执行层元数据）；bandit recorder 挂在 analyze；这些是观察/元数据耦合，不改变 L5 语义，但需保持单向。
14. **demo driver 与 production 混淆风险**：soak_demo `force_open:true` + 固定 LONG 是执行 soak；`ops_gate.force_open` 可绕过 soft-block。已隔离（small_live false + preflight + API demo-only），但治理上必须声明“soak 样本 ≠ alpha 证据”。

### D3. 数据 / 决策 / intent / 反馈四问（直接回答）

- **哪些数据没进决策**：orderbook（研究轨道）、onchain（弱）、funding/OI（只进 forecast 特征，不进评分/排名）、universe rank、cross-sectional 因子。
- **哪些决策没进 TradeIntent**：alpha_ref、decision_id、strategy_id、expected_edge_bps、regime 依据、sizing rationale、universe rank、authority 状态。
- **哪些 intent 无完整 provenance**：当前所有 council intent（无 alpha_ref；strategy_source 可能仅带 hypothesis_id）。
- **哪些结果没反馈**：live_alpha 无 alpha_ref → attribution unmatched → learning no_data；bandit OFF；feedback loop 需人工 CLI。

---

## E. Production Alpha Target Architecture

目标不是修 patch，而是把现有“接线但休眠”的 seam 激活为一条**可信决策链**：

```text
Binance Futures Universe（ccxt，真实）
  ↓ Universe Filter v2（volume/funding/OI/spread/volatility/regime）
  ↓ Factor Panel（真实；orderbook+derivatives+technical）
  ↓ Alpha Hypothesis（H1 注册 → 实测 IC/OOS → S27 closure → measured edge）
  ↓ ProductionAlphaSignal（alpha_ref · edge 实测 · data_provenance）
  ↓ Runtime Resolver（registry/health/decay/evidence/symbol/regime 门）
  ↓ Alpha Authority（ENHANCE + human approval → ENHANCE_ACTIVE）
  ↓ Council Decision（方向/置信度 + alpha 依据融合，audit 先于 enhance）
  ↓ Cross-Asset Ranking（候选池 → 排序 → 选择，provenance 落 intent）
  ↓ Sizing（风险预算 + 波动率 + 硬上限；PortfolioEngine 仍是唯一硬真相）
  ↓ TradeIntent（完整 provenance：alpha_ref/decision_id/edge/regime/size 依据/rank）
  ↓ HITL → L5（FROZEN 不变）→ Binance → fill
  ↓ EvaluationLedger（带 alpha_ref 的 live_alpha）
  ↓ Attribution → Learning Loop → 治理建议 → 人工闭环
```

设计原则：

1. **Frozen Zone 零接触**：决策链全部建在 L4/L7 与 intent 契约之上；L5 只消费 TradeIntent。
2. **实测 edge 唯一来源**：edge 只能来自 S27 closure / 实测 IC-OOS 证据；绝不从 IC/confidence/factor score 推导（现有 authority 已强制）。
3. **分层激活**：先 shadow（默认）→ 证据 → enhance → 人工批准 → 生产，逐级 fail-closed。
4. **provenance 是硬契约**：TRADE_INTENT 必须携带可审计字段，缺失即拒绝进入首笔 live。
5. **单一真相源**：regime 收敛（ADR-0302/0308 已完成部分）；sizing 唯一真相 = PortfolioEngine（ADR-0304）。

---

## F. Gap → Capability → Module → Interface → Data Contract → E2E Chain → Tests → Gate

| # | Gap | Capability | Module（现状/建议） | Interface | Data Contract | E2E Chain | Tests | Gate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F1 | 无实测 edge | measured-edge 生产化 | `production_provider.py` + `alpha-produce`（已有）；补：`claim_evidence` 回填 edge | `provider(symbol,horizon,regime) -> [ProductionAlphaSignal]`；`signal.expected_edge_bps` 来自 S27 实测 | Signal: alpha_ref/edge/factor_ids/data_provenance | factor panel → alpha-produce(S26/S27) → registry → resolver | `test_production_provider` + 新增“edge 来自实测而非推导”测试 | 治理：H1 live + S27 closure |
| F2 | provider/resolver 休眠 | profile 激活 shadow runtime | `factory.py` `alpha_runtime_enabled` 接入 `resolve_profile`；small_live 开启（先 shadow） | `AnalysisProfileSettings.alpha_runtime_enabled` | 无新契约 | analyze → build_production_alpha_provider → resolver(shadow) → alpha_ref 影子 | `test_production_shadow_runtime`（已有）+ small_live 集成 | preflight 新检查“alpha_runtime_enabled 已开（或显式豁免）” |
| F3 | authority 未接入生产 | authority enhance 激活 | `authority.py`（已写，未提交）+ `evaluate_authority_from_resolved`（未提交） | `evaluate_alpha_authority(...) -> AlphaAuthorityDecision`；`alpha_authority_approved` 由人工 CLI 提供 | `strategy_source.alpha_authority` | resolver → authority → ENHANCE_ACTIVE → gate edge 替换 → intent 绑定 | `test_alpha_authority*`（未提交） | 人工批准 + preflight “authority 状态=enhance_active” |
| F4 | universe→trade 断链 | 候选选择 provenance | `universe/service.py` + 新 `opportunity_selector`（复用 factor rank） | `select_candidates(settings, panel) -> ranked candidates` | intent 增加 `candidate_rank/selection_reason`（放 strategy_source） | universe → factor rank → top-N → regime/quality 过滤 → 选择 → intent | 新 `test_opportunity_selection_e2e` | 首笔 live 要求 candidate rank 字段 |
| F5 | 无 cross-sectional ranking | 多资产排序 | `layer2_factor` rank + `multi_asset_signal.py`（已有 advisory） | `rank_symbols(panel, weights) -> [(symbol,score)]` | intent `strategy_source.cross_sectional_rank` | panel → rank → 选择 → intent | `test_multi_asset_signal` 扩展 | P1（首笔后可延） |
| F6 | sizing 无依据 | sizing rationale | `PortfolioEngine`（不动）+ intent 扩展字段 | intent.entry.size_pct_equity + `strategy_source.sizing_rationale` | `{method,edge_bps,volatility,risk_budget,cap}` | PM → sizing 规则（edge/vol/风险预算）→ PortfolioEngine 硬算 | 新 `test_sizing_rationale_contract` | preflight 校验字段存在 |
| F7 | provenance 缺失 | TRADE_INTENT 完整 provenance | `propagate_alpha_ref`（已有）+ `bind_authority_to_intent`（未提交）+ strategy_source 扩展 | intent 契约 | alpha_ref/decision_id/strategy_id/edge/regime/rank/sizing | council → alpha_ref 绑定 → authority 绑定 → publish → ledger | `test_alpha_traceability_hardening`（已有）+ 新 contract 测试 | 首笔 live 前置：provenance 必填 |
| F8 | attribution 断链 | attribution 覆盖率门槛 | `attribution.py`（已有）+ `trace.py`（已有） | `build_alpha_attribution(records, resolver)` | live_alpha 必须携带 alpha_ref | fill → live_alpha(带 ref) → attribution → report | `test_alpha_attribution` 扩展 | ops 门：coverage ≥ 阈值 |
| F9 | learning 未闭环 | 治理闭环（人工执行） | `learning_loop.py` + `learning_driver.py`（已有，advisory） | `assess_learning_loop(...) -> report`；CLI `alpha learning` | 建议必须人工确认后写 registry | outcome → attribution → health/decay → 建议 → HITL 执行 | `test_alpha_learning*`（已有） | 治理 SOP（非代码门） |
| F10 | demo/soak 与生产混淆 | 样本治理声明 | soak 配置 + `alpha-report` 分层 | `live_alpha.source` 区分 soak/driver/alpha | 样本必须带 `alpha_ref` 才计入 alpha 证据 | soak → 报表分层（research/signal/paper/live） | `test_alpha_report_layers` | 治理：报表强制分层 |
| F11 | R/R gate 关闭 | 校准后启用 R/R | `gate.py`（已有逻辑） | `rr_gate_enabled` + 实测 calibration | expected_return/drawdown 校准 | forecast v2 → gate R/R → intent | 新增 shadow 证据链测试 | 先 shadow 后 enable |
| F12 | regime v2 未用 | regime 收敛 + 概率化 | `regime_engine_v2`（已有）+ ADR-0302/0308 | 单一真相源 | regime_label/probability 入 intent | regime → 权重/路由 → intent | 已有组件测试 | P1 后置 |

---

## G. 实盘最短可信路径

```text
Architecture Baseline（本次审计 = 基线确认）
  ↓
P0-A 实测 edge 生产化（一个真实 hypothesis：注册 H1 → IC/OOS → S27 closure → measured edge）
  ↓
P0-B profile 激活 shadow runtime + authority（先 shadow，人工批准后 enhance）
  ↓
P0-C 机会选择 + provenance 契约（universe/rank 至少进入 intent 的 selection 字段）
  ↓
P0-D sizing rationale + 决策融合（edge/regime 进入方向与仓位，PortfolioEngine 仍是硬真相）
  ↓
P0-E E2E DEMO 验证（真实决策链在 demo 跑 N 单：provenance 全字段、attribution coverage、无 force-open）
  ↓
P0-F MAINNET Preflight（现有 preflight + 新增 alpha provenance / authority 检查；RD 钻完成）
  ↓
First ≤200 USDT MAINNET（HITL；intent 必须带 alpha_ref/decision_id/edge/rank/sizing）
```

**第一笔 MAINNET 的允许条件（全部满足才可）**：

1. intent 来自真实决策链：alpha_ref ≠ None，且 registry 状态 = live、authority = ENHANCE_ACTIVE（或经治理批准的最小等效路径，如“measured forecast edge + 明确决策依据”）。
2. `expected_edge_bps` 来自实测证据（S27 closure / walk-forward OOS），非 IC/confidence/factor score 推导。
3. TradeIntent 完整 provenance：decision_id、strategy_id、hypothesis_id、edge、regime、sizing rationale、candidate rank（单标的也须有 selection 依据）。
4. 无 `force_open`、无硬编码方向/仓位；方向与 size 由决策链产出并经 RiskGuard/PortfolioEngine 复核。
5. E2E demo 验证通过（同一链路在 demo 环境 ≥ N 单，全字段可审计，attribution 有 alpha_ref 覆盖率）。
6. 现有 preflight 全 PASS（FROZEN 门不动）+ 新增 alpha provenance 检查 PASS + P0-E2 重启/S3 钻完成。
7. HITL 人工审查 intent provenance 后显式确认。

---

## H. Stage / Gate 重估

| Gate | 类型 | 判定 |
| --- | --- | --- |
| Stage 0 本机 Dry Run（allow_real_order=false 构造强制） | 真正的安全硬门 | 保留 |
| Stage 1/2 Demo soak ≥14d + RD-1/2/3 + 日检 | 运行环境门 | 保留；只证明执行稳定性 |
| Stage 3 Live ≤200（preflight 23+ 项） | 真正的安全硬门（FROZEN） | 保留；需追加 alpha provenance 检查 |
| P0-E1 classic testnet 退役 | 历史遗留门 | 已关闭（fail-closed 保留） |
| P0-E2 重启/S3 钻 | 运行环境门 | 保留；RD-1 定于 8/11 |
| P0-E3 首笔 live | 流程治理门 + 用户门 | 保留；但按现状执行不满足“真实决策链”标准 |
| WP-08F F-5 soak（force-open） | 运行环境门（执行 soak） | 保留为执行 soak；**禁止作为决策来源/alpha 证据** |
| production-hardening | 安全硬门（已完成/冻结） | 保留 |
| production-alpha-pipeline（当前分支 Wave I/L/M/N + 未提交 Wave K） | 流程治理门（接线完成，未激活） | 保留；这是 P0 的主战场 |
| Wave J / K 历史工作 | 历史遗留 | Wave K authority seam 是当前未提交状态，需先落 commit |
| `p0-live-alpha-runbook`（Freqtrade 升档） | 历史遗留门 | 已弃用为 promotion 路径；保留文档但不再作为门 |
| `alpha.ops_gate.force_open` 默认/soak | 流程治理门 | soak=true 属预期；默认/small_live=false 且 preflight 强制 |
| ops_gate soft_block live / auto_confirm_modes=[] / HITL 矩阵 | 真正的安全硬门 | 保留 |

**结论**：无“已不适合当前目标”的门需要删除；需要新增的是 **alpha provenance 前置门**，并把“soak 样本 ≠ alpha 证据”写成治理声明。

---

## I. P0 / P1 / P2

### P0（第一笔可信 MAINNET 之前必须完成）

1. 实测 edge 生产化：选定 1 个真实 hypothesis，完成 H1 注册 → 实测 IC/OOS → S27 closure → measured edge 回填（或等效“measured forecast edge”治理路径）。
2. 激活生产 alpha 运行时：small_live 开启 `alpha_runtime_enabled`（先 shadow），authority 在人工批准后进入 enhance。
3. TradeIntent provenance 契约：alpha_ref / decision_id / strategy_id / edge / regime / sizing rationale / selection 依据必填。
4. 机会选择最小闭环：即使首笔单标的，也必须产出一条可审计的“为什么是这个资产/方向/仓位”链。
5. E2E demo 验证 + attribution 覆盖率门槛 + preflight 扩展。

### P1（首笔后立即补齐）

- 实时 orderbook 流 + OFI/CVD/slope 因子（当前只有 REST 快照 + 静态 5 因子）。
- regime 收敛 + small_live 启用 v2 概率化。
- bandit production selection 设计（先离线 replay/scorecard 证据）。
- prediction v2 R/R 启用（校准后，shadow 先行）。
- multi-asset ranking 进入决策；组合相关性/HRP（仍 advisory → 后硬化）。
- drift detection、model versioning/rollback、`_fill_seq` 持久化、自动备份。
- universe filter 补齐（funding/OI/spread/vol、`min_listing_days` 实现）。

### P2（增强能力）

- Monte Carlo / stress；online learning（river/FTRL，按 ADR-0303 前置）；news PIT；正式 council 仲裁指标；whale-wallet；stablecoin 特征；FinRL runtime；notification 整合；factory DI 容器化。

---

## J. 当前分支 / 未提交状态 / 纪律建议

- 当前 HEAD `f8f9327`（Wave N P5），工作区未提交：Wave K authority 实现（`authority.py` / `authority_comparison.py` / `readiness_authority.py`）+ `decision_pipeline.py`/`runtime_factory.py` 改动 + 6 个新测试 + 3 份审计/计划文档 + soak 文档更新。
- 建议：**先独立 commit 这批 Wave K 接线与测试**（targeted tests 已存在），再进入 P0-A 的实施；提交粒度 = capability，每步 diff/Frozen Zone 检查 + 独立 commit。
- 本审计未改动任何代码/配置/凭据；新增文件仅本报告（docs/superpowers/audits/）。

## 附录：关键证据索引

- 未提交 diff：`decision_pipeline.py`（authority edge 进 gate）、`runtime_factory.py`（evaluate_authority_from_resolved）
- 休眠证据：`settings.py` `alpha_runtime_enabled=False`、`integration_mode=audit_only`、`rr_gate_enabled=False`、`bandit_runtime.enabled=False`；无 shipped profile 开启；small_live 无 `alpha_registry.db`、无 `factor_panel.db`
- force-open 隔离：`trade_service._force_open_intent`、`api/app.py:863`（demo-only）、`live_preflight.py`（force_open false + symbols==[BTC/USDT] + REQUIRED_SAFETY_FLAGS 18 项）
- 运行态：`data/small_live/health/sigforge_heartbeat.json`（demo env、truth=true、f8f9327）；`data/soak_testnet_v2`（42 orders/42 fills/21 live_alpha，Cycle #2 Day0=8/8，Day14=8/22）
- 评估账本（只读）：small_live 6 forecast/6 signal/1 live_alpha；root 58/58/4/1 ops_gate_block；soak 21 live_alpha
- 闭环模块：`attribution.py`、`learning_loop.py`、`closure.py`、`alpha_feedback_loop.py`、`bandit/*`（observe-only）、`strategy_selection.py`（advisory）
- 治理/设计：ADR-0302/0303/0304/0306/0514；`docs/superpowers/audits/2026-08-09-*`（Sprint 2 readiness、completion matrix）；`docs/superpowers/plans/2026-08-08-*`（mainline roadmap、safety closure）
