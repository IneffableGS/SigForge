# SigForge 命名规范

> 状态：生效 | 日期：2026-10-27
> 定位：系统级命名的单一事实来源，覆盖模块、层级、API、CLI、配置、数据库、UI、测试与文档。
> 领域术语的**含义**仍以 `docs/architecture/ubiquitous-language.md`、`docs/glossary.md` 与 ADR-0010 为准；本文规定这些概念**叫什么、怎么写**。

## 1. 原则

1. **名称表达职责，不表达来历。** 名称回答"它做什么"，而不是"它是哪一期、哪一波、哪个任务做出来的"。
2. **一个概念一个名字。** 同一概念在后端、前端、CLI、文档中用同一名称（中文显示名与英文标识一一对应）；不同概念不得共用相近名称。
3. **稳定优先。** 已持久化或对外承诺的标识（数据库字段、证据记录、拒绝码、对外响应字段）不为美观改名；需要改名时先提供兼容层（见 §6）。
4. **默认语言为简体中文。** UI 显示文本、文档正文用简体中文；代码标识符、路由、配置键、命令名用英文。业内通用缩写与专有名词保留英文（Alpha、OMS、IC、Sharpe、Walk-forward、Regime、Kill Switch、HITL）。

## 2. 标识分类

所有带编号或前缀的标识先归入下列四类，再决定处理方式。

| 类别 | 例子 | 规则 |
|---|---|---|
| **A. 过程标签**（无业务语义） | `Phase 10`、`EP1 Phase 11 I2`、`Wave K P5`、`Stage 4 (P4)`、`P0-A`、`B1-I8`、`Task C1`、`Sprint 22`、`M14-B1`、`D020 split`、`Phase 3 Enterprise` | **禁止**出现在任何名称中（模块、类、函数、路由、CLI、配置键、UI 标签、文档标题）。注释中也应删除。 |
| **B. 追溯 ID**（指向治理文档） | `ADR-0514`、`HG-D7-…-001`、`DEC-CERTAUTH-2026-09-16`、`CHG-2026-10-037`、`OI-38`、合同条款 `C-L1-05` / `C-M5-7`、ADR 条目 `AD-5` / `BD-1`、真值不变量 `T1/T2/T3/T6`（ADR-0515）、假设 ID `H01` / `H03` / `HYP-FACTOR-RET4H` | **只能作为引用**，放在名称之后的括注或"决策依据"里，例如 `ClaimPolicy v1 (ADR-0514)`；不得作为名称主体，例如 ~~`ADR-0514 Alpha Validation & Evidence`~~。 |
| **C. 稳定技术码**（已持久化或对外） | 拒绝码 `C06_REVERSE_PROVENANCE_FAILED`、`C08_HITL_REQUIRED`；授权 ID 前缀 `AUTH-D7-…`；master 契约响应字段 `c07_passed` / `c08_passed` / `d8_status` / `gates_evaluated.d7`；`EXPERIMENT0_REAL_EXECUTION_ENABLED`；P5 连续性链状态 `P5_FAIL_CLOSED`；晋级阶梯 `R4`–`R7` | **保留原值**，语义名称见 §3.3 映射表；新增代码引用时在注释中写语义名称。 |
| **D. 版本号** | `decision_artifact_v1`、`EvidenceIdentityV1`、`binance_spot_v2`、`regime_engine_v3`、`ClaimPolicy v1` | 允许，仅用于表示**合同 / schema / 数据版本**。不得用版本号区分仍然并存、职责相同的两套实现（这种情况属于命名冲突，见 §8）。 |

## 3. 规范术语表

### 3.1 架构层

包名 `layerN_*` 是技术标识。它被 Frozen Zone（`layer5_execution`）、governance `architecture_boundary`、45 份 ADR 和大量测试引用（见 `docs/refactor/REFACTOR-2026-10.md` §3），**保留不改**。显示与文档一律用中文层名，不写 `L0`–`L7`。

| 中文名 | 英文名 | 包 | 废弃写法 |
|---|---|---|---|
| 标的池层 | Universe | `layer0_universe` | L0、L0 Universe |
| 数据层 | Data | `layer1_data`（入口 `MarketDataHub`，中文"市场数据中心"） | L1、L1 DataHub、DataHub |
| 预测层 | Forecast | `layer2_forecast` | L2、L2 Predictor、L2 Forecast |
| 因子层 | Factor | `layer2_factor`（Factor Lab） | L2.5、L2.5 Factor Lab |
| 图谱层 | Graph | `layer2_graph` | — |
| 研究层 | Research | `layer3_research` | L3、L3 Hypothesis |
| 情景层 | Scenario | `layer3_scenario` | L3.5 |
| 决策层 | Decision | `layer4_decision`（决策委员会 Decision Council） | L4、L4 Council、L4 Quorum、L4.2 |
| 执行层 🔒 | Execution | `layer5_execution`（OMS） | L5、L5 OMS |
| 记忆层 | Memory | `layer6_memory` | L6 |
| 进化层 | Evolution | `layer7_evolution` | L7、L7 Evolution |

**`Ln` 的四种含义**（同一记号指不同概念，是本规范要消除的主要歧义）：

| 语境 | `L0` | `L1` | `L2` | 写法 |
|---|---|---|---|---|
| 架构层 | 标的池层 | 数据层 | 预测层 | 用上表中文层名或包名 |
| 研究主线（C-L1 合同、ResearchUnit） | dataset path / closure envelope 规则 | 研究数据层（数据身份、时钟、回放、准入） | 研究单元层（ResearchUnit / Run 绑定） | "数据层" / "研究单元层"；合同条款 ID `C-L1-xx`、`L2-I21` 原样保留 |
| 订单簿 | — | level-1 / BBO（`book_ticker`） | L2 orderbook（深度） | 必须带 `book` / `BBO` / `orderbook` |
| AI 输出级别（`OutputLevelGate`） | L0–L3 输出级别 | | | 仅在该模块语境内使用 |

### 3.2 分析管线（数据 → 决策）

`AnalyzeService` 驱动的一次分析，统称**分析管线**（Analysis pipeline），不写 `L1→L4 pipeline`。

| 阶段 | 中文名 | 废弃写法 |
|---|---|---|
| 1 | 市场数据 | L1 DataHub |
| 2 | 预测 | L2 Predictor / L2 Forecast |
| 3 | 假设评估 | L3 Hypothesis |
| 4 | 决策委员会 | L4 Council |

### 3.3 生产授权链

代码类名本来就是语义名称，编号只是历史工作项代号。显示和文档用中文名，代码用类名。下表右列的代号只用于检索历史文档。

| 中文名 | 代码标识 | 历史代号 |
|---|---|---|
| 生产执行授权（人工签发） | `ProductionExecutionAuthorization`（`contracts/production_execution_authorization.py`） | D7 |
| 生产执行资格（8 项条件合取，默认拒绝） | `production_execution_eligibility`（`application/production_execution_eligibility.py`） | D8 |
| 决策→意图适配器 | `StrategyDecisionToTradeIntentAdapter` | C06 |
| 标准交易意图闸门 | `ProductionCanonicalTradeIntentGate` | C07 |
| 生产执行权限 | `ProductionExecutionAuthority` | C08 |
| 执行通道分类 | `execution_seam_classification.classify_execution_seam` | C08 classification |

### 3.4 研究、生命周期与工作台

| 中文名 | 英文名 / 代码 | 废弃写法 |
|---|---|---|
| 截面多尺度自适应概率交易与极值风险研究 | `CS-MAPT-EVT`，独立的截面动量 `CS-MAPT-CS` 与日内择时 `CS-MAPT-INTRA`，仅研究。多因子动量 `CS-MFMT` 和修正的 Gianluca 属于对照 | 把研究范围、预测或排序当作资格或授权 |
| 主动研究范围 | `research_scope`，仅决定默认研发选择，保留大背离反转 `divergence_reversal/2.0`。历史、对照和直接访问互不替代 | 用一个 enabled 改动调度、运行及权限 |
| 证据与认证（2026-11-11 前称“Alpha 验证与证据”） | `ResearchEvidenceView`（`#/research/evidence`：认证出口上的数据集、研究运行、证据、声明闸门、证据链、认证标准与决定）、`/api/research/{datasets,runs,evidence,certification,evidence-chain}` | ADR-0514 Alpha Validation & Evidence、“Alpha 验证与证据” |
| Alpha 有效性声明闸门（Claim Gate） | `ClaimPolicy` / `ClaimVerdict`（ADR-0514） | ADR-0514 Claim Gate、ADR-0514 Gate |
| 假设生命周期（2026-11-10 前称“策略生命周期”） | `StrategyLifecycleView`、`/api/lifecycle/*` | Strategy Lifecycle Registry (L7)、P3 Continuous Lifecycle、“策略生命周期” |
| 研究可信度 | `contracts/researchCredibility.ts`、`/api/research/{pre-registered,evidence-chain,deflated-sharpe,walk-forward}` | P1 Research Credibility |
| 经济账本 | （2026-11-11 随受控模拟页移除：`contracts/economicLedger.ts`、`/api/simulation/{ledger-state,wal-records}`；CHG-2026-11-070） | P2 Economic Ledger |
| AI 与算力基础设施 | `ComputeInfraView`、`contracts/computeInfra.ts`、`/api/infra/*` | P4 / Stage 4 Compute Infra |
| 基线封存 | `contracts/baseline.ts`、`/api/baseline/*` | P0 Baseline Seal |
| 真实市场因子面板 | 4h 因子面板（ADR-0513） | Phase 10 panel |
| 实盘上线闸门 | `application/live_gate.py`（`run_live_gate` / `LiveGateReport`），CLI `sf admin live-gate` | Phase 6 Gate |
| 市场数据总览 | `DataLayersView`、`/api/data-layers` | Data Layers (L1–L5) |
| DEMO 决策链端到端演练 | `application/demo_e2e.py`，profile `demo_e2e` | P0-F Phase 1 demo、`p0_demo` |
| 因子探索筛选（探索卡，非证据） | `layer7_evolution/research/factor_screen.py`（`screen_factor` / `record_screen`），`scripts/research/factor_screen_batch.py`（HG-EVOLVE-1103 D2） | — |
| 前瞻单元单次评估记录 | `application/single_evaluation.py`，`scripts/research/run_single_evaluations.py`，计划任务 `SigForge-Single-Evaluations`，产物 `data/research/single_evaluations/`（07 DP-1） | — |
| 研究用按时点成员资格（非 universe 合同） | `layer0_universe/pit_membership.py`（`monthly_membership`），产物 `data/research/pit_universe/`（HG-EVOLVE-1103 D4） | — |
| 按时点日线价格因子（研究） | `layer2_factor/pit_price_panel.py`（`ret_1d` / `ret_7d` / `ret_28d` / `vol_28d`，07 DP-5） | — |
| 探索批次规格 | `config/research/discovery/<日期>-batch-<id>.json`，`factor_screen.load_screen_spec`，运行器 `scripts/research/factor_screen_run.py`（07 DP-7） | — |
| Data Vision 衍生品探索因子 | `layer2_factor/vision_derivative_factors.py`，因子 id 前缀 `vis_`（与冻结的 H-NEWINFO 面板定义不同） | — |
| 风险平衡多空腿 | `measure.risk_balanced_leg_weights`；筛选选项 `weighting="inverse_vol"`（`factor_screen.WEIGHTING_INVERSE_VOL`） | — |
| 低波动前瞻功效核算 | `scripts/research/low_volatility_power.py`（设计辅助，不是证据） | — |
| 加密 20 指数（核心 10 / 观察带 / 采集集合） | `layer0_universe/crypto_index.py`（`IndexRule` / `index_month` / `load_index_contract` / `month_view` / `current_symbols` / `collection_symbols`），合同 `data/universe/binance_index20_v1.json`（`CONTRACT_NAME = "binance_index20_v1"`），生成器 `scripts/research/build_crypto_index.py`（CHG-2026-11-013） | 手写币种清单（`universe_tiers.yaml` 名单、页头 / 雷达数组） |
| 指数研究面板 | `layer2_factor/index_panels.py`（`build_daily_panel` / `build_weekly_panel`），产物 `data/research/crypto_index/factor_panel_index20_{1d,1w}.db` | — |
| 量化核心论文库（文献登记） | `docs/research/literature/registry.jsonl`，`layer7_evolution/research/literature_registry.py`，`/api/research/literature*`，前端 `LiteratureLibraryView`（`#/research/literature`）；字段 `metadata_verified` / `claims_verified`（CHG-2026-11-014） | "论文 RAG"、"知识库问答"（未建，也不是这个东西） |
| 分层认证标准 | `application/certification_standard.py`（`evaluate_layered_economics` / `LayeredEconomics`，规则版本 `cert-v2`）；判定键 `n_ge_50` / `dsr_ge_0_95` / `sharpe_annualized_gt_1_5` / `capacity_within_validated_notional` / `net_mean_gt_0_at_2x_cost` / `cost_source_single`（CHG-2026-11-012） | "22 bps 认证"（`cert-v1`，只用于历史复算） |
| 确认性检验登记 | `docs/registries/confirmatory_tests.json`，`layer7_evolution/research/confirmatory_registry.py`（`confirmatory_test_count`） | — |
| 逐笔优势缓冲 | `production_contract.PRODUCTION_EDGE_BUFFER_BPS`（= 22 − 17）；策略引擎拒绝码 `EDGE_BELOW_COST_BUFFER`；就绪事实 `edge_buffer_verified`、晋级证据 `edge_buffer` | `ci_lower_ge_22bps(_verified)` |
| 分阶段评估 | `layer7_evolution/research/sequential_evaluation.py`，`obrien_fleming_boundaries` / `evaluate_sequential`；结论 `EVIDENCE MISSING` / `CONTINUE` / `PASS` / `FAIL`（2026-11-04 单元修订） | "单次评估"（单次评估只看一次，二者不得混用） |
| 按实际换手计成本 | `measure.leg_turnover` / `measure.factor_long_short_periods`；每期成本 `2 × PRODUCTION_CONSERVATIVE_TCA_BPS × 换手` | "全换手成本"（`factor_long_short_returns` 的口径，冻结单元使用） |
| 单元修订评估 | `layer7_evolution/research/amended_units.py`（`AMENDMENT_ID = "UNIT-AMENDMENT-2026-11-04"`），`scripts/research/amended_units_evaluate.py`；撤回状态 `WITHDRAWN`（`single_evaluation.STATE_WITHDRAWN`） | — |
| 周期无关研究门槛 | `layer7_evolution/research/period_invariant_gate.py`，`evaluate_period_invariant_gate`；条件键 `n_ge_50` / `net_ci_low_gt_0` / `net_mean_gt_0_at_2x_cost` / `holm` / `sharpe_annualized_gt_1_5`（HG-GATE-1103；只用于该决定之后新预注册的单元） | "Research Gate"（这是旧预注册里"每期 CI 下限 ≥ 22 bps"的名称，两者不得混用） |
| 两段式评估（历史留出 + 前瞻确认） | `layer7_evolution/research/two_stage_evaluation.py`（`evaluate_holdout_stage` / `evaluate_forward_stage` / `combined_z`）；第 1 段结论 `ADVANCE` / `FAIL` / `EVIDENCE MISSING`，第 2 段结论 `CONTINUE` / `PASS` / `FAIL` / `EVIDENCE MISSING`；第 2 段条件键 `n_ge_50` / `combined_z_ge_critical` / `forward_z_gt_0` / `forward_sharpe_ge_half_holdout` / `forward_net_mean_gt_0_at_2x_cost`（CHG-2026-11-015） | 把第 1 段的 `ADVANCE` 称为 PASS 或"研究门槛通过" |
| 数据使用登记 | `docs/registries/data_usage.json`，`layer7_evolution/research/data_usage.py`（`load_data_usage` / `holdout_conflicts`）；数据族 `price` / `funding` / `derivative_metrics` / `orderflow` / `liquidations` / `hyperliquid_positioning` / `announcements`（交易所上新与合约上线公告，CHG-2026-11-035）；判断历史区间"未被使用"的唯一依据 | "干净数据"（口头判断，不以登记为准） |
| 留出单元（第一批） | `layer7_evolution/research/holdout_units.py`（`HOLDOUT_UNITS`，检验族 `FAMILY_ID = "HOLDOUT-B1"`，单元 `HO-FUNDING-7D` 七日资金费率逆向、周度调仓），数据 `scripts/research/holdout_backfill.py`，执行器 `scripts/research/holdout_stage_run.py`，结果 `data/research/two_stage/HOLDOUT-B1/holdout.json` | — |
| 留出单元（第二批） | `layer7_evolution/research/holdout_taker_4h.py`（检验族 `FAMILY_ID = "HOLDOUT-B2"`，单元 `HO-TAKER-4H`：冻结单元 H-TAKER-4H 在未用历史上的复刻，信号取永续 4h K 线主动买入量），数据 `scripts/research/holdout_b2_backfill.py`（`data/research/holdout_b2/bars_4h.db`），执行器 `scripts/research/holdout_b2_stage_run.py`；Data Vision 通用 K 线 `binance_vision.kline_file_url` / `parse_klines` | — |
| 每日日报（推送） | `notifications/daily_report.py`（`build_report` / `render_html` / `render_text` / `daily_report_event`），事件 `report.daily`（状态 `issued`），`scripts/ops/send_daily_report.py`，计划任务 `SigForge-Daily-Report`，产物 `data/notifications/reports/<日期>.html`（HG-NOTIFY-DIGEST-1104） | 逐条数据源状态邮件 |
| 研究门槛（Sharpe 下限 1.0） | `layer7_evolution/research/research_gate.py`（`evaluate_research_gate` / `evaluate_sequential_research_gate`，条件键 `sharpe_annualized_gt_1_0`，`GATE_ID = "HG-GATE-1104"`；只用于该决定之后新预注册的单元） | 把它与认证的 1.5 混为一谈 |
| 低波动周度多空单元 | `layer7_evolution/research/low_vol_unit.py`（`UNIT_ID = "H-LOWVOL-1W"`，`target_weights` 供模拟 / 实验交易取目标权重），评估 `scripts/research/low_vol_forward_evaluate.py` | — |
| 留出永续指数 | `data/research/holdout/index_history.json`（`contract = "holdout_perp_index20_v1"`：加密 20 规则用在 USDT-M 永续成交额上，含已下架 / 改名合约；只用于留出检验） | 当作生产的加密 20 合同 `binance_index20_v1` |
| 探索组合构造 | `factor_screen.long_short_periods` / `factor_screen.scored_timestamps`（探索筛选与留出单元共用：至少 5 个币、退化日不计、可隔 n 期调仓）；冻结单元继续用 `measure.factor_long_short_periods` | — |
| 成交事件流（只读） | `application/account_event_stream.py`（`AccountEventClient` / `AccountEventJournal` / `AccountEventStream` / `backfill` / `reconcile` / `venue_fills`），`scripts/ops/account_event_stream.py`（`run` / `backfill` / `check` / `fees`）；成交来源 `stream` / `rest_backfill`；产物 `data/account_events/<环境>/{account_events.db, status.json, commission_rates.json}`；计划任务 `SigForge-Account-Events-Demo`（主网为 `-Mainnet`）（HG-EXEC-INFRA-1105 1a） | 把它当作执行真相（接入执行真相是第 2 步，需另行授权） |
| 实盘成交 markout 诊断 | `application/fill_markout.py`（`measure_fill` / `summarize`；字段 `half_spread_bps` / `slippage_vs_touch_bps` / `cost_vs_mid_bps` / `fee_bps` / `markout_bps`；状态 `OK` / `NO_QUOTE` / `REFERENCE_VENUE_MISMATCH`），`scripts/ops/account_event_stream.py markouts`，产物 `data/account_events/<环境>/markouts.json`（HG-EXEC-INFRA-1105 1c；执行诊断，不是经济真相） | 用主网报价衡量模拟环境成交 |
| 告警记录页（只读） | 事件日志 `notifications/journal.py`（`NotificationJournal`，`<data_dir>/notifications/events.jsonl`：派发器评估过的每个事件，含被压下的），接口 `GET /api/notifications/history`（读取需要 API key），前端 `components/AlertsView.tsx`、`utils/alerts.ts`，路由 `#/governance/alerts`（CHG-2026-11-024） | 投递账本（`delivery_ledger.jsonl` 只记投递尝试） |
| 因子挖掘页（2026-11-11 前称“研究筛选页”） | 接口 `GET /api/research/screening`（指数成分、预注册单元进度、发现批次、确认性检验次数、认证候选数；CHG-2026-11-023 起另含研究池、每周自动发现状态、待预注册候选与已预注册的发现单元），前端 `components/FactorDiscoveryView.tsx`、`utils/screening.ts`，路由 `#/research/discovery`（原 `#/research/screening`；CHG-2026-11-024 / 068）；2026-11-11 起另读 `GET /api/research/exploration-ledger`（迭代轨迹），指数成员与研究池成员移到因子库页，预注册单元进度移到假设与验证页；唯一的写操作是所有者对待预注册候选的决定（见下） | 把初筛结果当作证据 |
| 孵化策略的规格与证据 | `config/research/incubation/*.json`（规格先写定、只运行一次）；S2 `layer7_evolution/research/trend_following.py` 与 `scripts/research/trend_following_evidence.py`；S3 / S3B `layer7_evolution/research/funding_carry.py` 与 `scripts/research/funding_carry_holdout.py`（两段式的第一段：未用过的历史上的保留样本，事先写定进入第 0 级的规则）；S4 `layer7_evolution/research/listing_events.py` 与 `scripts/research/listing_event_holdout.py`（公告事件研究，同样只运行一次）；S5 `layer7_evolution/research/ml_factor.py` 与 `scripts/research/ml_factor_evidence.py`（机器学习组合因子）；结果 `data/research/incubation/`（CHG-2026-11-029 / 030 / 034 / 035 / 036 / 037） | 看过结果再改规格；把保留样本重跑 |
| 多策略组合层 | `application/sleeves.py`（`SleeveSpec` / `combine` / `record_execution` / `provisional_pnl` / `stopped` / `apply_stops`）；范围文件 `sleeves`；实验交易器 `strategy_books` / `effective_scope` / `apply_sleeve_stops` / `record_sleeves`，状态 `<状态目录>/sleeves.json`（各策略的虚拟归因）；S2 交易簿 `application/trend_book.py`（CHG-2026-11-032） | 把虚拟归因当作真实盈亏；只有一个策略的环境走多策略路径 |
| 事件风险守卫 | `application/event_risk.py`（`guard` / `affected` / `record_exclusions` / `load_exclusions`）；公告判定 `layer1_data/sources/binance_announcements.exit_kind`（合约下架、现货下架、监控标签）与正文合约 `body_symbols`；实验交易器 `event_guard`（5 分钟监控只减仓平掉命中的持仓，告警 `event_exit`）与 `without_event_risk`（调仓剔除），排除名单 `<状态目录>/event_exclusions.json`（CHG-2026-11-031） | 用新闻判断方向；按标题模糊匹配合约（PUMPBTCUSDT ≠ PUMPUSDT） |
| 目标波动率配仓 | `layer2_factor/portfolio_risk.py`（`ex_ante_annual_vol`：28 天样本协方差与 RiskMetrics EWMA 取大；`vol_target_scale`：带校准的风险乘数）；实验交易器 `vol_targeted_notionals`（范围字段 `target_annual_vol` / `risk_multiplier`）；`trend_following.weekly_periods(target_annual_vol=…)`。每个策略按自己的实测选择固定缩放或动态缩放（CHG-2026-11-030） | 把未校准的事前估计当作真实风险；对所有策略套用同一种缩放 |
| 公告事件研究 | `layer7_evolution/research/listing_events.py`（`listed_ticker` 现货上新 / `launched_symbol` 单合约上线 / `build_events` 每个永续只取最早一次公告 / `market_index` 研究池等权指数 / `event_return` 相对市场的空头收益 / `held_funding` 持仓期资金费 / `event_records` / `summarize_events` / `cluster_bootstrap_p` 按入场月份分簇）；公告历史回填 `layer1_data/sources/binance_announcements.backfill`；一次性脚本 `scripts/research/listing_event_holdout.py`，结果 `data/research/incubation/s4-newperp-fade_holdout.json`（CHG-2026-11-035） | 把公告当作通用的涨跌预测信号（这里只研究新合约上线后的回落）；按事件逐个重抽来估计显著性（同月事件一起涨跌） |
| 机器学习组合因子 | `layer7_evolution/research/ml_factor.py`（`cross_sectional_ranks` 每周横截面排序 / `close_features` / `feature_rows` 时点特征与下一周标签 / `walk_forward_scores` 扩展窗口滚动训练，只学重训日之前已完整的标签 / `book_weights` 多空各 10 个、腿内按波动倒数）；共用的周度记账 `funding_carry.book_period`；一次性脚本 `scripts/research/ml_factor_evidence.py`，结果 `data/research/incubation/s5-ml-gbm-1w_evidence.json`；每个模型配置是探索台账里的一次试验（CHG-2026-11-036） | 把滚动训练的样本外周数当作没有用过的历史；看过结果再换模型或参数而不新增试验 |
| 事件型策略 | `application/event_sleeve.py`（`EventSpec` / `perpetual_onboard_days` 只取 USDT 加密永续，TradFi、指数与盘前合约不算事件 / `detect_events` 沿用 `listing_events.build_events` / `advance` 每天推进事件状态：待入场、持有、到期平仓、被交易所平掉、错过、跳过 / `hedge_target_usdt`）；范围文件里策略的 `event` 字段；`record_fills` / `managed_symbols`；实验交易器 `event-sleeve` 命令（每天收盘后运行，空单与对冲各按自己的逐仓杠杆，`--dry-run` 只打印计划）、`strategy_ownership`（按订单编号 `<前缀>-s4…` 区分 S1 与 S4 的合约：S1 每周调仓、止损和盈亏只看自己的合约）与 `event_stop`（S4 自己的停止线），状态 `<状态目录>/s4_events.json`、停止标记 `STOP_S4`（CHG-2026-11-038） | 把事件型策略并进每周的净目标调仓；每周调仓把事件仓位的名义金额拉回去 |
| 周内退出规则 | `layer7_evolution/research/position_exits.py`（`ExitRule`：单个仓位按自身周波动的倍数止损 `stop_sigma` / 止盈 `take_sigma`，可只作用于一边 `legs`，或整个交易簿按当周盈亏 `book_stop` / `book_take`；`path_exit` 用日内高低价判断触发；`simulate` 每周一按差额调仓、周内平掉的仓位空到下周一；`summarize` 含从最高点的最大回吐）；一次性脚本 `scripts/research/s1_position_exits.py`（CHG-2026-11-041） | 看过拆分结果再挑参数而不新增试验；把周内退出的回测当作确认证据 |
| 单边周内退出（前向验证） | `application/leg_exits.py`（`parse_exit_spec` / `set_levels` 每周一按执行时的标记价与周波动设定一边的止损、止盈价 / `due` / `mark_done`）；范围文件 S1 的 `exits`（只列出的环境生效）；实验交易器 `set_leg_exits`（调仓后写 `<状态目录>/s1_exits.json`）、`run_leg_exits`（监控只平 S1 那一份，其他策略的份额保留，到下周一前不再持有）、`leg_sigmas`（CHG-2026-11-042）；交易所条件单（`exchange_environments`，主网）：`experimental_live.create_exit_order` / `cancel_exit_orders`（`/fapi/v1/algoOrder`，closePosition、标记价、价格保护）、`leg_exits.exit_orders`、实验交易器 `place_exchange_exits` / `cancel_exchange_exits` / `set-exits` 命令，审计 `<状态目录>/exit_orders.jsonl`（CHG-2026-11-045） | 把前向验证当作已通过；在合并持仓的账户上用交易所条件单（会作用到其他策略的份额） |
| 动态退出（最优停止） | `layer7_evolution/research/dynamic_exits.py`（`position_rows` 每个仓位每天收盘一行、只用当时已知的信息、标签为到周日收盘的变动 / `walk_forward` 多空分开、按周隔离的扩展窗口训练 / `exit_days` 预估不够付平仓与买回成本即平仓）；`position_exits.simulate(close_exits=…)`；一次性脚本 `scripts/research/s1_dynamic_exits.py`（复用 `s1_position_exits.build_weeks`；CHG-2026-11-043） | 把没有预测力的估计直接当作平仓信号；看过样本外结果再换模型或阈值而不新增试验 |
| 证据冻结 | `docs/governance/2026-11-05-evidence-freeze-decision.md`（FREEZE-2026-11-05）：没有证据的模块不再开发、不接入主线，到期没有正向证据就移除（冻结区除外）；清单写在 `CLAUDE.md`“当前方向与证据冻结” | 把冻结当作已删除，或把冻结模块接回主线 |
| 工作区数据目录 | `api/workspace.py`（`workspace_data_dir`）：运营页面（实验交易、告警记录与通知设置、研究筛选与候选决定）读写定时任务所用的 `data/`；`serve-trading --workspace-data-dir`（默认 `data`）与运行时自己的 `--data-dir`（服务为 `data/soak_demo`）分开，`serve` 两者相同 | 把交易运行时的数据目录当作定时任务产物的位置 |
| 研究池“加密 100” | `layer0_universe/research_universe.py`（`RESEARCH_RULE` / `build_research_history` / `write_research_contract` / `research_members`；只含加密资产：`non_crypto_symbols` 按 `exchangeInfo` 排除 TradFi / 指数 / 盘前合约，加 `DELISTED_INDEX_PERPETUALS`，分类存于 `perp_daily.db` 表 `contract_types`；`changed_months` 报告成分被改动的过去月份），合同 `data/universe/binance_perp_index100_v1.json`（`RESEARCH_CONTRACT_NAME = "binance_perp_index100_v1"`：加密 20 规则用在 USDT-M 永续成交额上，100 个成员，含已下架 / 改名合约），数据 `scripts/research/build_research_universe.py`（`data/research/universe100/perp_daily.db`），下载工具 `layer1_data/sources/vision_download.py`；计划任务 `SigForge-Research-Universe`（HG-UNIVERSE-DISCOVERY-1105，CHG-2026-11-023） | 当作交易池；“加密 20 扩容” |
| 研究池衍生品数据 | `layer1_data/sources/research_derivatives.py`（`funding_months` / `metrics_days` / `aggregate_metrics_day` / `is_settled` / `rest_funding_months`）；Data Vision 未发布的日线与资金费率月份由公开 REST 补一次（`vision_download.rest_gap_days` / `parse_rest_klines_1d`，`files` 表 kind `klines_rest` / `fundingRate_rest`），`scripts/research/research_universe_derivatives.py`，产物 `data/research/universe100/derivatives.db`（表 `funding_rates` / `metrics_1d` / `files`） | — |
| 研究池因子面板 | `layer2_factor/research_panels.py`（`derivative_factors` / `merge_panels`；衍生因子 `funding_7d` / `oi_chg_7d` / `taker_ratio_7d` / `long_short_7d` / `toptrader_ls_7d`），`scripts/research/build_research_panels.py`（`begin_build` 先撤下 `panels_status.json`，`write_panel` 临时文件整体替换），产物 `data/research/universe100/factor_panel_u100_{1d,1w}.db`；筛选来源 `research_panel`、universe `u100` | 与 `vis_` 探索因子或冻结的 H-NEWINFO 面板混用 |
| 因子库 | `config/research/discovery/factor_library.json`（`library_id = "U100-FACTOR-LIBRARY"`，条目 id 如 `MOM-28D-1W`，每条有出处），`weekly_discovery.load_factor_library` | 库外临时加的因子（不得初筛） |
| 每周自动发现 | `layer7_evolution/research/weekly_discovery.py`（`batch_spec` / `due_entries` / `passes` / `merge_candidates` / `leg_liquidity` / `usage_recorded`；每个条目每个数据季度最多初筛一次），`scripts/research/weekly_discovery.py`；批次 id `DISCOVERY-WEEKLY-<日期>`，规格 `data/research/discovery/auto/`，运行状态 `data/research/discovery/weekly_status.json`（`SCREENED` / `NOTHING_DUE` / `REFUSED` / `FAILED`）；数据使用登记 `DISCOVERY-WEEKLY-U100-PRICE` / `-FUNDING` / `-DERIVATIVES`；计划任务 `SigForge-Weekly-Discovery` | “自动交易新策略” |
| 待预注册候选 | `data/research/discovery/candidates.json`，状态 `PENDING_PREREGISTRATION` / `PREREGISTERED` / `LAPSED` / `DECLINED`；所有者决定 `application/discovery_candidates.py`（`preregister_candidate` / `decline_candidate`），接口 `POST /api/research/candidates/{candidate_id}/preregister`、`/decline`（需要 API key、重新输入候选编号与批准人姓名） | 把候选当作证据或信号 |
| 发现候选前瞻单元 | `layer7_evolution/research/discovered_unit.py`（`UNIT_PREFIX = "H-U100-"`；`preregistration_spec` / `write_preregistration` / `lock_problems` / `evaluate_all`），规格与锁 `data/research/preregistrations/H-U100-<条目>.json` / `-lock.json`，评估 `scripts/research/discovered_units_evaluate.py`（`run_single_evaluations.DISCOVERED_SCRIPT`，每日） | — |
| 实验交易页（只读） | 后端 `api/bridge_experimental.py`（`GET /api/experimental/overview`、`/api/experimental/{env}/orders`、`/runs`、`/fills`，读取需要 API key），前端 `components/ExperimentalTradingView.tsx`、`utils/experimental.ts`，路由 `#/models/runs`（“运行明细”；原 `#/trading/experimental`，2026-11-10 移入模型与策略引擎；CHG-2026-11-021 / 063） | 在该页面上下单或批准调仓（不提供） |
| 模型与策略（工作台） | 路由 `#/models`，子页 `experiments` / `backtests` / `strategies` / `runs` / `attribution` / `channels`（`utils/routes.ts` 的 `ModelsSub`）：模型实验、策略构建与回测、孵化运行、运行明细、交易归因、执行通道与风控。回答“怎样把有预测力的东西做成可以拿钱运行的组合，运行得怎样”（2026-11-11 按研究主线重排并改名，CHG-2026-11-068；2026-11-10 前称“模型与算力引擎”） | “模型与策略引擎”“模型与算力引擎”；“AI 算力调度” |
| 研究主线（六个阶段、两个出口） | 阶段 `hypothesis` → `factor` → `evaluation` → `model` → `strategy` → `validation`（研究假设、因子生成、因子评价、模型训练、策略构建、回测验证）；出口“孵化”（签字范围内的实验交易器）与“认证”（声明闸门 → 资格评估 → 认证候选 → 认证决定）互不替代。后端 `application/research_workflow.py`（`research_workflow`：各阶段计数、`hypotheses`、`queue`、`not_implemented`），接口 `GET /api/research/workflow`；前端 `components/ResearchOverviewView.tsx`，路由 `#/research/overview`（研究工作台默认子页；原 `#/research/pipeline`，CHG-2026-11-068） | “研究流水线”（2026-11-11 前按治理阶段分七段的页面，`ResearchPipelineView` / `useResearchFlow` / `utils/researchFlow.ts` 已删除）；把阶段计数当作认证或授权 |
| 研究对象的连接 | 论文、因子条目、试验、验证单元、模型试验、策略、在册策略之间只按文件里声明的编号连接：条目 `reference.literature`、台账 `parameters.library_entry`、候选编号 = 条目编号、单元 `H-U100-<条目>`、规格 `rule.factor_id` / `features`、范围 `sleeves[].rule`、模块常量（`low_vol_unit.FACTOR_ID`）。连接在后端完成（`factor_catalog.factor_detail` 的 `links`、`strategy_research.factor_uses`、`research_workflow` 的 `hypotheses`）；连不上为 `null`，页面显示 `--`（取代 2026-11-10 的“策略谱系”：`researchFlow.strategyLineage` 在前端按规则编号匹配） | 按名称模糊匹配研究记录；在前端做字符串匹配 |
| 孵化运行页（只读；2026-11-11 前称“策略运行台”） | 前端 `components/StrategyDeskView.tsx`、`hooks/useStrategyDesk.ts`、`utils/strategyDesk.ts`（`strategyState` / `ladderCriteria` / `automationLoop` / `stopMechanisms` / `BOT_CAPABILITIES`），路由 `#/models/strategies`；后端 `GET /api/experimental/{env}/strategies` 增加每个策略的 `kind`（`weekly_book` / `event`）、`evidence`、`expectation`、`exits`、`event` 等范围字段与 `ladder_generated_at`，`GET /api/experimental/overview` 增加无人值守包络字段与 `stop_unattended_file` / `stop_s4_file` / `monitor_health`（2026-11-10） | “交易机器人”“全自动交易”（不说明签字包络与环境）；在该页启停、改参数或平仓（不提供） |
| 执行通道与风控页（只读） | 前端 `components/ExecutionChannelsView.tsx`，路由 `#/models/channels`：实验交易器、生产链路（`POST /trade`）两条通道的订单来源、风控、人工批准与此刻状态（受控模拟这条通道已于 2026-11-11 移除，CHG-2026-11-070）；读 `GET /api/governance/status`、`/api/execution/risk-limits`、`/api/experimental/overview`（2026-11-10） | 把页头 Kill Switch 说成能停止实验交易器（它只认自己状态目录的 `STOP`） |
| OMS 页平仓（经实验交易器） | 后端 `api/bridge_experimental_actions.py`（`POST /api/experimental/{env}/positions/{symbol}/close`、`POST /api/experimental/{env}/flatten`，需要 API key，只运行交易器命令），交易器 `scripts/ops/experimental_trader.py close`（排除名单条目类型 `MANUAL_CLOSE`；退出码 0 平仓 / 2 拒绝 / 3 下单失败 / 4 交易锁被占用）与 `flatten --operator --reason`；前端 `components/execution/PositionsSection.tsx`、`utils/traderActions.ts`、`hooks/useTraderStatus.ts`（CHG-2026-11-062） | “前端下单”（这里只减仓）；对交易器没开过的合约平仓（拒绝） |
| 交易归因（真实成交） | 后端 `GET /api/experimental/{env}/attribution`（`bridge_experimental._attribution`：账户事件流的成交按交易簿 `weekly_book` / `event` / `other` 与合约汇总已实现盈亏与 USDT 手续费；没有客户端订单号的补录成交按交易所订单号对回账本），前端 `components/AttributionView.tsx`、`utils/fillAttribution.ts`，路由 `#/models/attribution`（原 `#/research/attribution`；CHG-2026-11-063）。生产链路的 `/api/attribution/*`（`live_alpha` / `paper_alpha`）保留，只在页面上报告记录数 | 把周度组合的真实成交拆到 S1 / S2（它们合并下单，拆分只有虚拟归因） |
| 实验交易器服从 Kill Switch | 签字范围字段 `kill_switch`（`store` 为交易运行时的 `data/soak_demo/sigforge.db`，`on_unreadable: no_new_risk`）；`application/experimental_live.py` 的 `KillSwitchSpec` / `read_kill_switch`（只读安全快照，结果为 `normal` / `stopped` / `unreadable`）；交易器 `observe_kill_switch` / `kill_switch_blockers` / `new_risk_stopped` / `restore_exits`，无人值守调仓结果 `KILL_SWITCH`，状态文件 `kill_switch.json` 与 `status.json` 的 `kill_switch`；告警 `kill_switch_blocked` / `kill_switch_unknown`（P0）、`kill_switch_cleared`（P2）；治理检查 `security_boundary` 要求范围字段与 `read_kill_switch` 调用（HG-EXP-KILL-1110，CHG-2026-11-064） | 交易器实例化 `KillSwitch` / `SafetyStateMachine`（构造时会写入）；"读不到就照常交易"；用 Kill Switch 联动平仓（要平仓用 `flatten`） |
| 假设与验证页 | 前端 `components/HypothesisValidationView.tsx`，路由 `#/research/validation`：假设总表（`research_workflow` 的 `hypotheses`：因子条目、孵化规格、未由二者派生的验证单元）、在途前瞻单元、确认性检验登记、数据使用登记，以及“旧账本”（展开后是 Alpha 生命周期账本的 `AlphaScorecardView`、`StrategyLifecycleView` 与研究 Copilot：旧验证流程，2026-09-20 之后没有新事件）。原 `#/research/scorecard`（“假设登记簿”）与 `#/research/lifecycle`（“假设生命周期”）并入此页（CHG-2026-11-063 / 068） | “策略生命周期”（与在跑的策略混淆）；把旧账本当作现行主线的入口（新想法通过因子库条目或孵化规格进入） |
| 已移除的页面（2026-11-10） | 标的池预期 Gross Edge 扫描（`UniverseScannerView`、`GET /api/decision/pipeline/analyze-all`、任务队列 `/api/jobs*` 与 `application/jobs`）；市场状态雷达（`MarketRadar`、`RegimeBoardPanel`、`GET /api/regime/board`、`application/regime_board.py`）（CHG-2026-11-063） | — |
| 已移除的功能（2026-11-11） | OMS 页的模拟报价账户与人工审批（环境选项 `paper`、`pendingIntent` / `approveIntent` / `rejectIntent`、页头紧急平仓，后端 `api/bridge_paper.py` 的 `GET /api/simulation/paper/state`、`POST /paper/orders`、`POST /paper/settle`，`application/quote_paper_account.QuotePaperAccount`；`stream_store_quotes` 保留）；OMS 交易意图编辑器（`IntentComposer`、`generateTradeIntent`，决策合议、分析弹窗与命令台的起草按钮）；假设生命周期页的衰减面板与模型生命周期面板（`GET /api/lifecycle/decay`、`POST /api/lifecycle/decay-record`、`GET /api/lifecycle/drift`）（CHG-2026-11-066）；交易台子页“交易驾驶舱与微观结构”改名“合约”，去掉其中的资金费率与合约监控面板（`BinanceFundingRateWidget`，市场数据总览的“资金费率”表覆盖全部永续合约）和委员会合议面板（决策合议子页保留），K 线头部新增合约选择（CHG-2026-11-067）；治理与审计中心的“受控模拟与意图真相”页（`ControlledSimulationView`、`i18n/messages/simulation.ts`、`utils/draftIntent.ts`、`utils/authorizationView.ts`、`server/contracts/{simulation,economicLedger}.ts`，共享状态里的 `issueProductionAuthorization` / `revokeProductionAuthorization` / `runControlledSimulation` 与三个每 5 秒轮询却无人使用的读取）和全部 `/api/simulation/*` 接口（`api/bridge_simulation.py` 的 `run` / `execute` / `ledger-state` / `wal-records`，三个只返回空列表的 `execution-truths` / `economic-samples` / `research-intents`，四个 501 占位 `four-truths` / `research-feedback` / `recover` / `reconcile`）；旧地址 `#/governance/simulation` 落到执行通道与风控页，治理与审计中心默认打开审计记录。保留：生产执行授权的签发、撤销与逐意图资格评估接口（`POST /api/governance/production-execution-authorization/{issue,revoke}`、`…-eligibility/evaluate`）及其命令行，`application/production_simulation`（生产链路的回归测试）（CHG-2026-11-070） | — |
| 主网无人值守调仓（风险包络） | 范围文件 `docs/governance/2026-11-05-experimental-live-unattended-scope.json`（`EXPERIMENTAL-LIVE-2026-11-05-UNATTENDED`；字段 `mainnet_unattended` / `unattended_requires_prior_attended_rebalance` / `warning_loss_usdt` / `max_run_notional_usdt` / `max_run_orders` / `max_price_deviation` / `consecutive_failure_limit` / `monitor_max_age_minutes` / `margin_buffer`）；拒绝码 `FIRST_MAINNET_REBALANCE_NEEDS_OWNER` / `MONITOR_NOT_RUNNING` / `BALANCE_INSUFFICIENT` / `RUN_NOTIONAL_CAP` / `RUN_ORDER_CAP` / `PRICE_DEVIATION`；熔断文件 `STOP_UNATTENDED`，运行结果 `DISABLED`；告警 `warning_line` / `unattended_disabled`，摘要事件 `experimental_live.summary`（`rebalance_done`，P2）；计划任务 `SigForge-Experimental-Rebalance-Mainnet`、`SigForge-Experimental-Monitor-Mainnet`（HG-UNATTENDED-1105） | "全自动交易"（不说明包络与范围） |
| 模拟环境无人值守调仓 | `scripts/ops/experimental_trader.py unattended-rebalance`（`cmd_unattended_rebalance`，仅 `UNATTENDED_ENVS = ("demo",)`）；拒绝码 `BOOK_DATA_STALE` / `BOOK_EMPTY`；运行记录 `data/experimental_live/demo/unattended_runs.jsonl`，结果 `OK` / `FAILED` / `STOPPED`，`status.json` 字段 `last_unattended_run`；告警状态 `rebalance_failed`；计划任务 `SigForge-Experimental-Rebalance-Demo`（HG-EXEC-INFRA-1105 ④） | "自动调仓"（不说明环境）；主网无人值守（未批准） |
| 因子与假设研究（工作台） | 路由 `#/research`，子页 `overview` / `factors` / `discovery` / `validation` / `evidence` / `literature`（`utils/routes.ts` 的 `ResearchSub`）：研究主线、因子库、因子挖掘、假设与验证、证据与认证、量化核心论文库。回答“什么东西有预测力，证据到了哪一步”（2026-11-11 按研究主线重排并改名，CHG-2026-11-068） | “研究与假设实验室”“研究实验室” |
| 研究面板因子定义 | `layer2_factor/research_factor_catalog.py`（`ResearchFactorDefinition`：`factor_id` / `family` / `formula` / `inputs` / `lookback_days` / `min_data` / `module`；`RESEARCH_FACTOR_DEFINITIONS` 与 `research_panels.FACTOR_IDS` 一一对应；`FORWARD_RETURN`；`definition_row`）。只是元数据：数值仍由 `pit_price_panel` / `index_panels` / `research_panels` 计算 | 旧的 32 因子注册表（`layer2_factor/registry.py` / `catalog.py` 的 `FactorMeta`：另一套、未在主线使用） |
| 因子条目（因子假设） | 因子库 `config/research/discovery/factor_library.json` 的一条：因子 + 方向 + 持有期 + 依据 + 出处。读模型状态 `IN_LIBRARY` / `SCREENED` / `PENDING_PREREGISTRATION` / `PREREGISTERED` / `LAPSED` / `DECLINED`（后四个沿用待预注册候选的状态） | 把“已初筛”当作通过；库外临时加的因子 |
| 因子诊断（已记录筛选的分解） | `layer7_evolution/research/factor_diagnostics.py`（`decompose` 逐期 RankIC / 毛收益 / 换手 / 净收益、五分位平均前瞻收益、分年；`diagnose` 只在该条记录的 `first_ts`–`last_ts` 窗口内计算，并与记录的 `net_turnover_scaled_bps` 核对，容差 `RECONCILE_TOLERANCE_BPS`；状态 `RECONCILED` / `NOT_RECONCILED` / `NOT_AVAILABLE`；`rank_correlation` 只用因子值；`write_batch`），由 `scripts/research/factor_screen_run.py` 在写报告后调用，补算入口 `scripts/research/factor_diagnostics.py`，产物 `data/research/factor_diagnostics/<批次>/<条目>.json` 与 `correlation.json`（CHG-2026-11-068） | 把诊断当作新的试验或证据；在记录窗口之外用重建后的面板重算；改持有期、分位数或加权方式（那是新的试验，要先写进批次规格） |
| 因子库页与探索台账读模型 | 后端 `application/factor_catalog.py`（`factor_catalog` / `factor_detail` / `library_screens` / `exploration_ledger_view` / `trials_total`），接口 `GET /api/research/factors`、`/api/research/factors/{entry_id}`、`/api/research/exploration-ledger`；前端 `components/FactorLibraryView.tsx`（`#/research/factors[/<条目>]`：路由第三段是选中的条目）、`utils/researchObjects.ts`、`hooks/useResearchObjects.ts`。没有 `library_entry` 的早期筛选结果不归到任何条目（CHG-2026-11-068） | 在请求路径上计算因子或收益；把探索卡当作证据 |
| 噪声基准 | `factor_catalog.noise_benchmark_sharpe`：在累计试验数 N 下，假设试验独立、周收益正态、真实 Sharpe 为 0、样本为最近一个每周批次的最长期数时，预期的最大年化 Sharpe（`deflated_sharpe.expected_maximum_sharpe`，方差取 `1 / (n - 1)`，年化乘 `sqrt(52)`）；因子挖掘页的迭代轨迹逐批给出 | 当作门槛、证据或 DSR 的替代（入选规则仍是自助下限 > 0 且 DSR ≥ 0.95） |
| 策略与模型实验读模型 | 后端 `application/strategy_research.py`（`strategy_table` / `strategy_detail` / `model_experiments` / `factor_uses` / `scope_sleeves` / `volatility_evaluation`；策略类型 `weekly_book` / `event` / `model` / `exit_rule`；证据性质 `holdout` / `exploratory`；`spec_matches` = 证据记录的规格哈希是否等于规格文件现在的哈希），读 `config/research/incubation/*.json` 与 `data/research/incubation/*.json`；接口 `GET /api/research/strategies`、`/api/research/strategies/{strategy_id}`、`GET /api/models/experiments`；前端 `components/StrategyResearchView.tsx`（“策略构建与回测”，`#/models/backtests[/<策略>]`）与 `components/ModelExperimentsView.tsx`（“模型实验”，`#/models/experiments`，原 `#/models/evaluation` 的“模型评估”；已冻结的方向预测模型注册表折叠在其中）（CHG-2026-11-068） | 在这些接口里返回级别、权益或停止线（只在需要 key 的 `/api/experimental/*`）；在页面上重跑保留样本或发起回测（不提供） |
| 模型实验 | 规格的 `trials` 里带 `model` 字段的孵化规格（现有：机器学习组合因子 S5、S1 仓位的动态退出）；每个模型配置是探索台账里的一次试验。页面按“数据集（特征来自因子面板）→ 试验 → 判定”展示 | “模型评估”（2026-11-11 前的页面，主体是已冻结的方向预测模型）；“AI 模型注册表” |
| 因子表达式 | `layer2_factor/expression.py`：因子库条目的另一种写法，一条受限的表达式（`parse` → `ParsedExpression`：规范形式 `canonical`、`sha256`（规范形式加算子集版本）、`fields`、`families`、`lookback_days`；`evaluate` 在“日 × 合约”矩阵上求值，行 D 只用到 D 及更早的行，因子在时点 t 的值取行 t−1；`derive_family` 取最严的数据族）。只接受四则运算、取负、算子集里的函数与字段、有限的数值常数；延迟与窗口是 1–`MAX_WINDOW` 的整数字面量；上限 `MAX_CHARS` / `MAX_NODES` / `MAX_DEPTH`（`Limits`；`parse(..., limits=)` 让公式特征集带自己的上限，界面提案用默认值，上限不进入表达式的哈希）；错误码 `ExpressionError.code`（`SYNTAX` / `NOT_ALLOWED` / `UNKNOWN_NAME` / `BAD_ARGUMENT` / `TOO_LONG` / `TOO_COMPLEX` / `NO_FIELD` / `UNKNOWN_SET`）。缺失永不变成零（所有者决定 HG-FACTOR-PROPOSAL-1111，CHG-2026-11-069） | 用 `eval` 求值；“公式因子”“自定义因子”“alpha 表达式”；把现有 11 个面板因子迁移成表达式（它们的条目与记录原样不动） |
| 算子集 | `layer2_factor/expression_sets/v<N>.py`：一版表达式可用的字段与函数（`FIELDS`：名称 → 数据族；`FUNCTIONS`：名称 → 种类 `elementwise` / `lag` / `window` / `cross_section` 与实现；`load_fields` 从研究池的日度表只读取出字段矩阵）。现有 `v1`：字段 `close` / `quote_volume` / `funding` / `oi_value` / `oi_value_mean` / `taker_ratio` / `long_short` / `toptrader_ls`，都在 2026-11-05 批准的首批数据范围内。`v2`（CHG-2026-11-072）包含 `v1` 的全部字段与函数（同一份实现），另加日线开高低价库里的 `open` / `high` / `low` / `volume` / `vwap`（数据族 `price`），以及多序列函数（`Function.series`：`ts_corr` / `ts_cov` / `ts_beta` / `ts_resid_std`、比较 `lt` / `le` / `gt` / `ge` / `eq`、`where`、`emin` / `emax`、`power` / `signed_power`）、窗口函数 `ts_skew` / `ts_argmax` / `ts_argmin` / `ts_product` / `ts_decay_linear`、窗口内取值对天数的回归 `ts_slope` / `ts_rsquare` / `ts_resid`、分位数 `ts_quantile`（后四个 CHG-2026-11-073）和截面函数 `cs_mean` / `cs_demean` / `cs_scale`；它引用 `v1`，所以 `v2` 表达式的前瞻单元同时锁两个文件（`DEPENDS_ON`）。K 线文件里的主动买入量不是任何算子集的字段。窗口统计量逐窗计算，常数窗口的标准差是精确的 0；`v2` 里窗口内恒定的序列没有相关（缺失）、协方差是精确的 0（按取值本身判断，不靠浮点下不一定为零的离差平方和）。条目用 `expression_set` 记下版本，哈希包含版本 | 修改已被因子库条目使用的算子集（新增字段或算子另起一版）；在算子集里加入新的数据源而不先登记数据窗口 |
| 表达式因子 | 由表达式定义的研究面板因子：因子编号以 `x_` 开头（`expression_panels.FACTOR_ID`），由 `layer2_factor/expression_panels.py`（`load_inputs` / `mask_windows` / `factor_panel` / `entry_panels`）在每日面板构建时算出，与面板模块的因子一起写进 `factor_panel_u100_{1w,1d}.db`；之后的筛选、记账、诊断、前瞻单元都把它当作普通的因子编号。资金费与衍生品指标字段在 `weekly_discovery.FAMILY_START` 之前一律缺失；截面函数只在当月成员内计算。因子库条目的可选字段 `expression` / `expression_set` / `expression_sha256` / `families` / `lookback_days` / `proposal`，由 `load_factor_library` 逐项与解析结果核对；表达式条目只在 `1w` 面板上筛选；前瞻单元的规格带上表达式，锁加上 `expression.py`、`expression_panels.py` 与所用的算子集（`discovered_unit.locked_files`） | 为加一个因子去改已被预注册锁哈希的面板模块；一个因子编号对应两条表达式，或一条表达式挂两个因子编号 |
| 因子提案 | `application/factor_proposals.py`：新条目进入因子库的唯一界面路径。提案 = 一个表达式条目加一份校验报告，存在 `<数据目录>/research/discovery/factor_proposals.json`（只追加状态变化，不删除）；编号 `FP-<日期>-<序号>`；状态 `PROPOSED` → `APPROVED` / `DECLINED` / `WITHDRAWN`。持有 API key 的人（包括 AI 会话）可以提交；**批准只由所有者作出**（重新输入条目编号并填写姓名），批准时在因子库文件的条目末尾追加一条，原有字节不动（`append_entry_text`，新文本先通过 `load_factor_library` 才原子替换，跨进程用锁文件）。接口 `api/bridge_factor_proposals.py`：`GET|POST /api/research/factor-proposals`、`POST …/{proposal_id}/approve|decline|withdraw`；前端在因子挖掘页（CHG-2026-11-069） | 提交即回测、参数扫描、自动搜索表达式；由 AI 批准或代填批准人；绕过提案直接把表达式写进因子库文件而不经 `load_factor_library` 校验 |
| 提案校验 | `layer7_evolution/research/factor_proposal_validation.py`（`validate`）：只读因子值、不读任何前瞻收益的检查，所以不是试验、不记探索台账。内容：覆盖（周度面板上有 `MIN_SYMBOLS` 个以上有值合约的周数，少于 `MIN_WEEKS` 只提示）、退化（超过 `DEGENERATE_SHARE` 的周里所有合约同一取值则拒绝）、相似度（与库内每个因子的截面秩相关的时间均值，绝对值 ≥ `REJECT_ABOVE` 0.98 拒绝、≥ `WARN_ABOVE` 0.7 提示）、截断不变性（截掉之后的日子，截点之前的值不变）。由后端经子进程调用 `scripts/research/factor_proposal.py validate`（有超时，不在请求线程里做数值计算）；研究数据缺失时是 `ValidationUnavailable`，不是结论 | 把校验结果当作筛选结果或证据；在校验里读取 `forward_returns`；“预筛”“试跑” |
| 停筛 | 所有者对一个因子库条目作出的“不再筛选”决定：记录在因子库文件顶层的 `retired` 列表（`{id, at, by, reason}`，只追加），条目本身与它的全部筛选记录原样保留；`weekly_discovery.retired_ids` 与 `due_entries(…, retired=…)` 让之后的每周发现跳过它。接口 `POST /api/research/factors/{entry_id}/retire`（需要 key、重新输入条目编号、姓名与原因），前端在因子库页的条目详情 | 删除或改写已筛过的条目；“下架”“删除因子”；用停筛表示候选被拒绝（那是 `DECLINED`）或单元撤回（`WITHDRAWN`） |
| 假设记录 | `application/research_hypotheses.py`：一个想法在被量化之前写下的便签，存在 `<数据目录>/research/hypotheses.json`，编号 `HY-<日期>-<序号>`。字段：陈述、机制、预期方向、先验出处（论文库编号，可为空表示自有想法）、需要的数据族、证伪条件、验证计划、作者与来源（`human` / `ai`）。录入不读数据、不花试验数，所以不需要批准。**记录写下后不可编辑**：要改就放弃（`drop_hypothesis`，写明是谁、为什么）并另录一条，用 `supersedes` 注明承接。被检验的对象保持自己的身份（因子库条目、策略规格、模型实验、前瞻单元），它们用 `hypothesis_id` 指回假设；`links` 从这些存储里读出一条假设被量化成了什么。接口 `GET|POST /api/research/hypotheses`、`POST …/{hypothesis_id}/drop`；前端在假设与验证页（所有者决定 HG-RESEARCH-AUTHORING-1111，CHG-2026-11-071） | 把假设记录当作检验流程或证据；编辑已写下的陈述、方向或证伪条件；“假设草稿”“Alpha 草稿”（那是旧账本的说法） |
| 假设适配判断 | 录入假设时先回答三问（`research_hypotheses.fit`）：多久调一次仓（`FREQUENCIES`：周 / 日 / 日内）、靠什么做决定（`SHAPES`：截面排序 / 单品种择时 / 事件触发）、是否需要研究库里没有的数据（`EXTRA_DATA`）。结果是这条假设能走的验证路径和它缺的能力（`MISSING_CAPABILITIES`）：缺任何一项就没有路径，假设以空的验证计划录入，状态为“暂无验证路径”（`STAGE_NO_PATH`）；有路径时验证计划只能在这些路径里选。总览“没有的能力”按能力统计有几条在研假设在等（`waiting`）。策略假设的方向说的是做哪几个方向（`DIRECTIONS_BY_KIND`）；出处除论文库里的论文外，可以是任意来源的一句说明加可选链接（`other_sources`，标明不是论文）（所有者 2026-11-13，CHG-2026-11-075） | 给一条系统验证不了的想法配一个执行不了的验证计划；把“暂无验证路径”当作被否定（它只说明缺能力）；把非论文来源写进论文库或冒充文献 |
| 一次性专项检验 | 为一个没有验证路径的想法做的预注册检验：参数、品种、区间和判定规则先写进声明规格（`config/research/studies/<日期>-<名称>.json`，带 `locked_files`），专用脚本只运行一次并拒绝再跑，结果记入确认性检验登记和数据使用登记。第一例是大背离反转（`STUDY-DIVREV-1M`，CHG-2026-11-076）：分钟线在 `<数据目录>/research/studies/minute_klines.db`（`layer1_data/sources/vision_minute_klines.py`，只下载声明规格点名的合约）；K 线合成、指数均线、MACD、RSI、ATR、分形摆动点在 `layer7_evolution/research/intraday_structure.py`；信号、成交模拟与判定在 `layer7_evolution/research/divergence_reversal.py`（做多是把行情上下颠倒后的做空，同一段代码）；收益以风险单位计。它不是通用的日内回测平台，界面上没有入口 | 看到结果后换参数重跑同一段历史并把新结果当证据；把它称为“回测引擎”“日内策略平台”；把分钟线当作研究主线的常规数据（主线仍是日线与周度组合）；把“通过”说成可以执行（实验交易器没有逐笔的触发与分批止盈） |
| 验证计划 | 假设记录里的 `plan` 字段：从系统已有的验证路径里选择并排序（`research_hypotheses.PLAN_PATHS`：`factor_screen` 因子初筛、`forward_unit` 前瞻单元、`exploration_backtest` 探索回测、`incubation` 孵化）。每条路径的判定规则写在代码里，计划里不能填写规则；批准发生在每条路径自己的关口上 | 可以自由填写判定规则或阈值的验证表单；把验证计划当作预注册 |
| 研究运行 | `application/research_runs.py`：一个已批准的对象在子进程里计算一次。每次运行一个目录 `<数据目录>/research/runs/<记录编号>/`：`status.json`（`QUEUED` → `RUNNING` → `DONE` / `FAILED`）、`heartbeat`、`log.txt`、`result.json`（最后写，先写探索台账）。同一时间只跑一个；低优先级、限制数学库线程数；每类有时限（`TIME_LIMIT_SECONDS`）；没有心跳或超时的运行读作 `FAILED`。入口脚本 `scripts/research/research_run.py`：记录不是 `APPROVED`、规格与哈希不符、或结果已存在时拒绝。失败且没有结果的运行没有看过任何数据，可以由所有者重新启动；有结果的运行永不再跑 | 在请求线程里做数值计算；恢复已删除的任务库（`application/jobs`）；同一条记录运行第二次；“任务”“作业队列” |
| 市场技术指标库（TradingView 口径） | `sigforge.indicators`（`moving_averages` / `oscillators` / `volatility_trend` / `volume_structure` / `catalog`、`OHLCVSeries`、`align_higher_timeframe`）、接口 `GET /api/indicators` / `POST /api/indicators/compute`、CLI `sf indicators`；仅操作单品种因果时间序列 | 把单品种 OHLCV 技术指标混入横截面因子面板（`layer2_factor`） |
| K 线时间与完整性 | `indicators/bar_integrity.py`（`bar_time` / `strict_resample_ohlcv` / `classify_utc_buckets` / `assess_return_annualization` / `local_coverage_report`）。理论收盘是 `open + timeframe`；可用时间是假设 `AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE`。`sample_stride_ms` 是收益观测间隔，`holding_duration_ms` 单独记录。年化方法 `NAIVE_SQRT_PERIODS`，自相关 `NOT_ASSESSED`。覆盖身份 `LOCAL_STORE_ONLY`。Binance 历史数据可得性与 PIT 可行性审计见 `docs/audits/2026-12-01-binance-historical-data-availability.md`，六项均为 `PARTIAL`，不把本机覆盖升级为官方完整覆盖 | 把本机覆盖说成 Binance 官方历史完整覆盖；用 K 线周期代替 `sample_stride_ms` 年化；把持仓时长当作评估间隔；改 `resample_ohlcv` 或用这份报告授权下单 |
| 单合约研究时钟 | `layer7_evolution/research/intraday_backtest.py` 的可选参数 `research_clock = phase2_single_contract`，以及 `research_input_manifest.py` 的 `OHLCV_CANONICAL_V1`。只在规格显式打开时生效。成交 bar 的开盘时间是 `BAR_OPEN_TIME_PROXY`。期末未平仓是 `OPEN_AT_SAMPLE_END`，未成交信号单是 `SAMPLE_END_NO_NEXT_BAR`。`source_slice_sha256` 与 `research_series_sha256` 分开。结果保持 `EXPLORATORY` | 把 bar 开盘时间写成真实撮合或止损触发时刻；把未实现盯市算进已实现收益；用数据库文件哈希代替切片哈希；未显式打开研究时钟时改变旧规格；用这条路径授权下单 |
| 研究模拟账本 | `layer7_evolution/research/simulation_ledger.py`：一次 `phase2_single_contract` 运行目录里的 `simulation_ledger.json`。它只投影 `result.json` 已公布的权益和 `trades.jsonl` 已记录的成交，不重新按价格计算盈亏。`result_sha256` 与 `trades_sha256` 一起标识来源；来源变化就重新投影，不退回旧的 `PASS`。现金取 `summary.initial_equity` / `ending_equity`，已实现盈亏取 `summary.total_net_pnl`。手续费已含在记录的 `net_pnl` 中。已平仓交易上的部分平仓含在该笔 `net_pnl`；样本结束仍未平仓的部分平仓和未实现盈亏只复制快照，不进已实现现金。来源是 `PAPER_SIMULATION`，`authorizes_orders` 为 false | 把这本账写成 `EconomicSample`、生产 `TradeIntent` 或交易所成交；用它授权下单；按买卖价再算一套现金；来源文件变了仍返回旧账 |
| 指数20固定篮子趋势研究 | `layer7_evolution/research/index20_fixed_trend.py`：2026-12 `index20` 合同里的 20 个当前永续，在整个窗口里按固定名单研究。规则是 `trend_sign`（28 日与 84 日），权重用 `trend_weights`，周收益用 `weekly_backtest.run` / `book_period`，成本仍是 8.5 bps/边。只把持仓合约都有下一周周日收盘的周计入完整统计。结果是 `EXPLORATORY`，`authorizes_orders` 为 false，并保存每周实际用于收益的权重和输入指纹 | 标成 `u100` 或历史全部指数成员；改周度收益公式；把不完整周的周六收盘当成周日；写入单合约模拟账本；用它授权下单 |
| 指数20逐月成员趋势研究 | `layer7_evolution/research/index20_pit_trend.py`：用 `weekly_research_data.load_members(..., "index20")` 读取合同里已经存好的逐月永续名单。规则仍是 `trend_sign`（28 日与 84 日），权重用 `trend_weights`，周收益用 `weekly_backtest.run` / `book_period`，成本仍是 8.5 bps/边。`economic_status` 与 `data_quality` 分开记录。经济汇总只含 `COMPLETE` 和 `FLAT_COST`；26 周门槛只数 `COMPLETE`。缺合同月份或该月成员都没有日线时记 `DATA_GAP`，不回填 2026-12 名单。结果是 `EXPLORATORY`，`authorizes_orders` 为 false，输入指纹包含窗口内逐月名单 | 用 2026-12 名单回填更早月份；改周度收益公式或 8.5 bps；把 `FLAT_COST` 计成完整持仓周；把 `INCOMPLETE_EXIT` 或 `FLAT` 计入经济汇总；把一次平仓成本再扣一次；写入模拟账本或用它授权下单 |
| 探索结果外围适配层 | `application/exploratory_result_adapter.py`（`ExploratoryResultEnvelope`、`RunLineage`、`ValidationProtocolSummary`、`ResearchCredibility`）与 `application/cost_semantics.py` 的 `ResearchCostBinding`、`contracts/risk_metrics.py` 的 `MetricsSemantics`：面向现有周频/日内/因子/深度序列/统计套利/波浪期望值/波段趋势突破探索引擎的只读外围投影层，保留原始引擎结果、显式统计口径、成本来源状态、10 维血缘槽位与 4 维独立可信度，强制 `stat_kind="EXPLORATORY"` 且 `authorizes_orders=false` | 新建 `UnifiedPortfolioBacktester` 或第三套研究入口；用统一字段名掩盖统计口径差异；将 4 维可信度压缩为单分；把未知成本视为 0；用其授权下单或替代 `ResearchEvidence` |
| 波浪期望值事件研究引擎 | `layer7_evolution/research/gianluca_wave_expectancy/`（`ENGINE = "gianluca_wave_expectancy/1"`、`ExpectancyStrategyConfig`、`CompoundingSizingConfig`、`LeverageBracketTier`、`BayesianChangePointDetector`、`CausalValueAreaTracker`、`CausalWaveStateMachine`、`SerialLossTracker`、`CausalKellySizer`、`MultiSymbolExpectancySimulator`、`run_expectancy_ablation_suite`）、交互配置与只读回测服务 `application/gianluca_wave_service.py`（路由 `/api/research/gianluca-wave/{config,config/reset,backtest,runs}`，配置持久化 `<data_dir>/research/gianluca_wave_expectancy/config.json` 与 `runs.jsonl`）、前端 `frontend/src/api/gianlucaWave.ts` + `components/runs/GianlucaWaveConfigPanel.tsx`（挂于 `#/models/backtests`）、配置 `config/research/gianluca_wave_expectancy.yaml`、只读消融脚本 `scripts/research/gianluca_wave_expectancy_ablation.py` 与适配函数 `adapt_gianluca_wave_expectancy_result`：多币种严格因果日内/波段事件驱动探索回测、动态复利调仓与逐层消融框架（`stat_kind="EXPLORATORY"`、`authorizes_orders=false`），完整隔离于 S1/S2/S4 实盘与冻结区 | 将其与 S1/S2/S4 做信号融合或接入 `layer5_execution`；使用整日回填/ZigZag 重绘或样本内胜率回填凯利；硬编码 8h 资金费或忽略强平与步长约束；把探索消融当作确认性证据 |
| 波段趋势突破双时钟研究引擎 | `layer7_evolution/research/swing_trend_breakout/`（`ENGINE = "swing_trend_breakout/1"`、`SwingBreakoutConfig`、`Causal4HSignalBundle`、`compute_causal_4h_signals`、`build_causal_4h_feature_trace`、`MultiSymbolSwingBreakoutSimulator`、`run_swing_breakout_backtest`、`run_swing_breakout_study`、`select_best_is_scenario`）、配置 `config/research/swing_trend_breakout.yaml`、只读研究脚本 `scripts/research/swing_trend_breakout_study.py` 与适配函数 `adapt_swing_trend_breakout_result`：4H 信号 / 1H 撮合双时钟极简趋势突破探索引擎（零网格搜参 7 组预设、`stat_kind="EXPLORATORY"`、`authorizes_orders=false`），与 S1/S2/S4 及已封存基线完全隔离 | 对 4H 追踪止损在当根 1H/4H bar 内自触发；偷看 OOS 为小资金组选型；网格调参后隐瞒试次；接入 `layer5_execution` 或修改已封存的 `gianluca_wave_expectancy` 行为 |
| 验证诊断与后置禁运切分 | `layer2_forecast/training/purged_cv.py`（`effective_purge_gap`、`purged_kfold_splits`、`PurgedKFoldSplit`）、`layer7_evolution/research/bootstrap.py`（`moving_block_bootstrap` / `circular_block_bootstrap` / `cluster_bootstrap`）、`layer7_evolution/research/validation_diagnostics.py`（`compute_dsr_diagnostic` / `compute_pbo_diagnostic` / `evaluate_multi_config_pbo` / `single_run_validation_diagnostics`）与 `application/research_authoring.evaluate_pbo_for_records`：为探索工作台补齐测试块之后真正的 Post-test Embargo、label horizon 校验、共享自助原语与只读 DSR/CSCV PBO 过拟合诊断（强制 `diagnostic_only=true`、`stat_kind="EXPLORATORY"`、`authorizes_orders=false`） | 改动历史已锁定的 8 套自助实现或预注册锁文件；放宽受保护门禁阈值（22/50/200/35/3）；用诊断指标代替正式确认证据或授权下单 |
| Funding 缺失与周期语义 | `contracts/funding_semantics.py`（`FundingStatus` / `FundingCoverageStatus` / `FundingWindowSummary` / `infer_funding_interval_hours` / `summarize_funding_window` / `summarize_book_funding_coverage`）与 `layer2_forecast/training/history_data.py`（`AlignmentPointStatus` / `AlignedSeriesResult` / `align_series_to_bars_strict`）：在不改动历史表结构与回测锚点算术的前提下，显式区分真实零费率（`ZERO_RATE`）、缺失（`MISSING` / `None`）、未知周期（`UNKNOWN_INTERVAL`）与混合周期（`MIXED_INTERVAL`），并在探索 job 中附带只读 `funding_diagnostics` | 擅自修改 `derivatives.db` 公共 Schema 或 `research_data/canonical.py` 8h 校验；将缺失或过期点位静默视作观察到的 `0.0` |
| Feature/Label 三时间语义合同 | `contracts/feature_label_time.py`（`FeatureLabelTimeViolationCode` / `FeatureLabelTimeRecord` / `FeatureLabelTimeValidation` / `validate_feature_label_times` / `validate_train_test_time_isolation`）与 `layer2_forecast/training/dataset.py`（`TrainingRow` 三时间戳字段、`training_row_time_record`）：机器校验 `feature_available_ts_ms <= decision_ts_ms < label_realized_ts_ms` 因果链与训练/测试间预置标签重叠及后置禁运违反 | 用决策时刻之后的特征构造成本/预测行；在 K-fold 切分中放行未通过 `validate_train_test_time_isolation` 的样本 |
| 离线闭环收口报告 | `application/exploratory_result_adapter.py` 的 `build_exploratory_closure_report`：基于 `ExploratoryResultEnvelope` 与可选重放信封生成只读四维收口与 `deterministic_replay_match` 报告（关联 `quality_report_hash` 与 `funding_diagnostics`） | 把离线闭环报告当成实盘准入或 `PASS` 认证；因外围报告完整而跳过 PIT 全市场或经济真相前提 |
| 统计套利协整检验与双腿配对回测 | `layer7_evolution/research/cointegration.py`（`estimate_ols_hedge_ratio` / `adf_test` / `kpss_test` / `engle_granger_test` / `johansen_trace_test` / `estimate_ou_half_life` / `compute_spread_zscore` / `evaluate_rolling_stability`）、`layer7_evolution/research/stat_arb_backtest.py`（`ENGINE = "stat_arb_pairs/1"`、`PairBacktestSpec`、`run_pair_backtest`）与 `application/exploratory_result_adapter.adapt_stat_arb_result`：严格因果滚动 OLS 对冲比率双腿价差回测（`stat_kind="EXPLORATORY"`、`authorizes_orders=false`），输出 `cointegration_diagnostics`、`funding_diagnostics` 与 `validation_diagnostics` | 用原位全样本 OLS/ADF 代替滚动因果对冲；接入 `layer5_execution` 或将其作为实盘交易授权；与 `regime_mean_reversion.py` 单品种体制回归混淆 |
| 非冻结 Financial AI 统一评估与基准原语 | `layer7_evolution/research/ai_model_benchmark.py`（`NON_FROZEN_AI_FAMILIES`、`FROZEN_MODEL_FAMILIES`、`assert_non_frozen_model_family`、`evaluate_har_rv_benchmark`、`compare_non_frozen_models`、`compute_probability_calibration`、`check_truncation_invariance`、`evaluate_truncation_invariance`、`persist_model_artifact`、`verify_model_artifact`、`SignalSmoothingConfig`、`apply_signal_smoothing`、`apply_turnover_buffer`）与 `deep_sequence_job.py` 的 `input_lineage` / `baseline_comparison`：强制执行 `FREEZE-2026-11-05` 拒绝全部冻结模型家族，严格分离 `RETURN_ALPHA_FORECAST`（周频 ML 因子 / Deep Sequence）与 `RISK_VOLATILITY_FORECAST`（HAR-RV），提供概率校准（Brier/LogLoss/ECE）、时间截断不变性防泄漏校验、确定性 `artifact_sha256` 落盘验签与默认关闭的可选换手平滑配置（强制 `stat_kind="EXPLORATORY"`、`authorizes_orders=false`） | 把 QLIKE 波动率风险评估与 Sharpe 方向/收益模型混排；绕过 `FREEZE-2026-11-05` 纳入 Kronos/Chronos2/TimesFM/TimeGPT/`ml_direction`/LLM 委员会；用基准对比授权实盘 |
| 组合净化交叉验证（CPCV）与多配对 StatArb 组合 | `layer2_forecast/training/purged_cv.py`（`CPCVSplit`、`cpcv_path_count`、`combinatorial_purged_cv_splits`）、`layer7_evolution/research/stat_arb_portfolio.py`（`ENGINE = "stat_arb_portfolio/1"`、`PairCandidate`、`RollingWalkForwardSpec`、`screen_cointegrated_pairs_with_accounting`、`allocate_pair_risk_budget`、`run_multi_pair_portfolio`、`run_rolling_walk_forward_portfolio`）、`stat_arb_portfolio_job.py`、`research_records.STAT_ARB_PORTFOLIOS`（编号前缀 `SA`）、`research_authoring.KINDS["stat_arb_portfolio"]` 与 `/api/research/stat-arb-portfolios*`：提供全边界 Purge+Embargo 组合切分、静态热身与滚动 Walk-Forward 再筛选、协整失效平仓与冷却期、全候选配对试次记账（写入 `exploration_accounting` 并传入 DSR `number_of_trials`）及人工审批一次性执行闭环（强制 `stat_kind="EXPLORATORY"`、`authorizes_orders=false`） | 用全样本选对或样本外波动率分配权重引入前瞻偏差；仅按入选 Top-K 记试次低估多重检验；将其接入实盘执行模块 |
| 研究只读数据卫生层（`tradable_mask`） | `layer7_evolution/research/data_hygiene.py`（`KNOWN_SYMBOL_REUSE_EXCLUSIONS`、`DataHygieneSummary`、`TradableDailyBars`、`build_tradable_mask`、`load_tradable_daily_bars`）与 `contracts/funding_semantics.py` 的 `funding_interval_source="inferred"`：只读（`mode=ro`）显式剔除零/空成交量 bar、退市重用代码（`ANTUSDT`/`NUUSDT`）及非加密合约并输出非静默剔除原因计数，零 SQLite Schema 变更下标记推断 Funding 周期来源 | 静默丢弃异常 bar 或静默把缺失 Funding 填 0；修改公共 SQLite 表结构绕过 Human Gate |
| 研究诊断与多范式基准工作台 | 后端只读视图 `application/research_diagnostics_view.py` 与路由 `GET /api/research/diagnostics/{overview,pbo,stat-arb/screen}`（`api/bridge_research_authoring.py`），前端 `utils/researchDiagnostics.ts` 与 `components/runs/ResearchDiagnosticsPanel.tsx`（嵌入策略构建与回测页 `#/models/backtests` 及模型实验页 `#/models/experiments`）：只读展示 CSCV PBO、Funding 覆盖诊断、Stat-Arb 协整筛查（优先读取已落盘只读产物、受限符号上限与 mtime 缓存并显式披露截断规则与幸存者偏差警示）与非冻结 AI 基准对照（严格遵循 `FREEZE-2026-11-05`，缺失字段统一显示 `--`） | 在只读诊断接口执行写盘/下单或无界 $O(N^2)$ 全库扫描；将 `PARTIAL_MISSING`/`NOT_APPLICABLE` 渲染为通过态 |
| 技术指标目录（工作台） | 前端 `components/indicators/IndicatorCatalogPanel.tsx`、`utils/indicators.ts`、读模型钩子 `useIndicatorCatalog` | — |
| 日内策略规格（探索） | `application/research_records.INTRADAY_SPECS`（编号前缀 `IS`）、`application/research_authoring.KINDS["intraday_spec"]`、接口 `/api/research/intraday-specs*`、前端 `components/runs/IntradaySpecSection.tsx` / `utils/intradaySpecs.ts` | 把探索性日内回测当成正式确认证据或实盘授权 |
| 多周期事件回测引擎 | `layer7_evolution/research/intraday_backtest.py`（`run_backtest`、`InstrumentSpec`、`AccountRiskConfig`、`IntradayStrategy`）、`intraday_strategies.py`、`intraday_backtest_job.py`（`ENGINE = "intraday_backtest/1"`）、CLI `sf intraday-backtest` | 接入实盘执行模块（`layer5_execution`）；硬编码单策略 |
| 大背离反转策略（通用实现） | `layer7_evolution/research/divergence_reversal_strategy.py`（`DivergenceReversalStrategy` / `DivergenceReversalParams`） | 改动已锁定一次性专项文件（`divergence_reversal.py` / `intraday_structure.py`） |
| 研究选品合议 | `application/target_discovery/`（`collectors.run_stage1_and_stage2`、`council_seats.evaluate_finalists`、`minute_hydration.hydrate_symbol_minute_klines`、`service.discover_targets` / `prepare_backtest_handoff` / `build_backtest_handoff`、`store.TARGET_SELECTION_STORE` 存 `<数据目录>/research/target_selections/runs.json`，编号 `CD-<日期>-<序号>`），接口 `api/bridge_target_council.py`（`GET /api/research/target-council`、`GET …/{selection_id}`、`POST /api/research/target-council/discover`、`POST …/{selection_id}/prepare-backtest`），前端 `components/DecisionCouncil.tsx` / `utils/targetCouncil.ts`（`#/trading/council`）；只做热点标的遴选并带入选前瞻偏差提示（`SELECTION_BIAS_WARNING`），产出 `research_only=true` 与 `authorizes_orders=false` | 把研究选品当成交易授权或入场信号；用代理判断替代真实回测；跳过单品种 1m Data Vision 校验直接起跑回测 |
| 跨周期 K 线库 | `layer1_data/sources/vision_timeframe_klines.py`：面向 `>= 15m` 执行策略（`15m` / `1h` / `4h`）的单品种原生 K 线持久化存储 `<数据目录>/research/studies/timeframe_klines.db`（`klines_tf`、`tf_files`），通过 `POST /api/research/intraday-specs/hydrate-klines` 或研究选品交接自动补齐，与 `minute_klines.db` 严格隔离；供 `intraday_backtest_job.py` 与 `deep_sequence_job.py` 在执行周期 `>= 15m` 时免去全量 1m 下载直接回测 | 修改 `minute_klines.db` 或 `perp_daily.db` 既有锁哈希契约；用低分辨率 K 线替代声明依赖 `1m`/`5m` 微观触发的大背离专项 |
| 时序深度学习 | `layer7_evolution/research/deep_sequence_job.py`（`ENGINE = "deep_sequence/1"`，`GRU` / `LSTM` / `Causal Dilated TCN`，CPU PyTorch 因果扩张滚动 Walk-Forward）、`research_records.DEEP_SEQUENCE_MODELS`（编号 `DS-<日期>-<序号>`）、`application/research_authoring.KINDS["deep_sequence"]`、接口 `/api/research/deep-sequences*`、前端 `components/SequenceModelsView.tsx` / `utils/deepSequenceModels.ts`（`#/models/sequence`）；严格输出 `research_only=true`、`authorizes_orders=false`，样本外预测写入 `signals.json` 后可作为 `ml_signal` 输入日内规则回测，全数计入探索台账 | 将深度序列模型放进实盘交易器（`layer5_execution`）；允许未来 K 线泄漏进窗口归一化或卷积右填充；绕过规格哈希复跑或脱离台账计数 |
| 只运行一次的研究对象 | `application/research_authoring.py`：所有会读收益的界面操作共用的一条生命周期：提出（持有 API key 的人，包括 AI 会话）→ 不读收益的检查 → 所有者批准（重新输入记录编号并填写姓名）→ 研究运行一次 → 探索台账 → 结果与规格哈希绑定（`spec_sha256`：规格的规范 JSON 的 sha256）。记录状态 `PROPOSED` → `APPROVED` / `DECLINED` / `WITHDRAWN`，运行状态取自研究运行。同一规格不能提出第二次（`DUPLICATE_SPEC`）；改任何一项都是新记录、新试验。每类有季度上限（`Kind.quarter_limit`；`hard_limit` 为真时超出即拒绝，否则只提示）。现有三类：策略规格（`SP-`，12 次，提示）、模型实验（`MX-`，6 次，提示）、挖掘运行（`MR-`，1 次，拒绝）。界面上发起的一切都是探索证据：不写 `docs/registries/` 下的登记表，不让任何对象“通过”，不进入交易器。接口 `api/bridge_research_authoring.py` | 界面上的“重新运行”“调参再跑”；由 AI 批准；把探索回测或模型实验的结果称为“通过”“已验证”；从界面写确认性检验登记或数据使用登记 |
| 策略规格 | 界面上新建的周度组合规格（`research_records.STRATEGY_SPECS`，`<数据目录>/research/strategy_specs.json`，编号 `SP-<日期>-<序号>`）：标的池、信号（面板因子，或某次已完成模型实验的分数）、组合规则、区间。成本与统计设置由引擎固定，不属于可填写的内容。检查（`weekly_backtest_job.check_spec`）不读收益：规则在提供范围内、信号存在、区间不早于该数据族的发现窗口起点（`weekly_discovery.FAMILY_START`）也不晚于最后一个已走完的周一。接口 `GET|POST /api/research/strategy-specs`、`GET …/{record_id}`、`POST …/{record_id}/approve|decline|withdraw|retry`；前端在策略构建与回测页。`config/research/incubation/` 下的孵化规格是另一回事（经孵化决定产生，可以带保留样本），两者互不替代 | 把界面规格放进 `config/research/incubation/` 或交易器的范围文件；在规格里填写成本、统计设置或判定规则 |
| 周度回测引擎 | `layer7_evolution/research/weekly_backtest.py`：周度组合共用的一套记账（周一调仓、此前周日收盘价进、下一个周日收盘价出、周净收益 = 价格收益 + 收到的资金费 − 换手成本，`funding_carry.book_period`；28 天波动率；总敞口 1；成本 `COST_BPS_PER_SIDE` 并按两倍再报告一次）。三种组合规则，每种都有锚点（用等价规格重现已有证据的逐周序列，`scripts/research/weekly_backtest_anchors.py` 与 `tests/test_weekly_backtest.py`）：`quantile_long_short`（S3 资金费套息）、`count_long_short`（S5 机器学习组合因子）、`trend_sign`（S2 趋势跟随）。两条腿按波动率倒数加权并共用一个比例，所以组合不是金额中性。没有锚点的规则不提供。只读输入在 `weekly_research_data.py` | 引入通用回测框架或事件驱动引擎；修改 `trend_following.py` / `funding_carry.py` / `ml_factor.py`（交易器引用它们）；提供没有锚点的组合规则；把引擎的结果当作保留样本检验 |
| 模型实验规格 | 界面上发起的模型实验（`research_records.MODEL_EXPERIMENTS`，编号 `MX-<日期>-<序号>`；`layer7_evolution/research/model_experiment_job.py`）：把多个因子合成一个打分。训练协议固定为机器学习组合因子（S5）的协议（特征逐周截面排名、标签为下周收益的截面排名、自 `FIRST_TRAINING_WEEK` 起扩展窗口、每 `RETRAIN_EVERY_WEEKS` 周重训、样本外自 `OOS_START`），规格只能选特征、白名单内的模型（岭回归；深度不超过 3 的梯度提升）、随机种子和每条腿的标的数。特征顺序由系统固定（`panel_feature_ids`），所以同一组选择就是同一份规格。样本外分数存为运行目录下的 `scores.json`，可以作为策略规格的信号。所有模型实验共用同一段样本外区间，`prior_looks` 报告它已被多少个配置看过。接口 `/api/research/model-experiments`（与策略规格相同的七条路由）；前端在模型实验页。训练出的模型是研究产物，不进入交易器 | 深度模型、序列网络；在规格里改训练协议、切分或成本；把模型分数称为“已验证的因子”；把模型部署到交易器 |
| 挖掘运行 | 界面上发起的自动因子搜索（`research_records.MINING_RUNS`，编号 `MR-<日期>-<序号>`；`layer7_evolution/research/factor_mining.py`）。产出是证据包，不是因子。运行前固定的挖掘协议（`check_spec`）：搜索空间 `search_space`（固定模板在算子集 `v1` 上生成的表达式，只用价格与成交量字段，窗口取 `WINDOWS`，带哈希 `space_sha256`；资金费与衍生品指标不进入搜索）、预算（`BUDGETS` 之一）、随机种子、置换次数。打分：表达式的截面排名先对库内价格因子（`LIBRARY_CONTROLS`）回归取残差，再与下周收益的排名求相关；前三分之一的周只定方向，统计量是其余周上的 t 值。置换对照：每周的收益在标的之间打乱后整次搜索重新打分，取每次的最好 t 值。同时报告打分数、有效试验数（按 IC 序列相关性聚类）、过拟合概率（组合对称交叉验证）。幸存者至多 `MAX_SURVIVORS` 个（越过置换最好值的 `1 − SURVIVOR_P` 分位，且与库内因子和已选幸存者的相关低于 `CORRELATION_CAP`），各做一次扣成本的周度回测。记账：一条探索台账记录，`tests_conducted` = 打分数加幸存者回测数；逐条明细在运行目录的 `candidates.jsonl`。每个数据季度最多批准一次（硬限制）。幸存者只是候选：入库仍要写因子提案并由所有者批准。接口 `/api/research/mining-runs`（与策略规格相同的七条路由）；前端在因子挖掘页 | “挖出的因子”“已验证的因子”；把幸存者直接写进因子库；在搜索里加入资金费或衍生品指标；不带同预算随机搜索对照的“智能搜索”；用 LLM 生成表达式（证据冻结）；同一季度第二次搜索 |
| 日线开高低价库 | `<数据目录>/research/universe100/perp_daily_ohlc.db`：研究池日线的开盘价、最高价、最低价、基础币成交量、成交笔数与主动买入量，由 `scripts/research/download_daily_ohlc.py` 从币安 Data Vision 的同一批 1d K 线文件重新下载（先月度文件，再日度文件，最后对 Data Vision 没有的少数几天逐日请求公开 REST），解析在 `layer1_data/sources/vision_daily_ohlc.py`。已有的日线收盘库 `perp_daily.db` 及其解析器（被预注册单元的锁哈希）不改。一行只有在收盘价和成交额与收盘库的那根日线相同时才入库（`consistent_rows`），不一致的计数后丢弃；每个请求过的文件都记在 `files` 表里，重跑只取缺的。默认只下载研究池成员出现过的合约（`--all-symbols` 取全部）。算子集 `v2` 的 `open` / `high` / `low` / `volume` / `vwap` 字段读它 | 修改 `perp_daily.db` 的解析器或表结构来加列；把主动买入量当作已经可用的研究数据（它从未被用过，要先有预注册的使用计划）；“OHLC 库”与收盘库各存一份互不核对的收盘价 |
| 公式特征集 | `layer2_factor/feature_sets.py`：一组固定的表达式，整套作为一个模型实验的输入（`FeatureSet`：名称、算子集版本、`(编号, 规范表达式)` 列表；`feature_set_sha256` 是它的身份，模型实验规格记下这个哈希，定义变了就拒绝运行）。特征集不是因子清单：其中的表达式不是因子库条目、不逐个初筛、单独不声称任何东西；一个模型用一整套只计一次试验。现有两套：`alpha158_v1`，Qlib Alpha158 默认配置的 158 个特征（K 线形态 9 个、价格比 4 个、29 族滚动统计 × 5 个窗口），已逐条对照 `qlib/contrib/data/loader.py`，差别只在取值规则（窗口里每天都要有值；分母为零记为缺失，Qlib 加 1e-12）；`alpha101_v1`，“公式化 alpha 移植”里有值的 81 条。特征集可以带自己的表达式上限（`FeatureSet.limits`）。`weekly_feature_values` 按周一取值（值是此前周日那一行，只给当月成员），以 `WeeklyValues` 的形式交给 `ml_factor.feature_rows` | 把特征集里的表达式称为因子或逐个放进因子库（要入库仍走因子提案）；把特征集称为“Alpha158 的复现结果”或“101 个因子”（它们是模型的输入特征，不重现任何论文的收益）；改动已被模型实验规格使用的特征集而不换名字 |
| 公式化 alpha 移植 | `layer2_factor/alpha101.py`：把 Kakushadze（2016）《101 Formulaic Alphas》（arXiv:1601.00991）附录的公式从论文记法机械转换成算子集 `v2` 的表达式（`transpile`；映射写在模块说明里：`rank` → `cs_rank`，`adv{d}` → `ts_mean(volume, d)`，非整数天数向下取整，`min(x, d)` / `max(x, d)` 的第二个参数是数字时为窗口极值、是序列时为两者取小 / 取大，`? :` → `where`）。`EXPRESSIONS` 是 82 条转换结果；`NOT_PORTED` 是 19 条不能移植的及原因（18 条要行业分类 `INDUSTRY`，1 条要市值 `MARKET_CAP`）；`NEVER_VALUED` 是转换了但在研究数据上从来没有值的（第 96 条）。仓库里只存转换后的表达式，不存论文原文；`scripts/research/check_alpha101_port.py --paper-text <附录文本>` 从原文重新推导并逐条比对。论文注明公式经 WorldQuant 许可发表、权利归其所有，这里是所有者自用的研究实现（CHG-2026-11-073） | 把这些公式称为“因子”“已验证的 alpha”，或逐个写进因子库（单独使用仍走因子提案和一次初筛）；手工修改 `EXPRESSIONS`（改映射规则后重新生成并跑核对脚本）；为了让某条公式有值而放宽缺失规则 |

`市场数据总览` 的五个分区（行情、指标/因子、新闻/事件、资金流、大额资金行为）是**数据类别**，不是架构层，不得编号为 L1–L5。

### 3.5 已改名模块对照

便于检索历史文档。标 † 的旧路径保留了兼容别名（见 §6）。

| 旧名 | 新名 |
|---|---|
| `application/phase6_gate.py` | `application/live_gate.py` |
| `application/p0_demo_e2e.py` | `application/demo_e2e.py` |
| `application/c08_execution_classification.py` | `application/execution_seam_classification.py` |
| `application/a2_closure.py` | `application/directional_claim_closure.py` |
| `application/l1_{dataset_integrity,dataset_state,eligibility,provider_registry}.py` | `application/{dataset_integrity,dataset_state,research_eligibility,data_provider_registry}.py` |
| `contracts/l1_{clock_semantics,dataset_identity_kind,dataset_state,dataset_truth,eligibility,provider_identity,replay_manifest,research_requirement}.py` | `contracts/{data_clock_semantics,dataset_identity_kind,dataset_state,dataset_truth,research_eligibility,data_provider_identity,replay_manifest,research_data_requirement}.py` |
| `layer7_evolution/research/l1_{acquisition,providers}.py` | `layer7_evolution/research/book_ticker_{acquisition,providers}.py` |
| `layer7_evolution/research/wave2a.py` † | `layer7_evolution/research/regime_mean_reversion.py` |
| `layer7_evolution/research/wave2b.py` † | `layer7_evolution/research/mean_reversion_cost_sensitivity.py` |
| `layer7_evolution/research/wave2c.py` | `layer7_evolution/research/funding_rank_carry.py` |
| `layer7_evolution/research/wave2d.py` | `layer7_evolution/research/regime_threshold_calibration.py` |
| `layer2_factor/v2_panels.py` † | `layer2_factor/universe_factor_panels.py` |
| `cli/experiment0.py` † | `cli/experiment_operator.py` |
| 测试 `test_wp*` / `test_m*` / `test_vs0*` / `test_phase*` / `test_p[1-3]_*` / `test_r0_l1_*` / `test_wave2*` / `test_c0[678]_*` / `test_l[012]_*` 等 157 个 | 按被测对象命名（例：`test_vs01b_d7_to_intent` → `test_authorized_decision_to_intent`） |
| `scripts/p0_{start,status,init}.ps1` | `scripts/testnet_stack_{start,status,init}.ps1` |
| `scripts/p0_serve.ps1`、`p0_daily_check.ps1`、`p0_weekly_check.{ps1,sh}` | `scripts/serve_api.ps1`、`daily_gate_check.ps1`、`weekly_sanity_check.{ps1,sh}` |
| `scripts/p0_daily_alpha.{ps1,sh}`、`p0_cron_fill_ingest.{ps1,sh}`、`p0_cron_etf_farside.ps1` | `scripts/daily_alpha_job.{ps1,sh}`、`fill_ingest_job.{ps1,sh}`、`etf_farside_sync.ps1` |
| `scripts/p0_register_cron_{daily_alpha,fill_ingest}.ps1`（任务 `SigForge-P0-DailyAlpha` / `-FillIngest`） | `scripts/register_{daily_alpha,fill_ingest}_task.ps1`（任务 `SigForge-DailyAlpha` / `SigForge-FillIngest`） |
| `scripts/p0_ft_trade.py`、`p0_ensure_single_ft.ps1`、`p0_fix_ft_network.ps1`、`p0_sync_ft_keys.py`、`p0_copy_leverage_tiers.py` | `scripts/freqtrade_testnet_trade.py`、`freqtrade_ensure_single.ps1`、`freqtrade_fix_network.ps1`、`freqtrade_sync_keys.py`、`freqtrade_copy_leverage_tiers.py` |
| `scripts/p0_validate_testnet.py`、`p0_demo_e2e.py`、`p0_cleanup_wrong_bridge.ps1` | `scripts/validate_testnet.py`、`demo_e2e.py`、`cleanup_wrong_signal_db_path.ps1` |
| `scripts/b1_exit_gate.py` … `b5_exit_gate.py`（ADR-0501 … 0505 验收） | `scripts/{research_generator,knowledge_graph,automated_experimentation,continuous_learning,outcome_wiring}_exit_gate.py` |
| `scripts/b1_p0_baseline.py`、`ep1_production_wiring_exit_gate.py`、`phase11_claim_exit_gate.py` | `scripts/validation_zero_change_baseline.py`、`production_wiring_exit_gate.py`、`claim_gate_exit_gate.py` |
| `docs/ops/p0-live-alpha-runbook.md`、`p0-daily-gate-checklist.md` | `docs/ops/live-alpha-runbook.md`、`daily-gate-checklist.md` |

保留原名的脚本：`a2_exit_gate.py`（`docs/audit/parity_baseline/b1_validation_baseline.json` 把它记为 harness）、`ep1_capture_baseline.py` / `ep1_validate_migration.py`（parity 证据按路径记录为生成者）、`r2_*`（R2 认证窗口名）、`r3_*` / `r4_*`（研究轮次 ID）、`p5_*`、`phase13_*`（见 §8）。exit gate 的报告文件名 `docs/audit/B<n>_exit_gate_report.md` 中的 `B<n>` 是 ADR 章节 ID，保持不变。

持久化取值不随模块改名：记录 kind（如 `"l1_dataset_state"`）、存储文件名（`l1_dataset_state.jsonl`）、证据中的 `provider_adapter` / `PRODUCER_REF` 字符串、实验 ID `exp-0` 与 `data/experiment0`、`config/research/experiment0/`。

## 4. 各类标识的格式

| 对象 | 格式 | 示例 |
|---|---|---|
| Python 包 / 模块 | `snake_case` 名词短语，描述职责 | `live_gate.py`、`execution_seam_classification.py` |
| 类 / 合同 | `PascalCase` | `ProductionExecutionAuthorization`、`LiveGateReport` |
| 函数 | `snake_case` 动词短语 | `run_live_gate`、`classify_execution_seam` |
| 模块 docstring 首行 | 语义标题；追溯 ID 放末尾括注 | `Claim correctness guards (ADR-0514).` |
| HTTP 路由 | `/api/<领域>/<资源>[/<动作>]`，`kebab-case` | `/api/governance/production-execution-authorization/issue` |
| 请求体模型 | `<动作><对象>Body` | `IssueProductionAuthorizationBody` |
| HTTP 错误码 | `UPPER_SNAKE`，以领域对象开头 | `AUTHORIZATION_REJECTED` |
| CLI 命令 | `kebab-case`；与路由同名的概念保持同名 | `production-execution-authorization-issue` |
| 配置键 / 数据库列 | `snake_case` | `alpha.ops_gate.enabled` |
| 前端组件 / 合同文件 | `PascalCase` 组件，`camelCase` 合同文件 | `ComputeInfraView.tsx`、`strategyLifecycle.ts` |
| UI 标签 | 简体中文（专有名词保留英文） | `生产执行授权（人工批准）` |
| 测试文件 | `test_<被测模块或行为>.py` | `test_live_gate.py` |

## 5. 不得改动的标识

以下标识即使带编号也**不改**；需要改时走对应的人工流程。

1. **Frozen Zone**（CI 零 diff）：`src/sigforge/layer5_execution/`、`core/config/binance_env.py`、`core/secrets/`、`application/live_preflight.py`、`config/small_live/`、`config/soak_demo/`。
2. **被预注册锁按字节哈希的文件**：`application/claim_plane_adapter.py`、`layer2_factor/derivative_panels.py`、`layer7_evolution/research/{h_hlpos,h_newinfo,h_xrev}.py`、`scripts/research/{h_hlpos_evaluate,h_newinfo_evaluate,h_xrev_evaluate,vol_model_qualify}.py`（锁文件在 `docs/audits/*-preregistration-lock.json`）。
3. **历史证据与其文件名**：`docs/research`、`docs/audits`、`docs/hardening/Phase*_*.md` 等。`live_gate` 仍按 `Phase1*`…`Phase5*` 匹配这些证据，文件名保持原样。
4. **治理文档 ID**：ADR 编号、`HG-*`、`DEC-*`、`CHG-*`、`OI-*`、假设 ID、P5 连续性链。
5. **§2 C 类稳定技术码。**

## 6. 兼容别名

阶段编号路由已改为语义路由。旧路径曾作为隐藏别名保留，**2026-11-03 已删除**：`origin/master` 已完整包含在 `integrated` 中（`integrated..origin/master` 为 0 个提交），不再有独立调用方。`tests/test_api_semantic_routes.py` 守护旧路径返回 404、新路径在 OpenAPI 中。

| 旧路径（已删除） | 新路径 |
|---|---|
| `/api/lifecycle/p3/*` | `/api/lifecycle/*` |
| `/api/research/p1/*` | `/api/research/*` |
| `/api/simulation/p2/*` | `/api/simulation/*`（2026-11-11 全部移除，CHG-2026-11-070） |
| `/api/infra/p4/*` | `/api/infra/*` |
| `POST /api/governance/issue-d7` | `POST /api/governance/production-execution-authorization/issue` |
| `POST /api/governance/revoke-d7` | `POST /api/governance/production-execution-authorization/revoke` |
| `POST /api/governance/evaluate-d8` | `POST /api/governance/production-execution-eligibility/evaluate` |

**响应字段**：同日删除了 master 契约别名，只输出语义字段。

| 语义字段 | 已删除的别名 |
|---|---|
| `intent_gate_passed` | `c07_passed` |
| `execution_authority_passed` | `c08_passed` |
| `production_eligibility_status` | `d8_status` |

`gates_evaluated` 的键名为 `production_authorization` / `intent_gate` / `execution_authority`；前端类型 `d8_result` / `d8_evaluations_count` 改为 `eligibility_result` / `eligibility_evaluations_count`。

**模块别名（保留）**：旧模块路径用 `sys.modules` 指向新模块，导入旧路径得到的是同一个模块对象，常量和状态不会分叉。它们的保留理由与 `origin/master` 无关，不随路由别名删除。

| 旧路径 | 保留原因 | 移除条件 |
|---|---|---|
| `layer7_evolution/research/wave2a.py`、`wave2b.py`、`layer2_factor/v2_panels.py` | §5.2 中被哈希锁定的预注册代码按旧路径导入 | 对应预注册锁被新的 Human Gate 记录替换后 |
| `cli/experiment0.py` | Human Gate 记录、runbook、confirm 提示语引用 `python -m sigforge.cli.experiment0` | exp-0 实验关闭且治理记录不再要求该命令 |

研究 CLI `python -m sigforge.layer7_evolution.research` 的 `--wave2a`…`--wave2d` 开关仍可用，规范写法为 `--regime-mean-reversion` / `--cost-sensitivity` / `--funding-rank-carry` / `--threshold-calibration`。

## 7. 新增命名检查清单

提交前自查：

- [ ] 名称里没有 Phase / Wave / Stage / Task / P0–P5 / EP1 / Bn-In / Ln 等过程标签或层号。
- [ ] 概念已在 §3 中有名字的，用那个名字；没有的，先在 §3 补一行再用。
- [ ] ADR / HG 等 ID 只作为括注引用出现。
- [ ] 改了对外标识（路由、CLI、GET 响应结构）的，已同步 `tests/characterization/golden/`、`frontend/openapi.json`、`frontend/src/generated/`，必要时加兼容别名。

## 8. 遗留命名冲突与待决事项

已处理（2026-10-27 至 2026-11-03）：测试文件改名、数据层 / 研究模块改名、`v2_panels` 改名、master 契约字段双写、注释与知识库清理、`experiment0` 按职责改名、运维脚本与 exit gate 改名（本机在用的 16 个 SigForge 计划任务都不调用这些脚本）。仍未处理的事项如下。

| # | 现状 | 结论 / 依据 | 建议 |
|---|---|---|---|
| 1 | 研究轮次 `R2`–`R4`（`r2_window`、`r3_*`、`r4_*` 脚本）与晋级阶梯 `R4`–`R7`（`promotion/contract.py`、`small_live_readiness.py`）共用 R 编号 | 两套编号都已写入证据与治理记录，`R4` 同时指"第 4 轮研究"和"晋级阶梯第 4 级" | 新写内容时写全称："R2 认证窗口"、"R4 研究轮次"、"晋级 R4 级"；不改既有 ID |
| 2 | `scripts/p5_continuity_{supervisor,verify}.py`、`post_p5_readiness_audit.py`、`p5_*` 测试 | P5 是治理实体名：`config/governance.yaml` 的 `inputs.p5_state_path`、状态值 `P5_FAIL_CLOSED`、`docs/governance/2026-10-26-oi02-annualized-gate-and-p5-decision.md` 与 CLAUDE.md 都按字面量引用 `p5_continuity_supervisor.py init`；链已终止，已归档任务 `SigForge-P5-DailyVerify` 调用该脚本 | 保留（B 类）。开新链时由 Human Gate 记录决定是否改名 |
| 3 | `scripts/phase13_*`、`phase13_*` 测试、`data/*_phase13.db` | phase13 积累已由 HG-AUDIT-1025-10（CHG-2026-10-014）退役，任务 `SigForge-Phase13-Accumulate` 已归档；`phase13` 是退役 v1 面板数据集的标识，数据库文件名、证据和 `campaign_readiness.py` 都绑定这个名字 | 保留（数据集 ID）。退役脚本可在单独的 Human Gate 下删除 |
| 4 | ~~`layer2_forecast/regime_engine_v2.py` 与 `regime_engine_v3.py` 并存~~ | 2026-11-03 已删除 v2。此前判断"v2 仍在分析主路径上"有误：`detect_regime` 等三个函数早已委托 `RegimeEngineV3`，`RegimeEngineV2` 类只剩对比测试使用。调用方改为从 `regime_engine_v3` 导入；`regime_governance` / `sf admin regime-model --engine-type` 改为 `regime_engine_v3`；历史标签的 `source="regime_engine_v2"` 是数据，保留 | — |
| 5 | ~~master 契约别名 `c07_passed` / `c08_passed` / `d8_status`~~ | 2026-11-03 已删除（§6） | — |
| 6 | 拒绝码 `C06_*` / `C08_*`，授权 ID 前缀 `AUTH-D7-` | 已写入 append-only 账本与证据 | 不改 |
| 7 | `application/h03_*.py` | `H03` 是登记的假设 ID；`h03_statistical_inference.PRODUCER_REF` 已写入锁定的 H03 证据（`data/foundation_runs/vs02b-h03/.../inference/*.json`），挪动模块会让该引用悬空；且 CLAUDE.md 禁止重跑 H03 | 保留。若将来重新封存 H03 证据，可整体移入 `application/hypotheses/h03/` 命名空间 |
| 8 | 注释正文中的句中过程叙述（`src` 约 480 处、`tests` 约 460 处、`scripts` 约 120 处） | 括注、行首标签、层号与授权链代号已清理；剩余为句中叙述（"added in Phase 4"）及合法用法（P5 链、通知优先级 P0–P3、`M5` 合同编号、ADR 内条目） | 修改相关代码时顺手改写；不宜批量替换 |
| 9 | `cli/alpha.py`、`regime_label.py` 中的 `D7` / `L6` | 指 ADR-0510 内部条目，不是生产执行授权或记忆层 | 改写时写成 "ADR-0510 D7" 以消除歧义 |
| 10 | `docs/governance/*`、`docs/adr/*`、`docs/hardening/*` 等以代号行文 | 历史记录 / 证据，按规定不改 | 不改 |
| 11 | `/api/data-layers`、hash 路由 `#data-layers` | 显示名已改为"市场数据总览" | 收益低，暂不改 |
| 12 | `scripts/research/rg05_v2_execute.py` 无法编译 | 不是编码问题（文件是合法 UTF-8；`docs/ops/*.md` 也都是 UTF-8，之前看到的乱码来自控制台）。第 162 行有语法错误并引用未定义的 `close_index`。`docs/research/rg-05/2026-09-18-rg05-v2-sequential-research-results.md` §9.1 把它记录为授权前遗留、从未执行、违反冻结成本 / 采样合同的废弃脚本，已由 `rg05_v2_research.py` 取代；OI-05 决定不改动它，只列入 ruff `extend-exclude` | 不修。修好语法会让违约脚本变得可运行，也会改动证据所描述的原始产物 |
