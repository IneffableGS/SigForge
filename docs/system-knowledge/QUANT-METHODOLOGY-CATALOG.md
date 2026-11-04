# SigForge 量化方法论图谱（Quant Methodology Catalog）

> Knowledge Status: VERIFIED_AT_HEAD · HEAD `c7eac71`（分支 `refactor/cleanup`）+ 本次工作区修正（见 §12）· 2026-10-22
> 范围：`src/`、`tests/`、`config/`、`docs/`、`scripts/`、`freqtrade/`、`frontend/src/`、`pyproject.toml`
> 方法：关键词扫描（约 110 个术语，结果逐条人工复核）+ AST 大纲 + 调用方 grep + 读源码。只记录能在仓库里找到证据的内容。
> 维护：新增或删除量化方法时，同步更新对应小节的状态和证据列；状态以代码与测试为准，不以文档意图为准。

## 0. 读法与状态定义

| 状态 | 含义 | 判定依据 |
|---|---|---|
| **WIRED** | 已实现，并被 CLI / API / 研究管线实际调用 | 有生产调用方（非测试） |
| **IMPL** | 已实现，有测试，但调用面有限（单个 CLI、研究脚本或仅展示） | 有测试，调用方少 |
| **PARTIAL** | 部分实现：定义了但没接线，或只覆盖一部分语义 | 见各条说明 |
| **REF** | 只在注释、文档字符串、配置或文档里出现，没有对应算法 | 只有文字 |
| **ABSENT** | 全仓检索无结果 | 关键词扫描 0 命中（已排除假阳性） |

证据写法：`路径:行号 符号`。行号取自 HEAD `c7eac71` 的 AST 大纲，后续提交可能漂移，以符号名为准。

**治理提醒**：本图谱描述的是"方法在哪里、做到什么程度"，**不构成**任何研究结论、资格或交易授权。Research / Economic / Execution truth 的分离见 `10-research-architecture.md`、`41-research-to-production-boundary.md`。

---

## 1. 分类总览

| 维度 | 小节 | 核心模块 |
|---|---|---|
| 统计验证与防过拟合 | §2 | `layer7_evolution/alpha/claim_*`、`application/h03_*`、`application/multiplicity_governance.py`、`layer7_evolution/research/*` |
| 绩效与风险指标 | §3 | `layer2_forecast/risk_metrics.py`、`layer7_evolution/research/deflated_sharpe.py`、`layer7_evolution/risk_evidence.py` |
| 因子挖掘与因子研究 | §4 | `layer2_factor/*` |
| 预测模型与机器学习 | §5 | `layer2_forecast/*`、`layer2_forecast/training/*` |
| 策略族与交易思想 | §6 | `layer4_decision/agents/*`、`layer7_evolution/research/{hypotheses,wave2*}.py` |
| 决策、AI Agent 与在线学习 | §7 | `layer4_decision/*`、`layer7_evolution/bandit/*`、`layer3_scenario/*`、`layer6_memory/*` |
| 交易成本、执行与风控 | §8 | `layer7_evolution/alpha/canonical_cost.py`、`layer7_evolution/alpha/tca.py`、`layer5_execution/risk/*`（Frozen Zone，只读） |
| 数据与时点一致性（PIT） | §9 | `layer1_data/*`、`application/closed_candle_acquisition.py`、`layer2_factor/panel.py` |
| 治理即方法论（研究门槛） | §10 | `alpha/claim_policy.py`、`alpha/production_contract.py`、`application/research_certification.py` |
| 理论、流派、著作、人物、参考项目 | §11 | 见对应关系表 |
| 本次发现与修正的缺陷 | §12 | — |
| 未确认、缺失与潜在遗漏 | §13 | — |
| 配置参数索引 | §14 | `config/sigforge.yaml`、`core/config/settings.py` |
| 测试证据索引 | §15 | `tests/` |
| 脚本、ADR、前端与文档索引 | §16 | `scripts/`、`docs/adr/`、`frontend/src/` |

---

## 2. 统计验证与防过拟合

### 2.1 信息系数（IC）

| 方法 | 状态 | 证据 | 说明 |
|---|---|---|---|
| 截面 Pearson IC（每个 ts 一个 IC） | WIRED | `layer2_factor/ic.py:39 cross_sectional_ic_at_ts`、`:55 compute_ic_from_store`；`layer7_evolution/alpha/measure.py`（`factor_ic_series_with_returns`，ADR-0513） | Claim Plane 的因子路线就用它（D-1：每个 panel ts 一个 IC） |
| IC 信息比率 ICIR = mean/sample_std | WIRED | `layer2_factor/ic.py:10 information_ratio` | `ClaimPolicy.ic_ir_min = 0.30` |
| 方向 IC：Pearson(sign(bias), forward_return) | IMPL | `layer7_evolution/alpha/decay.py:17 information_coefficient`；MOM-1 决策 `docs/governance/2026-09-27-mom-1-ic-falsifiability-design-decision.md` | 信号路线 |
| IC 方向归一化（short 翻转） | WIRED | `layer7_evolution/alpha/claim_stats.py:41 normalize_ics` → `alpha/canonical.py canonicalize_ic_series` | `both` 为恒等映射（CHG-2026-09-064） |
| 滚动 IC 符号稳定性 | IMPL | `layer7_evolution/alpha/decay.py:44 rolling_ic_stability` | `ClaimPolicy.stability_min = 0.60` |
| Rank IC / Spearman | **ABSENT** | 全 `src/` 无 `spearman` / `rank_ic` | `layer2_factor/rank.py` 是因子打分排名，不是 Rank IC |
| IC 衰减（近期 vs 前期） | IMPL | `layer2_factor/research.py:111 compute_ic_decay` | 本次修正了近期/前期颠倒的缺陷（§12） |
| 跨持有期 IC 半衰期（指数拟合） | IMPL | `layer2_factor/ic_profile.py:30 horizon_half_life` | 仅展示，测试 `tests/test_ic_profile_non_authoritative.py` 守护它不进任何门禁；思路与 Hyper-Alpha-Arena `factor_effectiveness_service._compute_decay_half_life` 相同 |
| 因子相关性 / 冗余对 | IMPL | `layer2_factor/research.py:168 factor_correlation_matrix` | 排行榜标注 `redundant_with` |

### 2.2 Bootstrap 与置信区间

| 方法 | 状态 | 证据 | 用途 |
|---|---|---|---|
| 循环块 bootstrap（block = ⌊√n⌋） | WIRED | `layer7_evolution/alpha/claim_stats.py:46 circular_block_bootstrap_means`、`:76 _bootstrap_ci` | Claim Plane 每个 OOS 周期独立 CI（HG-3：周期之间不共享随机流，`derive_window_seed`） |
| 移动块 bootstrap（非循环，L=3，R=5000） | WIRED | `application/h03_statistical_inference.py:139 moving_block_resample_indices`、`:162 moving_block_bootstrap_means` | H03 合同锁定参数：`application/statistical_contract.py:80-100` |
| 事件统计的块 bootstrap | IMPL | `application/event_qualification_statistics.py`（复用 `circular_block_bootstrap_means`） | EVQ-2 方向性事件统计 |
| 时间簇 bootstrap（按决策时间戳聚类） | IMPL | `layer7_evolution/research/regime_mean_reversion.py:230 time_cluster_bootstrap_mean_ci` | 多标的面板同一时刻样本不独立 |
| 时间块 bootstrap | IMPL | `layer7_evolution/research/mean_reversion_cost_sensitivity.py:51 time_block_bootstrap_mean_ci` | 成本敏感性研究 |
| 百分位 bootstrap（i.i.d.） | IMPL | `layer7_evolution/research/evaluator.py:114 bootstrap_mean_ci` | PHASE 10B 评估器 |
| 正态近似 CI（edge ± 1.96·se） | WIRED | `layer7_evolution/alpha/evidence_pipeline.py:312`（`se = std/√n`）；`12-research-run-and-measurement.md` 的 `_edge_stats` | Measurement 平面 |
| PnL 序列 Monte Carlo（bootstrap 路径 → MDD/VaR/CVaR） | IMPL | `layer7_evolution/risk_evidence.py:30 run_monte_carlo`、`:63 stress_scenarios` | 只作证据，不碰风控执行 |
| 种子纪律（身份派生种子） | WIRED | `application/h03_statistical_inference.py:218 derive_h03_seed`；`application/event_qualification_statistics.py:47 derive_event_seed` | 可复现 |

### 2.3 多重检验与研究偏差控制

| 方法 | 状态 | 证据 | 说明 |
|---|---|---|---|
| Holm-Bonferroni step-down | WIRED | `application/multiplicity_governance.py:129 holm_step_down`；H03 m=2：`application/h03_statistical_inference.py:502 holm_rejections`、`statistical_contract.py:103-104` | 由 `directional_claim.py`、`qualification_result_verifier.py` 调用 |
| 单侧 p 值（H0: mean ≤ 0） | IMPL | `application/multiplicity_governance.py:167 one_sided_p_value` | — |
| Multiplicity 状态机（NOT_REQUIRED/DECLARED/BLOCKED/COMPUTED/VERIFIED） | WIRED | `application/multiplicity_governance.py:28,49`；`layer7_evolution/research/governance.py:17 MultiplicityStatus` | 方法本身保持 OPEN（不自动选） |
| 探索记账（LOCK 之前每次尝试都计数，Option A） | IMPL | `layer7_evolution/research/exploration_accounting.py:122 append_exploration`、`:177 build_multiplicity_status` | 探索记录禁止出现 `net_edge`、`ci_low`、`certified` 等正式字段（`:24`） |
| 尝试枚举 / 账本对账 | IMPL | `application/attempt_enumeration.py`；`multiplicity_governance.py:97 reconcile_attempts` | — |
| Deflated Sharpe Ratio（Bailey & López de Prado 2014） | IMPL | `layer7_evolution/research/deflated_sharpe.py:127 evaluate_deflated_sharpe`、`:106 expected_maximum_sharpe` | **本次修正了 z 值多乘 √(n−1) 的缺陷**（§12）。调用方：`application/directional_claim.py:147`（仅信息字段，不进门禁）、`POST /api/research/p1/deflated-sharpe` |
| PBO / CSCV（回测过拟合概率） | **ABSENT** | — | — |
| White Reality Check / Hansen SPA | **ABSENT** | 扫描命中均为 `whitespace` 假阳性 | — |
| Benjamini-Hochberg FDR | **ABSENT**（仅文档提及 "FDR/family-wise" 概念） | — | — |
| 预注册（参数先验固定） | WIRED | `layer7_evolution/research/hypotheses.py:166 builtin_hypotheses`（"Parameters are fixed a-priori"）；`docs/research/*/preregistration.md` | — |
| 证伪带（CI 上界 < 0 或均值在噪声带内 → FALSIFIED） | WIRED | `layer7_evolution/alpha/claim_stats.py:141 decide_falsified`；MOM-1 `falsifiable_ic_range = (-0.020, +0.020)` | — |

### 2.4 样本外切分与时间序列交叉验证

| 方法 | 状态 | 证据 | 说明 |
|---|---|---|---|
| Purged walk-forward（训练只用测试时刻已实现的标签；purge ≥ horizon，可加 embargo） | WIRED（预测层训练器的 purge 本次修正；2026-10-22 已按新协议重训 BTC/ETH h6/h12/h24） | `layer2_forecast/training/purged_cv.py:4 purged_train_end`、`:19 walkforward_oos_indices`；`trainer.py`、`alpha/evidence_pipeline.py`、`alpha/research_evaluation.py` 调用；embargo 配置 `core/config/settings.py:103-104` | 与 López de Prado 的 purging/embargo 思想一致（代码内未署名） |
| OOS 窗口：35 天连续不重叠 × ≥3 周期，按研究冻结 cutoff 重新推导 | WIRED | `layer7_evolution/alpha/oos_split.py:28 OOS_WINDOW_DAYS`、`:72 split_oos_windows`、`:114 partition_oos`、`:152 check_freeze_conflict` | HG-2：不读旧的 OOS 标签字段 |
| 非重叠因果 walk-forward 窗口 | WIRED | `layer7_evolution/research/evaluator.py:134 evaluate_window`；`application/walk_windows.py iter_walk_windows` | 研究评估器按下一根 bar 开盘入场（`bars[t+1].open`） |
| IS-only 阈值校准，OOS 不回看 | IMPL | `layer7_evolution/research/regime_threshold_calibration.py:47 calibrate_regime_thresholds` | — |
| 预测模型 walk-forward 回放 | IMPL | `layer2_forecast/walkforward.py:42 ForecastWalkForward`；`application/walk_forward.py WalkForwardService` | — |
| 时间复制（R2）/ PIT regime 稳健性（R1） | WIRED | `application/directional_claim.py:615 build_directional_robustness_artifact`、`:838 build_directional_replication_artifact` | Qualification 的 robustness / replication criterion 文件 |

### 2.5 概率校准与分类评估

| 方法 | 状态 | 证据 |
|---|---|---|
| Brier score、可靠性分箱 | WIRED | `layer2_forecast/training/calibration.py:20 brier_score`、`:29 reliability_bins` |
| Isotonic 校准（OOS 原始分数上拟合） | WIRED | `layer2_forecast/training/calibrator.py:7 IsotonicCalibrator`、`:39 CalibratedClassifier` |
| 质量监控（Brier 漂移 → 重训建议） | IMPL | `layer7_evolution/quality_monitor.py`、`retrain_scheduler.py`、`prediction_retrain.py` |
| Platt scaling、Log-loss、AUC | **ABSENT** | — |

### 2.6 漂移检测

| 方法 | 状态 | 证据 |
|---|---|---|
| KS / PSI 漂移 | **REF** | 字段在 `api/bridge_lifecycle.py:15,193` 返回 null + `source`（`REFACTOR-2026-10.md` §9.5："运行时里本来就没有这些数据源"） |

---

## 3. 绩效与风险指标

| 指标 | 状态 | 证据 | 定义要点 |
|---|---|---|---|
| Sharpe（通用） | WIRED | `layer2_forecast/risk_metrics.py:6 sharpe` | mean / sample std × √periods_per_year |
| Sharpe（因子组合回测） | WIRED | `layer2_factor/portfolio_backtest.py run_portfolio_backtest` | **本次修正**：原为 √252（股票日历）；现按实际调仓间隔、365×24h 年化，并输出 `periods_per_year` |
| Sharpe（PnL 回放） | WIRED | `application/pnl_backtest.py _sharpe` | **本次修正**：原为总体标准差 × √交易笔数（随样本量增长，不是 Sharpe）；现为每决策步收益（空仓记 0）、样本标准差、按 bar 间隔 × step 年化 |
| Sharpe（影子组合，日频 √365） | IMPL | `layer7_evolution/shadow_portfolio.py:18` | — |
| Sharpe（每期，DSR 输入） | IMPL | `layer7_evolution/research/deflated_sharpe.py:51 sharpe_ratio` | 不年化 |
| Sharpe 相关字段（scorecard/governance/promotion） | WIRED | `layer7_evolution/alpha/{scorecard,governance,policy,analyzers,evaluation}.py`；`promotion/evidence.py:170` | 各自定义，未统一（§13） |
| 最大回撤 | WIRED | `layer2_forecast/risk_metrics.py:19 max_drawdown`；`pnl_backtest._max_drawdown_pct`；`portfolio_backtest._max_drawdown`；`alpha/evaluation.py:118`；`shadow_portfolio.py:71` | 5 份实现，口径一致（峰谷比例） |
| Calmar | IMPL | `layer2_forecast/risk_metrics.py:37 calmar` | — |
| VaR / CVaR | IMPL | `layer7_evolution/risk_evidence.py:30`（MC）；`alpha/analyzers.py:48`；`bandit/scorecard.py:41` | — |
| Sortino | **ABSENT** | — | — |
| 胜率 / hit rate | WIRED | `layer2_factor/ic.py`（IC>0 比例）；`ClaimPolicy.hit_rate_min = 0.52` | — |
| 换手率 | WIRED | `layer2_factor/portfolio_backtest.py:24 _turnover`（对称差 / 并集） | 成本 = 换手 × `turnover_cost_bps` |
| PSR（概率 Sharpe） | IMPL | 由 DSR 在 `number_of_trials=1` 时退化得到 | — |

---

## 4. 因子挖掘与因子研究

### 4.1 因子目录（`layer2_factor/catalog.py`，由计算代码逐条写出）

| 类别 | 因子 | 计算位置 |
|---|---|---|
| 技术（动量/波动/均线/量） | `return_1d`、`return_7d`、`return_30d`、`volatility_20d`、`rsi_14`（简单求和，非 Wilder）、`ma_dev_20`、`volume_ratio`、`volume_rank_cs`、`volume_ping_1h`、`net_vol_1h_pct` | `registry.compute_technical`、`apply_volume_rank_cs`、`volume_ping.py` |
| 衍生品 | `funding_rate`、`funding_zscore`、`oi_change_24h`、`long_short_ratio`、`liq_bias` | `registry.compute_derivatives` |
| 链上 | `exchange_netflow_proxy`、`active_addresses_proxy` | `registry.compute_onchain` |
| 新闻 | `macro_news_sentiment`（关键词，可与 LLM 信号 0.4/0.6 混合）、`symbol_news_count_24h`、`symbol_news_sentiment` | `registry.compute_news`、`intelligence/news_features.py` |
| 图 | `btc_corr_7d`、`btc_lead_lag`、`graph_neighbor_mom`、`defi_systemic_score` | `layer2_graph/{features,panel_graph,message_pass,defi_graph}.py` |
| 盘口 | `ob_imbalance`、`ob_spread_bps`、`ob_microprice_dev`（微观价格）、`ob_depth_slope`、`ob_tob_concentration`、`ob_ofi_1m`（订单流失衡）、`ob_depth_slope_trend` | `orderbook.py`、`orderbook_timeseries.py` |
| 成交 | `ob_cvd_slope_1m`（CVD 斜率） | `trades.py compute_cvd_slope` |
| EP1 PIT 面板（研究） | `ret_4h`、`ret_24h`、`vol_24h` | `layer2_factor/panel.py:33 factors_from_known_closes` |

### 4.2 因子研究方法

| 方法 | 状态 | 证据 |
|---|---|---|
| 截面 z-score | WIRED | `layer2_factor/registry.py zscore_cross_section` |
| 基准中性化（OLS 残差，对 BTC beta 代理） | IMPL | `layer2_factor/neutralize.py:4 neutralize_against_benchmark`（`sf factor` CLI） |
| 分位数组合（5 分位、多空价差） | WIRED | `layer2_factor/research.py:19 assign_quintiles`、`:33 quintile_returns_at_ts`、`:394 build_quintile_series` |
| 因子报告 / 排行榜 / IC 热力图 | WIRED | `research.py:220 build_factor_report`、`:313 build_leaderboard`、`:429 build_ic_heatmap`；API `/factor/*`、CLI `sf factor *` |
| Top-K 等权因子组合回测（含换手成本） | WIRED | `layer2_factor/portfolio_backtest.py run_portfolio_backtest`（`sf factor backtest`、`GET /factor/backtest`） |
| 遗传编程因子挖掘（gplearn，IC 门槛） | IMPL | `layer2_factor/mining/gp.py:33 mine_gp_factors`；依赖组 `factor-mining = gplearn, scikit-learn` |
| 候选选择（质量/流动性/regime 过滤） | IMPL | `layer2_factor/opportunity.py:80 select_candidates` |
| MA 交叉事件 | IMPL | `layer2_factor/ma_crossover.py:47 detect_crossover_events`（结构上保证 PIT） |
| 假设生成（规则 / LLM 单次生成） | PARTIAL | `layer3_research/hypothesis.py:64 generate_factor_hypothesis`（legacy 单次生成器）、`:124 evaluate_hypothesis`（|IC| ≥ 0.02 且 n ≥ 5） |
| 研究指令 / 研究 Agent | IMPL | `layer7_evolution/alpha/research_agent.py`、`research_directive.py`、`generation.py`、`draft.py` |
| Alpha 知识图谱 | IMPL | `layer7_evolution/alpha/knowledge_graph.py`（ADR-0502） |

**forward 收益语义（2026-10-22 已统一，CHG-2026-10-005）**：修正前，实时引擎 `layer2_factor/engine.py` 用 `registry.compute_forward_returns` 把**截至 ts 的已实现收益** `(ts−h, ts]` 写成 `forward_returns(ts)`，而 `layer2_factor/panel.py` 写的是真实前瞻收益 `(ts, ts+h]`，实时库上的 IC / 分位价差 / 组合回测因此是同期相关。修正后引擎调用 `registry.realized_forward_returns`（只用已收盘 bar），把 `(ts−h, ts]` 的收益记到起点桶 ts−h；两个写入方语义一致。`data/factor_panel.db` 修正前的 2 行已删除（备份 `data/factor_panel.db.bak_20261022_pre_p0a`）。

---

## 5. 预测模型与机器学习

| 方法 | 状态 | 证据 | 说明 |
|---|---|---|---|
| LightGBM 方向分类器 | WIRED | `layer2_forecast/training/trainer.py:55 DirectionTrainer`、`:234 _create_classifier`；`models/ml_direction.py:32 MLDirectionForecastModel` | 依赖组 `prediction`；`sf forecast-train` |
| LightGBM 网格调参 | IMPL | `layer2_forecast/training/tuning.py:20 tune_lightgbm`；`trainer.py DirectionTrainer._fit` | 嵌套选参：每个 walk-forward 训练集内部再按 80/20 切分，不触及 OOS 测试点；网格固定 3 组（`LIGHTGBM_PARAM_GRID`） |
| 多持有期联合训练 | WIRED | `training/multi_horizon_trainer.py` | h6/h12/h24 |
| 标签：前瞻收益 / 方向 | WIRED | `training/labels.py:6 forward_return`、`:14 direction_label` | — |
| 特征：OHLCV / 扩展 / 订单流 / 快照 | WIRED | `training/{ohlcv_features,extended_features,snapshot_features}.py`、`flow_features.py`、`features.py` | — |
| Logistic 回归 | IMPL | `layer7_evolution/alpha/evidence_pipeline.py:189` | 证据管线内的简单模型 |
| 启发式基线（动量 + 波动） | WIRED | `models/heuristic.py:10 HeuristicForecastModel` | 测试与回退 |
| 结构化多信号模型 | WIRED | `models/structural.py:11 StructuralForecastModel` | 衍生品/资金流/链上/OHLCV |
| 时间序列基础模型：Kronos、TimesFM、Chronos-2、TimeGPT | PARTIAL | `models/{kronos,timesfm_runtime,chronos2,timegpt}.py`；`training/*_inference.py`；依赖组 `forecast/timesfm/chronos/timegpt` | 只作评估候选，不得绕过 qualification（CLAUDE.md） |
| Regime V3（趋势/震荡/高波动，sigmoid 软分，无新闻） | WIRED | `layer2_forecast/regime_engine_v3.py:65 RegimeEngineV3`（阈值 `_VOL_THRESHOLD=0.035`、`_TREND_THRESHOLD=0.02`） | — |
| Regime V2 | REMOVED | 2026-11-03 删除 `regime_engine_v2.py`；调用方早已委托 `RegimeEngineV3`，现直接导入 `regime_engine_v3.detect_regime` / `detect_regime_with_probability` / `detect_training_regime`。历史标签 `source=regime_engine_v2` 作为数据保留 | — |
| HMM regime | **REF** | `layer2_forecast/regime_governance.py:1-6`（"HMM is a registered engine_type slot … no pretend HMM"） | 只有登记位，没有算法 |
| GARCH | **REF** | `application/trade_service.py:592,852`（仅字样） | — |
| 事件冲击（方向性、分级否决、半衰期衰减） | WIRED | `layer2_forecast/event_shock.py:159 evaluate_event_shock`、`:138 _decay_inputs` | 配置 `config/*/sigforge_event_shock.yaml` |
| 期限结构一致性 | IMPL | `layer2_forecast/term_structure.py` | — |
| 集成治理（冠军/挑战者，append-only） | IMPL | `layer2_forecast/ensemble_governance.py:95 select_champion` | 只记录来源，不改预测 |
| 模型验证报告（OOS/WF/IC/稳定性/风险） | IMPL | `layer2_forecast/validation.py:25 ModelValidationReport` | 输出 EvidenceEnvelope |
| 图消息传递特征 | IMPL | `layer2_graph/message_pass.py`、`panel_graph.py` | 相关矩阵加权，非 GNN |
| 新闻 LLM 抽取 / 情绪 | IMPL | `intelligence/news_llm.py`、`sentiment.py` | — |
| 预测市场概率（Polymarket） | IMPL | `intelligence/prediction_markets.py`、`layer2_forecast/models/event_market.py` | — |
| Kalman、协整、PCA、Conformal、Copula、分数阶差分、三重障碍/元标签 | **ABSENT** | — | — |

---

## 6. 策略族与交易思想

| 策略思想 | 状态 | 证据 | 说明 |
|---|---|---|---|
| 关键点突破（利弗莫尔） | IMPL（默认关闭） | `layer4_decision/agents/schools.py:8 LivermoreAgent`（价格 ≥ 20 日高点 × 0.995） | orchestrator 导入（`orchestrator.py:16`），受 `evolution.schools_enabled` 控制，`config/sigforge.yaml:188` 为 `false` |
| 海龟通道突破（20 日、2×ATR 止损） | PARTIAL | `schools.py:42 TurtleAgent` | **已定义但未接入 orchestrator**；bandit 臂 `school_turtle` 引用其 id（`bandit/arms.py`） |
| 均值回归（布林带 / RSI 30/70） | PARTIAL | `schools.py:82 MeanReversionAgent`；`council.py:91 CouncilTechnicalAgent`（轻量均值回归叠加） | 同上：school 版本未接线 |
| 宏观 | WIRED | `layer4_decision/agents/analysts.py MacroAgent` | bandit 臂 `school_macro` |
| 动量 / 均值回归 / 波动突破 / regime 动量 / 资金费率反向（预注册） | IMPL | `layer7_evolution/research/hypotheses.py:44,67,87,108,121` | PHASE 10B |
| Regime 条件均值回归（9 格 × h6/12/24） | IMPL | `layer7_evolution/research/regime_mean_reversion.py` | 结果写 `data/phase10c/` |
| 截面资金费率 carry（多最负 K=3 / 空最正 K=3，美元中性） | IMPL | `layer7_evolution/research/funding_rank_carry.py:46 rank_buckets` | 价差/滑点仍是假设值，不认证 |
| 成本敏感性（价差情景 0.5–8 bps） | IMPL | `layer7_evolution/research/mean_reversion_cost_sensitivity.py:32` | "HYPOTHETICAL"，`venue_cost_verified=False` 不可认证 |
| 订单流（签名成交量、CVD、买卖失衡） | IMPL | `layer7_evolution/research/orderflow.py:182 orderflow_feature_series`（Binance Vision aggTrades，sha256 校验） | — |
| 盘口 alpha | IMPL | `layer7_evolution/alpha/orderbook_alpha.py`、`orderbook_evidence.py` | — |
| 资金费率 carry 席位 | WIRED | 决策层 seat `funding_carry`（前端映射 `frontend/src/context/SigForgeContext.tsx`） | — |
| 多 alpha 组合（显式 > regime 路由 > 等权） | IMPL | `layer7_evolution/alpha/combination.py`、`combination_weights.py:52` | — |
| Delta 中性套利 | **明确排除** | `docs/adr/0305-no-delta-neutral-arbitrage.md` | — |
| 做市（Avellaneda-Stoikov）、配对交易 | **ABSENT** | — | — |

---

## 7. 决策、AI Agent 与在线学习

| 方法 | 状态 | 证据 | 说明 |
|---|---|---|---|
| 决策委员会：分析师席位 → 多空辩论 → 风控 → PM | WIRED | `layer4_decision/orchestrator.py DecisionOrchestrator`；`agents/{council,debate,risk,portfolio_manager,supervisor}.py` | `max_debate_rounds=2` |
| LLM 辩论总结（可选） | PARTIAL | `agents/debate_llm.py llm_debate_conclude` | 代码默认 `debate_llm_enabled=False`；`config/sigforge.yaml:187` 设为 `true`。没有 LLM 凭据时的实际行为未核实（UNKNOWN） |
| JSON 声明式 Agent（规则 / LLM 引擎） | IMPL | `layer4_decision/json_agents/*` | — |
| 双脑分歧（预测层时序 vs 情景层叙事） | WIRED | `layer4_decision/dual_brain.py:7 compute_dual_brain` | — |
| 确定性决策融合（forecast + 认证 alpha 边际 + regime + 候选） | WIRED | `layer4_decision/fusion.py:52 fuse_decision`（`DIRECTION_THRESHOLD=0.12`，权重 1.0/0.5/0.2） | 永不下单 |
| 风险预算仓位建议 | WIRED | `layer4_decision/sizing.py:45 risk_based_size` | PortfolioEngine 才是唯一硬仓位事实 |
| 相关性"风险平价"组合建议（advisory） | IMPL | `layer4_decision/portfolio_advisor.py:48 PortfolioAdvisor`（相关阈值 0.7，最小权重 0.05） | ADR-0304：只建议 |
| 折扣 LinUCB 多臂老虎机（臂 = 交易流派） | PARTIAL | 2026-11-04 移除推荐（`recommend`）、运行时记录（`BanditRecorder`、`record_bandit_observation`）与 `sf alpha outcome settle`（OI-45）；保留 `bandit/policy.py DiscountedLinUCB` 作为 `outcome_replay` 回放历史账本的状态模型、`reward.py`、`scorecard.py`、`outcome_query.py`。`prior.py BanditPriorAdapter` 实为 AlphaScore softmax 与市场状态路由的 70/30 混合，仍在 alpha 决策路径上，去留待所有者决定 | 不推荐、不记录 |
| PPO 仓位策略（stable-baselines3） | REMOVED | 2026-11-04 删除 `layer7_evolution/rl/`、PM 的仓位乘数参数、CLI `offline-sizing-train` / `finrl-experiment` 与依赖组 `finrl`（HG-EVOLVE-1103 D5，OI-45：无正向证据，默认一直关闭） | ADR-0303：在线学习延后 |
| 离线仓位乘数（从 live_alpha 成交推导） | REMOVED | 2026-11-04 删除 `layer7_evolution/rl/`、PM 的仓位乘数参数、CLI `offline-sizing-train` / `finrl-experiment` 与依赖组 `finrl`（HG-EVOLVE-1103 D5，OI-45：无正向证据，默认一直关闭） | — |
| 情景模拟（MiroFish-lite，多角色情绪） | WIRED | `layer3_scenario/engine.py:32 ScenarioEngine` | "MiroFish" 只作命名来源，未见引用 |
| 记忆 / RAG（chromadb + embedding） | IMPL | `layer6_memory/*`；依赖组 `memory` | — |
| 研究 Copilot 技能（因子研究、证据审查） | IMPL | `application/copilot/skills/{factor-research,evidence-review}.md`；`application/copilot/*` | 技能文本提到 DSR |
| 反思 / 学习循环 | IMPL | `layer7_evolution/reflection.py`、`alpha/learning_loop.py`、`alpha_feedback_loop.py` | — |
| Alpha 生命周期（健康、衰减、晋级、剪枝） | IMPL | `alpha/lifecycle_governance/{health,decay,promotion}.py`、`alpha/pruning.py`（ADR-0307） | — |

---

## 8. 交易成本、执行与风控

| 方法 | 状态 | 证据 | 说明 |
|---|---|---|---|
| 规范往返成本（单腿 fee + slippage + impact，×2） | WIRED | `layer7_evolution/alpha/canonical_cost.py:9 TradingCost`、`:71 expected_round_trip_cost`、`:42 net_edge_bps` | — |
| 资金费成本（按持有期、带符号） | WIRED | `canonical_cost.py:52 funding_cost_bps` | — |
| 研究保守成本 17 bps（CONSERVATIVE_MODEL，非事实） | WIRED | `contracts/production_costs.py:11 PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0`；`application/directional_claim.py:58` | 与 EconomicSample（已实现）平面隔离 |
| 已实现成本对账（实际成交腿） | IMPL | `canonical_cost.py:97 LegExecution`、`:122 realized_round_trip_cost` | — |
| 滑点 TCA 汇总 | IMPL | `layer7_evolution/alpha/tca.py:12 tca_summary`（ADR-0306 只读） | — |
| 执行质量 / paper-live 差距 | IMPL | `alpha/execution_quality.py`、`alpha/paper_live_gap.py` | — |
| TWAP / VWAP | **REF** | `contracts/execution_model_registry.py:4`、`application/economic_lifecycle.py:186` | 只在执行模型登记中出现 |
| Almgren-Chriss / 平方根冲击 | **ABSENT** | — | — |
| 风险预算仓位、熔断、敞口、杠杆、kill switch | WIRED（Frozen Zone） | `layer5_execution/risk/{risk_budget_sizing,circuit_breaker,exposure,leverage_engine}.py`、`safety/kill.py` | 只读引用，零 diff |
| FakeExchange（按设定价格成交，默认无手续费/滑点/延迟） | WIRED（Frozen Zone） | `layer5_execution/exchange/fake.py:14`、`:170` | 受控模拟只是工程证据（`REFACTOR-2026-10.md` §9.5） |

---

## 9. 数据与时点一致性（PIT）

| 方法 | 状态 | 证据 |
|---|---|---|
| 已收盘 K 线判定（close_time ≤ observed_at，排除未收盘尾部） | WIRED | `application/closed_candle_acquisition.py:84 close_time_ms`、`:89 is_closed` |
| 数据集身份（字节 + 逻辑指纹）、Replay Manifest（只用本地 artifact） | WIRED | `contracts/dataset_identity.py`、`contracts/replay_manifest.py`（`11-research-data-and-replay.md`） |
| PIT 因子面板（factor(ts) 只用 ts 之前已收盘 bar；forward = (ts, ts+4h]） | WIRED | `layer2_factor/panel.py:1-12` |
| PIT regime 标签（窗口止于信号 bar） | WIRED | `application/directional_claim.py:573 pit_regime_labels`；ADR-0510 |
| 订单流特征只用 event_time ≤ bar open 的成交 | IMPL | `layer7_evolution/research/orderflow.py:182` |
| 资金费率 as-of 合并（8h → 1h 向后对齐） | IMPL | `layer7_evolution/research/validation.py:62 load_funding_aligned` |
| bookTicker 采集（WORM、心跳、UTC 漂移、缺口） | WIRED | `layer1_data/sources/bookticker/*` |
| 干净 UTC 日判定 | IMPL | `layer7_evolution/research/clean_day.py:109 evaluate_clean_day` |
| 历史回放不读 RAG 记忆（记忆无 as-of 字段） | WIRED | `application/pnl_backtest.py`、`application/full_replay_backtest.py`（`use_rag=False`）；`tests/test_replay_point_in_time_memory.py` |
| 未来替换不变性（前视检测）：训练特征、`causal_regime`、预注册信号、PIT 因子面板、实时引擎 forward 收益 | IMPL（测试） | `tests/test_truncation_invariance.py`（思路来自 Freqtrade `LookaheadAnalysis`） |
| 下一根 bar 开盘入场（避免同 bar 成交） | WIRED（研究评估器） | `layer7_evolution/research/evaluator.py`（docstring："entered at the next bar open"） |

---

## 10. 治理即方法论：研究门槛

| 门槛 | 值 | 证据 | 平面 |
|---|---|---|---|
| Claim：样本数 / ICIR / 命中率 / 稳定性 / CI 下界 / OOS 周期 / bootstrap R | 200 / 0.30 / 0.52 / 0.60 / >0 / ≥3 / 5000 | `layer7_evolution/alpha/claim_policy.py:15 ClaimPolicy` | Research / Claim |
| Claim 面板：10 symbols × 210 个 4h ts | — | `alpha/claim_evidence.py:38-39`（ADR-0513 D2） | Research / Claim |
| Certification（`cert-v2` 分层标准，2026-11-04 起）：n ≥ 50、DSR ≥ 0.95、年化 Sharpe > 1.5、容量、成本加倍后均值 > 0、样本来源单一；逐笔预期净优势 ≥ `PRODUCTION_EDGE_BUFFER_BPS`（5）。`cert-v1`（ci_low ≥ 22 bps、n ≥ 50、net > 0）只用于历史复算 | `application/certification_standard.py`；`PRODUCTION_MIN_EDGE_BPS = 22.0` | `alpha/production_contract.py:6`；`application/research_certification.py` | Certification |
| OOS 窗口 35 天 | — | `alpha/oos_split.py:28` | Research |

这些是受保护阈值（22/50/200/35/3），改动需要 Human Gate 并记入 `docs/governance/CHANGE-LEDGER.md`。它们**不是**执行层的前提条件（`41-research-to-production-boundary.md`）。

---

## 11. 理论、流派、著作、人物、参考项目对应关系

### 11.1 人物与著作

| 对象 | 关系 | 状态 | 证据 |
|---|---|---|---|
| Bailey & López de Prado (2014)，"The Deflated Sharpe Ratio" | 直接实现 | IMPL | `layer7_evolution/research/deflated_sharpe.py:1,87,94` |
| López de Prado，purging / embargo（*Advances in Financial Machine Learning*） | 方法一致，代码与文档未署名 | 概念关联（推断） | `layer2_forecast/training/purged_cv.py`；全仓无 "AFML"/书名 |
| Jesse Livermore（利弗莫尔） | 规则化为突破 Agent | WIRED | `layer4_decision/agents/schools.py:8` |
| 海龟交易法则（Richard Dennis / William Eckhardt） | 规则化为 20 日通道 + 2×ATR | PARTIAL | `schools.py:42`（代码只写"海龟"，未署名人物） |
| Holm (1979) step-down | 直接实现 | WIRED | `application/multiplicity_governance.py:129` |
| Grinold & Kahn（主动组合管理/基本定律） | **无** | ABSENT | `workflow/loader.py:38` 的 "Kahn layering" 是 Kahn 拓扑排序算法，属假阳性 |
| Fama-French、Markowitz、Kelly、Black-Litterman、HRP、Kyle、Almgren-Chriss、Avellaneda-Stoikov、Thorp、Taleb | **无** | ABSENT | 扫描 0 命中 |
| Moskowitz、Kahneman | **无** | ABSENT | 仅出现在外部文档语料 `docs/research/rcs-15a/docs_corpus.json`，与本项目方法无关 |

### 11.2 参考开源项目（在仓库中的出现方式）

| 项目 | 关系 | 状态 | 证据 |
|---|---|---|---|
| Freqtrade | 可选依赖 + 信号导出 / worker 对照 | IMPL | `pyproject.toml [freqtrade]`；`application/freqtrade_export.py`（"comparison only"）、`freqtrade_worker.py`；`freqtrade/user_data/` |
| Hyper-Alpha-Arena | 数据源清单对齐（免费 RSS、行情→大资金五类信息链） | REF | `core/config/settings.py:911`；`docs/system-knowledge/11-research-data-and-replay.md` |
| FinRL | 依赖组与 CLI 开关 | REMOVED | 2026-11-04 删除 `layer7_evolution/rl/`、PM 的仓位乘数参数、CLI `offline-sizing-train` / `finrl-experiment` 与依赖组 `finrl`（HG-EVOLVE-1103 D5，OI-45：无正向证据，默认一直关闭）；冻结区与 pilot / experiment0 配置中残留的键被忽略 |
| NautilusTrader、TradingAgents | 只允许借鉴原则 | REF | `docs/adr/0001-product-identity.md`、`docs/adr/0011-benchmark-policy.md` |
| "finance-agent" 风格 | 命名来源 | REF | `application/backtest_service.py:22`、`layer3_research/plugins/crypto_sentiment.py:63` |
| Qlib、vectorbt、QuantStats、MLflow、Optuna、LEAN、Dexter | **无** | ABSENT | `src/` 中 "lean" 命中均为英文单词 |

### 11.3 依赖组 → 方法

| 依赖组（`pyproject.toml`） | 支撑的方法 |
|---|---|
| `prediction`：scikit-learn、joblib、lightgbm | §5 方向分类、isotonic 校准、调参 |
| `factor-mining`：gplearn | §4.2 GP 因子挖掘 |
| `forecast` / `timesfm` / `chronos` / `timegpt` | §5 时间序列基础模型 |
| `finrl`（2026-11-04 已删除）：gymnasium、stable-baselines3、torch | §7 PPO 仓位（REMOVED） |
| `memory`：chromadb、sentence-transformers | §7 RAG 记忆 |
| `research-data`：cryptohftdata==0.7.0 | 盘口 BBO 研究数据（`research_data/cryptohftdata.py`） |
| `dev`：pyarrow、zstandard | BBO canonical 管线 |
| 核心：pandas、numpy | 全部数值计算（多数统计函数为纯 Python 实现） |

---

## 12. 本次核查发现的缺陷与处理

| 编号 | 缺陷 | 证据 | 处理 |
|---|---|---|---|
| FIX-1 | DSR 的 z 值多乘了一次 √(n−1)：σ(SR) 已含 1/(n−1)，结果严重高估（SR=0.1、n=253 时报 1.0，正确约 0.94） | `deflated_sharpe.py _deflate`；对照 vectorbt `returns/metrics.py::deflated_sharpe_ratio`、LEAN `Statistics.ProbabilisticSharpeRatio` | 已修；旧测试本身也写错了公式，一并更正 |
| FIX-2 | IC 衰减把最旧的窗口当成"近期"（序列是新→旧，切片按旧→新理解），衰减符号相反，排行榜 halt 判定也随之颠倒 | `layer2_factor/research.py compute_ic_decay` | 已修 |
| FIX-3 | 组合回测、分位序列、IC 热力图用 `ORDER BY ts ASC LIMIT N`，取到的是**最早**的 N 个 ts | `portfolio_backtest.py`、`research.py build_quintile_series / build_ic_heatmap` | 已修：新增 `FactorPanelStore.list_recent_timestamps` |
| FIX-4 | 组合回测：面板间隔小于持有期时逐 ts 复利重叠收益；Sharpe 用 √252 | `portfolio_backtest.py` | 已修：不重叠调仓、按 365×24h 年化、输出 `periods_per_year` |
| FIX-5 | PnL 回放 Sharpe = 总体标准差 × √交易笔数，随样本量增长；step < horizon 时重叠复利 | `application/pnl_backtest.py _sharpe` | 已修：每决策步收益（空仓 0）、样本标准差、年化；step < horizon fail-closed |
| FIX-7 | 预测层方向模型 walk-forward 训练用到测试时刻尚未实现的标签（单周期 purge 默认 0；联合多周期完全不 purge） | `layer2_forecast/training/trainer.py`、`multi_horizon_trainer.py`；仓库自身约定见 `alpha/research_evaluation.py:67-70` | 已修：purge = max(purge_gap, horizon)；联合训练按行过滤 `bar_index + horizon ≤ 测试 bar`；测试 `tests/test_training_label_leakage.py`。现有模型 artifact 未重训 |
| FIX-6 | `--full` 历史回放调用研究层时默认启用 RAG，而 `layer6_memory/rag.py retrieve_context` 没有 as-of 过滤，回放时刻之后写入的记忆会进入历史决策 | `layer3_research/engine.py:43 use_rag=True`；`application/pnl_backtest.py`、`full_replay_backtest.py` | 已修：回放路径传 `use_rag=False`（参照 TradingAgents `dataflows/date_window.py` 的时点规则） |
| FIX-8（P0-A） | 实时因子引擎把截至 ts 的已实现收益写入 `forward_returns(ts)`（同期相关） | `layer2_factor/engine.py`、`registry.py` | 已修（所有者授权）：`realized_forward_returns` 写到起点桶；测试 `tests/test_factor_engine.py`、`tests/test_truncation_invariance.py`；ADR-0513 已追加修订 |
| FIX-9 | 同一模型重训后旧 run manifest 仍在磁盘，准入按文件名（内容哈希）倒序取第一个匹配的 manifest，可能选到旧的而拒绝新 artifact（BTC/ETH h24 实际触发） | `layer2_forecast/training/manifest.py`、`models/ml_direction.py`、`registry_report.py` | 已修：`select_manifest_for_artifact` 选列出该 artifact 指纹的 manifest；准入门其余检查不变；测试 `tests/test_ml_direction_admission.py` |

---

## 13. 未确认、缺失与潜在遗漏

1. **Sharpe/回撤定义未统一**：至少 5 份 Sharpe、5 份最大回撤实现；本次只修了两处明显错误，`alpha/{scorecard,governance,analyzers,evaluation}.py` 的口径未逐一核对（UNKNOWN）。
2. **`layer2_factor` 的 `window_days` 实为 ts 个数**：1h 面板下 `window_days=30` 是 30 小时。命名与语义不符，未改（改动影响 API/CLI 语义）。
3. **调参已是嵌套的**：`DirectionTrainer._fit` 只在训练行内部切 80/20 选参，OOS 点不参与，网格固定 3 组且写在代码里，因此 OOS 准确率不含调参选择偏差。试验次数没有写进 artifact metadata（只有 `best_params`），属于可追溯性小缺口，不影响结论。
4. **school 型 Agent 未接线**：`TurtleAgent`、`MeanReversionAgent` 只有定义和测试，bandit 臂却引用其 id；bandit 推荐已于 2026-11-04 移除（OI-45），臂 id 只用于历史账本。
5. **关键词扫描的盲区**：方法若只以数学形式出现、没有可识别名称，可能漏检；纯前端启发式（`frontend/src/context/SigForgeContext.tsx computeConsensus`）只粗读过。
6. **`docs/research/`、`docs/audits/` 中的历史实验结论**（H01–H07、H03、Phase 10C 等）只按"方法是否存在"引用，未复核其数值。
7. **`alpha validate` 默认读 `data/factor_panel.db`**（实时库，见 CHANGE-LEDGER CHG-2026-09-032）：P0-A 修复后实时库的 forward 语义已正确，但该库目前只有 1 个时点，远不足以产生 IC 点；Claim Plane 的 4h 间隔门槛（D4）对每小时写入的实时库应会判 INSUFFICIENT，仍属推断、未实跑（UNKNOWN）。
8. **`scripts/research/rg05_v2_execute.py` 无法解析**（第 162 行关键字参数里用了未加括号的海象表达式）。这是已知的历史遗留：`docs/research/rg-05/2026-09-18-rg05-v2-sequential-research-results.md` 说明该脚本因抽样规则不一致未被采用，结果来自 `rg05_v2_research.py`。脚本属于研究证据的生产方，本次没有改动。

---

## 14. 配置参数索引（`config/sigforge.yaml`）

只列与量化方法直接相关的键。未在 yaml 中出现的取 `core/config/settings.py` 默认值。

| 配置键 | 当前值 | 对应方法 | 备注 |
|---|---|---|---|
| `forecast.models` | heuristic, structural, ml-direction, kronos-small | §5 预测模型 | 注释："16GB CPU / no CUDA" 方案 |
| `forecast.prediction.backend` / `feature_set` / `calibrate` / `tune` | lightgbm / extended / true / false | §5 LightGBM + isotonic | `tune=false`：默认不跑网格调参 |
| `forecast.prediction.min_train_samples` | 60 | §2.4 walk-forward | — |
| `forecast.prediction.purge_gap` / `embargo_pct` | 未设置 → 0 / 0.0（`settings.py:103-104`） | §2.4 purging | 本次修正后训练器至少按 horizon purge（FIX-7） |
| `forecast.prediction.admission_stage` | research | 预测层准入 | 所有者 2026-10-21 决定 |
| `forecast.prediction.retrain.accuracy_threshold` / `brier_threshold` | 0.52 / 0.26（`retrain.enabled=false`） | §2.5 质量监控 | — |
| `forecast.multi_horizon.horizons` | [6, 12, 24] | §5 联合训练 | — |
| `forecast.regime_v2_enabled`、`regime_k1/k2/k3` | true、0.12/200/350 | §5 Regime V2 概率管线 | ADR-0302/0308，shadow 模式 |
| `forecast.bandit_enabled` / `bandit_runtime`（2026-11-04 已删除，残留键被忽略） | — | §7 bandit | OI-45 |
| `scenario.max_agents` / `simulation_rounds` / `run_only_when_news` | 12 / 2 / true | §7 情景模拟 | — |
| `evolution.schools_enabled` | false | §6 流派 Agent | Livermore 默认不参与 |
| `evolution.debate_llm_enabled` | true | §7 LLM 辩论 | — |
| `evolution.offline_sizing_enabled` / `finrl_min_forecasts`（2026-11-04 已删除，残留键被忽略） | — | §7 RL | — |
| `alpha.min_edge_bps` / `min_live_samples` / `decay_window_days` / `decay_halt_threshold` / `decay_metric` / `benchmark` | 8 / 50 / 30 / −0.05 / ic / btc_buy_hold | alpha 生命周期与衰减 | 与 Certification 的 22 bps 是不同平面（§10），不可互相替代 |
| `alpha.ops_gate.gap_p50_max_bps` | 15 | paper-live 差距门 | — |
| `data_gate.floors` / `degrade` | paper 55/40、testnet 70/50、live 85/60；降级乘数 0.5–0.75 | 数据质量门 | — |
| `layer_health.min_data_quality_score` | 70 | 数据质量 | — |
| `universe.filters` | 24h 成交额 ≥ 5,000,000 USDT、上市 ≥ 7 天、最多 250 个 | §6 候选池 / 生存者偏差相关 | 静态白名单另见 `data/universe/*.json`（Claim 用） |
| `factor_lab.default_timeframe` / `forward_horizons` | 1h / [4h, 1d] | §4 因子实验室 | 与 P0-A 相关：实时引擎每小时写入 |
| `factor_lab.graph.lookback_bars` / `lead_lag_max` | 24 / 3 | §4 图因子 | — |
| `factor_lab.volume_ping.*` | 60 根 1m、阈值 0.3% / 10 BTC | §4 `volume_ping_1h` | — |
| `analysis.default_profile` | universe_momentum | 因子权重 profile | — |
| ~~`research_trust.walk_forward_spine_v0`~~ | 已删除（2026-11-04） | §2.4 | 对应模块已在 2026-10 重构中删除，开关只让 live-gate 报 pass |

其他配置目录：`config/pilot/`、`config/research/experiment0/`、`config/small_live/`（Frozen Zone）、`config/soak_demo/`（Frozen Zone）各有一份 `sigforge.yaml` 与 `sigforge_event_shock.yaml`（事件冲击半衰期等）。

---

## 15. 测试证据索引

| 方法 | 测试文件（`tests/`） |
|---|---|
| DSR | `test_deflated_sharpe.py`（含与 vectorbt / LEAN 公式的对照） |
| Claim 统计、块 bootstrap、方向归一化、证伪 | `test_claim_stats.py`、`test_claim_verdict.py`、`test_canonical_normalization.py`、`test_claim_guards.py`、`test_mom1_falsifiability_contract.py` |
| H03 移动块 bootstrap、统计合同 | `test_h03_statistical_inference.py`、`test_statistical_contract.py`、`test_h03_real_measurement_locked_inference.py` |
| Holm / 多重检验 | `test_holm.py`、`test_criterion_wiring_policy.py`、`test_h_xsec_multiplicity.py` |
| 探索记账 | `test_discovery_observation_governance.py` |
| OOS 窗口 | `test_oos_split.py`、`test_validation_oos_guard.py` |
| Purged walk-forward / embargo / 标签前视 | `test_embargo_semantics.py`、`test_purged_walkforward_and_neutralize.py`、`test_training_label_leakage.py` |
| 未来替换不变性（前视检测） | `test_truncation_invariance.py` |
| 概率校准 | `test_prediction_training.py`、`test_prediction_training_features.py`、`test_alpha_evidence_pipeline.py` |
| 方向性事件统计 / 定向 claim | `test_event_qualification_statistics.py`、`test_directional_return_claim.py` |
| 因子研究、组合回测、IC 画像 | `test_factor_research.py`、`test_portfolio_backtest.py`、`test_ic_profile_non_authoritative.py`、`test_factor_registry.py` |
| PIT 因子面板 | `test_factor_forward_panel.py` |
| GP 挖掘 / 中性化 | `test_factor_mining.py`；`test_purged_walkforward_and_neutralize.py` |
| Regime | `test_hd07_regime_integration.py`、`test_pit_momentum_regime.py` |
| 事件冲击 | `test_event_shock_*.py` |
| 决策融合 / 仓位 | `test_fusion_direction.py`、`test_fusion_candidate_to_provenance.py`、`test_risk_based_sizing.py`、`test_risk_budget_sizing.py` |
| 流派 Agent | `test_decision_analysts.py` |
| Bandit | `test_bandit_*.py`、`test_bandit_retirement.py`（历史记录夹具 `tests/bandit_history.py`） |
| 成本 / TCA | `test_canonical_cost_model.py`、`test_cost_semantics.py`、`test_tca_record.py`、`test_alpha_capability_closures.py` |
| 研究评估器与 Phase 10 研究波 | `test_research_evaluator.py`、`test_research_validation.py`、`test_regime_mean_reversion.py`–`test_regime_threshold_calibration.py` |
| 订单流 / 已收盘 K 线 | `test_orderflow_capability.py`、`test_h03_closed_candle_acquisition.py` |
| PnL 回放指标 / 回放时点 | `test_pnl_backtest_metrics.py`、`test_replay_point_in_time_memory.py`、`test_prediction_market_pnl_retrain.py` |
| Monte Carlo 风险证据 | `test_alpha_capability_closures.py`（经 `build_risk_evidence` 间接覆盖 `run_monte_carlo`） |

---

## 16. 脚本、ADR、前端与文档索引

**研究脚本（`scripts/`，离线、预注册）**：`scripts/research/experiment1_1h_alpha.py`（Experiment 1，1H 核心 alpha）、`experiment1b_multisymbol.py`（多标的复制）、`basis_carry_alpha.py` + `basis_dataset.py`（基差/carry）、`rg05_*`（RG-05 固定网格与 v2 顺序方向网格，含 prereg / lock / ledger）、`rg06_execute.py`（42 格固定网格）；`scripts/h_xsec_4h_{discovery,robustness,replication,multiplicity,certification_decision}.py`（截面 4h 假设全流程）；`scripts/orderflow_capability_run.py`、`orderflow_dataset_finalize.py`；`scripts/bench_measure_ic_series.py`（IC 序列性能门）。

**方法论相关 ADR（`docs/adr/`）**：0303 在线学习延后；0304 组合优化只给软建议；0305 不做 delta 中性双腿套利；0306 执行 alpha 只读观测；0307 持续 alpha 淘汰；0401 通用假设验证；0503 自动化实验；0506 信号 IC 序列化与 window_returns 语义；0509 regime 切片验证；0510 PIT regime 标签管线；0513 真实因子面板测量验收；0514 Alpha 有效性定义与可审计 Claim Gate；0001 / 0011 参考项目只借鉴原则。

**前端（`frontend/src/`）**：`context/SigForgeContext.tsx` 把后端席位分数映射为 STRONG/LEAN 多空（阈值 ±0.45 / ±0.15）、席位说明（趋势、资金费率 carry、订单流、风险哨兵），`computeConsensus` 只在没有后端分析时做本地展示；前端不做任何量化计算的权威来源（bridge 字段缺失时显示 "--"）。

**知识与研究文档**：`docs/system-knowledge/10–15`（研究主线）、`ECONOMIC-EVALUATION-BOUNDARY.md`、`EVALUATION-EVOLUTION-PLANE.md`；`docs/research/`（预注册、lock、结果，承重数据，只读）；`docs/A2_Alpha_Research_Infrastructure.md`；`application/copilot/skills/{factor-research,evidence-review}.md`（Copilot 的研究方法提示）。
