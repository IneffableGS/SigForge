---
name: SigForge Alpha OS
description: 一个可以整天坐在它面前的交易终端：白底网格上的精密仪器，精密、克制、清晰，让每一项市场数据、研究证据与交易决策都经得起核对。
colors:
  canvas: "#FFFFFF"
  surface: "#FFFFFF"
  surface-raised: "#FFFFFF"
  inset: "rgb(20 20 20 / 0.04)"
  line: "#E6E6E6"
  line-strong: "#D4D4D4"
  grid-line: "rgb(20 20 20 / 0.08)"
  grid-rule: "rgb(20 20 20 / 0.12)"
  grid-tick: "rgb(20 20 20 / 0.45)"
  ink: "#141414"
  ink-2: "#3A3A3A"
  ink-3: "#5C5C5C"
  ink-4: "#6B6B6B"
  ink-on-solid: "#F6F6F5"
  mute-solid: "#A3A3A3"
  field-edge: "#8A8A8A"
  tide: "#0462D3"
  tide-hover: "#0352B1"
  tide-soft: "rgb(4 98 211 / 0.07)"
  tide-border: "#C0D8F4"
  on-accent: "#FFFFFF"
  up: "#0D7A50"
  up-soft: "rgb(15 138 95 / 0.08)"
  down: "#C22C44"
  down-soft: "rgb(208 58 82 / 0.08)"
  danger-solid: "#BD2B43"
  warn: "#9A5C0A"
  warn-soft: "rgb(194 124 18 / 0.09)"
  sim: "#4E41BB"
  sim-soft: "rgb(78 65 187 / 0.07)"
  sim-border: "#D3CEF8"
  scrim: "rgb(20 20 20 / 0.36)"
typography:
  overview-title:
    fontFamily: "Newsreader Variable, Noto Serif SC Variable, Georgia, serif"
    fontSize: "3.5rem"
    fontWeight: 450
    lineHeight: 1.12
    letterSpacing: "-0.035em"
  display:
    fontFamily: "Newsreader Variable, Noto Serif SC Variable, Georgia, serif"
    fontSize: "2rem"
    fontWeight: 500
    lineHeight: 1.1
    letterSpacing: "-0.015em"
    fontFeature: "\"lnum\", \"tnum\""
  headline:
    fontFamily: "Newsreader Variable, Noto Serif SC Variable, Georgia, serif"
    fontSize: "1.5rem"
    fontWeight: 500
    lineHeight: 1.3
  title:
    fontFamily: "Newsreader Variable, Noto Serif SC Variable, Georgia, serif"
    fontSize: "1.25rem"
    fontWeight: 500
    lineHeight: 1.4
  nav:
    fontFamily: "Source Serif 4 Variable, Noto Serif SC Variable, Georgia, serif"
    fontSize: "14px"
    fontWeight: 500
    lineHeight: 1.5
  body:
    fontFamily: "Source Serif 4 Variable, Noto Serif SC Variable, Georgia, serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.6
    fontFeature: "\"lnum\", \"tnum\""
  label:
    fontFamily: "Source Serif 4 Variable, Noto Serif SC Variable, Georgia, serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
  code:
    fontFamily: "JetBrains Mono Variable, ui-monospace, monospace"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.6
  status:
    fontFamily: "JetBrains Mono Variable, ui-monospace, monospace"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.333
    letterSpacing: "0.04em"
rounded:
  sm: "3px"
  md: "4px"
  lg: "4px"
  xl: "0px"
  2xl: "0px"
  full: "9999px"
spacing:
  hairline-gap: "4px"
  tight: "8px"
  inner: "12px"
  gutter-sm: "16px"
  card: "28px"
  section: "28px"
  page-bottom: "48px"
components:
  button-primary:
    backgroundColor: "{colors.tide}"
    textColor: "{colors.on-accent}"
    typography: "{typography.nav}"
    rounded: "{rounded.md}"
    padding: "9px 16px"
  button-primary-hover:
    backgroundColor: "{colors.tide-hover}"
  button-secondary:
    backgroundColor: "transparent"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.md}"
    padding: "9px 16px"
  button-card-action:
    backgroundColor: "{colors.tide-soft}"
    textColor: "{colors.tide}"
    rounded: "{rounded.md}"
    padding: "9px 16px"
  button-card-neutral:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "9px 16px"
  button-danger:
    backgroundColor: "{colors.danger-solid}"
    textColor: "#ffffff"
    rounded: "{rounded.md}"
    padding: "9px 16px"
  nav-pill:
    textColor: "{colors.ink-3}"
    typography: "{typography.nav}"
    rounded: "{rounded.md}"
    padding: "7px 12px"
  nav-pill-active:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "7px 12px"
  status-line-item:
    textColor: "{colors.ink}"
    typography: "{typography.status}"
    rounded: "0px"
    padding: "8px"
  sim-badge:
    backgroundColor: "{colors.sim-soft}"
    textColor: "{colors.sim}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "3px 8px"
  card:
    backgroundColor: "transparent"
    rounded: "{rounded.xl}"
    padding: "28px"
  modal:
    backgroundColor: "{colors.surface-raised}"
    rounded: "{rounded.2xl}"
    padding: "28px"
  overview-card:
    backgroundColor: "transparent"
    rounded: "{rounded.xl}"
    padding: "28px"
  overview-panel:
    backgroundColor: "{colors.inset}"
    rounded: "{rounded.lg}"
    padding: "16px"
  input:
    backgroundColor: "{colors.inset}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "10px 16px 10px 36px"
---

# SigForge — System Technical Design & True Architecture

> **Verification Baseline**：Verified against local repository at HEAD `ccf7f9cb` (`integrated`, `2026-12-05`).
> **Scope**：Part I 记录当前系统的真实技术架构、源码路径、入口调用链、数据/验证合同与已知技术债；Part II 完整保留 `2026-11-11` 确立的前端视觉设计系统规范。
> **Status Legend**：`IMPLEMENTED` | `PARTIALLY_IMPLEMENTED` | `PLANNED` | `DEPRECATED` | `NOT_VERIFIED`。

---

## Part I. System Technical Design & True Architecture

### 1. 总体架构与层次职责

SigForge 是 Python 包 `sigforge`（`src/sigforge/`）+ React 前端（`frontend/`）构成的 Crypto Alpha OS，围绕 **Research（探索与受控验证）**、**Production（受控执行与风控）** 与 **Governance（静态边界与台账门禁）** 三条主线组织：

```text
接口层   src/sigforge/cli/ (sf)      src/sigforge/api/ (FastAPI + /api bridge)      frontend/ (React 19 + Vite 6)
                │                                        │ ▲ HTTP /api/*
                ▼                                        ▼ │
组合根   src/sigforge/application/   factory.py 构建 SigForgeApp；用例服务、双研究入口、成本语义、实验交易器
                ▼
领域层   layer0_universe → layer1_data → layer2_{factor,forecast,graph🔒F}
         → layer3_{research🔒F,scenario🔒F} → layer4_decision🔒F → layer5_execution🔒FZ
         → layer6_memory🔒F → layer7_evolution (research / alpha / certification)
         辅助域：research_data/  experiments/  pilot/  notifications/  plugins🔒F/  intelligence🔒F/
                ▼
基础层   contracts/ (Pydantic 领域合同与基础指标)   core/ (配置/事件总线/ccxt/secrets🔒FZ)   persistence/ (SQLite)
治理层   governance/ (`python -m sigforge.governance check`，CI 强制执行)
```

> 注：`🔒FZ` 表示 Frozen Zone（CI 强制零 diff）；`🔒F` 表示 Evidence Freeze（`FREEZE-2026-11-05`，有效期至 `2027-01-31`，停止开发、不接入新主线）。

**依赖与边界硬约束**（`IMPLEMENTED`，由 `config/governance.yaml` 强制检查）：
- 单向依赖方向：接口层 → `application/` → 领域层 → 基础层；`contracts/` 严禁 import `layer*` 或 `application/`（`architecture_boundary` 为 `BLOCK`）。
- 包循环上限：`import_cycle_ceiling.max_largest_scc_size = 3`（`HG-BATCH-1026D`），仅可降低、不可抬高。

---

### 2. 四种 Truth 边界与层次职责

| Truth 类别 | 权威来源 | 严禁混淆的边界 | 当前状态 |
|---|---|---|---|
| **Research Truth** | 样本外验证结果、`ResearchResult`、`ResearchEvidence`、预注册评估 | 探索记账 `ExplorationRecord` 永不自动升格为正式 `ResearchEvidence` | `IMPLEMENTED` |
| **Economic Truth** | 真实交易所成交回报（`execution_fills`）与 `EconomicSample`（`REAL_EXCHANGE_FILL`） | 模型假设成本（`CONSERVATIVE_MODEL`）与行情费率（`MARKET_DATA`）不得冒充已实现会计真相 | `PARTIALLY_IMPLEMENTED`（仅 `fee_usdt` 在库中存在；已实现资金费现金流与每笔滑点基准缺失） |
| **Execution Feasibility** | `universe_quality` 流动性/振幅门禁、杠杆档位 `/fapi/v1/leverageBracket`、最小名义额 | 历史 K 线回测可行不等于实盘流动性与逐仓杠杆可行 | `PARTIALLY_IMPLEMENTED` |
| **Execution Truth** | 生产授权链（`POST /trade` + Frozen Zone `layer5_execution`）或限时范围文件下的 `experimental_live.py` | **研究结论永远不直接授权下单**；`simulation_ledger.json` 不是生产 OMS 对账 | `IMPLEMENTED` |

**L1–L4 核心层次真实状态**：
- **L0 Universe & L1 DataHub**（`layer0_universe/`、`layer1_data/`、`research_data/`）：`IMPLEMENTED`。负责 Binance Data Vision 日/分钟 K 线、衍生品 Funding/Metrics 采集、PIT 宇宙月度成员合同（`binance_index20_v1.json`、`binance_perp_index100_v1.json`）及本地 SQLite 存储。
- **L2 Factor & Forecast**（`layer2_factor/`、`layer2_forecast/`）：`PARTIALLY_IMPLEMENTED`。因子面板与筛选（`research_panels.py`、`portfolio_backtest.py`）和 HAR-RV 波动率模型（`volatility.py`）处于活跃主线；`layer2_forecast/models/{kronos,chronos2,timesfm_runtime,timegpt,ml_direction,event_market,macro}.py` 与 `regime_router.py` / `regime_engine_v3.py` 处于 **Evidence Freeze**（`DEPRECATED` / 冻结至 `2027-01-31`）。
- **L3 Hypothesis / Research & L4 Council / Decision**（`layer3_research/`、`layer3_scenario/`、`layer4_decision/`）：**Evidence Freeze**（`DEPRECATED`，LLM 对照试验已于 `2026-12-03` 经 `CHG-2026-12-006` 正式结案为无显著正向增量，排入 `2027-01-31` 移出）。当前活跃的策略假设管理已迁至 `application/research_hypotheses.py` 与 `research_authoring.py`。

---

### 3. 核心模块规格卡（已核验源码）

#### 3.1 Research Authoring（探索工作台入口）
- **职责**：管理研究假设、策略规格、日内规格、模型实验、深度序列模型、因子挖掘与 Holdout 测试的“提议 → 无收益预检 → 人工批准 → 单次子进程运行 → 探索记账”生命周期。
- **真实源码路径**：`src/sigforge/application/research_authoring.py`、`src/sigforge/application/research_runs.py`、`src/sigforge/application/research_records.py`、`src/sigforge/api/bridge_research_authoring.py`、`scripts/research/research_run.py`。
- **主要入口**：HTTP `/api/research/*`（经 `bridge_research_authoring.py`）→ `research_authoring` → `research_runs.start()` → 子进程 `scripts/research/research_run.py <kind> --record-id <id>`。`POST /api/research/strategy-interview`（`application/strategy_interview.py`）只把自然语言收成一条周度规格草稿或追问缺的字段，不写记录、不读收益、不批准运行；提交和一次探索回测仍走既有 `strategy-specs` 的提议与所有者批准。
- **关键调用关系**：按 `kind` 分发至 `weekly_backtest_job`、`intraday_backtest_job`、`model_experiment_job`、`deep_sequence_job`、`factor_mining`、`holdout_test_job`；完成后先追加 `ExplorationRecord` 到 `data/research/discovery/exploration_ledger.jsonl`，再原子写入 `data/research/runs/<record_id>/result.json`；若为 `intraday_spec` 且含 `research_clock="phase2_single_contract"`，额外投影 `simulation_ledger.json`。
- **输入与输出**：输入为 JSON spec（按 `spec_sha256` 去重）；输出为 `status.json`、`result.json`、`ExplorationRecord` 及可选的 `scores.json`/`trades.jsonl`/`signals.json`/`candidates.jsonl`。
- **依赖合同**：`stat_kind="EXPLORATORY"`、`authorizes_orders=false`；`exploration_accounting.py` 硬编码拒绝正式证据字段名（`net_edge`/`ci_low`/`alpha`/`certified`/`candidate`/`strategy_authority`）。
- **当前实现状态**：`IMPLEMENTED`。
- **已知限制**：多数 job（除 Phase 2/4/5 外）缺少 `store_sha256`、`logical_dataset_hash`、`quality_report_hash`；未在 job 结果中接入 DSR 与 PBO 诊断。

#### 3.2 Canonical Research Entry（受控证据入口）
- **职责**：为受控研究与实盘经济测量提供 fail-closed 的规范对象链（`ResearchIntent → DatasetIdentity → ReplayManifest → ResearchRun → ResearchResult → ResearchEvidence → Qualification`）。
- **真实源码路径**：`src/sigforge/application/canonical_research_entry.py`、`src/sigforge/application/research_foundation_run.py`、`src/sigforge/application/research_result_adapter.py`、`src/sigforge/application/research_result_evidence.py`、`src/sigforge/application/research_evidence_store.py`、`src/sigforge/application/research_qualification_adapter.py`。
- **主要入口**：`canonical_research_entry.canonical_research_entry(intent, ...)`（由 `research_foundation_run.py`、`h03_measurement_pipeline.py` 等调用）。
- **关键调用关系**：`resolve_research_requirement` → 数据采集 → `build_dataset_identity` → `ReplayManifest` → `produce_admission` → `build_canonical_research_run` → `ResearchRunStore` → `research_result_adapter` → `ResearchEvidenceStore`。
- **输入与输出**：输入 `ResearchIntent` + `ResearchUnit(LOCKED)`；输出字节级可验证的 `ResearchRun`、`ResearchResult`、`ResearchEvidence`。
- **依赖合同**：`contracts/{dataset_identity,replay_manifest,research_run,research_result,research_evidence,research_unit}.py`。
- **当前实现状态**：`IMPLEMENTED`（服务于 H03 与真实成交经济样本平面）。
- **已知限制**：与 `research_authoring` 存在两套并行运行/结果存储，身份不互通。**设计原则：保留双入口，严禁擅自合并或新增第三套 Research Entry**。

#### 3.3 Experimental Live Trader（限时实验实盘孵化器）
- **职责**：在所有者签字的限时范围文件（有效期至 `2027-01-31`）与后端 Kill Switch 约束下，自动执行 S1、S2、S4 三个组合孵化策略。
- **真实源码路径**：`src/sigforge/application/experimental_live.py`、`src/sigforge/application/low_vol_book.py`、`src/sigforge/application/trend_book.py`、`src/sigforge/application/event_sleeve.py`、`scripts/ops/experimental_trader.py`。
- **主要入口**：`scripts/ops/experimental_trader.py`（周一 09:15 调仓调度 S1/S2；每日 09:15 调度 S4）。
- **关键调用关系**：读取 `docs/governance/2026-11-05-experimental-live-unattended-scope.json` → 只读校验 `data/soak_demo/sigforge.db` Kill Switch 状态 → S1（`S1-COUNCIL-LOWVOL-1W`）与 S2（`S2-TSMOM-VT-1W`）计算目标仓位并经 Frozen Zone `leverage_engine.optimize_symbol_leverage` 计算 1x–37x 动态逐仓杠杆（含 `universe_quality` 与 10% 日内振幅降杠杆至 ≤10x 规则）；S4（`S4-NEWPERP-FADE`）执行新永续做空 + `ALLUSDT` 2x 对冲（持有 21 天）。
- **当前实现状态**：`IMPLEMENTED`（受范围文件与 Kill Switch 保护，不得擅自修改）。
- **已知限制**：`experimental_live.py:1` 与 `low_vol_book.py:1` 文件头注释仍沿用旧名 `H-LOWVOL-1W`（运行时已通过 `CHG-2026-12-004` 正式更名为 `S1-COUNCIL-LOWVOL-1W`）。

#### 3.4 Phase 2–5 已关闭研究接口（受保护历史合同）
- **Phase 2**（`2026-11-30`，`CLOSED WITH CONDITIONS`，`CHG-2026-11-078`）：`research_input_manifest.py` 与 `intraday_backtest_job.py` 的 `phase2_single_contract` 研究时钟；仅接受 `GenericDeclarativeStrategy`，拒绝 `cost_bps_per_side` 与 `funding_bps_per_8h > 0`（标 `NOT_MODELED`）。
- **Phase 3**（`2026-12-03`，`CLOSED — PASS WITH KNOWN LIMITATIONS`，`CHG-2026-12-003`）：`src/sigforge/layer7_evolution/research/simulation_ledger.py`，仅按 SHA-256 绑定投影 Phase 2 的 `result.json` + `trades.jsonl` 为只读 `simulation_ledger.json`，不接入 OMS。
- **Phase 4 / Phase 5**（`2026-12-01`，`CLOSED — PASS WITH KNOWN LIMITATIONS`，`CHG-2026-12-003`）：`src/sigforge/layer7_evolution/research/index20_fixed_trend.py`（固定 2026-12 20 币）与 `index20_pit_trend.py`（逐月 `MONTHLY_INDEX20_PIT`），调用既有 `weekly_backtest.run`（`trend_sign` 28/84、`COST_BPS_PER_SIDE=8.5`），区分 5 种经济状态（`COMPLETE`/`FLAT_COST`/`FLAT`/`INCOMPLETE_EXIT`/`DATA_GAP`）。

---

### 4. 现有五套回测引擎对比

**架构原则**：保留现有独立引擎与历史关闭接口；**当前不应通过新建 `UnifiedPortfolioBacktester` 或第三套统一回测框架来解决引擎差异**，应在外围通过纯只读 Result Adapter 统一结果与元数据视图。

| 引擎 | 真实源码路径 | 输入与时间频率 | 收益与权益口径 | 成本与 Funding 处理 | 指标口径与已知问题 | 状态 |
|---|---|---|---|---|---|---|
| **Weekly** | `layer7_evolution/research/weekly_backtest.py` + `funding_carry.py` + `trend_following.py` | 日线收盘 + 月度成员表 + Funding 结算；周一调仓、周日收盘到下周日收盘 | 组合总敞口 1；复利计算 `total_return` 与 `max_drawdown` | 固定 `COST_BPS_PER_SIDE = 8.5`（`CALIBRATED`）；锚点公式内缺失 Funding 仍按 `0.0` 处理以保护 `1e-9` 锚点，由 `weekly_backtest_job` 附带只读 `funding_diagnostics` 显式揭示缺失率与混合周期 | `ddof=1`，`sqrt(52)` 年化，块自助 `p_positive`；`weekly_backtest_job` 已接入只读 DSR 诊断（`validation_diagnostics`）与 `funding_diagnostics`，外围适配层同步计算 `quality_report_hash` 并提供闭环收口报告 | `IMPLEMENTED`（锚点受 `1e-9` 回归保护） |
| **Intraday** | `layer7_evolution/research/intraday_backtest.py` + `intraday_backtest_job.py` | 单合约 `OHLCVSeries`（1m/5m/15m 等）+ `InstrumentSpec` + `AccountRiskConfig` | 逐 bar 事件驱动、绝对资金权益曲线（含 TP1/TP2/保本）；日收益率按逐日起始权益复利 | `InstrumentSpec` 默认 `commission_bps=0, slippage_bps=0, funding_bps_per_8h=0`（经 `ResearchCostBinding` 标为 `NOT_MODELED`）；非 0 时硬编码 8h 结算；Phase 2 拒绝 funding > 0 | `ddof=1`，24/7 市场按 `365d` 年化（设置 `session_open_utc_minutes` 时按 `252d`），已补 `daily_sortino`/`cagr`/`metrics_semantics`；`intraday_backtest_job` 已接入只读 DSR 诊断 | `IMPLEMENTED`（8h Funding 仍受限于数据合同） |
| **Factor Portfolio** | `layer2_factor/portfolio_backtest.py` | `FactorPanelStore` 因子面板 + 指定 `horizon` forward returns；防重叠调仓 | 等权 Top-K 多头；复利权益曲线 `equity *= 1 + net` | 默认 `turnover_cost_bps = 5.0`（`HYPOTHETICAL`）；无 Funding（`NOT_MODELED`）；可经 `ResearchCostBinding` 显式映射 | `contracts/risk_metrics.sharpe`（`ddof=1`），`365*24` 小时年化；可由 `exploratory_result_adapter.py` 补充 Sortino/CAGR | `IMPLEMENTED` |
| **Deep Sequence** | `layer7_evolution/research/deep_sequence_job.py` | 单合约 12 维因果 OHLCV/指标特征；PyTorch CPU GRU/LSTM/TCN expanding walk-forward（purge=`horizon+2`）；**Batch 6 已补** `input_lineage.logical_dataset_hash` 与因果基线对照（`always_long`/`trailing_sign`/`zero_flat`） | `pos = tanh(pred)`；非重叠 H-bar 步进；已改为复利权益曲线（保留 `additive_return_pct` 参考） | 硬编码 `COST_BPS_PER_SIDE = 4.0`（`ASSUMED`）；无滑点与 Funding（`NOT_MODELED`）；可经 `ResearchCostBinding` 显式映射 | 已修正为 `ddof=1` 与复利 MDD，已补 `sortino_annualized`/`cagr`/`metrics_semantics`、只读 DSR 诊断与输入切片血缘；历史遗留结果由外围适配层按 `ddof=0` 保留原语义 | `IMPLEMENTED` |
| **PnL / Forecast Replay** | `application/pnl_backtest.py` | 单合约 `OHLCVBar` + `ForecastEngine` + 冻结的 L3/L4 `DecisionOrchestrator`；`step >= horizon` 防重叠 | `_position_return(action, bias, actual_return)`；复利权益曲线 | 默认 `fee_bps=4.0, slippage_bps=2.0`（`ASSUMED`）；无 Funding | `ddof=1`，365 天年化；依赖冻结管线 | `DEPRECATED`（不扩建） |
| **Stat-Arb Pair（Batch 5 新增离线引擎）** | `layer7_evolution/research/cointegration.py` + `stat_arb_backtest.py`（`stat_arb_pairs/1`） | 双合约对齐时间序列（价格 + 可选双腿 Funding）；因果滚动窗口 OLS 重估与 Z-score 进出场 | 双腿归一化总敞口 `\|w_y\|+\|w_x\|=1`；复利收益与 2x 成本对比 | 经 `ResearchCostBinding` 映射 `fee`（默认 8.5 bps `ASSUMED`）与可选双腿 `funding`（`CALIBRATED` / `NOT_MODELED`），输出只读 `funding_diagnostics` | `contracts/risk_metrics.py` 全套指标（`ddof=1`、24/7 年化）、块自助、DSR 与全套协整/OU 诊断；已接入 `adapt_stat_arb_result` 与 `build_exploratory_closure_report` | `IMPLEMENTED`（仅离线研究，不连实盘） |
| **Gianluca Wave Expectancy（独立离线事件引擎）** | `layer7_evolution/research/gianluca_wave_expectancy/`（`gianluca_wave_expectancy/1`）+ `application/gianluca_wave_service.py` + `config/research/gianluca_wave_expectancy.yaml` + `scripts/research/gianluca_wave_expectancy_ablation.py` + 前端 `GianlucaWaveConfigPanel.tsx`（挂于 `#/models/backtests`，核心层 + 高级折叠抽屉） | 多合约 1m→1h/15m/4h 严格重采样 OHLCV + 真实 `funding_rates` + `data_hygiene`；严格因果价值区（日内冷启动按周期自适配）/ 独立解耦的 ATR 分位与 BOCPD 变点 / 波浪衰竭状态机 / 连败虚拟追踪 / 滚动凯利 / `DirectionMode` 多空切换与多币种风控锁（`t` 收盘信号、`t+1` 开盘入场、同 bar 强平→止损→止盈） | 支持 `CompoundingSizingConfig` 动态实时权益复利 / 固定本金对照、固定风险 vs 评分凯利双模式、复利封顶与单币名义上限、币安阶梯保证金档位（`LeverageBracketTier`）动态降杠杆、小本金跳过→复利自动解锁、峰值高水位动态回撤软刹车/硬熔断、币安 `Decimal` 步长/`min_notional` 校验与 120h 断层保守平仓 | 经 `ResearchCostBinding` 映射 Maker/Taker 手续费（`ASSUMED`）、单边滑点（`ASSUMED`，Maker 止盈要求严格穿透）与真实时间戳 `funding`（`CALIBRATED` + `funding_diagnostics`），支持 1x/2x 成本压测切换并只读暴露 `execution_assumptions` | `contracts/risk_metrics.py`（`ddof=1`、365d 日频年化）、块自助、诚实试次 DSR、CSCV PBO、IS/OOS + Walk-Forward 期望值衰减预警、`check_truncation_invariance` 防泄漏验签与交互 REST 接口 `/api/research/gianluca-wave/{config,config/reset,backtest,runs}`（v2 契约含 v1 自动迁移、单飞 409 锁、Pydantic 安全边界、非有限浮点清洗、强制 `EXPLORATORY` & `authorizes_orders=false`） | `IMPLEMENTED`（仅离线探索研究，与 S1/S2/S4 完全隔离） |
| **Swing Trend Breakout（双时钟离线突破引擎）** | `layer7_evolution/research/swing_trend_breakout/`（`swing_trend_breakout/1`）+ `config/research/swing_trend_breakout.yaml` + `scripts/research/swing_trend_breakout_study.py` | 4H 闭合 K 线信号（EMA50 + Donchian20 + ATR14 + 可选放量过滤）+ 1H 盘中撮合与真实 `funding_rates` + `data_hygiene`；严格防同 Bar 自触发的 Chandelier 追踪止损（4H 收盘更新、仅作用于后续 1H bar）、阶段止盈保本（+1.5R 严格穿透）、同 bar 强平→止损/追踪→阶段止盈 | 固定 1R 仓位、3 并发与 5% 组合风险锁（保本位以上风险计 0）、6×4H 亏后冷却、双轨回撤（`would_halt_at_20pct_date` 观测 vs 130U 20% 硬熔断）、币安 `Decimal` 步长校验与 120h 断层保守平仓 | 复用 `ResearchCostBinding` 映射 Maker/Taker 手续费（`ASSUMED`）、单边滑点（`ASSUMED`，2x 压测对阶段/固定止盈保守施加双倍滑点）与真实时间戳 `funding`（`CALIBRATED` + `funding_diagnostics`） | 7 组预设零网格对照（`number_of_trials=7`）、仅凭 IS 选型小资金组、4 折 Walk-Forward、CSCV PBO（`n_blocks=12`）、块自助、双遍确定性重放与 `check_truncation_invariance`；已接入 `adapt_swing_trend_breakout_result`（强制 `EXPLORATORY`、`authorizes_orders=false`） | `IMPLEMENTED`（仅离线探索研究，与 S1/S2/S4 完全隔离） |

---

### 5. 数据模型、数据合同、时间语义与 PIT Universe

- **本地数据资产**（`VERIFIED_LOCAL` at `2026-12-05`，详见 `docs/audits/2026-12-01-binance-historical-data-availability.md`）：
  - `data/research/universe100/perp_daily.db`：925 符号日线 `daily_bars`（`2020-01-01`..`2026-12-03`）、`contract_types`（含 `PERPETUAL/COIN` 与 `TRADIFI_PERPETUAL/*`，由 `CHG-2026-12-007` 按 `2025-12` 分界过滤 TradFi 复用 ticker）。
  - `data/research/universe100/derivatives.db`：`funding_rates` 871,473 行 / 393 符号（`2020-08-01`..`2026-12-05`）；`metrics_1d` 40,275 行 / 217 符号（`2025-10-27`..`2026-12-03`）。
  - `data/research/studies/minute_klines.db`（~4.0 GB）：20 个当前 USDⓈ-M 永续的 1m K 线（`2020-12-01`..`2026-12-04`，存在幸存者偏差）。
  - `data/universe/binance_index20_v1.json` 与 `binance_perp_index100_v1.json`：带 `fingerprint` 的月度成员合同。
- **PIT Universe 限制**（`PARTIALLY_IMPLEMENTED`）：本地具备月度成员快照与部分下架合约日线（如 `LUNAUSDT`），但缺少全市场逐日官方 `TRADING/HALT/SETTLING` 状态时间线、精确下架时刻与完整改名映射表。
- **Funding 周期合同状态**（`PARTIALLY_IMPLEMENTED` — Python 合同已补，DB Schema 待 Human Gate）：本地 `derivatives.db` 实测 **39.0%** 结算间隔非 8h（`8h`: 530,595 条 / `4h`: 323,388 条 / `1h`: 16,699 条），`funding_rates` 表仍缺少 `funding_interval_hours` 列（改动公共 Schema 需 Human Gate），且 `intraday_backtest.py:1356`、`research_data/canonical.py:34`、`validation.py:93,146`、`derivative_history.py:33`、`orderflow.py:306` 保持 8h 默认/合同；纯只读合同 `contracts/funding_semantics.py`（`infer_funding_interval_hours` / `summarize_funding_window` / `summarize_book_funding_coverage`）在零 DB Schema 改动下显式标记 `funding_interval_source="inferred"` 并观测 `8h`/`4h`/`2h`/`1h`、`MIXED_INTERVAL`、`PARTIAL_MISSING` 与 `UNKNOWN_INTERVAL`；`layer7_evolution/research/data_hygiene.py` 提供只读 `tradable_mask` 统一过滤零/空成交量 bar、退市重用符号（`ANTUSDT`/`NUUSDT`）及非加密合约并输出显式剔除摘要。
- **缺失值语义状态**（`PARTIALLY_IMPLEMENTED` — 新增严格非零对齐，保留旧接口兼容）：`layer2_forecast/training/history_data.py` 保留向后兼容的 `align_series_to_bars(..., fill_missing=0.0)`，同时新增 `align_series_to_bars_strict`（返回 `None` 与 `AlignmentPointStatus`：`OBSERVED` / `MISSING_BEFORE_START` / `MISSING_EMPTY_SERIES` / `STALE`）；`weekly_backtest` 锚点内 `_funding_sum` 保持 `1e-9` 向后兼容，由 `weekly_backtest_job` 与 `model_experiment_job` 附带只读 `funding_diagnostics` 显式标记 `ZERO_RATE` vs `MISSING`（`has_silent_zero_fallback`）。
- **Feature / Label 时间语义**（`IMPLEMENTED` 基础合同 + `PARTIALLY_IMPLEMENTED` 全面接入）：除生产决策对象（`decision_artifact_v1.py:46-48`）与 Phase 2 `AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE` 外，**Batch 2 已新增** `contracts/feature_label_time.py`（`FeatureLabelTimeRecord`、`validate_feature_label_times`、`validate_train_test_time_isolation`）并在 `layer2_forecast/training/dataset.py` 为 `TrainingRow` 写入三时间戳与 `training_row_time_record` 映射。

---

### 6. 公共能力现状：指标、成本语义、Validation 与实验血缘

- **风险与收益指标**（`contracts/risk_metrics.py`）：`sharpe`（`ddof=1`）、`max_drawdown`、`max_drawdown_from_equity`、`calmar`、`downside_deviation`、`sortino`、`cagr` 与 `MetricsSemantics` 均已 `IMPLEMENTED`；`intraday_backtest.py` 与 `deep_sequence_job.py` 已接入显式统计元数据并修正 24/7 年化、起始权益分母、`ddof=1` 与复利 MDD。
- **成本语义注册表**（`application/cost_semantics.py`）：除核心 `COST_SEMANTICS_REGISTRY` 外，已新增 `ResearchCostBinding` / `build_research_cost_binding()`（`MEASURED`/`CALIBRATED`/`ASSUMED`/`HYPOTHETICAL`/`NOT_MODELED`），将各探索引擎成本假设映射至单一注册表并保证未知成本为 `None`（永不视作 0）且防重复扣费；旧有 `pnl_backtest.py`（冻结链路）未接入（`PARTIALLY_IMPLEMENTED`）。
- **Validation 能力**（`IMPLEMENTED` 完整基础 + CPCV）：
  - `layer2_forecast/training/purged_cv.py`：支持前向 expanding `walkforward_oos_indices`（`label_horizon` 强制校验）、`purged_kfold_splits`（测试块前 Purge + 后置 **Post-test Embargo**）以及 **CPCV**（`combinatorial_purged_cv_splits` / `CPCVSplit` / `cpcv_path_count`，逐边界同时执行 Purge 与 Embargo）。
  - `layer7_evolution/research/pbo.py` + `validation_diagnostics.py`：已通过 `research_authoring.evaluate_pbo_for_records` 接入多配置 CSCV PBO 只读诊断。
  - `layer7_evolution/research/deflated_sharpe.py` + `validation_diagnostics.py`：除因子筛选与认证标准外，已通过 `single_run_validation_diagnostics` 接入 `weekly_backtest_job`、`intraday_backtest_job`、`model_experiment_job`、`deep_sequence_job`（只读 `validation_diagnostics` 字段，不改变门禁阈值），并同步投影至 `ExploratoryResultEnvelope`。
  - Bootstrap：新增共享基础原语 `layer7_evolution/research/bootstrap.py`（`moving_block_bootstrap` / `circular_block_bootstrap` / `cluster_bootstrap`），完整保留历史已锁定的 8 套独立实现不变。
- **实验血缘与外围结果适配**（`IMPLEMENTED` 外围只读投影 + `PARTIALLY_IMPLEMENTED` 存储全量覆盖）：`canonical_research_entry` 与 Phase 2/4/5 局部具备 `DatasetIdentity` / `ReplayManifest` / `ohlcv_canonical_sha256` / `store_sha256` / `inputs_sha256`；`application/exploratory_result_adapter.py` 提供 `ExploratoryResultEnvelope`、`RunLineage`（10 维槽位）、`ValidationProtocolSummary`、4 维独立 `ResearchCredibility` 以及 **Batch 4** `build_exploratory_closure_report`（含 `deterministic_replay_match` 验证），周频/模型实验通过 `funding_diagnostics`、深度序列通过 `input_lineage`/`baseline_comparison`、配对回测通过 `funding_diagnostics`+`cointegration_diagnostics` 均已自动填充 `quality_report_hash` 或 `logical_dataset_hash`（`FactorPanelStore` 存储文件哈希仍为局部缺口）。

---

### 7. 研究可信度的四个独立维度

系统评估任何研究结果时，必须分别核验以下四个独立维度，**严禁将其压缩为单一未定义的可信度总分**：

1. **Data Integrity（数据完整性）**：原始归档校验和、条形/时间戳连续性、缺失值非零语义、PIT 成员无未来回填、可变 Funding 结算周期准确表达。
2. **Statistical Validity（统计有效性）**：无未来泄漏、Purge 与 Post-test Embargo 严格隔离、非重叠收益窗口、多重检验记账（Exploration Ledger / Confirmatory Registry）、DSR / PBO / 块自助置信区间。
3. **Economic Validity（经济有效性）**：显式成本来源分类（`MEASURED` / `CALIBRATED` / `ASSUMED` / `HYPOTHETICAL` / `NOT_MODELED`）、2x 成本压力测试、换手与资金费扣减不重不漏、流动性与杠杆可行性。
4. **Reproducibility（可复现性）**：源码版本、不可变规格哈希（`spec_sha256`）、存储/逻辑切片哈希、宇宙快照指纹与确定性随机种子绑定。

---

### 8. 研究范式能力矩阵与建议建设顺序

| 研究范式 | 当前能力（已核验源码） | 主要缺口 | 状态 |
|---|---|---|---|
| **Trend & Momentum** | 周频 TSMOM（`trend_following.py`）、XSMOM 与 `weekly_backtest.py`、Volatility Targeting、Phase 4/5 固定与逐月 PIT `index20` 接口、S2 孵化运行；周频与日内动量已补齐统一指标口径、成本绑定、只读 DSR/PBO 诊断、`funding_diagnostics`、`quality_report_hash`、`build_exploratory_closure_report` 及前端 `ResearchDiagnosticsPanel` 只读 PBO/Funding 展示 | 全市场逐日官方 PIT 状态与改名表、`derivatives.db` Schema 持久化 `funding_interval_hours` 列（需 Human Gate） | `IMPLEMENTED`（离线探索闭环与工作台诊断视图均已就绪；全局 PIT/DB Schema 限制明确保留为 `PARTIAL`） |
| **Statistical Arbitrage** | `layer7_evolution/research/cointegration.py`（OLS 对冲比率、ADF、KPSS、Engle-Granger、Johansen、OU 半衰期、因果 Z-score、滚动稳定性）+ `data_hygiene.py`（`tradable_mask` 只读异常过滤）+ `stat_arb_backtest.py`（`stat_arb_pairs/1` 双腿回测）+ `stat_arb_portfolio.py`（`stat_arb_portfolio/1` 静态热身与滚动 Walk-Forward 再筛选、协整失效平仓与冷却期、全试次记账入 DSR）+ `stat_arb_portfolio_job.py`（`SA-` 人工审批一次性作者闭环与 `/api/research/stat-arb-portfolios*`）+ 加固后的 `GET /api/research/diagnostics/stat-arb/screen`（产物优先、受限缓存与显式截断规则）；另有单资产 `regime_mean_reversion.py` 与横截面反转 | 实盘双腿原子撮合与借贷滑点建模（当前仅限离线研究，不接入实盘）；真实高流动永续日线基线（静态与滚动 WF）当前均为 `INSUFFICIENT`（见 `docs/research/2026-12-06-three-pillar-research-core-baseline.md`） | `IMPLEMENTED`（单对 + 静态/滚动多配对组合离线研究、作者闭环与只读工作台筛查已就绪；不接入实盘） |
| **Financial AI** | 周频 ML 因子（`ml_factor.py` + `model_experiment_job.py`）、HAR-RV 波动率（`volatility.py`，豁免冻结）、PyTorch CPU Deep Sequence（`deep_sequence_job.py`，含 `input_lineage.logical_dataset_hash` 与因果基线对照）、`layer2_forecast/training/`（Post-test Embargo、CPCV、`align_series_to_bars_strict`、`TrainingRow` 三时间语义）、`ai_model_benchmark.py`（强制 `FREEZE-2026-11-05`，内置概率校准 Brier/LogLoss/ECE、截断不变性防泄漏校验、确定性 `artifact_sha256` 落盘与默认关闭的因果换手平滑原语）以及前端工作台只读非冻结 AI 基准对比视图；外部基础模型与 `ml_direction` 处于 Evidence Freeze | 全量 `FactorPanelStore` 文件哈希、以及冻结模型清单（排期 `2027-01-31` 移除） | `IMPLEMENTED`（非冻结 Financial AI 离线评估、CPCV、校准/防泄漏/产物验签原语与工作台只读基准视图均已就绪；冻结模型严格隔离） |

**建议研究能力建设顺序**（仅作为工程路线建议，不构成研究执行或交易授权）：
1. **第一阶段**：先完善 **Trend & Momentum** 的可信研究闭环（补齐指标、成本语义、Funding/时间合同、Validation 接入、只读 Result Adapter 与 RunLineage）。
2. **第二阶段**：再建立 **Statistical Arbitrage** 的基础研究能力（协整检验、价差与半衰期、双腿回测与滚动稳定性验证）。
3. **第三阶段**：最后继续完善 **Financial AI** 的模型研究与统一评估体系（在遵守 Evidence Freeze 边界的前提下强化非冻结基线与 HAR-RV 风险模型）。

---

### 9. 测试能力与已验证基线

详见 [2026-12-06-batch0-test-baseline.md](docs/audits/2026-12-06-batch0-test-baseline.md)（HEAD `f1363aec`，`2026-12-06`，隔离串行执行：`PYTHONDONTWRITEBYTECODE=1`、`-B`、`-p no:cacheprovider`、`CI=1`、仓库外 `TEMP`/`TMP`、零真实研究库访问）：

- **`CURRENTLY_VERIFIED`（共 36 个测试文件：283 passed, 0 failed, 0 skipped, 2 deselected）**：
  - L1 `tests/governance`（21 files）：148 passed, 0 failed（39.29s）。
  - L2 `tests/characterization`（4 files）：17 passed, 0 failed（43.56s）。
  - L3 Research Core 安全子集（11 files，含 `test_weekly_backtest.py`、`test_index20_pit_trend.py`、`test_simulation_ledger.py`、`test_research_clock_api.py`、`test_cost_semantics.py`、`test_pbo.py`、`test_deflated_sharpe.py`、`test_embargo_semantics.py`、`test_purged_walkforward_and_neutralize.py`、`test_risk_metrics.py`、`test_portfolio_backtest.py`）：118 passed, 0 failed, 2 `READ_ONLY_ONLY` 用例 deselected（31.17s）。
  - 治理检查 `python -B -m sigforge.governance check --format json`：exit `0`；整体 `verdict=PENDING`（仅因既定 `governance_state: P5_FAIL_CLOSED`），其余 9 项检查全部 `PASS`（Frozen Zone `violations=0`，`largest_scc_size=3 <= 3`）。
- **Batch 1–Batch 6 工作树与本地提交验证（`2026-12-06`）**：涵盖 `test_risk_metrics.py`、`test_metric_unification.py`、`test_cost_semantics.py`、`test_research_cost_binding.py`、`test_exploratory_result_adapter.py`、`test_embargo_semantics.py`、`test_purged_walkforward_and_neutralize.py`、`test_pbo.py`、`test_deflated_sharpe.py`、`test_validation_protocol.py`、`test_batch2_funding_and_time_contracts.py`、`test_batch4_trend_momentum_closure.py`、`test_batch5_stat_arb.py`、`test_batch6_financial_ai_benchmark.py`、`test_prediction_training_features.py`、`test_research_authoring.py`、`test_weekly_backtest.py`、`test_intraday_backtest.py`、`test_deep_sequence_and_timeframe.py`、`test_volatility_model.py` 与 `test_phase2_{clock_preservation,manifest_accounting,research_clock}.py`，并同步复核 L1/L2/L3 安全回归与 `sigforge.governance check`。
- **`NOT_RUN` / `HISTORICAL_ONLY`**：上述被 `--deselect` 的 2 个 `READ_ONLY_ONLY` 本地研究库锚点测试（`test_the_engine_reproduces_the_incubation_evidence` 与 `test_local_history_replays_every_week_from_that_months_members`）及仓库其余约 1,210 个测试文件（含 L4 集成测试与 L5 全量套件）。

#### 3.6 AI 驱动策略构建与历史回测工作台（Standalone Node 研究主线，`2026-12-15`；独立审计加固 `v2`，`2026-12-16`）
- **宿主接入（2026-12-18）**：Vite 将策略构建器九条接口精确分流到回环 Node。会话读取和写入统一鉴权。自然语言解析、编辑和诊断采用本地确定性逻辑。回测执行已保存并校验指纹的 DSL，在独立子进程加载锁定日期前的历史行情；快照复现检查版本、截止时间和内容指纹。Node 试验留在探索登记表。Python 规格提案、日内大背离、历史台账和实验审批拥有独立入口（ADR-0519）。
- **职责**：将 `#/models/backtests` 的自然语言策略构建升级为严格因果、可复现的量化研究闭环：`自然语言描述 → 研究意图与显式假设解析 → 声明式策略 DSL v1 → 规则校验与前视偏差检查 → 可视化编辑与版本化差异 → 真实 Binance 长周期历史 K 线/已结算资金费率因果回测 (v2) → 多维稳健性评估（1×/1.5×/2× 成本阶梯 / Purged & Embargoed IS-OOS 与单侧 t 检验 / 4 折 Purged Walk-Forward / 市场状态拆解 / 二维 3×3 参数稳定性热力图）→ 内容寻址不可变快照与比特级复现校验 → 实证驱动定向迭代`。
- **真实源码路径**：
  - 声明式 DSL 与独立校验器：`server/strategySpecDsl.ts`（`STRATEGY_SPEC_SCHEMA_VERSION = 'sigforge.strategy_spec.v1'`，`MAX_LOOKBACK_BARS = 2400`，22 项白名单指标、5 项横截面因子、递归 `ConditionNode` AST、`validateStrategySpec`、`computeSpecDiff`、`computeSpecHash`）。
  - 长周期分页行情与资金费率拉取：`server/binanceMarketData.ts`（`fetchBinanceKlinesPaginated` 支持逆序分页拉取最多 `2,400` 根已收盘 K 线并严格过滤未收盘 bar；`fetchFundingHistoryRange` 支持顺序分页拉取最多 `4,000` 条 `/fapi/v1/fundingRate` 真实已结算记录并显式返回 `fetchStatus: 'OK' | 'FETCH_FAILED'`，永不静默吞错）。
  - 自然语言解析、局部修改与实证诊断：`server/strategyNlParser.ts`（配置 `GEMINI_API_KEY` 时通过 `@google/genai` `ai.interactions.create` 调用 `gemini-4-hydrogen` 且 `store: false`；未配置时诚实透明披露 `parserMode: 'deterministic_local_parser'` + `llmConfigured: false`，绝不伪装为大模型输出）。
  - 因果历史回测引擎 v2：`server/strategyBacktestEngine.ts`（`BACKTEST_ENGINE_VERSION = 'sigforge.backtest_engine.v2'`、`COST_MODEL_VERSION = 'binance_usdm_taker_slip_spread_funding.v2'`；涵盖 `SINGLE_ASSET_RULES` 与 `CROSS_SECTIONAL_PORTFOLIO` 双引擎）：
    - 统一 6 时间戳事件与数据可用合同（`TimeSemanticsContract`：`htfPublishDelayMs` 与 `fundingPublishDelayMs` 强制 `T_available <= T_signal`）；
    - 严格因果移动止损（仅基于前一根 K 线已知极值与当前 `bar.open` 判定，本根存活后才更新极值）；开盘跳空穿透止损/止盈按 `bar.open` 优先成交（不伪造缺口内成交价）；
    - 简化全仓保证金与解析强平价（`LIQUIDATION_CLEARANCE_FEE_BPS = 50`）、单 K 线内先止损后强平保守排序、横截面盘中保守强平检测、交易所下单约束拒绝审计（`minNotionalUsdt`、`qtyStep`、`ZERO_VOLUME_BAR`、`INVALID_PRICE`）；
    - 精确边界资金费结算（Step 0 在 `(prevClose, bar.openTime]` 为已持仓结算精确 `00:00/08:00/16:00 UTC` 整点费率，并排除在 `bar.openTime` 新开仓位）、动态 `8h→4h→1h` 分段覆盖率审计（`auditFundingCoverage`）、`cs_funding_carry` 缺失返回 `NaN` 绝不补 0、资格分级门禁（`QUALIFIED_RESEARCH | DEGRADED_FUNDING_COVERAGE | LOW_SAMPLE_WARNING | BLOCKED_FUNDING_UNAVAILABLE`）；
    - 非正水下回撤约定（`EquityPoint.drawdownPct <= 0`）、同口径扣成本等权 Buy & Hold 基准（锚定 `startIdx` 收盘为 `0.00%`）、无捏造指标（`cagrPct` 与 `payoffRatio` 不可定义时返回 `null`）；
    - `1× / 1.5× / 2×` 成本压力阶梯、Purged & Embargoed IS/OOS（含单侧 t/p 检验与 Holdout 治理提示）、4 折 Purged Walk-Forward、二维 `3×3` `paramSensitivityGrid` 与 `computeDatasetsFingerprint`（SHA-256）。
  - 原子持久化与不可变数据快照：`server/strategyBuilderStore.ts`（会话写入 `data_runs/strategy_builder/strategy_builder_sessions_v1.json`，内容寻址不可变快照写入 `data_runs/strategy_builder/snapshots/<sha256>.json`，支持 `parentVersionNumber` 血缘、`compareVersions(sessionId, vA, vB)` 与跨重启比特级复现）。
  - HTTP API 路由：`server.ts`（`GET /api/strategy-builder/catalog`、`GET /api/strategy-builder/sessions[/:id]`、`GET /api/strategy-builder/sessions/:id/compare`、`POST /api/strategy-builder/{parse,modify,validate,backtest,reproduce,diagnose}`，受并发上限 3 与 60 秒长周期超时保护）。
  - 前端工作台：`frontend/src/components/runs/StrategyInterview.tsx`、`frontend/src/components/strategy-builder/{StrategySpecEditor,StrategyBacktestResults,StrategyEquityChart}.tsx`、`frontend/src/utils/strategyBuilderApi.ts`、`frontend/src/i18n/messages/strategyBuilder.ts`。
- **隔离与治理合同**：硬编码 `executionAuthority: 'OFFLINE_RESEARCH_ONLY'`，零实盘 OMS 访问，零 Frozen Zone 改动，禁止任意代码执行（无 `eval`/`Function`），保留原 `onApply` 向既有周度规格表导出的兼容入口。
- **当前实现状态**：`IMPLEMENTED`（离线研究模式；`2026-12-16` `CURRENTLY_VERIFIED`：`server/__tests__/backtestAuditSuite.test.ts` 16/16 确定性数学与独立参考实现对照通过、`server/__tests__/strategyBuilder.test.ts` 11/11、`server/__tests__/workbenchAudit.test.ts` 9/9、前端 Vitest 56 文件 / 389 用例含 SVG 水下回撤坐标与双语渲染验证全通过、`tsc --noEmit` 服务端零错误、4 组真实 Binance 长周期回测最高 `1,500` 根 1h / `1,200` 根 4h（`195.7` 天、`100%` 资金费覆盖）及 `POST /reproduce` `exactMatch: true` 与 `/compare` 实测通过）。
- **已知限制**：
  1. 数据层级为 `OHLCV_KLINES_AND_SETTLED_FUNDING`（已收盘 K 线与已结算资金费率），不含历史 L2 订单簿、逐笔成交流、盘口冲击曲线或挂单排队模拟；
  2. 保证金模型为 `SIMPLIFIED_CROSS_MARGIN_OHLC_CONSERVATIVE`（统一维持保证金率近似），未接入 Binance 分档维持保证金梯度表、自动减仓（ADL）或标价/指数价双轨偏差；
  3. 当前独立容器无本地 `data/` 历史数据库与 `binance_index20_v1.json`，公共 REST 分页上限为 `2,400` 根 K 线（如 4h 约 400 天、1h 约 100 天），多年度与 PIT 历史成分股回测需接入完整宿主环境本地研究库；
  4. 未配置 `GEMINI_API_KEY` 时以本地确定性解析引擎运行；容器内未预装 Chromium/Playwright 二进制，前端渲染通过 React SSR/SVG 几何自动化测试 + 实盘 HTTP API 联调验证。

---

## Part II. Frontend Visual Design System（Preserved from 2026-11-11）

# Design System: SigForge Alpha OS

## 1. Overview

**Creative North Star:「白底网格上的精密仪器」（Precision Instruments on a White Grid）**

SigForge 是一个面向长期使用的量化研究与交易终端。它的使用者需要长时间观察市场、账户、研究证据、策略状态与执行结果，并在必要时作出经过充分核对的决策。

视觉设计不追求传统交易终端的高刺激感，也不采用常见 AI 产品的霓虹光效、近黑玻璃、荧光青色和过度装饰。

**前端重构进行中（所有者 2026-11-09）。** 第一步把整个系统改为浅色系：白色画布，背景采用参考站点 gaki-portfolio.vercel.app 的网格（细线分栏 + 交点十字），但底色是白色而不是天空图。版式、组件、交互将在后续步骤逐项重做；本文件随每一步同步更新，未改动的章节沿用此前的规定。

当前的设计语言：

- 白色与 #0462D3：系统主颜色是白色和 #0462D3（所有者 2026-11-10）。白色是画布，#0462D3 是唯一的主色：主按钮、选中、焦点和链接。
- 背景参照 warp.dev（所有者 2026-11-10）：白底上 6 栏发丝竖线贯穿整页，22px 点阵在页头下渐显、约两屏后渐隐，页头下和页脚上各有一条带刻度的横尺（见 4.5），内容与竖线对齐。
- 网格贯穿页面：面板没有底色，只有发丝边线，背景网格从每个面板中穿过；只有 K 线图绘图区、弹窗和控件是不透明的（所有者 2026-11-10 要求）。
- 全站衬线（2026-11-10 起）：Newsreader 用于标题和展示数字，Source Serif 4 用于正文、表格和数据，中文统一 Noto Serif SC（思源宋体）。
- 技术字体：JetBrains Mono 只用于状态行、代码、路径和真实系统标识，是唯一的非衬线字体。
- 技术线稿：使用内联 SVG 和 CSS 表现数据流、研究流程、策略层级和执行链路。
- 克制动效：通过缓慢的入场、线条描绘和环境光漂移营造空间感，而不是用闪烁和发光制造活跃感。

核心设计理念：

**安静的视觉，不代表模糊的真相。**

原有 PRODUCT.md 的四项原则继续具有最高优先级：

1. **真相先于舒适**：失败、缺失、UNKNOWN、INSUFFICIENT 不得被视觉设计美化为通过。
2. **刻意的动作**：涉及资金、授权、审批和真实交易的操作必须明确表达后果。
3. **有空气的密度**：保持交易终端的信息密度，但通过卡片结构、层级和留白组织信息。
4. **研究与生产隔离**：模拟、沙盒、fixture 和模型建议始终与真实执行事实分离。

视觉设计不能改变任何业务语义、风险约束、权限边界或后端状态定义。

### 设计参考的取舍

借鉴 warp.dev（2026-11-10 起，替换此前 gaki-portfolio.vercel.app 的三等分网格与交点十字）：

- 白底上的分栏发丝竖线、渐隐点阵、带刻度的横尺。
- 内容贴合竖线对齐。

页头状态行的 `标签[值]` 写法仍沿用 gaki-portfolio.vercel.app（见 4.2）。

继续沿用 Atlas Cognition Lab 的：

- Newsreader 衬线展示字体。
- 低对比度边框。
- 插图面板内部的径向环境光。
- Bento Grid 内容布局。
- 内联 SVG 技术插图。
- 小型等宽标签。
- 卡片进入视口时的渐进式显现。
- 轻量、缓慢的交互反馈。

不直接复制：

- Atlas 的品牌名称、Logo、文案和产品结构。
- 其 RL 训练产品的具体业务内容。
- 其 Reward 曲线、Step 数值和训练进度。
- 其装饰性 LoRA 标签和虚构部署状态。
- 其营销页面结构。

SigForge 必须使用自己的数据、研究、组合、执行与治理概念。

---

## 2. Colors

### 2.1 Primary Canvas

页面背景为纯白，背后叠一层固定的细线网格（见 4.5）。

- Canvas：#FFFFFF
- Surface：#FFFFFF（不透明白：K 线图绘图区、按钮、表格的固定首列；面板本身没有底色，见 5）
- Surface Raised：#FFFFFF（弹窗、浮层，靠更深的阴影区分）
- Inset：rgb(20 20 20 / 0.04)（面板内部区域、输入框、插图面板）。半透明，叠在白底上约等于 #F6F6F5，网格能从下面透出来。语义浅底（tide/up/down/warn/sim-soft）同样是半透明。

中性色是不带色相的纯灰，与参考站点的黑白基调一致；不使用大面积彩色渐变。

### 2.2 Primary Accent

**主色蓝：#0462D3**（token 仍叫 `tide`；所有者 2026-11-10：系统主颜色为白色和 #0462D3，替换原 #1B58AA）

这是全站唯一的主要交互强调色。白底上对比 5.7:1，可直接用作正文色；白字放在 #0462D3 实底上同样 5.7:1。悬停加深为 #0352B1，浅底为 rgb(4 98 211 / .07)，浅边线 #C0D8F4。

用于：

- 当前选中状态。
- 主要导航图标。
- 输入焦点。
- 当前选中的交易对。
- 主要的非危险操作。
- 图表中的主要指标序列。

不用于：

- 普通标题装饰。
- 纯装饰性光效。
- 盈亏方向。
- 认证结果。
- 未经确认的系统成功状态。

### 2.3 Semantic Colors

**上涨 / 通过绿（Up Green）：#0D7A50**

只表示上涨、多头、正向盈亏及明确通过的状态。

**下跌 / 危险红（Down Rose）：#C22C44**

只表示下跌、空头、负向盈亏、失败、HALTED 和危险操作。

**危险实底（Danger Solid）：#BD2B43**

用于主网确认、紧急平仓、熔断等高风险最终操作。

**警示琥珀（Caution Amber）：#9A5C0A**

只表示警示、降级、待定、未认证及状态不确定。

**鸢尾紫（Iris）：#4E41BB**

只表示模拟、沙盒、纸面、fixture 和模型建议。

模拟相关内容必须始终与真实执行事实保持视觉隔离。语义色都有对应的浅底（*-soft）与浅边线，用于标签和提示块。

### 2.4 Neutral Colors

| Token | Value | 用途 |
|---|---|---|
| canvas | #FFFFFF | 页面背景 |
| surface | #FFFFFF | K 线图绘图区、按钮、固定表头列（面板无底色） |
| surface-raised | #FFFFFF | 浮层和弹窗（阴影更深） |
| inset | rgb(20 20 20 / .04) | 面板内部区域、输入框（半透明，白底上约 #F6F6F5） |
| line | #E6E6E6 | 普通边框 |
| line-strong | #D4D4D4 | 强调边框、悬停边线 |
| grid-line | rgb(20 20 20 / .08) | 背景分栏竖线 |
| grid-rule | rgb(20 20 20 / .12) | 页头下、页脚上的横尺 |
| grid-tick | rgb(20 20 20 / .45) | 横尺上的刻度 |
| ink | #141414 | 标题和重要数据 |
| ink-2 | #3A3A3A | 正文 |
| ink-3 | #5C5C5C | 次级信息 |
| ink-4 | #6B6B6B | 辅助标签（白底与 inset 上都满足 4.5:1） |
| ink-on-solid | #F6F6F5 | 深色实底上的文字 |
| mute-solid | #A3A3A3 | 中性状态、图表十字线 |
| field-edge | #8A8A8A | 输入框、下拉框、文本框的静止边线（白底 3.5:1，inset 底 3.2:1；所有者 2026-11-10 决定） |

### 2.5 Named Rules

**The One Tide Rule**

潮汐蓝是唯一的主要交互强调色，只表达当前选中或主要交互。

**The Iris Quarantine Rule**

鸢尾紫只表示模拟和模型建议，不得出现在真实成交、真实持仓和真实账户余额上。

**The Direction-Only Rule**

绿色表示上涨、正向和通过；红色表示下跌、负向和失败；琥珀色表示警示。

**The Neutral Absence Rule**

所有缺失值统一显示中性的 `--`。

UNKNOWN、INSUFFICIENT、NOT_RUN 不允许渲染成绿色。

---

## 3. Typography

**所有者 2026-11-10 决定：前端全部改为衬线体，美观是原则；只在确有必要的地方用非衬线。** 现在的体系是三种衬线加一种等宽：

### 3.1 Newsreader：标题与展示数字

- 屏幕标题（h2，24px）、面板标题（h3，20px）、工作流总览主标题（56px）、页头品牌字 SigForge（19px，半粗，正常大小写）。
- 读数条的数值（22px，领头数字 32px）和其他大号展示数字：衬线数字比无衬线更有分量，也更像一份研究报告。
- 加载带光学尺寸轴（opsz）的可变字体：大字号自动用展示切割，小字号自动用正文切割。字重 450–500。
- 一个标题只用一种字形：不在正体标题里单独把一个词设成斜体（2026-11-10 起，总览标题的 "SigForge." 也是正体）。

### 3.2 Source Serif 4：正文、表格与数据

- 正文、表格、表单、导航、按钮、标签、提示、Tag，以及所有需要快速扫描的信息。
- 为屏幕阅读设计，同样带光学尺寸轴：小字号的笔画和字距会自动放宽，13–14px 依然清楚。
- 数字一律用等高、等宽的衬线数字：全站默认 `font-variant-numeric: lining-nums tabular-nums`，表格里同一列的数字上下对齐。
- 字重只用 400、500、600。

### 3.3 Noto Serif SC：中文

- 所有衬线字体栈的中文回退都是 Noto Serif SC（思源宋体），同一行里的中英文都是衬线，不会在句子中间跳到黑体。
- 宋体在小字号偏细，所以正文 14px、标签 13px，最小 12px（见 3.6）。

### 3.4 JetBrains Mono：技术标识（唯一的非衬线）

用于后端状态码、CLI 命令、文件名与路径、策略 ID 与假设编号、哈希、原始错误信息、时间戳和页头状态行。

保留等宽的理由：这些内容要逐字符对齐、能复制核对；等宽也让"系统标识"与"阅读文字"在视觉上分开。页头状态行保持全大写、字距 0.04em（所有者决定，见 4.2）。

### 3.5 图表

- 坐标轴、图例和十字线读数用 Source Serif 4（`frontend/src/theme/chartPalette.ts` 的 `CHART.font`，lightweight-charts 和自研 SVG 引擎共用）。
- 图例里的序列名用墨色文字加序列色短线，不用序列色文字（赭色在白底上对比不足 4.5:1）。
- TradingView 嵌入组件是第三方 iframe，字体不受本系统控制。

### 3.6 Typography Hierarchy

| 层级 | 字体 | 字号 | 字重 | 用途 |
|---|---|---:|---:|---|
| Overview Title | Newsreader | 56px | 450 | 工作流总览主标题 |
| Lead Figure | Newsreader | 32px | 500 | 读数条领头数字（现价、钱包权益、认证状态等） |
| Figure | Newsreader | 22px | 500 | 读数条其他数字 |
| Headline | Newsreader | 24px | 500 | 屏幕标题（h2） |
| Title | Newsreader | 20px | 500 | 面板标题（h3） |
| Subhead | Source Serif 4 | 14px | 600 | 面板内小标题（h4） |
| Body | Source Serif 4 | 14px | 400 | 正文、表格、表单、按钮 |
| Nav | Source Serif 4 | 13–14px | 500 | 主导航 13px（2026-11-10 起，保证 1280–1920 宽时一行放下）、子导航 14px |
| Label | Source Serif 4 | 13px | 400 | 标签、表头、说明、Tag |
| Code | JetBrains Mono | 12–13px | 400 | 命令、路径、ID、哈希 |
| Status | JetBrains Mono | 12px | 400 | 页头状态行（全大写，字距 0.04em） |

**The Serif Rule**

Newsreader 负责标题与展示数字，Source Serif 4 负责信息，Noto Serif SC 负责中文，JetBrains Mono 负责技术标识。不再使用 Inter 或其他无衬线 UI 字体；代码里沿用的 `font-sans`、`font-mono` 两个类名都指向 Source Serif 4。

实现：`frontend/src/index.css` 的 `@theme` 定义 `--font-display`（Newsreader）、`--font-text`（Source Serif 4）、`--font-code`（JetBrains Mono），`--font-sans`、`--font-mono` 是 `--font-text` 的别名；字体由 `frontend/src/main.tsx` 通过 `@fontsource-variable` 加载（newsreader 与 source-serif-4 的 opsz 文件、noto-serif-sc、jetbrains-mono）。

**The Gross Edge Rule**

"Gross Edge"（扣除交易成本前的预期收益）在中文界面里不翻译，保留英文原词（所有者 2026-11-10），例如"标的池预期 Gross Edge 扫描""最高预期 Gross Edge"。中英混排时英文两侧各留一个空格，紧邻全角标点时不加空格。

**The Real-Command Rule**

等宽字体只能展示仓库真实存在的命令、文件名、路径和标识符。

不使用 `$`、`>`、`//` 等伪代码前缀制造技术感。

**The 12px Floor Rule**

界面可读文字不得低于 12px；正文 14px、标签 13px。衬线体和宋体在小字号偏细，需要比无衬线大一级（2026-11-10 起，原 11px 下限上调）。

---

## 4. Layout

### 4.1 Global Layout

页面背景使用 #FFFFFF，背后是固定的背景网格（4.5）。

主要内容容器：

- 最大宽度：1480px，居中。
- 左右边距（页面 gutter）：`clamp(24px, 7.5vw, 112px)`，1440 宽时约 108px（2026-11-10 起再次加宽，参照 warp.dev 的留白）。页头、主区和页脚的内容共用 `--page-gutter`。
- 背景网格有自己的边距 `--grid-gutter`：`clamp(20px, 5.6vw, 96px)`（1440 宽时约 80px），比内容边距窄。容器不必贴在网格线上，按整体视觉灵活摆放（所有者 2026-11-10）。
- 主区上留白 32px、下留白 64px。
- 模块（面板）间距：28px（`--space-section`）。
- 卡片内部间距：12–16px。
- 卡片默认内边距：28px（`--space-section`）。

页面保持单一主工作区，避免大量互相竞争的浮动面板。

### 4.2 Header

页头为两层结构（2026-11-09 起，所有者要求删除原第三层的交易对条和品牌图标方块）：

第一层：状态行——品牌、API 连接、执行环境、Binance 账户、候选认证、界面语言、安全状态、Kill Switch（有持仓时加紧急平仓）。

第二层：主导航。运行分析管线、全币种扫描和诊断面板三个按钮作用于驾驶舱当前的交易对，只在交易与 OMS 驾驶舱（含其子页）显示，其他工作台不显示。

交易对的切换留在驾驶舱内部（资金费率表、标的池扫描、市场雷达）；页头不再放交易对、持仓数和未实现盈亏。

**状态行**仿照所有者指定的参考站点 gaki-portfolio.vercel.app 的页头（WORK / CONTACT / THEME[A] / SOUND[/]），实现见 `frontend/src/index.css` 的 `.sf-status-line` / `.sf-chrome-*` 与 `components/ui/Bracketed.tsx`：

- 全部为纯文字：JetBrains Mono 12px、全大写、字距 0.04em、墨色；不用底色、胶囊、圆点或图标。品牌字 SigForge 用 Newsreader 半粗、正常大小写（2026-11-10 起）。
- 状态写成 `标签[值]`，例如 `API[在线]`、`环境[BINANCE DEMO]`、`安全[NORMAL]`；括号只是视觉标点，读屏只读标签和值。值带语义色：通过/已认证/在线为上涨绿，HALTED 为下跌红，警示、Demo、未认证、候选为琥珀，未连接为 ink-4。
- 每一项保留 8px 内边距，让项的边框（而不是文字）落在网格线上：≥1280px 时品牌占网格第一栏，其余各项在后两栏内两端分布，首项贴 1/3 竖线、末项贴右侧竖线；更窄时自动换行、左对齐，390px 宽下不出现横向滚动。
- 可交互的项（环境、Binance 账户、语言、Kill Switch、紧急平仓）悬停和键盘聚焦时画一个 2px 点线框，颜色取自身文字色；禁用项不画。
- 环境用原生下拉框嵌在括号里，选主网仍先弹确认框；处于主网时整项（标签、括号、值）变危险红。
- 环境下拉框的值下有一条 1px 的 field-edge 下划线，标明这是可选项（2026-11-10，输入框边线 3:1 的决定同样适用于这里）。
- Kill Switch 为危险红文字，HALTED 时变为绿色"恢复交易"，安全状态 UNKNOWN 时禁用为 ink-4。
- 研究界面（`npm run dev:research`，连分析后端）在状态行首项显示 `后端[分析配置 · 研究阶段]`，值用鸢尾紫（模型建议），避免和连交易运行时的界面混淆；默认界面不显示这一项。

整体使用白色半透明工作面，网格在其下若隐若现。

- 背景：rgba(255,255,255,.86)。
- 边线：1px solid #E6E6E6。
- 允许轻微 backdrop blur（8px）。
- 不使用发光边框。
- 不使用大面积玻璃拟态。
- 页头只放有真实状态来源的标签；不放写死的状态文案（例如原来的"实盘交易：不具备资格"，已于 2026-11-09 移除，生产资格由绑定认证状态的"候选"标签表达）。

主导航使用低对比度文本，选中项使用浅灰底和发丝边线。

主网环境始终使用危险红。

### 4.3 Dashboard

驾驶舱仍然以真实交易信息为中心。

推荐布局：

1. 市场图表：通栏。
2. 资金费率及市场状态：通栏。
3. 委员会合议：通栏的横向区块。
4. 活跃持仓：通栏的横向区块。
5. 风险、执行记录、账户信息：根据现有模块组织。

CLI 控制台（SigForge 交互式 CLI）已移到"设置与通道中心"页底部（所有者 2026-11-10）。

在 1024px 以下逐步收缩为双列或单列。

在 768px 以下采用单列，优先保证关键数据可读性。

不能为了追求 Bento 布局而牺牲驾驶舱的操作效率。

2026-11-10 起的驾驶舱构图：图表面板以现价读数条开头（现价与 24h 涨跌最大，标记价、指数价、24h 高低在其下；资金费率、持仓量、基差并列），下一行是行情状态、周期和图表引擎；资金费率面板左侧是当前标的的费率，右侧六个主流交易对是一张按行切换的列表。

2026-11-10 起（所有者要求）：

- **资金费率列表**：去掉"切换"文字，整行可点；四列（交易对、8h 费率、年化 APR、标记价）全部左对齐，选中行用浅蓝底、交易对名变主色蓝。
- **切换无感**：切换币种时，数据层会先清空旧币种的 K 线（不在新币种下显示旧 K 线），这期间图表区的加载占位沿用图表区上一次的高度，页面不会上下跳动。在 1440 宽下实测，点击后 3 秒内列表位移为 0px。
- **委员会合议**：通栏区块。标题右侧放两个动作（运行分析管线并查看、查看全部 4 个席位；起草意图已于 2026-11-11 随交易意图编辑器删除）；内容是一条读数条，共识立场领头最大，信心水平、市场状态、预测 12h 收益、建议杠杆横向并列；合议依据在下方，用贯穿区块的发丝线隔开。
- **活跃持仓**：通栏区块。标题右侧放"打开执行台（OMS）"；每笔持仓一行，横向排列标的与方向杠杆、规模与开仓价、未实现盈亏、平仓。

### 4.4 Workflow Overview

工作流总览是阅读型页面，使用四张 Bento 卡片：

- 数据（Data）。
- 因子研究（Research）。
- 组合（Portfolio）。
- 执行与监控（Execution & Monitoring）。

布局规则：

当容器宽度 ≥1164px：

- 第一行：数据，通栏，插图在左，文案在右。
- 第二行：因子研究和组合，并排。
- 第三行：执行与监控，通栏，插图在右，文案在左。

窄屏时全部单列，插图在上，文案在下。

卡片宽度和内部插图使用容器查询缩放：

`--c = 100cqw / <reference-width>`

参考宽度：

- 通栏卡片：1164px。
- 半宽卡片：572px。
- 插图面板：520px。

插图使用 SVG 坐标系和 CSS 尺寸缩放，不通过缩小字体来适配窄屏。

390px 屏幕宽度下不得出现横向滚动。

### 4.6 屏幕构图（2026-11-10）

所有者的问题是"信息太挤、找不到重点""像模板"。每个工作台屏幕按同一套构图：

- **首屏面板**：屏幕标题（h2，Newsreader 24px）、一句说明、本屏动作在右；发丝线下面是**读数条**——本屏真实数字排成一行，最关键的一个放在最前、最大，本屏唯一的下一步动作放在读数条右端。读数条替代原来的四个统计卡盒子；缺失值仍是 `--`。实现见 `components/ui/Panel.tsx`（`ScreenHead`）与 `components/ui/Readout.tsx`。
- **一层容器**：面板（无底色、发丝边、直角、28px 内边距）里不再套带边框或阴影的盒子；内部分组用发丝线（`sf-rows`）、键值列表（`sf-kv`）、表格或无边的 inset 底（`sf-well`）。
- **先表格后卡片**：同类条目（交易对、席位、持仓、假设、模型、运行、告警）用表格或分隔行，不用小卡片网格。表格只有横线、没有外框，表头 Source Serif 4 13px、句子大小写；手机上横向滚动并固定首列。
- **一个主按钮**：每屏只有一个 #0462D3 实底白字的主按钮；其余为描边、文字按钮，表单内的动作用浅蓝底的 card action，最终危险操作用危险红并保留确认。
- **标签不是装饰**：只命名分类的胶囊（"策略治理""知识积累"等）不再显示；表达真实状态的用 Tag（浅底、浅边、语义墨色、文字说明状态）。
- **字号**：h2 屏幕标题、h3 面板标题（Newsreader）；面板内小标题 h4 用 Source Serif 4 14px/600；正文 14px、标签 13px；任何可读文字不低于 12px。字重只用 400、500、600。读数条的数字用 Newsreader（见 3.1）。
- **背景网格**贯穿所有面板（所有者 2026-11-10 要求），只在 K 线图绘图区停下；见 4.5。
- 页头状态行保持 4.2 的写法（全大写 JetBrains Mono，字距 0.04em）：这是所有者 2026-11-10 的明确选择，Hallmark 的 67 号规则在这里保持未通过并记录在案。

### 4.5 Background Grid

背景参照 warp.dev（所有者 2026-11-10 指定；1265 × 900 实测其背景层），画在纯白底上：

- **分栏竖线**：网格容器（最大 1480px，扣除网格边距 `--grid-gutter`）等分 6 栏，7 条 1px 竖线（两侧边缘加 5 条分隔），颜色 `--color-grid-line` rgb(20 20 20 / .08)。贯穿整页高度，随页面滚动（`position: absolute`）。网格边距比内容边距窄，面板不必贴线（2026-11-10 起）。warp.dev 用的也是 6 栏、7 条线，颜色约 7%。
- **没有点阵**：2026-11-10 起所有者要求去掉背景散点（此前参照 warp.dev 加过 22px 点阵）。
- **横尺**：页头下边缘和页脚上边缘各一条横贯视口的 1px 线（`--color-grid-rule` 12%），在每条竖线位置挂一个 1 × 5px 的刻度（`--color-grid-tick` 45%）。warp.dev 在每个区块分界处放这样的横尺；本系统的区块是面板，已有自己的边线，所以横尺只放在页头和页脚两处。页头是 sticky，横尺随页头停在顶部。
- 不再有横向网格线和交点十字（2026-11-09 版的 gaki 网格已移除）。
- 位于所有内容之下（`z-index: -10`，根容器 `isolation: isolate`）；不响应指针；对读屏隐藏。竖线用 SVG 绘制，`shape-rendering: crispEdges` 保证 1px 清晰。实现见 `frontend/src/components/ui/PageGrid.tsx`（`PageGrid`、`Ruler`）与 `frontend/src/index.css` 的 `.sf-page-grid*`、`.sf-ruler*`。

网格只是背景，不承载数据，也不随数据变化。

2026-11-10 起（所有者要求）：除 K 线图外，网格在整页都要看得见。

- 面板（`sf-panel`）和总览卡片没有底色，网格从面板中穿过。
- 面板内的浅灰底（inset、hover）和语义浅底都是半透明的，网格也能从提示块、输入框下面透出。
- 只有这些地方是不透明白底，网格在此停下：K 线图绘图区与副图（`sf-chart-ground`，含 lightweight-charts、自研 SVG 引擎和 TradingView 嵌入）、弹窗与下拉菜单、按钮、表格在手机上固定的首列。

---

## 5. Elevation & Depth

面板只用发丝边线区分，不用阴影（透明盒子的外阴影会显得发虚）；阴影只用于浮在内容上的弹窗、浮层和下拉菜单。

标准面板：

- 背景：无（透明，网格从中穿过；见 4.5）。
- 边框：`1px solid #E6E6E6`，悬停时升到 #D4D4D4。
- 直角（2026-11-10 起，参照 warp.dev）。

### Shadow Vocabulary

阴影统一为中性黑、低透明度、向下偏移、带负扩散：

- xs：`0 1px 2px rgba(0,0,0,.04)`
- sm：`0 1px 2px rgba(0,0,0,.05), 0 1px 1px rgba(0,0,0,.03)`
- md：`0 1px 2px rgba(0,0,0,.04), 0 6px 14px -8px rgba(0,0,0,.12)`
- lg：`0 1px 2px rgba(0,0,0,.04), 0 10px 24px -14px rgba(0,0,0,.14)`
- xl：`0 1px 2px rgba(0,0,0,.04), 0 14px 32px -22px rgba(0,0,0,.16)`
- 2xl：`0 2px 6px rgba(0,0,0,.06), 0 28px 64px -28px rgba(0,0,0,.24)`

禁止使用：

- 霓虹发光阴影。
- 强烈外发光。
- 大面积彩色投影。
- 无意义的多层光效。

### Panel Ambient Light

插图面板（inset 底）可以有非常缓慢的环境光漂移：一层白色径向渐变 `radial-gradient(38% 42% at 34% 30%, rgba(255,255,255,.85), transparent)`。

使用 CSS radial-gradient，两个独立周期分别控制 X、Y 方向。

建议周期：

- X：31 秒。
- Y：23 秒。

环境光移动幅度不超过面板尺寸的 6%。

`prefers-reduced-motion: reduce` 时保持静止。

---

## 6. Shapes

### 6.1 Card Shape

2026-11-10 起（所有者要求，参照 warp.dev）：所有大型矩形容器统一为直角。

- 标准面板、首屏面板、总览卡片：0（直角）。
- 弹窗：0。
- 内嵌浅底块、提示块、插图面板：0。
- 按钮、输入框、分段选择：4px（小控件保留一点圆角，仍能看出可点击）。
- 状态标签：3px。
- SimBadge 等少量药丸：保持全圆。

与原有设计相比，不再强制所有全局控件使用药丸形。

### 6.2 The Pill-Is-Intentional Rule

药丸形只用于：

- SimBadge。
- 少量需要明确区分的状态标签（页头之外）。

页头状态行里的环境、安全状态和连接状态是纯文字 `标签[值]`，不用药丸（见 4.2）。

普通卡片按钮、标签和插图元素优先使用矩形或小圆角矩形。

### 6.3 The Drawn-Not-Pasted Rule

所有图标和插图使用：

- Lucide React 线性图标。
- 内联 SVG。
- CSS 绘制的几何结构。
- CSS 渐变和线条。

不使用照片、位图、emoji、Unicode 符号或图标字体充当图标和插图。

SVG 描边建议 1.5–1.8px。

---

## 7. Components

### 7.1 Buttons

全局按钮与卡片内部按钮采用统一的语言。

Primary：

- 主色蓝实底 #0462D3，白色文字（2026-11-10 起，原为近黑实底）。悬停 #0352B1。
- 4px 圆角。
- Source Serif 4 14px、字重 500 的按钮文字（2026-11-10 起；见 3.2）。
- 低调的悬停颜色变化。

Secondary：

- 白色或透明背景。
- 1px 强边线 #D4D4D4。
- 次级墨色文字，悬停时底色变为浅灰 #F7F7F6。

Card Action：

- 浅蓝底 rgb(4 98 211 / .07)、浅蓝边线 #C0D8F4、主色蓝文字 #0462D3（2026-11-10 起；主按钮已是实底蓝，card action 用浅蓝，一屏不出现两种实底蓝）。
- 4px 圆角。

Danger：

- 使用危险红实底。
- 仅用于最终危险操作。
- 必须经过确认弹窗。

主网环境下的操作永远明确标记其真实后果。

### 7.2 Chips

状态标签采用浅色语义底色（语义色的 *-soft 浅底 + 浅边线 + 语义墨色）：

- NORMAL：绿色浅透明底。
- HALTED：红色浅透明底。
- UNKNOWN：中性灰或琥珀色。
- DEGRADED：琥珀色。
- SIMULATION：鸢尾紫。

标签不能仅依靠颜色传递含义，还必须有文字。

### 7.3 Cards

标准卡片：

- 无底色（网格从中穿过）。
- 1px 发丝边框 #E6E6E6。
- 直角。
- 28px 内边距。
- 不用阴影。

卡片标题采用 Newsreader。

卡片内部的数据、说明和操作采用 Source Serif 4。

代码、路径和技术标识采用 JetBrains Mono。

### 7.4 Status Indicators

所有状态指示必须由真实后端状态驱动。

包括：

- API 在线状态。
- Binance 连接状态。
- 数据同步状态。
- 策略运行状态。
- 风险状态。
- 交易执行状态。

状态点不允许凭空显示。

数据过期时，状态必须降低可信度，不再显示实时状态。

呼吸动画不能替代状态真实性。

### 7.5 Toasts

Toast 只在真实动作返回结果后出现。

成功、失败、拒绝、异常必须反映真实后端结果。

- 成功：短暂显示。
- 失败：保留至手动关闭。
- 主网危险操作：不能被 Toast 替代确认弹窗。
- 模拟结果：必须带 SimBadge。

阅读型页面不得出现虚构的操作反馈。

### 7.6 Inputs

输入区域采用浅灰内嵌底：

- 背景：#F6F6F5。
- 边线：field-edge #8A8A8A（对白底 3.5:1、对 inset 底 3.2:1，满足非文本对比 3:1；所有者 2026-11-10 决定，原 #E6E6E6 只有约 1.2:1）。
- 焦点边线：潮汐蓝。
- 文字：#141414。
- 占位符：#6B6B6B。

表单不得预填虚构的业务编号、数值或策略 ID。

没有可选数据时，必须明确展示暂无可用选项。

---

## 8. Workflow Overview

工作流总览是 SigForge 的核心产品介绍页面，也是整套设计系统最具表现力的页面。

它采用 Atlas Cognition Lab 的四卡 Bento 结构，但全部使用 SigForge 的真实业务概念。

### 8.1 Headline

页面顶部居中显示：

**SigForge.**

**从研究证据，到可审计的交易执行。**

标题使用 Newsreader，两行都用正体（一个标题只用一种字形）。

下面使用 Source Serif 4 显示一句说明：

研究结论不会直接获得交易授权，每一次执行都必须经过独立的资格、风险与权限验证。

两个入口：

- 进入工作台
- 治理与审计

按钮与全局一致：主入口为 #0462D3 实底白字，次入口为描边按钮，4px 圆角。按钮和链接文字后不挂箭头（所有者 2026-11-10 决定），动作由动词表达。

### 8.2 Data

标题：数据基础设施

说明：

从交易所和市场数据源获取信息，建立可追溯、可验证的数据基础。

三条要点：

1.1 数据归档与同步。

1.2 日线、指数及因子面板构建。

1.3 来源健康与数据完整性验证。

插图：

使用四节点菱形循环：

- 归档同步：`sync_binance_vision.py`
- 日线与指数：`build_crypto_index.py`
- 因子面板：`build_index_panels.py`
- 来源健康：`probe_source_health.py`

中心使用 `daily_bars.db` 圆形节点。

节点之间通过细线连接。

只展示仓库中真实存在的脚本和数据对象。

### 8.3 Research

标题：因子研究与证据评估

说明：

通过预注册假设、统一评估口径和可复核证据，识别具备研究价值的策略候选。

三条要点：

2.1 研究假设与评估标准。

2.2 回测、统计检验与证据记录。

2.3 候选资格与认证状态。

插图：

- 假设选择框。
- 预注册评估操作条。
- 检验指标列表。
- PASS、INSUFFICIENT、NOT_RUN 状态图例。

不展示虚构的收益率、胜率、Sharpe 或测试结果。

缺失值统一使用 `--`。

### 8.4 Portfolio

标题：组合与策略管理

说明：

将经过研究与资格评估的策略组织为组合，并明确区分模拟、候选和真实生产授权。

三条要点：

3.1 策略组合与权重管理。

3.2 组合资格和风险约束。

3.3 生产策略授权与决策边界。

插图：

采用三级阶梯结构：

- 模拟环境：第 0 级。
- 主网候选：第 1 级。
- 主网授权：第 2 级。

模拟环境必须使用 SimBadge。

主网相关内容使用危险语义标识。

阶梯仅表达架构层级，不代表实际资金规模、收益或认证进度。

### 8.5 Execution & Monitoring

标题：执行与风险监控

说明：

从策略决策到订单执行、交易所回执和经济结果，形成完整的可追溯执行链。

三条要点：

4.1 风险检查、人工审批与执行授权。

4.2 OMS、交易所订单与成交事实。

4.3 执行成本、经济结果与后续评估。

插图：

采用三条真实业务运行链路：

- Binance Demo。
- Binance Mainnet。
- 风险监控与调仓。

展示真实的执行记录链：

`plans/<id>.json → ledger.jsonl → 交易所回执`

所有状态必须由真实后端数据提供。

不展示虚构的部署节点、CPU、内存、任务进度和运行状态。

### 8.6 Illustration Rules

所有插图都是架构示意，不是业绩展示。

允许：

- 数据流。
- 状态转换。
- 系统组件。
- 研究步骤。
- 策略层级。
- 执行记录链。

禁止：

- 虚构收益曲线。
- 虚构 Reward 曲线。
- 虚构胜率。
- 虚构账户余额。
- 虚构实时遥测。
- 虚构认证结果。

**The Illustration-Is-Not-Data Rule：插图不是数据。**

---

## 9. Charts

图表继续使用统一的图表调色板（浅色）：

- 图表背景：#FFFFFF。
- 网格：#F0F0EF。
- 坐标轴：#E6E6E6。
- 十字线：#A3A3A3。
- 文字：#5C5C5C。

涨跌（图表专用，比界面 token 略亮，便于细蜡烛辨认）：

- 上涨：#0F8A5F。
- 下跌：#D03A52。

指标线：

- 主序列：#0462D3（与系统主色一致，2026-11-10 起）。
- 第二序列（赭色）：#C27C12。

图表分类色不允许直接用于界面语义状态。TradingView 组件使用 light 主题。

所有图表引擎继续共用：

`frontend/src/theme/chartPalette.ts`

图表数据缺失、延迟、不可用时必须显示明确状态。

不能为了让图表看起来完整而补造数据。

---

## 10. Motion

整体动效遵循安静、缓慢、克制的原则。

### 10.1 Entrance

工作流总览：

- 标题短语先上浮。
- 卡片进入视口时淡入并上移 8px。
- 使用 IntersectionObserver。
- 使用 Web Animations。
- 卡片间隔 90ms。
- 每张卡片只播放一次。

### 10.2 SVG Drawing

插图线条在卡片显现时描绘一次。

建议时长：1.2 秒。

不使用夸张的路径发光或颜色闪烁。

### 10.3 Ambient Light

卡片内部环境光缓慢漂移。

周期较长，运动幅度较小。

不能干扰阅读。

### 10.4 Hover

鼠标悬停：

- 卡片边线由 6% 提升到 12% 左右。
- 按钮背景产生轻微亮度变化。
- 不使用明显放大和弹跳。

只在支持 hover 的设备启用。

### 10.5 Reduced Motion

`prefers-reduced-motion: reduce` 时：

- 关闭入场动画。
- 关闭 SVG 描线。
- 关闭环境光漂移。
- 关闭非必要过渡。
- 直接展示最终状态。

---

## 11. Responsive Design

主要断点沿用 Tailwind 默认断点：

- sm：640px。
- md：768px。
- lg：1024px。
- xl：1280px。
- 2xl：1536px。

工作流 Bento 布局使用容器查询：

- ≥1164px：四卡 Bento。
- <1164px：单列布局。
- <640px：减少非关键辅助信息，保持标题和主要数据可读。

驾驶舱：

- ≥1024px：三列模块。
- 768–1023px：双列。
- <768px：单列。

不得通过缩小关键数据字号来适配小屏幕。

---

## 12. Do's and Don'ts

### Do

- 使用白色画布、背景网格与低对比度边线。
- 使用 Newsreader、Source Serif 4、Noto Serif SC 的全衬线体系，JetBrains Mono 只做技术标识。
- 使用无底色、发丝边线的面板，让背景网格贯穿页面（K 线图除外）。
- 使用 SVG 和 CSS 构建技术插图。
- 使用 Bento 布局组织工作流总览。
- 使用潮汐蓝表达选中和主要交互。
- 使用绿色表达上涨、正向和通过。
- 使用红色表达下跌、负向和危险。
- 使用琥珀色表达警示和不确定。
- 使用鸢尾紫隔离模拟和模型建议。
- 所有缺失值统一显示中性的 `--`。
- 保留真实后端状态与新鲜度约束。
- 保留真实交易的确认和授权边界。
- 使用缓慢、轻量的动效。
- 保证图表和交易数据准确性。

### Don't

- 不引入霓虹青、荧光色和发光边框。
- 不使用过度玻璃拟态。
- 不使用照片、emoji 或位图作为技术插图。
- 不把 Newsreader 用于所有正文（正文是 Source Serif 4）。
- 不再引入 Inter 或其他无衬线 UI 字体。
- 不把 JetBrains Mono 当成普通 UI 字体。
- 不使用伪造的收益曲线和 Reward 曲线。
- 不虚构实时在线状态、运行状态和遥测指标。
- 不将模拟结果伪装成真实执行事实。
- 不将 UNKNOWN、INSUFFICIENT、NOT_RUN 渲染成成功。
- 不为追求视觉效果改变交易系统业务语义。
- 不在工作流总览中放置真实下单、批准或风险修改控件。
- 不使用大面积彩色光晕、快速闪烁和高频动画。
- 不为了视觉简洁而隐藏失败、拒绝和异常信息。

---

## 13. Implementation Requirements

实施时以现有 SigForge 仓库为唯一业务事实来源。

1. 先检查现有前端架构、路由、组件、主题 token 和图表实现。
2. 识别哪些部分属于纯视觉层，哪些部分绑定真实后端数据。
3. 优先建立统一的 Design Token（当前为浅色）。
4. 更新字体体系、卡片、按钮、导航、表格、图表和状态组件。
5. 重构工作流总览为四卡 Bento 布局。
6. 使用真实业务内容和真实文件标识符构建插图。
7. 保留所有现有功能、路由、数据绑定、操作授权和安全确认。
8. 不得为了视觉演示引入假数据、假状态或假操作结果。
9. 不得改变交易、研究、认证、风险和执行的既有业务逻辑。
10. 完成后验证桌面端、平板和移动端布局，并检查减少动效模式。

**最终验收目标：**

在 1440×1080 屏幕上，SigForge 应呈现一个完整、安静、具有研究机构气质的浅色量化交易终端：白底、细线网格，内容贴合网格。

第一眼看到的是清晰的品牌、精致的字体和贴合网格、让网格穿过的面板；深入使用时，能够快速读取行情、研究证据、风险状态与真实执行事实。

它应当看起来像一套成熟的专业研究与交易操作系统，而不是一个套用了主题色的普通管理后台。

**视觉服务于信息，信息服务于判断，判断必须建立在真实证据之上。**

## 2026-12-13 研究、市场观察与恢复增量

本节适用于 `1b76f2ad` 后本轮工作树，细化前文 §3.1 的统计能力与 Part II 的交易台。历史版本以[归档](docs/audits/2026-12-12-frameworks/README.md)为准。取舍和未决条件见 [ADR-0518](docs/adr/0518-research-observation-and-recovery.md)、[阶段验收](docs/audits/2026-12-13-iteration.md)。

### 研究时序与经济样本

- `research_authoring.evaluate_pbo_for_records` → `research_comparison.comparison_series` → `validation_diagnostics`。多配置 PBO 要求原生时钟、可比净收益、相同经济合同与共同 UTC 时间段。配置身份和成分不同。DSR 使用账本或当前可核试次及逐期近似标准误，缺来源不可评价。二者属于探索诊断，均不产生资格、认证或授权。
- `stat_arb_portfolio_job` 固定起始 UTC 日历，按初训窗口的报价币成交量中位数排序，同量按代码。显式清单保持原选择。选后校验连续日历，缺口阻断整次请求。静态组合按预热段选对，滚动组合仅用 t 及以前的可交易性，暴露后缺下期估值即拒绝，不能提前避开。滚动结果附 `selection_policy=training_only/2`，旧结果不改写且不进入新比较。固定间隔须匹配 `bar_hours`。缺成交量时自动选池不成立。每日收盘价对应的可见时点、同价成交与样本终点未平仓成本仍须在独立真实模拟中验证。
- `contracts/funding_semantics.FundingIndex` 按单次运行与合约索引，区间左闭右开。覆盖只指仓位窗口内观察到记录。相抵非零费率不代表零费率，空窗不证明无结算义务。`application/economic_lifecycle.py` 在聚合前核对同合约、方向、去重与时间分桶库存，同一 UTC 时间内不推定先后。既有 HG-13 成本绑定与缺失状态保持独立。
- 时序工具见 `contracts/feature_label_time.py` 与 `layer2_forecast/training/purged_cv.py`。非连续测试块分别校验，规则行的后置隔离不短于标签跨度减一。组合切分全量物化前检查资源预算。CPCV 未替代现有 walk-forward。

### 交易台 · 市场观察

`frontend/src/App.tsx` 按 `utils/routes.ts`、`utils/navMenu.ts` 的 `#/trading/observe` 懒加载 `components/MarketObserver.tsx`。保留默认交易台。沿用 ScreenHead、Readout 和 Panel 的通栏、细线及留白。首行展示所选合约价格、标记、指数、基差、最近资金费、OI 和成交额。图表旁放列表广度，窄屏依次排列。方向除颜色外有文字、正负或位置。标识和紧密读数使用 font-code，图轴本地时间，时间读数 UTC。只在相邻有效报价变化时短暂着色，遵守减少动效偏好。

`hooks/useMarketFeed.ts` 沿用可见页轮询。报价 3 秒、常规 K 线 5 秒（1m 为 3 秒）、OI 30 秒。切换合约及周期隔离旧请求。对照视图每 60 秒按需读取同源 90 根 K 线。接收时效阈值分别为行情和图表 15 秒、OI 和对照 75 秒。行情源 closeTime 与本机接收时间单列，接收新鲜不能证明标记、OI 或资金费源端无缓存。名称 `fundingRate8h` 沿用桥接历史字段，来源 lastFundingRate，不承诺固定 8 小时结算。后端可读不代表交易授权。

`utils/marketObserver.ts` 仅使用有连续前后桶的固定周期收盘价。最近至多 120 个简单收益分 13 个对称箱。散点图按开盘毫秒内交取最近 60 对，样本不足 10 或零方差不报 Pearson。定格仅冻结主图。市场结构、研究进程和账户成交按需挂载原组件。实时连续深度、公共逐笔及新闻缺源时明确标为未接入。

`components/MarketTapeReplay.tsx` 仅在浏览器内使用独立文件，页面标明未核实历史或模拟。UTF-8 JSONL，最多 2 MiB、5,000 条，单一大写合约。可用 stream/data 包装。每条有 e、E（事件 UTC 毫秒，非递减）、s。bookTicker 使用 u、b/B、a/A，snapshot 使用 lastUpdateId 及 bids/asks 的价量字符串二元组，trade 用 t，aggTrade 用 a，二者均有 p、q 和布尔 m。盘口与成交编号分别递增。增量深度按下节连续性校验。拒绝跨盘、乱序、重复、无效价量及混合成交类型。显示每侧前十档和最近十笔，m 为真表示主动卖。按事件时间推进，每 100 ms 合并绘制，可逐条定位，隐藏暂停，卸载释放。文件不上传、不写入行情或账户上下文，不能证明来源或完整性。

### 运维边界

[离线恢复手册](docs/ops/offline-recovery.md)记录快照、摘要校验、不覆盖发布和匿名中间件分流检验。systemd 模板只演练合成恢复。未安装或启用 systemd 单元。保留[远程部署硬条件](docs/ops/deployment-security-checklist.md)及 Demo、Testnet、Mainnet 的独立权限。

### 2026-12-13 日内增量合同

MarketTape 允许本地标准化 depthUpdate，必须先有 snapshot，pu 等于前序末号、U = pu + 1、u ≥ U。b/a 为绝对数量更新，零删除，每侧最多保留 1,000 档。bookTicker 令深度链失效，需新快照。断号或跨盘拒绝整份文件。显示档位的量差除以总量，价差除以中价再乘 10,000。该格式未保证兼容原始交易所流。App 按需加载研究与证据视图，失败可刷新。

以下路径相对 src/sigforge。application/research_hypothesis_assist.py 提供预填，layer7_evolution/research 下 intraday_param_catalog.py → intraday_backtest_job.py → intraday_strategies.py 复用 configurable_ta_rule。dual_tsmom 在普通日内任务要求全区间完整桶和连续时钟。收盘相对 fast_length、slow_length 根之前价格的简单收益同正做多，同负做空，否则中性，再受已有过滤和风控约束。Phase 2 时钟不变。

stat_arb_backtest.run_pair_backtest 可附两腿 settlement_calendar（按标的的 UTC 毫秒数组）。在 [首时点,末时点) 逐笔核验时间集合，未到期与观测零费率分开。application/research_comparison.py 对显式日历要求 schedule_rates_sha256，整段费率或时间变化将隔离比较，连部分相交但全段不同的样本也不合并。未提供日历沿用旧口径。摘要不能证明来源。

ai_model_benchmark.evaluate_har_rv_benchmark 可传连续小时收盘 close_ts_ms。hourly_v2 输入摘要区分提供与假设时钟。probability_comparison 以未来 log RV 高于同跨度月基准为事件，两模型分别用已兑现、不重叠的最近至多 120 个折外误差估计概率。满 20 个后按 (超过阈值数 + 1)/(历史数 + 2) 先预测再更新，未产生评分保留 INSUFFICIENT_DATA。详见[阶段证据](docs/audits/2026-12-13-intraday.md)。

### 实际运行增量 · 2026-12-13 · 66d1d642

以本节及[运行验收](docs/audits/2026-12-13-runtime.md)界定当前实现。上述单机和无生产访问约束继续适用。

- tools/ops/public_market_capture.py 直接读取限定公共源，REST 快照衔接缓冲增量，按原生 pu 与前一 u 验证后续链。覆盖损失、断链或跨盘使深度失效并重新同步。raw.jsonl 保留接收时钟及原始字段，回放摘录按事件时间排序，转换十档变化并合成局部 U = pu + 1，不能倒推交易所原始 U。live.json 原子替换，不入账户。MarketObserver → PublicFeed → utils/publicFeed.ts 约每 500 ms 串行读取用户选择的文件，隐藏时暂停读取，卸载清理。采集器与盘口 5 秒、资金费 10 秒、聚合与原始逐笔分别 15 秒、OI 30 秒分别失效。REST 逐笔以成交时间标注，缺号清空旧段，独立于按事件时钟展示的 WS 聚合成交。文件内容未经来源认证。
- application/intraday_attribution.synchronized_cash 消费原日内任务结果及预选规格摘要。只支持双窗口默认时钟。日期、桶数、身份和终值须一致，分别投入各账户的初始资金，以每日已实现净损益合并计算日初权益收益。保留不同资产资金权重，不隐含每日再平衡或盘中净值。规格摘要不能证明快照完整性。
- application/paper_portfolio_budget.PaperPortfolioBudget 仅演练。共享临时 SQLite 写事务预留名义与亏损预算，D7 和 attempt 仍属原链。未决不释放，凭成交和空仓、无遗留单核销。与 D7 文件不是一个原子事务。禁止接入生产。

### 2026-12-14 · V1 RC 增量

[ADR-0518](docs/adr/0518-research-observation-and-recovery.md) 复核后，scripts/research/research_campaign.py 复用 intraday_backtest_job 和探索账本，campaign_models 承接训练期筛查、固定配对与 HAR 基准。campaign_report 核对协议、最终账本、领取记录、结果摘要及数量，生成观察投影。输入须来自受信的独立目录，摘要链没有独立签名。MarketObserver 的研究页显式读取投影，PublicFeed 用同源快照或本地文件。deploy/rc/serve.py 在独立进程白名单提供读取，未变更主 API。

PaperPortfolioBudget 在隔离 SQLite 中约束共享预留，提交前检查授权窗口、场内仓位与保护单，平仓后核实双向成交。仅适用于 FakeExchange 的受限生命周期。真实账户、跨服务原子提交、通用部分成交结算及免逐笔 HITL 均未接入。见[当前证据](docs/audits/2026-12-14-rc.md)。

### 2026-12-15 · 实时金融动态可视化与事件驱动服务端增量

本节记录基于现有 Light Grid 视觉体系与真实公共行情接入实现的四项实时动态可视化模块与配套 Node/TypeScript 实时服务端（仅只读行情接入、统计计算与系统遥测，不涉及 Frozen Zone、不启用 `FREEZE-2026-11-05` 冻结模型，亦不授予任何交易执行权限）：

本机完整仓库通过 Vite 按路径分流。根目录 `server.ts` 在回环 `:3101` 承接公开行情、盘口和拓扑 SSE、更新日志及探索研究；Python 后端（`SIGFORGE_API_TARGET`）独占权威因子目录、实验审批、账户、平仓与安全态，并通过 `api/bridge_observation.py` 转发受限观测路由。探索写请求校验 `X-API-Key` 或 `Bearer`，归档因子计算锁定在 `2026-12-01` UTC 之前。

- **实时服务与后端计算引擎**（`server.ts` 及 `server/*.ts`）：
  - `server/binanceOrderBook.ts`（`OrderBookManager`）：直连 Binance USDⓈ-M 公共深度快照（`fapi/v1/depth?limit=1000`）与增量流（`@depth@500ms` + `@aggTrade`），按 `pu === lastUpdateId` 严格校验序列连续性；检测断号、断流或过期后自动标记 `GAP` / `STALE` / `RESYNCING` 并重拉快照，绝不做虚假补全；维护有界环形缓冲并输出价格分箱热力帧与成交增量。接口：`GET /api/market/orderbook/snapshot`、`GET /api/stream/orderbook`（SSE）。
  - `server/binanceMarketData.ts`：统一公共行情代理与短时缓存（K 线、24h Ticker/资金费、Top 合约、Open Interest），所有上下游访问均上报 `telemetryBus`。接口：`GET /api/binance/{tickers,klines,symbols,symbols/stats,open-interest,account}`。
  - `server/assetNetworkEngine.ts`：对齐多资产已收盘 K 线，计算滚动 Pearson 相关性矩阵、年化协方差、Mantegna 距离完全链接聚类、确定性 Torgerson 经典多维尺度（MDS）二维稳定锚点，以及 Engle-Granger 两步协整检验（OLS 对冲比率、ADF t 统计量、OU 半衰期与价差 Z-Score）。接口：`GET /api/market/asset-network`。
  - `server/probabilisticForecastEngine.ts`：实现非冻结 Corsi HAR-RV 对数最小二乘波动率/风险预测模型（`har_rv_v1`，严格标识 `VOLATILITY_RISK`，不渲染为价格方向预测）及非生产条件收益分位数分布模型（`return_quantile_v1`，严格标识 `CONDITIONAL_RETURN_DISTRIBUTION`）；提供 `q05–q95` 多步预测扇形区间、Silverman 高斯 KDE 概率密度演化、经验风险事件概率、扩展窗口 Walk-Forward 样本外校准审计（RMSE/MAE/QLIKE/CRPS 与 50%/80%/90% 经验覆盖率）及版本化历史预测轨迹；同时在响应中显式列示受 `FREEZE-2026-11-05` 约束的冻结模型（`kronos`、`chronos2`、`timesfm_runtime`、`ml_direction`）并拒绝启用。接口：`GET /api/forecast/probabilistic`。
  - `server/telemetry.ts`（`SystemTelemetryBus`）：以 10 秒滑窗统计真实事件速率、平均/P95 延迟、队列深度与成败计数，如实区分 `LIVE` / `IDLE` / `STALE` / `DEGRADED` / `UNAVAILABLE` / `FROZEN` 状态；仅在真实事件批次发生时通过 SSE 广播。接口：`GET /api/topology/snapshot`、`GET /api/stream/topology`（SSE）。
- **前端可视化组件与工作台归属**（`frontend/src/components/visualizations/`，严格遵守 `DESIGN.md` 白底网格、发丝边线、衬线标题与 `font-code` 数值、零霓虹与减少动效支持）：
  - `OrderBookHeatmapPanel.tsx`：Bookmap 风格 Canvas 连续滚动流动性热力图 + 聚合成交气泡 + 右侧实时 DOM 深度剖面 + 缩放/暂停/历史回看滑块/悬停读数；嵌入 `ExecutionPanel.tsx` 实时可视化主画布及 `MarketObserver.tsx`（`heatmap` 页签）。
  - `AssetRelationshipNetworkPanel.tsx`：阻尼平滑 MDS Canvas 资产关系网络，支持滚动相关性、协方差、聚类、协整与统计套利候选五种观察模式、节点指标切换、阈值过滤与协整台账；嵌入 `MarketObserver.tsx`（`network` 页签）及 `ExecutionPanel.tsx` 视图切换栏。
  - `ProbabilisticForecastPanel.tsx`：预测扇形图（含历史预测轨迹叠加）、风险事件概率读数、多跨度 KDE 密度演化网格、Walk-Forward 样本外校准对照图与 Evidence Freeze 隔离提示带；嵌入 `ModelExperimentsView.tsx` 及 `ExecutionPanel.tsx` 视图切换栏。
  - `SystemDataFlowTopologyPanel.tsx`：基于真实系统架构与 SSE 事件流的动态数据流拓扑图，粒子仅由真实事件批次驱动，空闲/未接入（OMS 隔离）/冻结（Evidence Freeze）节点绝不播放虚假流量动画；嵌入 `SystemHomeView.tsx`（`#/workflow` 工作流总览）。

### 2026-12-15 · Market Intelligence Workbench 全面重构与统一市场数据层增量

本节记录将「市场行情」（`#/trading/observe`，`frontend/src/components/MarketObserver.tsx`）升级为六视图 **Market Intelligence Workbench（市场智能分析工作台）** 的真实源码路径、数据合同与职责收敛（严格保持只读观测与只读研究桥接，不接触 Frozen Zone、不启用 `FREEZE-2026-11-05` 冻结模型、零交易执行权）：

- **统一公共行情数据层、统计引擎与轻量化本地持久化（2026-12-15 可信度收敛增量）**：
  - `server/binanceMarketData.ts`：通过 `/fapi/v1/exchangeInfo` 过滤活跃 `TRADING` USDⓈ-M 永续合约（剔除非交易/交割合约）并暴露 `activeContractFilter`；明确区分预估下期费率（`ESTIMATED_NEXT_SETTLEMENT`）与历史已结算费率（`SETTLED_HISTORICAL`）、单利与复利年化、历史结算周期推断（`inferFundingIntervalHours`）及窗口累计已结算资金费（`computeFundingHistorySummary`）；将 24h 持仓量变化显式拆分为合约数量变化（`oiQtyDelta24h`）与美元名义额变化（`oiUsdDelta24h`）；`loadUniverseCatalog()` 在 `data/universe/binance_index20_v1.json` 缺失时严格返回 `index20PitContractStatus: 'BLOCKED_ABSENT'` 与各池治理角色说明，拒绝以活跃池冒充 PIT 成分。
  - `server/binanceOrderBook.ts`：修正逐笔成交流为真实活跃的 Binance `@trade`（替代无消息的 `@aggTrade`），引入单调 `lastSeenTradeId` 去重，在 UI 气泡 160 条截断之前对全帧逐笔成交无损累计 `frameBuyNotional` / `frameSellNotional` / `cvdNotional`，记录 `tradesInFrameTotal` / `tradesTruncatedInFrame` / `cvdStartedAt` / `cvdDiscontinuous` / `reconnectCount`，并向 `GET /api/diagnostics/runtime` 暴露实时流与内存/缓存诊断。
  - `server/assetNetworkEngine.ts`：升级 Engle-Granger 两步协整检验——增加输入对数价格 I(1) 单位根前置检验、AIC 滞后阶选择 ADF、有限样本 MacKinnon 临界值、双向回归（`Y~X` 与 `X~Y`）一致性校验、多配对 Benjamini-Hochberg FDR 校正（`fdrAdjustedQValue`）及严格半衰期门控（非均值回归序列 `halfLifeBars` 严格返回 `null` 与 `UNAVAILABLE_NON_MEAN_REVERTING`）；统一 `computeAssetNetwork()` 与 `computePairDetail()` 的连续对齐收益逻辑，统计套利信号收敛为客观偏离标签（`SPREAD_BELOW_MEAN` / `SPREAD_ABOVE_MEAN` / `WITHIN_BAND`）。
  - `server/probabilisticForecastEngine.ts`：样本窗口扩至 600 根已收盘 K 线，补齐 Persistence 与 Rolling-24 Mean 朴素基准对比、多跨度（`h=1, 4, 8` 含有效非重叠样本数 `N_eff`）OOS 评估、Pinball Loss、经验 Log Score 与 10 分箱 PIT 卡方均匀性检验；`return_quantile_v1` 改为真实 walk-forward HAR-RV 预测波动率缩放并修正多步尾部冲击概率计算；输出确定性 `qualificationStatus`（`LIMITED_OOS_EVIDENCE` / `EXPERIMENTAL_RESEARCH` / `INSUFFICIENT_DATA`），绝不将实验期模型包装为已认证预测。
  - `server/observationStore.ts` 与 `server/marketIntelligenceEngine.ts`：新增原子写入轻量化本地持久化（`data_runs/market_workbench_observations/workbench_observations_v1.json`，支持 `SIGFORGE_OBSERVATION_DIR` 覆盖、7 天保留窗口、规则版本 `regime_rule_v1.1` 与重启恢复计数）；`computeMarketScreener()` 统一全市场 `momentumRank` 口径并将 `coreMomentum24hRank` / `lowVolRank` 明确限定于 `FULL_QUANT` 池（附 `rankScopes`）；`computeHistoricalSnapshot()` 拆分 `serviceStatus` 与 `observationMode: 'HISTORICAL_RECONSTRUCTED'` / `coverageStatus: 'PARTIAL_CLOSED_BARS_ONLY'`，强制所有输出标的严格对齐至同一 `asOfBarTime <= requestedTs` 并显式声明 `universePolicy: 'FIXED_OBSERVE_SUBSET_NON_PIT'`。
  - 确定性审计单测位于 `server/__tests__/workbenchAudit.test.ts`（覆盖协整、相关性断裂、领先滞后、BH-FDR、资金费与金融指标、HAR-OLS/QLIKE/PIT 与跨重启持久化）。
- **六视图工作台架构与交易台职责分离**：
  - `frontend/src/components/MarketObserver.tsx` 与 `frontend/src/utils/marketWorkbench.ts`：提供统一的合约选择器、多周期与偏好持久化，组织 6 个主视图——`price_book`（行情与盘口：`CandleChart` + `OrderBookHeatmapPanel` 四布局切换 + 可折叠右侧 `WatchlistRail`）、`screener`（`MarketScreenerPanel` + 可折叠可点击 `HeatmapPanel`）、`network`（升级版 `AssetRelationshipNetworkPanel` + 集成配对统计下钻）、`regime`（`MarketRegimePanel` 六维状态/演化/动态因子/异常时间轴与本地持久化状态展示）、`probability`（解锁任意 `selectedSymbol` 的 `ProbabilisticForecastPanel`，展示资格等级、朴素基准与多跨度 PIT 校准）、`derivatives`（`DerivativesStructurePanel` 累计已结算资金费、区分合约量/美元额的 OI 变化、可点击全市场费率、多空情绪、`SourceHealthPanel` 及未挂载外部采集器自动折叠）；头部保留按需展开的 `HistoricalReplayDrawer`（`HISTORICAL_RECONSTRUCTED` 语义标注、非 PIT 警示与 JSON 取证导出）与 `MarketTapeReplay`（本地 JSONL 离线取证），并通过 `handoffToResearch()` 实现带只读上下文快照的单向研究桥接。
  - `frontend/src/components/ExecutionPanel.tsx`：收口交易驾驶舱可视化面板，默认回落至主 K 线（`candles`），仅保留 `candles` 与 `heatmap`（实盘执行紧耦合盘口），移除重复的资产关系网络与概率预测页签并改为直达 `#/trading/observe` 的只读入口。
  - 双语文案统一收敛至 `frontend/src/i18n/messages/workbench.ts`、`observer.ts` 与 `viz.ts`，满足全仓零硬编码中文守卫测试。

### 2026-12-16 · 正式工程集成、量化研究架构收敛与回测引擎 v2.1 增量

本节记录围绕统一研究合同、全量实验台账、因果回测引擎 `sigforge.backtest_engine.v2.1`、统计可信度加固、市场观测→策略研究单向只读闭环及跨引擎独立数学对账完成的收敛实现（严格维持 `OFFLINE_RESEARCH_ONLY`，零触碰 Frozen Zone 与 `FREEZE-2026-11-05` 冻结模块）：

- **统一研究合同与跨引擎口径收敛（`server/researchContracts.ts`，版本 `sigforge.research_contracts.v1`）**：
  - 统一 `CANONICAL_TIMEFRAME_MINUTES` 与 `barsPerYearForInterval()`，收敛 `server/assetNetworkEngine.ts`、`server/marketIntelligenceEngine.ts` 与 `server/strategyBacktestEngine.ts` 的周期年化口径，消除重复表定义。
  - 统一声明 `ExecutionFidelityTier`（`CONSERVATIVE_OHLC_NEXT_OPEN` / `DELAY_ADJUSTED_OHLC`）、`WalkForwardEvaluationMode`（明确区分 `FIXED_PARAM_ROLLING_EVALUATION` 与逐折重优化 WFO）、`PitUniverseStatus`、`QualificationBreakdown`（5 轴独立分级：`executionFeasibility`、`dataIntegrity`、`statisticalSignificance`、`economicViability`、`productionAuthority`）及标准统计函数（`standardNormalCdf`、Acklam `standardNormalInvCdf`、Newey-West HAC 稳健检验 `computeNeweyWestHac`、确定性 Mulberry32 平稳区块自助法 `computeStationaryBlockBootstrap` 与 Deflated Sharpe Ratio `computeDeflatedSharpeRatio`）。
  - 暴露只读元信息端点 `GET /api/research/contracts`。
- **统一实验注册表与失败试次记账（`server/experimentRegistry.ts`，版本 `sigforge.experiment_registry.v1`）**：
  - 原子持久化至 git-ignored `data_runs/research_registry/sigforge.experiment_registry.v1.json`，强制记录全部试次结果（`SUCCEEDED` / `VALIDATION_BLOCKED` / `FUNDING_BLOCKED` / `EXECUTION_FAILED`），杜绝幸存者筛选偏差。
  - 为每个会话提供累计真实试次数（`priorTrialsCount`）注入 DSR 多重检验修正，并支持 `POST /api/strategy-builder/reproduce` 重建历史试次上下文以实现比特级复现；显式保留 `holdoutPolicy: 'RESERVED_ONE_SHOT_UNTOUCHED'`。
  - 暴露 `GET /api/research/experiments`，并接入 `GET /api/models/experiments` 与 `GET /api/diagnostics/runtime`。
- **因果回测引擎升级（`server/strategyBacktestEngine.ts`，版本 `sigforge.backtest_engine.v2.1`）**：
  - 新增 `+1 bar` 延迟执行压力测试（`executionDelayBars: 1`，`delayStress1Bar`），补充拒绝单阶段分类（`PRE_TRADE_CONSTRAINT` / `EXECUTION_BAR_NO_TRADE_ACTIVITY`）与长周期棒内资金费/止损排序歧义计数（`FundingAuditReport.intraBarFundingAmbiguityCount`）。
  - 新增永续资金费调整后买入持有基准（`benchmarkFundingCarryPct`、`fundingAdjustedBenchmarkReturnPct`、`excessReturnVsFundingBenchPct`）。
  - OOS 统计升级为 Newey-West HAC 稳健检验 + 平稳区块自助法 95% 置信区间 + Deflated Sharpe Ratio（多重检验修正），输出 `significantRobustAt5Pct` 并附动态 `embargoBars` 与 `FIXED_PARAM_ROLLING_EVALUATION` 标识；`dataSnapshot.pitUniverseStatus` 基于 `loadUniverseCatalog()` fail-closed 判定；所有回测强制附加 5 轴 `QualificationBreakdown` 且 `productionAuthority` 锁定 `FORBIDDEN_OFFLINE_RESEARCH_ONLY`。
- **稳定性修复与市场→策略只读协同闭环**：
  - `server/binanceOrderBook.ts`：修复重同步 `setTimeout` 未追踪泄露，新增 `resyncTimer` 生命周期追踪与 `stop()` 清理及 `!this.closed` 守卫。
  - `frontend/src/utils/marketWorkbench.ts`、`frontend/src/components/runs/StrategyInterview.tsx` 与四大市场分析视图（`MarketScreenerPanel`、`MarketRegimePanel`、`DerivativesStructurePanel`、`AssetRelationshipNetworkPanel`）：闭环消费 `sigforge.research.handoff.v1` 上下文快照，支持一键将市场观测发现以只读假设草案形式带入 `#/models/backtests`（零自动回测、零下单授权），所有文案经 `translateIn(locale, ...)` 走 i18n 字典。
  - `frontend/src/components/strategy-builder/StrategyBacktestResults.tsx`：升级展示 5 轴研究资格矩阵、永续资金费调整基准、`+1 Bar` 延迟压力列、固定参数滚动评估标注及 HAC / Block Bootstrap / DSR 稳健统计读数。
- **确定性审计与独立 Python 3 数学对账**：
  - `server/__tests__/backtestAuditSuite.test.ts` 扩展至 20 个确定性数学场景（S01–S20），新增 HAC/Bootstrap/DSR、+1 bar 延迟与棒内资金费歧义、资金费调整基准与 5 轴分级、实验台账全记录。
  - `server/__tests__/crossEngineParity.test.ts` 通过宿主机 `/usr/bin/python3` 标准库独立实现独立收益/夏普/回撤/资金费/Newey-West HAC/偏度峰度/Acklam 逆正态参考预言机，与 Node 引擎完成逐项对账（核心误差 `< 1e-4`，逆正态误差 `< 1e-7`）。
- **开发日志与前端「更新日志」视图同步**：
  - 新增工程开发日志 [docs/development-log.md](docs/development-log.md)（保留 2026-07 至今完整历史记录，含文件变更核查与本地迁移清单）；
  - `server.ts` 新增路径受限只读端点 `GET /api/docs/development-log`；
  - 前端新增 `frontend/src/components/ChangelogView.tsx` 与双语字典 `frontend/src/i18n/messages/changelog.ts`，挂载于「治理与审计中心 → 更新日志（`#/governance/changelog`，兼容 `#/changelog`）」及页脚入口，展示与开发日志一致的结构化迭代记录、交付状态矩阵与可选展开的原始 Markdown 日志全文。


### 2026-12-21 · 截面多尺度研究的输入、账户和审批边界

本节描述隔离研发候选。控制台可见性、研究调度、资格、生产权限和实际运行相互独立。[输入合同与来源](docs/audits/2026-12-20-cs-mapt-data.md)、[模型资格与配对提案](docs/audits/2026-12-21-cs-mapt-proposal.md)和[接口核查](docs/audits/2026-12-20-cs-mapt-regression.md)记录对应版本。

- 在 `scripts/research/` 中，`recover_mapt_sources` 只接收原审计锁定的资产、文件种类和 UTC 区间。`normalize_mapt_data`、`normalize_mapt_valuations`、`reconcile_mapt_funding` 分别保存成交、估值、精确结算及回执。`audit_mapt_history` 对照重建成分和历史生效范围。`assess_mapt_readiness.assess` 按用途区分数据、授权与研究结论。只传审计摘要不能证明本地原件存在。无新公共表、成本注册表或回测入口。
- 共享账户研究模块位于 `src/sigforge/layer7_evolution/research/`。外部先验证二十币历史身份与时点成分。`cross_sectional_momentum.paired_price_frame` 经 `market_snapshot.eligible_universe` 在可见截面按已闭合的 24 小时报价额选八席，再交给 `layer2_factor.multiscale`。简单对照只需价格端点，残差与中性组合仍要求因果日封存。两臂共用每日输入，分别通过 `generate_targets` 和 `target_instructions.daily_instructions` 生成研究指令。
- `shared_capital_portfolio.run_shared_capital_portfolio` 只在显式传入严格执行配置时使用 `shared_events` 的延迟成交模式。按历史状态、可用量、逐仓余额、最新标记和批量费用复核。结算按真实毫秒与时钟核算，不能判定顺序时拒绝路径。`net_expectancy.realize_label` 核验完整持仓、加减仓、触发时间和实际资金费。`paired_diagnostics.paired_book_intervals` 对应 90 个决策日、91 个权益边界，逐日重建净值和双倍可变成本压力。方向预测标签与账户层差额分开。构造数据已覆盖此组件链，正式时变规则适配、事件凭证和完整研究循环尚未验证。
- `application/research_authoring.py` 的 `approve` 会启动现有种类的运行。草案未加入 `KINDS`，文件指纹与该模块的规范规格散列分别归档。不能借已有种类、过往批次或重试进入执行链。运行边界、组合审批条件及缺项见实验合同。
- 市场观察组件只对当前标的和周期展示可验证的已收盘相邻收益分布。研究工作台的候选状态只读取恢复索引中的逐币聚合与逐折清单中的评价期数据。两份旧核验保留并标识恢复前口径。恢复统计为历史快照。当前代码另从研究撰写桥读取登记草案状态，页面无启动动作。
- 小时尾部风险组件 `tail_risk.gpd_var_es` 使用超阈概率的全窗口分母。对有限损失上界，先求保留概率，再用分位点以上的条件生存函数积分计算预期损失。负形状紧邻有限端点时以原始浮点输入的精确有理数复核支持域。次正规乘积按指数极限计算，拟合形状和拒绝阈值保持不变。估计与缓存标识为 `hourly_simple_ewma_gpd/3`，旧版估计不可沿用。该组件不参与等权与五日动量首项提案。
- `ResearchScopeWorkbench` 首次打开核心概览时不挂载历史表单。进入历史或大背离入口后，表单在独立的 `React.Suspense` 内加载，返回概览时由 `React.Activity` 暂停效果并保留当前工作台草稿。跨工作区卸载或刷新没有新增持久化保证。

- 工程集中实施版通过 `api/bridge_observation.py` 把限定 HTTP 和事件流转到可选环回 Node 服务。该服务持有市场观察、确定性草案、历史诊断及旧登记表读取职责。浏览器继续访问同源 Python API。草案与旧登记接口沿用 API key。旧收益及复现请求返回治理状态 409，Python 研究入口保留审批权。
- `application/cs_mapt_preflight.py` 读取冻结草案，依规范 JSON 核对身份并核验组件指纹。只有明确给定外部目录的本地调用才比较清单摘要。浏览器可读取研究状态，不能传入目录、启动任务或占用试次。
- `paired_momentum.prepare_pair_decision` 以共同封闭截面生成两臂、两种延迟的候选指令。仓位来自各臂自己的已知成交。终止窗口禁增。动态历史费用、逐仓档位、联合试次占用、账本结果落盘和完整运行接线仍需满足真实输入及路线图门禁。
- `causal_derivatives` 仅从可见版本生成已结算 Funding 和同一事件时点的永续与现货基差。OI 与 CVD 的历史来源和可用性仍缺证。 `dual_alpha_netting` 以交易所数量步数计算虚拟抵消和外部净额，按累计比例分摊部分成交，验证待成交预留和数量对账。其逐事件资金费、整账归因和共同风险预算由后续正式接线核验。

- 最小执行路径由 `api/bridge_research_authoring.py` 的配对路由进入既有 `research_authoring` 和 `research_run.py`。 `cs_mapt_pair_job` 校验隔离工作区及精确规格，整组领取先于排队，进程开工有独占标记。 `paired_replay` 调用现有严格事件账户，逐日更新两臂两延迟并独立对账。当前范围是评价期账本，变化的交易参数、逐档保证金或缺失的历史时钟会阻断。
- `minute_cvd` 由真实分钟主动买量与总量计算累计有符号成交量，来源间断即停止。 `dual_alpha_netting` 从真实净仓资金费确定同向分摊，并用既有账户预算检查共同及子簿预留。两项仍属候选组件，统一启用受既有研究门槛约束。
- **2026-12-21 剩余工程收敛**：新增独立 L1 因子统计闭环（`layer2_factor/cs_mapt_l1.py` + `application/cs_mapt_l1_job.py` + `config/research/cs_mapt_l1_first_batch.json`，接入 `research_records`/`research_authoring`/`research_runs`/`research_run.py` 与 `/api/research/cs-mapt/l1`、`/api/research/cs-mapt/readiness`）；扩展 `layer7_evolution/research/paired_execution_adapter.py` 支持时变交易规则、逐币时变手续费、分档维持保证金与清算费、`replay_full_pair_folds` 三段账本及 `theta1`/`theta2`/`theta3` 移动区块自助法与 BY-FDR 主统计；在 `cs_mapt_pair_job.py` 补齐 L2 假设成本探索候选模式（独立签字与 `promotion_to_l3_forbidden=True`）；新增 `layer7_evolution/research/cs_mapt_suite.py` 统一接线 CS-MAPT-CS、CS-MAPT-INTRA、因果 NIG-BOCPD、概率净期望、EWMA-EVT-GPD 与 `DualAlphaCoordinator` 双账本净额/部分成交/资金费归因（全部高级模型默认禁用，不改动 20 份 SHA 锁定的历史提案组件）。
- **2026-12-22 三大策略研究工作台产品化（Phase B，IMPLEMENTED）**：见 [cs-mapt-strategy-workbench.md](docs/design/cs-mapt-strategy-workbench.md)。就地修复 `cs_mapt_suite.py` `GAP-01`–`GAP-06`；新增机器可读参数合同 `layer7_evolution/research/cs_mapt_workbench_schema.py`（`cs_mapt_param_schema/1`，109 参数中 101 可编辑 100% 后端消费）及三套零侵入参数化外围执行器（`cs_mapt_cs_runner.py`、`cs_mapt_intra_runner.py`、`cs_mapt_evt_runner.py`，同步时间轴共享 `DualAlphaCoordinator` 账户双账本对账）；新增带外密钥 `HMAC_SHA256_OWNER_KEY_V1` 统一限额 L2 交互研究授权校验 `application/cs_mapt_workbench_auth.py`（模板 `config/research/cs_mapt_workbench_l2_grant_template.json` 严格限定 `L2`，独立 L1/EVT 须另签专用清单；签署工具 `scripts/governance/sign_cs_mapt_workbench_grant.py`；三套零收益预检验收配置 `config/research/cs_mapt_workbench_acceptance_specs.json`）与编排服务 `application/cs_mapt_workbench_service.py`；将 `cs_mapt_cs`/`cs_mapt_intra`/`cs_mapt_evt` 接入既有 `research_records`/`research_authoring`/`research_runs`/`scripts/research/research_run.py` 及 13 条 REST 路由 `api/bridge_research_cs_mapt_workbench.py`；前端 `#/models/backtests` 升级为四策略总台（保留大背离及经典工具箱）与三套独立六区工作台。23 份配对锁文件与 3 份 EVT 锁文件 100% 保持 `MATCH`，Frozen Zone、`FREEZE-2026-11-05`、`S1/S2/S4` 与 `P5_FAIL_CLOSED` 零改动。
- **2026-12-23 策略研究终端 UI/UX 与交互架构重构及最终产品精修（Phase U3 + Final Polish，IMPLEMENTED · UI/UX 专项已收口）**：见 [cs-mapt-research-terminal-ux.md](docs/design/cs-mapt-research-terminal-ux.md)。仅在 `#/models/backtests` 路由启用独立宽屏轨道（`App.tsx` `.sf-backtests-track`，`max-w-[1680px]`），不影响其余五大工作台与全局导航/Kill Switch；`CsMaptStrategyHub.tsx` 重构为紧凑策略资产矩阵、明确标注 `L3 正式回放证据绑定` 与四维试次预算（计划/有效授权/已用/可用）、可交互悬停/直达的四策略关系 SVG 架构图与带工程合成记录过滤开关的真实活动表；`CsMaptStrategyWorkbench.tsx` 升级为三栏 Sticky 终端壳层（左导航 + 中专属画布 + 右三段式实时控制台：配置摘要 / 五项独立执行门禁 / 主要操作）与 4 主视图 + 4 滑出抽屉（审批 / 队列与日志 / 草案与 Diff / 新旧公式对照），100% 保留 109 参数（101 可编辑）；`CsFactorLabPanel.tsx` 默认首屏直入八因子实验室并严格隔离 `cs_mapt_cs_runner/v1` 与归档 `multiscale_hourly/4`；`IntraSignalCanvasPanel.tsx` 强化阶段/状态机点击定位联动与变体真实调用链；`EvtFusionCanvasPanel.tsx` 增加三步实际执行顺序条并保持五类资金/风险口径与四态模块矩阵分离；在 `cs_mapt_workbench_service.py` 与前端 `csMaptDomainMeta.ts` 建立基于可信 `data_provenance` 元数据的权威 `data_origin` 标识与 fail-closed 隔离（不以 `SYNTH` 字符串推断，合成数据禁用正式收益排名）；在三套 runner（`cs_mapt_{cs,intra,evt}_runner.py`）修复零回撤 `Calmar`、短窗口 `<30d` 年化与零波动 `Sharpe` 输出 `None → N/A`；升级 `SensitivityHeatmapSvg` 为符号感知连续绿/红色阶、显式色标方向图例与指标精确统计口径。23 份配对锁文件、3 份 EVT 锁文件、Frozen Zone 与 `divergence_reversal` 保持零退化。
- **2026-12-25 云端数据基础设施完善与 CS-MAPT 策略研究就绪（D1–D7，IMPLEMENTED · 零中断验证）**：
  - **D1 路径与解析收敛**：`api/binance_market_contracts.py::load_universe_tiers` 与 `api/frontend_bridge.py` 支持优先解析 `workspace_data_dir(request)/universe/binance_index20_v1.json`（保留 CWD 相对路径回退）；`server/binanceMarketData.ts::loadUniverseCatalog` 修复 `months[]` + `perp_symbols` 真实合同结构解析；云端在 `/data/sigforge/research/universe/binance_index20_v1.json` 生成 48 个月合同并软链至 `/opt/sigforge/data/universe/`，零重启恢复默认 `/api/binance/tickers`（`count=10`）。
  - **D2/D3 自动增量与质量治理**：升级 `scripts/research/sync_active_klines.py` 支持 `--incremental`、`--universe-mode existing`、`missing_archives` 确认 404 跳过与近 7 日迟到重试、`flock` 防重叠、活跃回测避让及 `--holdout-cutoff 2026-12-01` 物理隔离写入 `active_klines_holdout/`；新增 `scripts/research/sync_forward_aux.py`（核心 20 币合约规则快照/资金费/1h Mark/分钟 CVD）与 `scripts/research/audit_active_klines.py`（免 12.2 GiB 全扫的五周期覆盖质量清单）；部署 `deploy/systemd/sigforge-{active-klines-sync,forward-aux-sync,backup}.{service,timer}`。
  - **D4/D5 云端研究就绪**：`pyproject.toml` `campaign` 补入 `pyarrow>=14.0`；`cs_mapt_workbench_service.py` 逐币释放 1m 中间缓冲；迁移固定 20 币核心研究集至 `/data/sigforge/research/cs_mapt_recovery/`（340/340 分钟分区 + 20/20 资金费分区 + 5/5 清单 SHA256 全匹配）；新增 `scripts/research/verify_cs_mapt_cloud_readiness.py` 与 Linux 待签模板 `config/research/cs_mapt_workbench_l2_grant_template_linux.json`（2C4G 峰值内存 `496–506 MB`，零真实试次，待所有者带外密钥签署）。
  - **D6/D7 备份与安全加固**：新增 `scripts/ops/backup_sigforge_cloud.py`（SQLite Online Backup API 零停机一致性备份 + 隔离目录 `PRAGMA integrity_check` 恢复校验）并拉回 Windows 归档 `D:\SigForge-archive\cloud-backups-20261225\`（SHA256 + 独占 NTFS ACL）；新增 `scripts/research/isolate_active_klines_holdout.py` 无损剥离云端 `active_klines` 遗留 `2026-12-01..22` 至 `active_klines_holdout`（主库零越界），并在 `cs_mapt_workbench_service.py`（SQLite/JSON/Parquet 加载器）与 `cs_mapt_evt_runner.py::run_evt_l1_calibration` 加固 `< 2026-12-01` 硬截断；彻底移除 `frontend/src/utils/api.ts` 构建内嵌 `VITE_SIGFORGE_API_KEY`，改由 `Header.tsx` 会话密钥弹窗写入 `sessionStorage`；修正 `cs_mapt_workbench_auth.py::verify_owner_attestation` 区分未签模板（`WORKBENCH_UNSIGNED_TEMPLATE`）与签后篡改（`WORKBENCH_ATTESTATION_PAYLOAD_DRIFT`），并采用 `/etc/sigforge-owner/owner_signing.key`（`710/640 root:sf`）最小权限方案；云端停用默认 `nginx`（释放 `:80`）、配置 `PermitRootLogin no`、清理 `.venv.py312.bak`；`.gitignore` 屏蔽 `SigForge-cloud-connect.bat`/`*.pem`/`*.key`。

### 2026-12-26 · 全系统产品架构升级、研究冻结合同收敛与四大只读观测中心增量

本节基于 `main` 基线 `84c4d661`（PR #47 后）记录本轮产品架构收敛、前后端研究冻结授权统一、PIT 数据观测中心、Live Market Observatory 资源治理、研究证据/血缘回放及组合风险观测交付（严格保持只读观测与 Light Grid 设计体系，零改动 Frozen Zone、`FREEZE-2026-11-05`、`S1`/`S2`/`S4`、大背离、Phase 2–5 合同、历史锁文件及 `P5_FAIL_CLOSED`）：

- **研究冻结与前后端授权合同收敛（`IMPLEMENTED`）**：
  - `src/sigforge/application/cs_mapt_workbench_auth.py`：`inspect_workbench_grant()` 统一在未签模板（`UNSIGNED_MANIFEST_REQUIRED`）、生效/冻结与损坏文件（`INVALID_GRANT_FILE`）全分支稳定输出 `contract_status`、`budget_frozen`、`budget_freeze`、`prior_trials_consumed`、`used_trials`、`campaign_audit_trials_used`、`cumulative_used_trials`、`total_campaign_cap`、`remaining_trials`、`effective_remaining_trials`、`code_fingerprints_ok`、`attestation_verified`；`verify_workbench_grant()` 将 `inspect_budget_freeze()` 与 `REVOKED` 硬检查前置至独立 `L1`/`L1_RISK_CALIBRATION` 分支之前，阻断借独立授权绕过累计 15 次冻结门禁。
  - `frontend/src/api/csMaptWorkbench.ts`、`frontend/src/components/research/cs-mapt/csMaptDomainMeta.ts` 与 `CsMaptStrategyHub.tsx` / `CsMaptStrategyWorkbench.tsx` / `CsMaptResultsView.tsx`：重构 `computeTrialBudget()` 与 `isAuthorizedForMode()` 实现 fail-closed 状态机（缺失后端字段返回 `null → --`，严禁默认 `0`/`30`/`ACTIVE`），分离计划额度/当前授权额度/累计消耗/账面剩余/冻结额度/实际可执行额度；修正离线静态策略卡片不再伪装 `L2_READY`（改标 `STATUS_UNVERIFIED_OFFLINE`）；修复 `resolveDataOrigin()` 遗漏 `multiyear_manifest_sha256` / `MULTIYEAR_SQLITE_SNAPSHOT` 导致多年期真实运行误判的缺陷；冻结态下保留历史结果只读与 0 试次草案编辑，禁用 `propose`（含服务端 `dry_run`）。
- **只读观测服务与 7 条 REST 路由（`IMPLEMENTED`）**：
  - `src/sigforge/application/pit_observatory_service.py` 与 `src/sigforge/api/bridge_pit_observatory.py`（挂载于 `frontend_bridge.py`，并同步更新 `tests/characterization/golden/api_routes.json`）：新增 7 条严格只读 GET 路由（`GET /api/research/pit/{summary,evolution,lifecycle,quality-matrix}`、`GET /api/research/observatory/{evidence,risk,home-summary}`），通过受控环境变量（`SIGFORGE_PIT_UM_DB`、`SIGFORGE_PIT_SNAPSHOT_DIR`、`SIGFORGE_MULTIYEAR_SNAPSHOT_DIR`、`SIGFORGE_FORWARD_PIT_ROSTER_DIR`）与工作区本地回退动态解析路径；SQLite 严格 `mode=ro` URI + 有界 mtime/size 缓存 + `< 2026-12-01` Holdout 隔离；以运行期 `inspect.signature()` 实时核验 PIT 五层研究就绪度，诚实暴露 `run_cs_spec()` / `execute_workbench_record()` 接线缺口（`WIRING_GAP_BLOCKED`）。
- **四大观测视图与导航融合（保持原六大一级工作台与 Light Grid 视觉规范，`IMPLEMENTED`）**：
  - **PIT 数据观测中心（`#/research/pit` → `PitObservatoryView.tsx`）**：内嵌「研究与假设实验室」二级导航，提供动态资产池演化网络（支持真实历史周度时间轴播放/单步/倍速，仅绘真实共现与迁移边）、因果排名迁移流图（Bump Chart）、合约生命周期与五级证据置信度/代码复用切分/归档缺口区分、数据质量与覆盖矩阵（单元格下钻、L2≠L3 声明与 **253 币 Phase 2 口径 vs 267 币纯 Crypto 快照版本及 SHA256 索引**）及五层 PIT 研究就绪度。
  - **Live Market Observatory 增强与动态渲染资源治理（`#/trading/observe`）**：复用既有 8 个可视化面板，新增按需「实时观测专注模式（全屏，Esc 退出）」与默认关闭的「视图轮播」；修复 `OrderBookHeatmapPanel.tsx` 暂停漂移（`pausedRef` 锁定历史帧并区分后台新入帧计数）；改造 `SystemDataFlowTopologyPanel.tsx` 为按需调度重绘与 `ResizeObserver`（空闲/暂停/隐藏/低动效立即停用 `requestAnimationFrame`，低动效切换不重连 SSE，探测按钮正名为只读观测探测）；`ProbabilisticForecastPanel.tsx` 增加跨目标/单位/版本/期限不可混比提示；`AssetRelationshipNetworkPanel.tsx` 将实时行情叠层与低频统计关系解耦。
  - **研究证据与实验血缘观测（`#/governance/evidence` → `ResearchEvidenceObservatoryPanel.tsx` + `CsMaptResultsView.tsx`）**：内嵌「治理与审计中心 → 研究证据」，提供真实 `parent_id` 与规格指纹驱动的实验血缘网络、9 态假设证据地图、基于已落盘数据的 `HISTORICAL REPLAY` 播放器（显式披露未落盘逐 K 线字段，严禁逆向编造）与多口径 DSR/HAC/盈利集中度/会计分摊边界说明。
  - **组合风险与市场体制观测（`#/models/risk` → `PortfolioRiskObservatoryView.tsx`）**：内嵌「模型与计算」二级导航，零试次只读呈现风控状态机、外生 BTC 体制条件归因、多策略相关性网络与最差 10% 尾部共现矩阵（凸显 `F3 × S2` 2× 动量反转风险簇）、归档 1h EVT 校准结果及明确隔离的待验证风险假设（0.5× 恒定低杠杆 / 熊市缩减）。
  - **首页全局态势总览（`#/workflow` → `SystemHomeView.tsx`）**：轻量接入 `/api/research/observatory/home-summary`，聚合冻结态势、PIT 摘要、四大观测直达入口与近期真实研究事件，保留原有四步工作流与拓扑面板。
  - **全量双语与合同验证**：新文案统一收敛至 `frontend/src/i18n/observatoryCopy.ts`，满足全仓零硬编码中文守卫及前后端路由合同校验。
- **独立安全/因果审计与沉浸式视觉精修（RC Hardening，`IMPLEMENTED`）**：
  - **授权与只读接口安全加固**：`cs_mapt_workbench_auth.py` 拆分 Layer 1 哨兵检查（全模式即刻 fail-closed）与 Layer 2 内在 15 次账本门禁（保留未来所有者 HMAC 签署 `freeze_override_approved: true` 合法路径，并脱敏环境变量绝对路径）；`pit_observatory_service.py` 与 `bridge_pit_observatory.py` 增加允许根目录白名单/软链穿越拦截、公共响应绝对路径脱敏、`YYYY-MM-DD` 与枚举 422 校验、并发信号量与 LRU 缓存，以及损坏/未知 Schema SQLite 降级（`CORRUPTED_OR_UNSUPPORTED_SCHEMA`）。
  - **PIT 严格因果双模式（`AS_OF` vs `RETROSPECTIVE`）**：`GET /api/research/pit/evolution` 默认以严格因果 `AS_OF` 运行（隐藏未来退市/迁移/代码复用与 2026 `fixed_20` 存活标签），切换 `RETROSPECTIVE` 显式披露事后复盘边界；未挂载完整云端 267 币快照时诚实输出 `FULL_SNAPSHOT_NOT_VERIFIED`。
  - **六类动态视觉与统一沉浸观测模式**：升级 PIT 三环零重叠星图、血缘 DAG 宽卡片时间轴逐步展开、组合风控净值/回撤/敞口同步演化及宽屏观测轨道（`max-w-[1620px]`）；新增统一显示层 `AmbientObservatoryOverlay.tsx`（复用既有四大观测视图，不新增后端或一级导航，自动轮播默认关闭，支持 `Esc`/`Space`/`←→`/`A`、场景排序、交互暂停、页面隐藏挂起与 `prefers-reduced-motion`）。
