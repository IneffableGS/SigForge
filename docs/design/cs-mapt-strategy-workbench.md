# SigForge 三大策略研究工作台产品化专项 · Phase A 权威设计文档

> **文档状态**：`DESIGN_ONLY`（Phase A 设计交付，**待所有者审阅确认后推进实施**）  
> **核验基线**：`D:\SigForge` · 本地分支 `main`（追踪 `origin/main`，对应 `AGENTS.md` / `docs/ROADMAP.md` 所述正式合入线）· HEAD `f6e2d0dc216e157accdd3a4630e3567ce29074bc` · 工作树干净 · 核查日期 `2026-12-22`  
> **权威规格来源**：`D:\sigforge_research\CS-MAPT-EVT\{00_README,01_ORIGINAL_MODELS,02_FUSION_DESIGN,03_RESEARCH_CONTRACT,04_DEVELOPMENT_PLAN,05_MASTER_INSTRUCTION}.md`（v1.0，SHA256 与 `config/research/cs_mapt_first_pair.json` 一致）  
> **安全与权限声明**：**Research Only（纯离线研究设计）**。本设计不修改任何业务代码、不执行真实研究实验、不开放模拟盘或实盘交易授权、不触碰 Frozen Zone / Evidence Freeze / `S1`/`S2`/`S4` / 大背离策略 / 历史锁文件 / 确认性 Holdout / `P5_FAIL_CLOSED`。

---

## 目录

1. [现状核查与实现缺口矩阵](#1-现状核查与实现缺口矩阵)
2. [三大策略产品定位、数学定义与全量参数字典](#2-三大策略产品定位数学定义与全量参数字典)
3. [机器可读参数 Schema 合同规范（草案）](#3-机器可读参数-schema-合同规范草案)
4. [产品信息架构与 UI/UX 设计](#4-产品信息架构与-uiux-设计)
5. [前后端研究回测技术架构与调用链](#5-前后端研究回测技术架构与调用链)
6. [数据治理、研究安全与保护边界合同](#6-数据治理研究安全与保护边界合同)
7. [分阶段实施计划、受影响文件、验收标准与回滚方案](#7-分阶段实施计划受影响文件验收标准与回滚方案)

---

## 1. 现状核查与实现缺口矩阵

### 1.1 真实仓库基线与不可触碰保护边界

基于对 `D:\SigForge` 仓库源码、治理文件（`AGENTS.md`、`CLAUDE.md`、`DESIGN.md`、`PRODUCT.md`、`docs/ROADMAP.md`、`config/governance.yaml`、`docs/governance/CHANGE-LEDGER.md`）及六份外部研发规格的逐行核验，当前真实基线如下：

1. **Git 与运行时基线**：
   - 正式主仓库 `D:\SigForge` 当前检出分支为 `main`（`HEAD = f6e2d0dc216e157accdd3a4630e3567ce29074bc`），工作树干净。
   - 本地存在运行中的开发/交易服务（`:8000` Python trading demo 运行时、`:3101` Node 探索 API、`:3000` Vite 前端），Phase A 全程零修改、零重启。
2. **最高治理与保护红线（`ZERO_DIFF` / 不可退化）**：
   - **Frozen Zone（CI `BLOCK` 级零 diff）**：`src/sigforge/layer5_execution/`、`src/sigforge/core/config/binance_env.py`、`src/sigforge/core/secrets/`、`src/sigforge/application/live_preflight.py`、`config/small_live/`、`config/soak_demo/`。
   - **架构边上限**：`import_cycle_ceiling.max_largest_scc_size <= 3`（`HG-BATCH-1026D`）；`contracts/` 严禁 import `layer*` 或 `application/`。
   - **Evidence Freeze（`FREEZE-2026-11-05`，有效至 `2027-01-31`）**：所有冻结 AI 决策管线与无资格预测模型（`layer3_*`、`layer4_decision`、`layer6_memory`、`intelligence`、`layer2_forecast/models/{kronos,chronos2,timesfm_runtime,timegpt,ml_direction,event_market,macro}.py`、`regime_router.py`、`regime_engine_v3.py`、`bandit/`、`freqtrade/`）严禁解冻或接入新工作台。
   - **受保护实验实盘策略**：`S1`（`S1-COUNCIL-LOWVOL-1W`）、`S2`（`S2-TSMOM-VT-1W`）、`S4`（`S4-NEWPERP-FADE`）及其签字范围 `docs/governance/2026-11-05-experimental-live-unattended-scope.json` 零改动。
   - **大背离策略唯一身份与保留边界**：经 `config/research/cs_mapt_scope.json`、`src/sigforge/layer7_evolution/research/divergence_reversal_strategy.py` 及 `frontend/src/components/runs/IntradaySpecSection.tsx` 核验，正式 ID 为 `divergence_reversal`（v2.0），经 `intraday_spec` 路径（`#/models/backtests/divergence_reversal`）运行。Phase B 必须 100% 完整保留其入口、配置、回测和既有测试，零退化。
   - **23 份 SHA256 锁定文件（极其关键的架构约束）**：`config/research/cs_mapt_first_pair.json`（规范 JSON SHA256 `7b9e15f95e2d3f2e0aad2866c5738f64f32f07bd1fb97fbfd8e35ecf89c30f40`）按 UTF-8 LF SHA256 锁定了 **20 个核心 Python 源码文件 + 3 个配置/审计文件**，`src/sigforge/application/cs_mapt_preflight.py::check_registered_pair()` 会严格校验其全部为 `MATCH`。因此，**Phase B 不得直接修改这 20 份受锁定的核心 Python 源码**，必须通过新增外围适配层/编排模块（Adapter/Runner）复用其公开原语。
   - **确认性 Holdout 与 `P5_FAIL_CLOSED`**：`>= 2026-12-01T00:00:00Z` 为前瞻锁定区间，任何研究草案与回测严禁越界读取；`P5` 保持 `P5_FAIL_CLOSED`；`EXPERIMENT0_REAL_EXECUTION_ENABLED` 保持 `False`；受保护门禁阈值（`22/50/200/35/3`）零改动。
3. **当前已完成的真实历史研究证据（只读归档，不重放）**：
   - **`CS-MAPT-L1-20261221-01`（`L1-20261221-01` `DONE`，试次 `8`）**：固定 20 币 `[2025-10-27, 2026-09-26)` UTC，168h 主期限下 **0/8 因子通过 BY-FDR ≤ 0.10**；仅 `F1` 展现名义单调性 `+1.000`（`IC=+0.0650`、`RankIC=+0.0453`，OOS 折间不稳）；`F1`/`F7` 高度共线（`Spearman=+0.869`、`VIF=11.38/13.14`）；`F4` 保持 `MISSING_PIT_CLASSIFICATION`。不授权 L2/L3 收益晋级。
   - **`CS-MAPT-NEXT-EVT-RISK-01`（`EV-20261221-01` `DONE`，试次 `3`）**：4,995 小时样本外 1h 方向性尾部校准中，`R03`（EWMA-EVT-GPD）在全部 4 组 `(alpha∈{0.975,0.99} × side∈{+1,-1})` 的 `FZ0` 适当评分上 20/20 标的优于 `R02` 经验 ES 与 `R00` 固定 10% 预算；但**空头侧存在超限聚集**，且 **≥24h 空头递归 FHS 出现尾部方差放大退化**（已在 `run_cs_mapt_evt_risk_v2.py` 默认关闭 ≥24h FHS）；日线 500d EVT 维持 `BLOCKED_INSUFFICIENT_TAIL_SAMPLES`。
   - **`CS-MAPT-PAIR-20261220-01`（0 试次）**：17 项正式绑定当前为 `0/17`（5 项工程就绪 / 11 项外部历史证据阻塞 / 1 项待所有者签字），`cs_mapt_first_pair_owner.json` 与 `cs_mapt_l2_owner.json` 均不存在。
   - **`CS-MAPT-NEXT-INTRA-01`（0 试次）**：因缺固定 L2 假设成本表与敏感性网格、完整绑定输入清单及签字 L2 不可晋级合同，保持 `NOT_EXECUTED / BLOCKED`。
   - **`CS-MAPT-NEXT-PROB-REGIME-01`（0 试次）**：因尚无通过 G3/G4 的基础 Alpha 且无未污染样本，保持 `BLOCKED`。

---

### 1.2 全维度实现与缺口矩阵

> 状态定义沿用 `DESIGN.md` / `03_RESEARCH_CONTRACT.md`：`IMPLEMENTED`（已完整实现并接线）| `PARTIALLY_IMPLEMENTED`（组件存在但未接线或功能不全）| `DESIGN_ONLY`（仅有规格设计）| `DEFECTIVE`（存在经源码核验的接口/逻辑缺陷）| `BLOCKED`（受外部数据或前置研究门禁阻塞）。

| 能力域 | 真实源码位置 | 当前状态 | 真实实现事实 | 关键缺口与阻塞 |
|---|---|---|---|---|
| **八因子核心计算（F1–F8）** | `src/sigforge/layer2_factor/multiscale.py`（SHA 锁定） | `PARTIALLY_IMPLEMENTED` | 已实现 `F1`–`F8`、`F8_signed`、`rank`/`winsor_z` 标准化、60d 滞后 OLS 残差 `F3`、Leave-one-out `F4`、taker 参与度 `F6`、有符号效率比 `F7`、波动漂移 `F8`。 | ① 窗口 `WINDOWS_HOURS`、OLS 窗口 `60/40`、`RVOL_HISTORY=20` 全部硬编码；② `F4` 缺 PIT 历史板块分类表（`MISSING_PIT_CLASSIFICATION`）；③ `F3`/`BN` 强制 `DAILY_SEALS`，静态回看不可用。 |
| **L1 因子统计闭环** | `layer2_factor/cs_mapt_l1.py` + `application/cs_mapt_l1_job.py` + `api/bridge_research_authoring.py` | `IMPLEMENTED`（仅固定合同） | 已接入 `research_authoring.KINDS["cs_mapt_l1"]`、`/api/research/cs-mapt/l1*`、Moving-Block Bootstrap、BY-FDR、VIF/条件数与分折 Purging。 | `POST /api/research/cs-mapt/l1` 不接受自定义因子/窗口/标准化参数，锁死在单一 `cs_mapt_l1_first_batch.json`；前端仅展示文本记录链接，无图表与可视化分析。 |
| **CS-MAPT-CS 目标与变体** | `layer7_evolution/research/cross_sectional_momentum.py`（SHA 锁定） | `PARTIALLY_IMPLEMENTED` | 已实现 `A00_CASH`/`A00`/`A01`/`A02`/`A03`/`A04`/`A05`/`A06`/`A07`/`A07_ER`/`A07_GROUPS`，`LO`/`LS`/`BN`/`REGIME`，`equal`/`inverse_vol`，`absolute_filter`，20%/35% 滞回，7d 到期，单币 25% 上限，Beta 中性裁剪 `<=0.05`。 | ① 滞回 `20%/35%`、`MAX_DAYS=7`、`SYMBOL_CAP=0.25`、`BETA_LIMIT=0.05` 及因子权重 `_FACTOR_WEIGHTS` 硬编码，不支持用户自定义因子组合权重与归一化；② `cs_mapt_pair_job.py` 仅硬编码运行 `A00-LO` 与 `A02-LS`（D1/D2），其余变体未接入任何 Job/API。 |
| **CS-MAPT-INTRA 三时钟与结构择时** | `intraday_momentum.py`、`intraday_structure_timing.py`、`volume_profile.py`、`virtual_signals.py` | `PARTIALLY_IMPLEMENTED`（仅库级组件） | 已完整实现 4h/1h/15m 三时钟选币（`TSMOM`/`CSMOM`/`STRUCTURE`）、`APPROX_VP`/`TRADE_VP` 70% 价值区、三态波浪状态机（`FIXED_2R`/`STRUCTURE`/`ATR_TRAIL`）、因果 `VirtualTracker` 与 Gianluca 5/6 分对照。 | ① **无独立 Python Job 与 HTTP API 入口**，未接入 `research_authoring` 与 `research_runs`；② 缺少完整日内多币回测驱动循环（连接 `select_intraday` + `StructureTiming` + `VirtualTracker` + `_EventAccount`）；③ 历史真实逐笔 `TRADE_VP` 与 15m/1m mark 存在缺口，当前仅 `APPROX_VP` 在 20 币已恢复分钟上具备探索数据基础。 |
| **市场状态、BOCPD 与衍生品** | `market_context.py`、`gianluca_wave_expectancy/regime.py`、`cs_mapt_suite.py:CausalBOCPD` | `DEFECTIVE` / `BLOCKED` | 已实现 ATR14 200-bar 百分位、24h ER、市场宽度、两套 NIG-BOCPD、`derivatives_at` 骨架。 | ① 存在两套参数默认值冲突的 BOCPD 实现（详见 §1.3）；② `market_context.py:145` 中 `cvd`/`book_depth` 硬编码 `None`；③ 历史 PIT OI/实时盘口深度缺失；④ 未接入任何工作台 API。 |
| **概率预测与净期望** | `layer7_evolution/research/net_expectancy.py`（SHA 锁定） | `PARTIALLY_IMPLEMENTED` / `BLOCKED` | 已实现 `ForecastKey`、`SignalFeatures`、`NetLabel`、`realize_label`、`fit_forecaster`（`empirical`/`ridge`/`logistic`）、块自助法 SE、`diagnose_forecasts`（Brier/LogLoss/Pinball/校准斜率截距）。 | ① 未接入任何 Job/API；② `cs_mapt_suite.py:evaluate_probability_overlay` 存在状态码匹配 Bug（见 §1.3）；③ Ridge `alpha=1.0`、Logistic `C=1.0`、分位数 `(0.05,0.50,0.95)` 硬编码；④ 受 G3/G4 前置门禁阻塞（无通过基础 Alpha）。 |
| **EWMA-EVT-GPD 与联合场景** | `tail_risk.py`、`tail_scenarios.py`、`risk_dependence.py`、`scripts/research/run_cs_mapt_evt_risk_v2.py` | `PARTIALLY_IMPLEMENTED` | 已实现 1h 线性收益 EWMA-GPD（`TailRiskConfig` 10 项参数）、无裁剪 MLE 与多头解析截断积分、10 态 `TailStatus`、`evt_notional_cap`、多期限 `historical_scenarios`、`FallbackPolicy`、`calibrate_tail`、`dependence_snapshot`。 | ① 仅通过独立 CLI 脚本运行（`EV-20261221-01`），未接入 `research_authoring` 与前端工作台；② `cs_mapt_suite.py` 消费 `historical_scenarios` 与 `evt_notional_cap` 存在 2 处真实缺陷（见 §1.3）；③ 日线 500d EVT 永久样本不足（`BLOCKED_INSUFFICIENT_TAIL_SAMPLES`），≥24h 递归 FHS 退化默认关闭。 |
| **双 Alpha 融合、双账本与组合风险** | `planned_risk.py`（SHA 锁定）、`dual_alpha_netting.py`、`sleeve_attribution.py`、`cs_mapt_suite.py:DualAlphaCoordinator` | `PARTIALLY_IMPLEMENTED`（仅库级组件） | 已实现 `RiskBudget`、`allocate_increases`、精确步长净额指令、零费内部过账、部分成交比例分摊、外部资金费净头寸分摊、`reconciliation_report()` 与 `incremental_es`。 | ① **无端到端融合回放 Job 与 API**；② `DualAlphaCoordinator` 未与 `TimeVaryingEventAccount` 闭环串联；③ 缺通过 G3–G6 的子策略与未污染样本，默认禁用激活。 |
| **严格执行账户与时变成本** | `shared_capital_portfolio.py`、`shared_events.py`（SHA 锁定）、`paired_execution_adapter.py` | `IMPLEMENTED`（仅 CS 四臂配对） | 已实现 `DELAYED_OPEN_IOC/3`、1×/2× 成本、1m/2m 延迟、逐币时变规则/费率/分档保证金（`TimeVaryingEventAccount`）、三折独立现金账本与 $\theta_1/\theta_2/\theta_3$ 主统计。 | ① `cs_mapt_pair_job.py` 的 L3 绑定受 11 项外部历史证据与 1 项所有者签字阻塞（0/17）；② L2 假设成本模式仅支持固定 `A00/A02` 四臂，未泛化至 CS 变体、INTRA 或 EVT 融合。 |
| **后端研究 API 与鉴权桥** | `api/bridge_research_authoring.py`、`api/bridge_observation.py`、`application/cs_mapt_preflight.py` | `PARTIALLY_IMPLEMENTED` | 已有 `/api/research/cs-mapt/{readiness,first-pair,l1*,pairs*}`；Node 路由由 `vite.config.ts` 正则与 `bridge_observation.py` 清晰隔离。 | 缺少三套策略的目录/参数 Schema、草案持久化/版本对比、无收益预检、L1/L2/L3 参数化提交与结果对比 API。 |
| **Node API 服务边界** | `server.ts`、`server/strategyBuilderRoutes.ts`、`server/strategyBacktestEngine.ts` | `IMPLEMENTED`（独立探索域） | 负责公开行情观察、Market Intelligence Workbench、独立自然语言 DSL 探索（`strategy-builder`）与 M4R 归档研究。 | **架构约束**：Node 严禁承接 CS-MAPT 三大策略的正式研究回测引擎，避免制造重复回测引擎与双套统计口径。 |
| **前端策略构建与回测工作台** | `frontend/src/components/research/ResearchScopeWorkbench.tsx`、`StrategyResearchView.tsx`、`IntradaySpecSection.tsx`、`GianlucaWaveConfigPanel.tsx` | `PARTIALLY_IMPLEMENTED`（严重缺口） | 已实现 `core`/`history` 范围切换、大背离 `divergence_reversal` 入口、只读 `FirstPairPanel`、静态审计摘要卡片；同时已有成熟的 `IntradayParamField`、`GianlucaWaveConfigPanel`、`StrategyEquityChart`、`RunRecordList` 等可复用组件。 | **三大策略目前仅为 `ResearchScopeWorkbench` 中 3 条静态 `<details>` 文字折叠项**，完全缺失：独立工作台入口、数学公式/因子说明、参数表单/权重归一化、预设/版本/对比、敏感性分析、任务进度/日志与多维结果/归因/融合贡献可视化。 |

---

### 1.3 源码实证的 6 项前后端断链与跨模块缺陷（Phase B 必修复）

以下缺陷均经直接阅读源码实证，必须在 Phase B 实施前通过外围适配层或非锁定文件修复，严禁让前端暴露无法被后端真实消费的伪参数：

| 编号 | 缺陷位置（精确到行） | 真实问题 | 影响与修复策略 |
|---|---|---|---|
| **GAP-01** | `src/sigforge/layer7_evolution/research/cs_mapt_suite.py:405` vs `intraday_momentum.py:58` | `evaluate_intra_sleeve` 默认参数 `model="INTRA_CSMOM"`，但 `select_intraday` 仅接受 `("TSMOM", "CSMOM", "STRUCTURE")`，直接调用抛出 `ValueError("INVALID_INTRADAY_CLOCK_OR_MODEL")`。 | 统一规范枚举为 `"TSMOM"` / `"CSMOM"` / `"STRUCTURE"`，在 `cs_mapt_suite.py`（非 SHA 锁定文件）修复默认值。 |
| **GAP-02** | `src/sigforge/layer7_evolution/research/cs_mapt_suite.py:225-228` vs `net_expectancy.py:547,644` | `evaluate_probability_overlay` 校验 `forecaster.status != "OK"` 和 `fc.status != "OK"`，但 `net_expectancy.py` 成功拟合态为 `"FITTED"`、预测态为 `"UNCALIBRATED"`，开启 `enable_probability_gate=True` 时恒返回 `BLOCKED_NO_CALIBRATED_MODEL`。 | 修复 `cs_mapt_suite.py`（或新增 `cs_mapt_evt_runner.py`）状态机：仅当显式完成验证集校准（新增校准包装器并附 `calibration_receipt`）后才允许通过门禁；未校准态明确返回 `BLOCKED_UNCALIBRATED_FORECAST`。 |
| **GAP-03** | `src/sigforge/layer7_evolution/research/cs_mapt_suite.py:317` vs `tail_scenarios.py:68-86` | `evaluate_tail_risk_overlay` 执行 `scen.es if scen.status == "OK" else None`，但 `HistoricalScenarios` 无 `.status` 属性，会抛出未捕获的 `AttributeError`。 | 修复为校验 `scen.is_current() and math.isfinite(scen.es)`。 |
| **GAP-04** | `src/sigforge/layer7_evolution/research/cs_mapt_suite.py:102-105` vs `tail_risk.py:529` | `SuiteFeatureFlags` 允许 `single_symbol_es_budget <= 0.25`、`max_leverage_cap <= 5.0`，而 `evt_notional_cap` 硬限 `0 < es_budget <= 0.01` 且 `0 < leverage_cap <= 1.0`，超限返回 `None` 静默阻断。 | 参数 Schema 强制对齐下限约束：`single_symbol_es_budget ∈ (0, 0.01]`、`max_leverage_cap ∈ (0, 1.0]`，前后端校验完全一致。 |
| **GAP-05** | `gianluca_wave_expectancy/regime.py:86-91` vs `market_context.py:59-60` vs `cs_mapt_suite.py:127-133` | 三处 NIG-BOCPD 默认值分裂：`hazard_lambda`（`60` vs `100` vs `1/0.01=100`）、`prior_alpha`（`2.0` vs `2.0` vs `1.0`）、`max_run_length`（`240` vs `240` vs `250`）、`changepoint_k`（无 vs `3` vs `5`）。 | 在 CS-MAPT 参数合同中统一以 `02_FUSION_DESIGN.md` 与 `market_context.py` 为基线：`hazard_lambda=100`（`hazard=0.01`）、`prior_mu=0`、`prior_kappa=1`、`prior_alpha=2`、`prior_beta=1e-4`、`max_run_length=240`、`changepoint_k=3`，并由同一参数化适配器注入。 |
| **GAP-06** | `cs_mapt_suite.py:88-94`、`cs_mapt_l1_job.py`、`cs_mapt_pair_job.py` | `SuiteFeatureFlags.enable_kelly`、`enable_dual_alpha_fusion` 无消费分支；`enable_serial_loss_filter` 仅透传未接入 `VirtualTracker`；L1/Pair Job 不接收任何前端自定义参数。 | Phase B 严格执行「后端未消费不开放编辑」原则：凡未在 Runner 真实消费的开关标为 `EVIDENCE_GATED_OFF` 或 `DATA_BLOCKED`；需要消费的参数全部经新 Runner 参数化接线。 |

---

## 2. 三大策略产品定位、数学定义与全量参数字典

### 2.1 参数治理状态枚举（杜绝前端伪参数）

所有进入统一 Schema 的参数必须显式声明唯一治理状态，前端按状态渲染不同交互控件与徽章：

| 状态枚举 | 含义与交互行为 | 是否消费于后端 |
|---|---|---|
| `EDITABLE_IN_DRAFT` | 草案阶段自由编辑，参与实时校验与 `spec_sha256` 计算，提交后由 Python Runner 真实消费。 | 是（100% 消费） |
| `EDITABLE_WITH_NEW_TRIAL` | 可编辑，但修改会改变研究合同边界（如周期、样本窗、模型家族），保存即生成新版本与新试次预算预估。 | 是（100% 消费） |
| `DERIVED_READONLY` | 后端依据其他参数自动推导（如 `half_life_bars`、`embargo_hours`、`canonical_spec_sha256`、`n_trials_estimated`），前端只读展示。 | 派生输出 |
| `DATA_BLOCKED` | 后端算法已实现，但当前缺乏合法历史数据（如 `F4` 板块、`TRADE_VP` 逐笔、`OI`/`CVD`、日线 500d EVT），控件锁定禁用并展示具体阻塞码与恢复条件。 | 仅数据就绪后解锁 |
| `EVIDENCE_GATED_OFF` | 后端有算法但尚缺 G3–G7 样本外统计支持（如 `REGIME` 切换、概率硬门禁、EVT 实仓缩放、Kelly、连败过滤、≥24h 递归 FHS、双 Alpha 融合激活）；默认强制 `False`，仅在明确勾选「受控消融对照模式」并记录独立试次时允许设为实验臂，且严禁作为默认基线。 | 消融模式消费 / 默认关闭 |
| `GOVERNANCE_LOCKED` | 受 `03_RESEARCH_CONTRACT.md` / `AGENTS.md` 硬锁定的安全常量（如 `holdout_cutoff_utc = 2026-12-01`、`authorizes_orders = False`、`retries = 0`、`min_bootstrap_draws >= 2000`），前端只读呈现不可覆盖。 | 强制守卫 |

---

### 2.2 策略一：`CS-MAPT-CS`（截面多因子动量策略）

#### A. 策略原理与核心数学公式
- **研究假设**：高流动性永续合约的相对收益、波动率调整动量及剥离市场 Beta 后的残差动量在 2–7 日维度上可能具有截面延续性；通过进出滞回带（Buffer）抑制高换手，并采用独立因果残差、风险分层与真实成本约束进行对照评估。
- **核心数学公式**（核验自 `multiscale.py`、`cross_sectional_momentum.py`、`cs_mapt_l1.py`、`paired_execution_adapter.py`）：
  1. **波动率调整标准化动量**：
     $$M_i^{(h)}(t) = \frac{\sum_{j=0}^{h-1} r_{i,t-j}}{\sqrt{\sum_{j=0}^{h-1} r_{i,t-j}^2} + \epsilon}, \quad r_{i,\tau}=\ln\frac{P_{i,\tau}}{P_{i,\tau-1}}, \quad \epsilon=10^{-12}$$
  2. **截面标准化（逐时点无全样本泄漏）**：
     - 秩百分位（默认 `rank`）：$Z_i^{\text{rank}} = \frac{2\bar{R}_i - N - 1}{N - 1} \in [-1, 1]$（平局取平均秩，合成采用精确整数分子 `mean_rank_score` 保留数学平局）。
     - 缩尾标准分（对照 `winsor_z`）：5%/95% 缩尾后 $(x_i - \bar{x})/s_{ddof=1}$。
  3. **Crypto 八因子定义与角色分层**：
     - `F1`（核心 Alpha）：$\text{mean}(Z(M_{24h}), Z(M_{72h}), Z(M_{120h}))$
     - `F2`（动量加速度，Alpha/去冗余对照）：$Z(M_{24h}(T) - M_{24h}(T-24h))$（非重叠相邻窗）
     - `F3`（因果残差动量，独立 Alpha）：对每个 $\tau$ 使用严格早于 $\tau$ 的 60D（最少 40D）日收益拟合 $r_i = \hat{a}_{i,\tau-1} + \hat{b}_{i,\tau-1} r_m$，计算 OOS 残差 $\varepsilon_{i,\tau} = r_{i,\tau} - \hat{a}_{i,\tau-1} - \hat{b}_{i,\tau-1} r_{m,\tau}$，取 $\text{mean}(Z(\sum_{7d}\varepsilon), Z(\sum_{30d}\varepsilon))$（自身基准标 `SELF_BENCHMARK`）
     - `F4`（板块相对动量，**当前 `DATA_BLOCKED`**）：剔除目标币 $i$ 后的同业标准化均值差（至少 3 个同业成员，多标签按权归一），`MISSING_PIT_CLASSIFICATION`
     - `F5`（慢速趋势背景）：$\text{mean}(Z(M_{720h}), Z(M_{2160h}))$
     - `F6`（成交参与度，确认特征）：$\text{mean}_{h\in\{4,24\}}\left[\left(\frac{2 V^{\text{taker\_buy}}_{h}}{V_h}-1\right)\cdot\frac{V_h}{\text{median}_{20}(V^{\text{prev}}_h)}\right]$（仅消费交易所 `taker_buy_volume`）
     - `F7`（路径效率，确认/方向特征）：$\text{mean}_{h\in\{24,72\}}\left[\text{sign}(M_h)\cdot\frac{|P_t - P_{t-h}|}{\sum_{j=0}^{h-1}|P_{t-j}-P_{t-j-1}|}\right]$（与 `F1` 高度共线，禁止机械叠加）
     - `F8`（波动率状态漂移，风险特征）：$\left|\ln\frac{\sigma_{24h}+\epsilon}{\sigma_{168h}+\epsilon}\right|$；仅在 `A05`/`A06` 历史对照中使用有符号定义 `signed_stability` $= M_{24h}/(1 + \text{F8})$
  4. **进出滞回选币与权重**：
     - 进入名额 $k_{\text{enter}}=\lceil q_{\text{enter}}\cdot N \rceil$（默认 $0.20$），保留名额 $k_{\text{retain}}=\lceil q_{\text{retain}}\cdot N \rceil$（默认 $0.35$），须满足 $N\ge 5$ 且 $2 k_{\text{retain}}\le N$。
     - 权重：$w_i = d_i \cdot \min\left(w_{\max}, \frac{m_i}{\sum_j m_j}\right)$，其中等权 $m_i=1$、逆波动率 $m_i = 1/\sigma_{24h,i}$，超限剩余额度留现金不重分配。
     - `BN`（Beta 中性）：若 $|\sum w_i \hat{\beta}_i| > \beta_{\lim}$（默认 $0.05$），按比例缩减主导腿使组合 Beta 落入限额并输出估计误差三角上界 $\sum |w_i|\cdot \text{SE}(\hat{\beta}_i)$。
  5. **L2/L3 配对主统计量**：
     - $\theta_1 = \frac{\sum L_{\text{cand}}}{\sum N_{\text{cand}}}$，$\theta_2 = \theta_1 - \frac{\sum L_{\text{eq}}}{\sum N_{\text{eq}}}$，$\theta_3 = \overline{r_{\text{cand},d} - r_{\text{eq},d}}$，采用共同时间块移动自举（$b=8\text{d}, 2000$ 次）与 BY-FDR 校正。

#### B. `CS-MAPT-CS` 全量参数字典

| 参数唯一 ID | 中英文名称 | 数学含义 | 类型 | 默认值 | 单位 | 合法范围 / 步长 | 依赖 / 互斥 / 联动校验 | 数据源与预热要求 | 状态 | 后端实际消费位置（文件:对象:字段） |
|---|---|---|---|---|---|---|---|---|---|---|
| `cs.research_mode` | 研究层级 / Research Mode | L1 因子统计 / L2 假设成本探索 / L3 正式经济回放 | `enum` | `"L1"` | — | `["L1","L2","L3"]` | 切换模式联动启用/隐藏成本与签字绑定区块；L3 须 17/17 绑定齐备 | L1: 闭合价格; L2: +假设成本签字; L3: +11 项外部历史证据 | `EDITABLE_WITH_NEW_TRIAL` | `cs_mapt_l1_job.py` / `cs_mapt_pair_job.py` / 新 `cs_mapt_cs_runner.py` |
| `cs.model_variant` | Alpha 模型变体 / Alpha Model | 因子组合与基线对照标识 | `enum` | `"A07"` | — | `["A00_CASH","A00","A01","A02","A03","A04","A05","A06","A07","A07_ER","A07_GROUPS","CUSTOM_WEIGHTED"]` | `A00`/`A00_CASH` 互斥 `absolute_filter=True`、`weighting="inverse_vol"`、`variant="BN"`；`A05`/`A06`/`A07_GROUPS` 依赖 `F4` 且需开启 `enable_eight_factors`；`CUSTOM_WEIGHTED` 仅由新适配层消费 | `A04`/`A07*` 需 `DAILY_SEALS` + ≥60d; `A05`/`A06`/`A07_GROUPS` 需 90d(2161h)+`F4`+`taker_buy` | `EDITABLE_WITH_NEW_TRIAL` | `cross_sectional_momentum.py:generate_targets(model=...)` & 新 `cs_mapt_cs_runner.py` |
| `cs.portfolio_variant` | 组合多空形态 / Portfolio Variant | 多头 / 多空 / Beta 中性 / 状态切换 | `enum` | `"LS"` | — | `["LO","LS","BN","REGIME"]` | `BN` 要求多空双腿非空且必须具备 `DAILY_SEALS` 与有效 `beta`/`beta_se`；`REGIME` 依赖 `enable_regime_switch`（当前 `EVIDENCE_GATED_OFF`） | `BN` 需 ≥60d 日封存与基准 `BTCUSDT` | `EDITABLE_WITH_NEW_TRIAL`（`REGIME` 项 `EVIDENCE_GATED_OFF`） | `cross_sectional_momentum.py:generate_targets(variant=...)` |
| `cs.standardization` | 截面标准化方式 / Cross-Section Standardization | 逐日截面映射方式 | `enum` | `"rank"` | — | `["rank","winsor_z"]` | `rank` 走精确整数秩聚合 `mean_rank_score`；`winsor_z` 走 5%/95% 缩尾 Z-score | ≥2 个有效非退化资产 | `EDITABLE_IN_DRAFT` | `multiscale.py:compute_factor_frame(standardization=...)` |
| `cs.benchmark_symbol` | 残差与 Beta 基准 / Benchmark Symbol | `F3` 滞后 OLS 与 `BN` 暴露估计的市场基准 | `enum` | `"BTCUSDT"` | — | 资产池内白名单（默认 `"BTCUSDT"`，可选 `"ETHUSDT"`） | 必须在资产池中存在；基准自身在 `F3` 标记 `SELF_BENCHMARK` 不参与含 `F3` 排名 | 基准完整小时历史 + ≥40d 日收益非退化方差 | `EDITABLE_IN_DRAFT` | `multiscale.py:compute_factor_frame(benchmark=...)` |
| `cs.factors.enabled` | 启用的因子集合 / Enabled Factors | 参与 L1 统计或 `CUSTOM_WEIGHTED` 合成的因子白名单 | `array<enum>` | `["F1","F3"]`（L1 默认 `CORE_FACTORS` 8 项） | — | `["csmom_5d","F1","F2","F3","F4","F5","F6","F7","F8","F8_signed"]` | 当 `model_variant!="CUSTOM_WEIGHTED"` 且 `research_mode!="L1"` 时按模型固定映射只读；选 `F4` 自动提示 `DATA_BLOCKED`；同时选 `F1` 与 `F7` 触发高共线性警示（Spearman=0.869） | `F5` 需 2161h、`F6` 需 504h+`taker_buy_volume`、`F3` 需 60d+日封存、`F4` 需 PIT 板块 | `EDITABLE_IN_DRAFT`（`F4` 为 `DATA_BLOCKED`） | `cs_mapt_l1.py:evaluate_l1_study(factors=...)` & 新 `cs_mapt_cs_runner.py` |
| `cs.factors.weights` | 因子自定义权重向量 / Custom Factor Weights | `CUSTOM_WEIGHTED` 模式下的正整数权重比例 $w_k$ | `map<fid, int>` | `{"F1":50,"F3":50}` | `%`（内部归一为互质正整数） | 单项 `[0, 100]` 步长 `1`，已启用因子之和强制归一 `=100` | 仅当 `model_variant=="CUSTOM_WEIGHTED"` 可编辑；`F8` 无符号不得直接赋方向权重（须显式选 `F8_signed`）；缺任一已赋权因子禁止静默重分配权重 | 同 `cs.factors.enabled` | `EDITABLE_IN_DRAFT` | 新 `cs_mapt_cs_runner.py`（调用 `mean_rank_score(values, n, weights)`） |
| `cs.factors.enable_eight_factors` | 八因子全量开关 / Enable Eight-Factor Suite | 允许运行 `A05`/`A06`/`A07_GROUPS` 的治理开关 | `bool` | `false` | — | `true \| false` | 默认 `false`；开启仍受 `F4` `MISSING_PIT_CLASSIFICATION` 阻断，除非绑定合规 PIT 板块文件 | 需带 `effective_from_ms`/`available_at_ms` 的 `SectorMembership` 文件 | `EVIDENCE_GATED_OFF` / `DATA_BLOCKED` | `cs_mapt_suite.py:SuiteFeatureFlags.enable_eight_factors` |
| `cs.factors.windows_hours` | 八因子计算窗口（只读锚点）/ Factor Windows | `F1(24/72/120)`, `F2(24/48)`, `F3(168/720)`, `F4(24/168)`, `F5(720/2160)`, `F6(4/24)`, `F7(24/72)`, `F8(24/168)` | `map<fid, array<int>>` | 见 `WINDOWS_HOURS` | `h` | 锁定（由 `multiscale_hourly/4` 锚定） | `cs_mapt_first_pair.json` 锁定 `multiscale.py` SHA；仅在 Phase B 另立 `multiscale_parametric` 适配器时开放有限预登记邻域（如 4d/6d 对照） | 对应窗口完整闭合 1h 柱，禁止跨缺口 | `GOVERNANCE_LOCKED`（邻域对照单列） | `multiscale.py:WINDOWS_HOURS`（L35–44） |
| `cs.factors.csmom_lookback_hours` | 简单截面动量回看窗口 / CSMOM Lookback | `A01`/`A02` 端点对数涨幅回看（支持 4d/5d/6d 预登记邻域） | `int` | `120` | `h` | `{96, 120, 144}`（对应 4d/5d/6d） | L3 首对提案锁死 `120`；L2 邻域敏感性允许 `{96, 120, 144}` 并计入独立试次 | `lookback_hours + 1` 根连续闭合 1h 柱 | `EDITABLE_WITH_NEW_TRIAL`（L3 `GOVERNANCE_LOCKED`） | `multiscale.py:log_return_120h` & 新 `cs_mapt_cs_runner.py` |
| `cs.factors.beta_history_days` | 残差 OLS 训练窗 / Beta History Window | `F3` 滞后 OLS 回归最大/最小日观测数 | `int` / `int` | `60` / `40` | `d` | 锁定 `60` / `40`（`MIN_BETA_HISTORY <= BETA_HISTORY`） | 绑定 `multiscale_hourly/4` | 连续日封存 `DailyClose` | `GOVERNANCE_LOCKED` | `multiscale.py:BETA_HISTORY, MIN_BETA_HISTORY`（L29–30） |
| `cs.factors.rvol_history_buckets` | RVOL 中位数基线桶数 / RVOL Baseline Buckets | `F6` 成交量相对中位数的历史非重叠桶数 | `int` | `20` | 桶 | 锁定 `20` | 依赖 `taker_buy_volume` | `(20+1)*24 = 504` 根连续 1h 柱 | `GOVERNANCE_LOCKED` | `multiscale.py:RVOL_HISTORY`（L31） |
| `cs.factors.min_sector_peers` | 板块最少同业数 / Min Sector Peers | `F4` Leave-one-out 板块计算最低同业成员数 | `int` | `3` | 币 | 锁定 `3` | 低于 3 个成员不静默重归一 | PIT 板块分类表 | `DATA_BLOCKED` | `multiscale.py:MIN_SECTOR_PEERS`（L32） |
| `cs.selection.entry_quantile` | 入围分位阈值 / Entry Quantile | 新开多/空截面排名前/后分位占比 | `float` | `0.20` | 比例 | `[0.10, 0.35]` 步长 `0.05`（锁定引擎默认 `0.20`） | 必须满足 `entry_quantile <= retain_quantile` 且 `2 * ceil(retain_quantile * N) <= N`；L3 首对提案锁死 `0.20` | `N >= 5` | `EDITABLE_WITH_NEW_TRIAL`（L3 `GOVERNANCE_LOCKED`） | `cross_sectional_momentum.py:_rank_sides`（L187）& 新 `cs_mapt_cs_runner.py` |
| `cs.selection.retain_quantile` | 滞回保留分位阈值 / Retain Buffer Quantile | 已有同向持仓继续保留的分位缓冲带 | `float` | `0.35` | 比例 | `[0.20, 0.45]` 步长 `0.05`（锁定引擎默认 `0.35`） | `retain_quantile >= entry_quantile`；Buffer 不阻止风险退出或到期退出 | `N >= 5` | `EDITABLE_WITH_NEW_TRIAL`（L3 `GOVERNANCE_LOCKED`） | `cross_sectional_momentum.py:_rank_sides`（L187）& 新 `cs_mapt_cs_runner.py` |
| `cs.selection.weighting` | 截面权重方案 / Cross-Section Weighting | 等权或 24h 逆波动率加权 | `enum` | `"equal"` | — | `["equal","inverse_vol"]` | `A00`/`A00_CASH` 仅允许 `"equal"`；`inverse_vol` 依赖有效 `sigma_24h > 1e-12` | 完整 24h 非退化收益 | `EDITABLE_IN_DRAFT` | `cross_sectional_momentum.py:generate_targets(weighting=...)` |
| `cs.selection.absolute_filter` | 绝对方向过滤 / Absolute Direction Filter | 仅保留与过去 120h 对数收益同向的候选 | `bool` | `false` | — | `true \| false` | `A00`/`A00_CASH` 强制 `false` | 120h 闭合价格 | `EDITABLE_IN_DRAFT` | `cross_sectional_momentum.py:generate_targets(absolute_filter=...)` |
| `cs.holding.rebalance_hours` | 调仓时钟周期 / Rebalance Cadence | 截面信号决策间隔 | `int` | `24` | `h` | `{24}`（4h 仅作风险监控或独立预登记对照） | UTC 00:01 决策，基于截至 UTC 00:00 的完整小时柱 | 完整 1h 闭合桶 | `GOVERNANCE_LOCKED` | `paired_replay.py:91`、`cs_mapt_first_pair.json:233` |
| `cs.holding.max_holding_hours` | 最长持仓期限 / Max Holding Hours | 首次开仓成交起强制退出时长（加仓不重置） | `int` | `168` | `h` | `{24, 72, 168}`（对应 `HORIZONS["CS"]`） | 须与 `exit_rule` 及 `NetLabel` 期限严格一致 | 同 `holding_contract.py` | `EDITABLE_WITH_NEW_TRIAL` | `holding_contract.py:HORIZONS["CS"]`、`target_instructions.py:daily_instructions` |
| `cs.holding.exit_rule` | 退出合同 / Exit Rule | 滞回排名退出或固定持有期限退出 | `enum` | `"RANK_BUFFER"` | — | `["RANK_BUFFER","FIXED"]` | `FIXED` 仅在到达 `scheduled_exit_ms` 时按 `TIME_EXIT` 退出 | 同 `holding_contract.py` | `EDITABLE_WITH_NEW_TRIAL` | `holding_contract.py:EXIT_RULES["CS"]`、`target_instructions.py:daily_instructions` |
| `cs.sizing.gross_scalar` | 组合目标总暴露缩放系数 / Gross Target Scalar | 目标名义总权重乘子（如首对提案 `0.08`） | `float` | `0.08`（首对）/ `1.00`（满预算对照） | 倍数 | `[0.05, 1.00]` 步长 `0.01` | 受 `risk.max_gross` 与 `risk.max_symbol` 共同截断；L3 首对提案锁死 `0.08` | 无额外数据 | `EDITABLE_IN_DRAFT`（L3 `GOVERNANCE_LOCKED`） | `paired_momentum.py:61` & 新 `cs_mapt_cs_runner.py` |
| `cs.sizing.symbol_cap` | 单币最大权重上限 / Single-Symbol Weight Cap | 单个合约最大名义权益占比 | `float` | `0.25` | 比例 | `[0.05, 0.25]` 步长 `0.01` | 须 `<= risk.max_symbol`（硬上限 `0.25`） | 无额外数据 | `EDITABLE_IN_DRAFT` | `cross_sectional_momentum.py:SYMBOL_CAP`、`planned_risk.py:RiskBudget.max_symbol` |
| `cs.sizing.beta_limit` | 组合净 Beta 上限 / Max Abs Portfolio Beta | `BN` 变体容许的净市场 Beta 绝对值 | `float` | `0.05` | Beta | `[0.01, 0.05]` 步长 `0.01` | 仅当 `portfolio_variant=="BN"` 生效 | `DAILY_SEALS` + `beta`/`beta_se` | `EDITABLE_IN_DRAFT` | `cross_sectional_momentum.py:BETA_LIMIT`、`planned_risk.py:RiskBudget.max_abs_beta` |
| `cs.universe.parent_pool` | 父资产池与流动席位 / Parent Pool & Liquid Slots | 父池成员来源、活跃席位数与 24h 最低成交额 | `object` | `fixed_20` / `slots=8` / `min_quote_24h=1.0` | USDT | `slots ∈ [5, 20]`（L1 须 `>=10` 以满足 IC 门槛）；`min_quote_24h >= 1.0` | `slots < 10` 时 L1 IC/RankIC 自动标注 `INSUFFICIENT_ASSETS`；固定 20 币强制附带幸存者偏差披露 | L1/L2 可用 20 币已恢复分钟；L3 须 PIT 20 币完整名册（当前阻塞） | `EDITABLE_IN_DRAFT`（PIT 状态只读） | `cross_sectional_momentum.py:paired_price_frame`、`market_snapshot.py:eligible_universe` |
| `cs.l1.horizons_h` | L1 评估期限集合 / L1 Forward Horizons | L1 统计计算的前瞻收益窗口及主检验期限 | `array<int>` / `int` | `[24, 72, 168]` / 主 `168` | `h` | 子集 `⊆ {24, 72, 168}`，主期限须在集合内 | 仅 `research_mode=="L1"` 消费 | 闭合 1m 开盘价（用于 `T+60s+delay+h` 标签） | `EDITABLE_IN_DRAFT` | `cs_mapt_l1.py:evaluate_l1_study(horizons_h, primary_horizon_h)` |
| `cs.l1.entry_delay_minutes` | 执行延迟 / Entry Execution Delay | 决策后等待的完整分钟数 | `int` | `1`（压力对照 `2`） | `min` | `[1, 60]` 步长 `1`（L2/L3 固定对照 `[1, 2]`） | L1 单值；L2/L3 同时运行 `D1` 与 `D2` | 完整 1m 交易 K 线 | `EDITABLE_IN_DRAFT` | `cs_mapt_l1.py:build_forward_labels`、`shared_events.py:SharedExecution.delay_bars` |
| `cs.stats.bootstrap_block_days` | 块自助法块长 / Moving-Block Length | 共同时间块重采样块长（覆盖最慢标签依赖） | `int` | `8`（敏感性 `[8, 12, 15]`） | `d` | `[7, 30]` 步长 `1`（CS 硬下限 `>=7`） | 须满足 `n_days >= 2 * block_days` 且 `>= max_holding_days` | 连续日评价序列 | `EDITABLE_IN_DRAFT` | `cs_mapt_l1.py:596`、`paired_diagnostics.py:86`、`paired_execution_adapter.py:427` |
| `cs.stats.bootstrap_draws` | 自助法抽样次数 / Bootstrap Draws | 移动块自助法重抽次数与固定随机种子 | `int` / `int` | `2000` / `20261218` | 次 | `draws ∈ [2000, 10000]` 步长 `500`；`seed >= 0` | 低于 `2000` 后端直接拒绝（`INVALID_L1_BOOTSTRAP_CONFIG` / `INVALID_COMPARISON_CONTRACT`） | 无 | `EDITABLE_IN_DRAFT`（下限 `GOVERNANCE_LOCKED`） | `cs_mapt_l1.py:596`、`paired_execution_adapter.py:428-429` |
| `cs.stats.fdr_alpha` | 探索性 BY-FDR 水平 / BY-FDR Alpha | 家族多重检验校正阈值 | `float` | `0.10` | — | `{0.05, 0.10}` | 探索性固定 `0.10`，确认性 `0.05` | 无 | `GOVERNANCE_LOCKED` | `cs_mapt_l1.py:582`、`paired_execution_adapter.py:430` |

> **注**：`CS-MAPT-CS` 在 L2/L3 模式下共享的组合风险预算（`RiskBudget`）与执行成本参数统一列于 **§2.4 表 B（公共组合风险预算与执行成本参数）**，避免重复定义并确保三套策略使用同一套参数 ID 与后端校验。

---

### 2.3 策略二：`CS-MAPT-INTRA`（日内趋势与结构择时策略）

#### A. 策略原理与核心数学公式
- **研究假设**：在 4h 趋势方向与 1h 截面/时序动量对齐的条件下，价格向上/向下有效突破前日 70% 价值区边界（VAH/VAL）并经因果波段回调回踩确认后，在 15m 时钟上可能存在 1–24h 延续机会；修正版 Gianluca 结构择时与纯日内动量（`TSMOM`/`CSMOM`）作为独立对照在同成本、同风险预算下检验净期望。
- **核心数学公式与状态机**（核验自 `intraday_momentum.py`、`intraday_structure_timing.py`、`volume_profile.py`、`virtual_signals.py`、`market_context.py`）：
  1. **三同步因果时钟**（决策时刻 $t_{\text{dec}} \equiv d_{\text{pub}} \pmod{15\text{m}}$）：
     - **4h 趋势背景**：过去 7 根完整闭合 4h K 线的标准化动量 $\text{trend}_{4h} = M^{(6)}_{4h}$。
     - **1h 截面动量与 30D 残差**：过去 25 根完整闭合 1h 柱的 $(4h, 12h, 24h)$ 标准化动量秩均值（截面 $N\ge 10$，进入前/后 30%、保留前/后 50%）；可选 30D（720h 训练、745 根无修订按时发布 1h 柱）滞后 OLS 残差 `residual_{4h,12h,24h}`。
     - **15m 执行与结构时钟**：连续 14 根闭合 15m 柱计算 $\text{ATR}_{14,15m}$。
  2. **因果固定网格 70% Volume Profile**：
     - 价格分桶 $k = \lfloor p / \Delta_{\text{tick}} \rfloor$；`TRADE_VP` 用真实逐笔成交（需逐 15m `TradeBucket` 完整性证明），`APPROX_VP` 用完整 1m 典型价 $(H+L+C)/3$ 聚合，严禁混称。
     - 由最大成交量档 $\text{POC}$ 向左右相邻成交量较大侧扩张（平局优先低价侧）直至 $\text{covered} \ge 0.70 \cdot \text{total}$，输出 $[\text{VAL}, \text{VAH}]$；当日/滚动窗口至少 4 根完整 15m 柱（1h）。
  3. **因果波浪结构状态机（多头坐标，空头完全镜像）**：
     - **锚点**：`IDLE` 下收盘穿越 $\text{prev\_VAH} + 0.15\cdot \text{ATR}_{14}$（且前收 $\le \text{prev\_VAH}$）触发突破；向前最多 20 根连续 15m 柱寻找最近有效阴线（实体严格大于两侧最长影线），取区间最低点作为 `structure_floor`（无有效锚点则拒绝启动）。
     - **波段推进与回调**：`IMPULSE` 下持续更新 `peak`；当 $\text{peak} - C_t \ge k_{\text{atr}}\cdot \text{ATR}_{14}$（默认 $k_{\text{atr}}=2.0$）确认回调，记录完整波段标准化涨幅 $g = (\text{peak} - \text{origin})/\text{ATR}_{\text{leg\_start}}$，计算动能比 $g_n / g_{n-1}$，锁定 `frozen_prior_high = peak`，转入 `PULLBACK`。
     - **作废优先与入场分离**：收盘跌破 `structure_floor` 或超 24h 立即重置 `IDLE`；仅在**此前已闭合 Bar 曾触及边界（`touched_before=True`）** 且当前收盘重站上 $\max(\text{level}, H_{t-1}) + 0.15\cdot\text{ATR}_{14}$ 时产生候选信号（缩量 `require_contraction` 与续单 `allow_reentry` 默认关闭）。
     - **止损与冻结目标**：初始止损 $S = \min(L_t, P_{\text{entry}} - 0.5\cdot \text{ATR}_{14})$；退出模式 `FIXED_2R`（目标 $P+2(P-S)$）、`STRUCTURE`（使用信号时冻结的 `frozen_prior_high`，若利润空间 $\le \text{cost}$ 则拒绝 `INVALID_STRUCTURE_TARGET`）、`ATR_TRAIL`（单调递推 $\max(S_{\text{old}}, C_t - m\cdot \text{ATR}_{14})$）。
     - **波浪衰竭诊断**：$\text{exhausted} \iff (\text{leg\_count}\ge 3) \lor (\text{leg\_count}\ge 2 \land \text{momentum\_ratio}<0.7)$（仅作软特征/消融对照，不默认硬拒）。
  4. **虚拟信号追踪与序列相关性**：`VirtualTracker` 记录所有候选（含 `ACCEPTED`/`RISK_REJECTED`/`LOSS_SKIPPED`），严格按结果可用时间 `available_at_ms` 推进，未结算信号不暴露结果；连败跳过默认 `False`，先经 `sequence_diagnostics`（Wald-Wolfowitz Runs Test）诊断。

#### B. `CS-MAPT-INTRA` 全量参数字典

| 参数唯一 ID | 中英文名称 | 数学含义 | 类型 | 默认值 | 单位 | 合法范围 / 步长 | 依赖 / 互斥 / 联动校验 | 数据源与预热要求 | 状态 | 后端实际消费位置（文件:对象:字段） |
|---|---|---|---|---|---|---|---|---|---|---|
| `intra.research_mode` | 研究层级 / Research Mode | L2 假设成本探索 / L3 正式经济回放 | `enum` | `"L2"` | — | `["L2","L3"]` | L2 须签署假设成本表与敏感性网格且禁止晋级 L3；L3 需完整历史规则/费率/保证金/结算日历 | 完整 1m 交易+标记 K 线、结算事件 | `EDITABLE_WITH_NEW_TRIAL` | 新 `cs_mapt_intra_job.py` / `cs_mapt_intra_runner.py` |
| `intra.model` | 日内策略子模型 / Intraday Model | 纯日内时序动量 / 截面动量 / 趋势对齐结构择时 / Gianluca 独立对照 | `enum` | `"STRUCTURE"` | — | `["TSMOM","CSMOM","STRUCTURE"]`（注：修正 Gianluca 独立对照通过关闭多币截面排名的 `STRUCTURE` 对照预设或跳转现有 `GianlucaWaveConfigPanel`） | 选 `TSMOM`/`CSMOM` 时隐藏 Volume Profile 与波浪结构区块；选 `STRUCTURE` 时必选 VP 与波浪参数 | `TSMOM` 需 7×4h 柱；`CSMOM` 需 ≥10 币×25×1h 柱；`STRUCTURE` 另需 14×15m 柱 + VP | `EDITABLE_WITH_NEW_TRIAL` | `intraday_momentum.py:select_intraday(model=...)` |
| `intra.benchmark_symbol` | 1h 残差基准 / Hourly Residual Benchmark | 30D 因果 1h Beta 残差估计基准 | `enum` | `"BTCUSDT"` | — | 白名单合约（默认 `"BTCUSDT"`） | 需 745 根连续按时发布无修订 1h 柱，否则 `residual_status="INSUFFICIENT_30D_FIT"` | 31d 1h 闭合历史 | `EDITABLE_IN_DRAFT` | `intraday_momentum.py:select_intraday(benchmark=...)` |
| `intra.min_quote_24h` | 24h 最低报价成交额门槛 / Min 24h Quote Volume | 决策时前 24 个完整小时累计报价额准入下限 | `float` | `10_000_000.0`（最小合法 `1.0`） | USDT | `[1.0, 5e9]` 步长 `100_000` | 仅用已闭合 24h 报价额，严禁未来成交额过滤 | 24 根完整 1h 柱含 `quote_volume` | `EDITABLE_IN_DRAFT` | `intraday_momentum.py:select_intraday(min_quote_24h=...)` → `market_snapshot.py:eligible_universe` |
| `intra.publication_delay_ms` | 15m/VP 发布延迟假设 / Publication Delay | Bar 闭合至决策可见的保守延迟毫秒数 | `int` | `0`（延迟压力对照 `60000`） | `ms` | `[0, 899999]`（`< 15m`），推荐 `{0, 60000, 120000}` | 须满足 `decision_ms % 900000 == publication_delay_ms` 且 `< BAR_MS`；与 `vp.profile_publication_delay_ms` 联动对齐 | 1m/15m 可用时间序列 | `EDITABLE_IN_DRAFT` | `intraday_momentum.py:57`、`intraday_structure_timing.py:153`、`volume_profile.py:90` |
| `intra.cs_entry_quantile` | 1h 截面入围分位 / 1h Rank Entry Quantile | `CSMOM`/`STRUCTURE` 1h 截面进入前/后分位（只读锚点） | `float` | `0.30` | 比例 | 锁定 `0.30`（`ceil(0.30 * N)`） | 仅 `CSMOM`/`STRUCTURE` 生效，且 `N >= 10` | ≥10 个合格币种 | `GOVERNANCE_LOCKED` | `intraday_momentum.py:143` |
| `intra.cs_retain_quantile` | 1h 截面保留分位 / 1h Rank Retain Quantile | 已有日内持仓在 1h 截面保留缓冲（只读锚点） | `float` | `0.50` | 比例 | 锁定 `0.50`（`ceil(0.50 * N)`） | 同上 | ≥10 个合格币种 | `GOVERNANCE_LOCKED` | `intraday_momentum.py:143` |
| `intra.vp.source_mode` | 成交量分布来源 / Volume Profile Source | 真实逐笔 `TRADE_VP` 或 1m 典型价近似 `APPROX_VP` | `enum` | `"APPROX_VP"` | — | `["APPROX_VP","TRADE_VP"]` | `TRADE_VP` 需要逐 15m 桶 `TradeBucket` 完整成交笔数证明，当前历史库缺失，选择即显示 `DATA_BLOCKED`；`APPROX_VP` 必须在报告显著标注近似标签 | `APPROX_VP`: 完整 1m OHLCV（≥4×15m）；`TRADE_VP`: 原始 trades/aggTrades + 完整性证明 | `EDITABLE_IN_DRAFT`（`TRADE_VP` 为 `DATA_BLOCKED`） | `volume_profile.py:profiles_from_minutes` / `profiles_from_trades` |
| `intra.vp.measure` | VP 成交量计量单位 / VP Volume Measure | 报价成交额 `quote` 或基币成交量 `base` | `enum` | `"quote"` | — | `["quote","base"]` | 永不从 `base` 推算 `quote` | 1m `quote_volume` 或 `volume` | `EDITABLE_IN_DRAFT` | `volume_profile.py:profiles_from_minutes(measure=...)` |
| `intra.vp.rolling` | 滚动 24h 价值区对照 / Rolling 24h Value Area | 使用前日 UTC 固定 VA（`false`）或滚动 24h VA（`true`） | `bool` | `false` | — | `true \| false` | `false` 时使用 UTC 午夜封存的前日 VA，跨日取消未触发 setup | 完整 24h 前日或滚动 1m 柱 | `EDITABLE_WITH_NEW_TRIAL` | `intraday_structure_timing.py:StructureTiming(rolling=...)` |
| `intra.vp.tick_size_source` | 价格分桶网格来源 / VP Price Grid Tick Size | 从历史合约精度表按时点自动解析 `tick_size` | `enum` | `"FROM_PRECISION_CONTRACT"` | — | `["FROM_PRECISION_CONTRACT","L2_PROXY_TICK"]` | L3 强制历史有效精度；L2 允许签字 `precision_proxy` | 历史精度表或 L2 代理表 | `DERIVED_READONLY`（L2 可审阅代理） | `volume_profile.py:profiles_from_minutes(tick_size=...)` |
| `intra.vp.value_area_pct` | 价值区覆盖比例 / Value Area Coverage | 从 POC 扩张覆盖的总量比例 | `float` | `0.70` | 比例 | 锁定 `0.70`（`10 * covered < 7 * total`） | 与 `02_FUSION_DESIGN.md §5.1` 锁定一致 | 同 VP | `GOVERNANCE_LOCKED` | `volume_profile.py:110` |
| `intra.structure.exit_mode` | 结构退出模式 / Structure Exit Mode | 固定 2R / 冻结结构高点 / ATR 移动止损 | `enum` | `"FIXED_2R"` | — | `["FIXED_2R","STRUCTURE","ATR_TRAIL"]` | 仅 `intra.model=="STRUCTURE"` 生效；选 `"ATR_TRAIL"` 时强制要求填写 `trail_multiple > 0`；选 `"STRUCTURE"` 且目标空间 `<= cost` 时信号拒绝 | 15m 闭合 K 线 + ATR14 | `EDITABLE_WITH_NEW_TRIAL` | `intraday_structure_timing.py:StructureTiming(exit_mode=...)`、`holding_contract.py:EXIT_RULES["INTRA"]` |
| `intra.structure.trail_multiple` | ATR 移动止损倍数 / ATR Trail Multiple | `ATR_TRAIL` 模式下回撤止损的 ATR14 倍数 | `float \| null` | `null`（启用 `ATR_TRAIL` 时建议 `2.0`） | `× ATR14` | `(0.5, 6.0]` 步长 `0.25` | 互斥校验：`(exit_mode == "ATR_TRAIL") == (trail_multiple is not None)`，不满足则 `OrderTerms` 抛 `INVALID_EXECUTION_LABEL_CONTRACT` | 15m ATR14 已预热 | `EDITABLE_IN_DRAFT` | `target_instructions.py:timing_instruction(trail_multiple=...)`、`shared_events.py:OrderTerms.trail_multiple` |
| `intra.structure.require_contraction` | 缩量吞没开关 / Require Volume Contraction | 要求触发 Bar 成交量严格小于前一根 `volume[t] < volume[t-1]` | `bool` | `false` | — | `true \| false` | 默认关闭（02 规格裁决：不作默认硬门禁，仅消融对照） | 15m 成交量 | `EDITABLE_WITH_NEW_TRIAL` | `intraday_structure_timing.py:StructureTiming(require_contraction=...)` |
| `intra.structure.allow_reentry` | 同 Setup 续单开关 / Allow Continuation Re-entry | 首笔实际盈利结束且未触及冻结目标时是否允许续单 | `bool` | `false` | — | `true \| false` | 需真实 `FirstExit` 回执（`actual_fill=True, net_pnl>0, frozen_target_touched=False`） | 实际已结算成交回执 | `EDITABLE_WITH_NEW_TRIAL` | `intraday_structure_timing.py:StructureTiming(allow_reentry=...)` |
| `intra.structure.breakout_buffer_atr` | 突破缓冲倍数 / Breakout Buffer (ATR) | 突破前日 VA 与入场确认的最小穿透幅度 | `float` | `0.15` | `× ATR14` | 锁定 `0.15`（L2 参数化对照允许 `[0.05, 0.50]` 步长 `0.05`） | `intraday_structure_timing.py:267` 当前硬编码 `0.15 * atr`；L3 保持只读锁定 | 15m ATR14 | `GOVERNANCE_LOCKED` | `intraday_structure_timing.py:267` |
| `intra.structure.pullback_k_atr` | 波段回调确认阈值 / Wave Pullback k-ATR | `IMPULSE -> PULLBACK` 的最小回撤 ATR 倍数 | `float` | `2.0` | `× ATR14` | 锁定 `2.0` | `intraday_structure_timing.py:293` 硬编码 `2 * atr` | 15m ATR14 | `GOVERNANCE_LOCKED` | `intraday_structure_timing.py:293` |
| `intra.structure.min_stop_atr` | 最小初始止损距离 / Min Initial Stop (ATR) | 止损下限 `min(low, entry - 0.5 * ATR14)` | `float` | `0.50` | `× ATR14` | 锁定 `0.50` | `intraday_structure_timing.py:200` 硬编码 `0.5 * atr` | 15m ATR14 | `GOVERNANCE_LOCKED` | `intraday_structure_timing.py:200` |
| `intra.structure.exhaustion_rule` | 波浪衰竭判据（软特征）/ Exhaustion Diagnostic | `leg_count >= 3 or (leg_count >= 2 and ratio < 0.7)` | `object` | `leg>=3 \| (leg>=2 & ratio<0.7)` | — | 只读特征输出（不默认拒单或缩放） | 仅写入信号元数据与归因诊断 | 完整波段增益序列 | `DERIVED_READONLY` | `intraday_structure_timing.py:_exhausted`（L92–93） |
| `intra.holding.horizon_hours` | 日内最长持仓期限 / Max Holding Horizon | 单笔日内持仓硬到期时间 | `int` | `24` | `h` | `{4, 12, 24}`（对应 `HORIZONS["INTRA"]`） | 决定 `ForecastKey.embargo_ms` 与强制时间退出时刻 | 1m/15m 闭合价格 | `EDITABLE_WITH_NEW_TRIAL` | `holding_contract.py:HORIZONS["INTRA"]`、`target_instructions.py:intraday_instructions/timing_instruction` |
| `intra.holding.baseline_exit_rule` | 动量基线退出合同 / Baseline Exit Rule | `TSMOM`/`CSMOM` 模式下的退出规则 | `enum` | `"RANK_BUFFER"` | — | `["RANK_BUFFER","FIXED"]` | 仅 `intra.model in ("TSMOM","CSMOM")` 生效；`STRUCTURE` 走 `intra.structure.exit_mode` | 同上 | `EDITABLE_WITH_NEW_TRIAL` | `target_instructions.py:intraday_instructions(exit_rule=...)` |
| `intra.sizing.target_fraction` | 单候选目标名义权重 / Target Fraction per Signal | `TSMOM`/`CSMOM`/`STRUCTURE` 传递给风险分配器的单笔初始目标占比 | `float` | `0.15` | 比例 | `(0.01, 0.25]` 步长 `0.01` | 最终仓位受 `RiskBudget`（`trade_loss<=0.005`, `max_symbol<=0.25`, `max_intra<=3`）进一步截断 | 无 | `EDITABLE_IN_DRAFT` | `target_instructions.py:intraday_instructions/timing_instruction(fraction=...)` |
| `intra.virtual.enable_serial_loss_filter` | 连败跳过过滤开关 / Serial Loss Filter | 若虚拟追踪器上一已结算信号亏损（`<=0`），跳过真实开仓但继续虚拟追踪 | `bool` | `false` | — | `true \| false` | 默认关闭（02 规格：须经 Runs Test 与 OOS 验证）；未结算信号存在时自动挂起不跳过 | `VirtualTracker` 历史回执 | `EVIDENCE_GATED_OFF` | `virtual_signals.py:VirtualTracker.gianluca(loss_filter=...)` & 新 `cs_mapt_intra_runner.py` |
| `intra.virtual.record_gianluca_scores` | 记录五分/六分对照特征 / Record Gianluca 5/6-Pt Control | 仅作诊断归因记录 Q1–Q6 得分，不作默认硬门禁 | `bool` | `true` | — | `true \| false` | 依赖 1h `market_context`（ATR14 百分位 + BOCPD `run_age`） | 200 根 1h 柱（ATR 百分位预热） | `EDITABLE_IN_DRAFT` | `virtual_signals.py:VirtualTracker.gianluca` |
| `intra.regime.bocpd_hazard_lambda` | BOCPD 预期状态持续期 / BOCPD Hazard $\lambda$ | 常数风险率 $h=1/\lambda$（统一至 `market_context.py`） | `float` | `100.0` | `bar(1h)` | `[20.0, 500.0]` 步长 `10.0` | 仅作诊断特征（`DIAGNOSTICS_ONLY`）；不触发自动交易开关 | 连续 1h 对数收益（遇缺口强制重置） | `EDITABLE_IN_DRAFT` | `market_context.py:59` / `gianluca_wave_expectancy/regime.py:BayesianChangePointDetector` |
| `intra.regime.bocpd_max_run_length` | BOCPD 最大截断游程 / BOCPD Max Run Length | 在线后验截断长度（O(R) 复杂度） | `int` | `240` | `bar(1h)` | `[60, 500]` 步长 `20` | 统一收敛 `regime.py(240)` 与 `cs_mapt_suite.py(250)` 至 `240` | 同上 | `EDITABLE_IN_DRAFT` | `market_context.py:59` / `regime.py:87` |
| `intra.regime.bocpd_prior` | BOCPD NIG 先验参数 / NIG Prior $(\mu_0,\kappa_0,\alpha_0,\beta_0)$ | Student-t 预测似然的共轭正态逆伽马先验 | `object` | `(0.0, 1.0, 2.0, 1e-4)` | — | $\kappa_0>0, \alpha_0>0.5, \beta_0>0$ | 统一收敛 `alpha0=2.0`（修复 `cs_mapt_suite.py` `alpha0=1.0` 分裂） | 同上 | `EDITABLE_IN_DRAFT` | `market_context.py:60` / `regime.py:88-91` |
| `intra.regime.bocpd_changepoint_k` | 近期变点概率窗口 $k$ / Changepoint Horizon $k$ | 计算 $P(\text{run\_length} \le k \mid X_{1:t})$ | `int` | `3` | `bar(1h)` | `[1, 20]` 步长 `1` | 须 `<= bocpd_max_run_length` | 同上 | `EDITABLE_IN_DRAFT` | `market_context.py:36` |
| `intra.regime.derivatives_overlay` | 衍生品特征（Basis/OI/CVD/Depth）/ Derivatives Overlay | 永续基差、合约/名义 OI、资金费估计、CVD、盘口深度 | `object` | `disabled` | — | `basis/settled_rate` 可选观测；`oi/cvd/book_depth` 阻塞 | `market_context.py:145` 硬编码 `cvd=None, book_depth=None` | 缺少历史 PIT OI/逐笔 CVD/L2 归档 | `DATA_BLOCKED` | `market_context.py:derivatives_at` |

---

### 2.4 策略三：`CS-MAPT-EVT`（双 Alpha、概率预测与极值风险融合体系）

#### A. 策略原理与核心数学公式
- **研究假设**：将低换手截面动量（`CS-MAPT-CS`，1D 调仓 / 2–7D 持仓）与日内趋势结构择时（`CS-MAPT-INTRA`，15m 入场 / 1–24h 持仓）在**独立虚拟账本 + 统一外部净额执行 + 共同风险预算 + 条件概率与极值尾部风险约束**下有条件融合；**严格遵循证据门禁**：未经 G3–G7 验证的高级模块（概率门禁、EVT 实仓缩放、Kelly、双 Alpha 激活、≥24h 递归 FHS）全部默认关闭，任何不支持或数据缺失模块如实显示阻塞而非伪造收益。
- **核心数学公式**（核验自 `tail_risk.py`、`tail_scenarios.py`、`risk_dependence.py`、`net_expectancy.py`、`planned_risk.py`、`dual_alpha_netting.py`、`sleeve_attribution.py`、`cs_mapt_suite.py`）：
  1. **严格因果 EWMA 条件波动与标准化残差**（基于线性合约 simple return $r_t = P_t/P_{t-1}-1$，避免直接用 log return 乘名义仓位）：
     $$\sigma_0^2 = \text{Var}_{ddof=1}(r_{0..W_{\text{init}}-1}), \quad z_t = \frac{r_t}{\sigma_t}, \quad \hat{\sigma}_{t+1}^2 = \lambda \sigma_t^2 + (1-\lambda) r_t^2$$
  2. **全样本分母 POT-GPD 尾部外推与物理有界解析积分**（方向 $s\in\{+1,-1\}$，损失残差 $x=-s\cdot z$，阈值 $u = Q_{q_u}(x_{x>0})$，超额 $Y = x - u > 0$，$p_u = N_u / N_{\text{all}}$）：
     - 无界形式（空头或未触及上界，保留原始未裁剪 $\xi$）：
       $$\text{VaR}_\alpha(Z) = u + \frac{\beta}{\xi}\left[\left(\frac{p_u}{1-\alpha}\right)^\xi - 1\right], \quad \text{ES}_\alpha(Z) = \frac{\text{VaR}_\alpha(Z) + \beta - \xi u}{1-\xi}$$
     - 指数极限（$|\xi q| < \text{ulp}(1)$）：$\text{VaR}_\alpha(Z) = u + \beta \ln\frac{p_u}{1-\alpha}$，$\text{ES}_\alpha(Z) = \text{VaR}_\alpha(Z) + \beta$。
     - 多头物理损失上界（`bound = 1 / sigma_next`）：在 $Y < \text{bound}-u$ 上解析积分截断生存函数，避免多头单期损失率超过 100%。
     - 下一期条件尾部风险：$\text{EVT\_VaR}_{t+1} = \hat{\sigma}_{t+1}\text{VaR}_\alpha(Z)$，$\text{EVT\_ES}_{t+1} = \hat{\sigma}_{t+1}\text{ES}_\alpha(Z)$。
  3. **单币方向性 EVT 仓位上限**：
     $$N_{\text{evt}} = E \cdot \min\left(\frac{b_{\text{es}}}{\text{EVT\_ES}_{t+1}}, \; L_{\max}\right), \quad 0 < b_{\text{es}} \le 0.01, \; 0 < L_{\max} \le 1.0$$
     仅当 `valid_hourly_estimate(est)` 为真（`TailStatus.OK`、未过期、未触发 `shock_z`、收敛、HAC-24 置信上界 $<1$）时生效；否则 fail-closed 返回 `None` 阻断新增风险（永不阻断平仓退出）。
  4. **多期限联合历史场景与 FZ0 联合适当评分**：
     - 组合 $h$ 期复合线性损失：$L_p = -\sum_i w_i \left(\exp\left(\sum_{\tau=1}^k \ln(1+r_{i,\tau})\right)-1\right) + \text{cost}_h$。
     - 经验精确尾积分 $\text{ES}_\alpha$（部分质量加权）；严禁使用 $\sqrt{h}$ 缩放 1h ES 冒充多日 ES。
     - Patton-Ziegel-Chen (2019) FZ0 联合评分（越低越好）：
       $$\text{FZ0}(L, v, e) = \frac{1}{(1-\alpha)e}\max(L-v, 0) + \frac{v}{e} + \ln(e) - 1$$
  5. **条件概率净期望与稳健决策边界**（按 `ForecastKey` 严格隔离书/方向/期限/退出/成本版本）：
     $$E_{\text{robust}} = \hat{\mu}_{\text{net}} - \kappa \cdot \text{SE}_{\text{block}}(\hat{\mu}_{\text{net}}), \quad \text{Edge} = \frac{E_{\text{robust}}}{\text{ES}_{h,s} + \epsilon}$$
  6. **双账本精确步长净额指令与守恒对账**：
     - 令 $\Delta_{\text{CS}} = T_{\text{CS}} - V_{\text{CS}} - O_{\text{CS}}$，$\Delta_{\text{INTRA}} = T_{\text{INTRA}} - V_{\text{INTRA}} - O_{\text{INTRA}}$。
     - 若 $\Delta_{\text{CS}}\cdot \Delta_{\text{INTRA}} < 0$，产生零外部费用的内部过账 $c = \text{sign}(\Delta_{\text{CS}})\cdot\min(|\Delta_{\text{CS}}|, |\Delta_{\text{INTRA}}|)$，按标记价格记入 `internal_transfers`（两袖套之和恒为 `0`）。
     - 外部净单按累计比例取整分摊部分成交与费用/滑点；真实外部资金费仅在结算前净持仓同向方按虚拟绝对步数比例分摊；任何时刻满足 $V_{\text{CS}} + V_{\text{INTRA}} \equiv Q_{\text{actual}}$ 与 $\text{Fee}_{\text{CS}}+\text{Fee}_{\text{INTRA}} \equiv \text{Fee}_{\text{ext}}$。

#### B. `CS-MAPT-EVT` 专属参数 + 公共组合风险预算/执行成本全量参数字典

##### B.1 双 Alpha 融合与模块总控开关

| 参数唯一 ID | 中英文名称 | 数学含义 | 类型 | 默认值 | 单位 | 合法范围 / 步长 | 依赖 / 互斥 / 联动校验 | 数据源与预热要求 | 状态 | 后端实际消费位置 |
|---|---|---|---|---|---|---|---|---|---|---|
| `evt.research_mode` | 研究层级 / Research Mode | `L1_RISK_CALIBRATION`（单币/联合分布校准） / `L2`（假设成本融合探索） / `L3`（正式双账本） | `enum` | `"L1_RISK_CALIBRATION"` | — | `["L1_RISK_CALIBRATION","L2","L3"]` | `L1_RISK_CALIBRATION` 仅验证 EWMA-EVT-GPD 与历史场景分布（无需 Alpha 标签或费率）；`L2`/`L3` 须绑定子袖套规格 | L1: 20 币 1h 闭合收益（≥3020h）；L2/L3: +子袖套数据与签字合同 | `EDITABLE_WITH_NEW_TRIAL` | `run_cs_mapt_evt_risk_v2.py` & 新 `cs_mapt_evt_runner.py` |
| `evt.fusion.enable_dual_alpha_fusion` | 双 Alpha 融合开关 / Enable Dual-Alpha Fusion | 同时运行 `CS` 与 `INTRA` 双袖套并启用净额对账 | `bool` | `false` | — | `true \| false` | 开启时自动强制 `risk.split_sleeves=true` 并要求指定 `cs_sleeve_ref` 与 `intra_sleeve_ref`；缺通过 G3/G4 子策略时默认禁用，消融模式允许技术对账但不授 G7 资格 | 双袖套共同 UTC 闭合日历 | `EVIDENCE_GATED_OFF` | `cs_mapt_suite.py:SuiteFeatureFlags.enable_dual_alpha_fusion` & 新 `cs_mapt_evt_runner.py` |
| `evt.fusion.cs_sleeve_ref` | CS 袖套规格引用 / CS Sleeve Spec Ref | 融合所绑定的已保存 `CS-MAPT-CS` 草案/运行 ID | `string \| null` | `null` | ID | 合法 `draft_id` 或 `record_id` | 仅 `enable_dual_alpha_fusion=true` 必填 | 同 CS 袖套 | `EDITABLE_IN_DRAFT` | 新 `cs_mapt_evt_runner.py` |
| `evt.fusion.intra_sleeve_ref` | INTRA 袖套规格引用 / INTRA Sleeve Spec Ref | 融合所绑定的已保存 `CS-MAPT-INTRA` 草案/运行 ID | `string \| null` | `null` | ID | 合法 `draft_id` 或 `record_id` | 仅 `enable_dual_alpha_fusion=true` 必填 | 同 INTRA 袖套 | `EDITABLE_IN_DRAFT` | 新 `cs_mapt_evt_runner.py` |
| `evt.fusion.sleeve_risk_split` | 双袖套风险配比 / Sleeve Risk Split | CS 与 INTRA 共享 `max_loss` 的配比（当前固定 50/50） | `tuple<float,float>` | `[0.50, 0.50]` | 比例 | 锁定 `[0.50, 0.50]`（`planned_risk.py:171,265` 硬编码 `0.5`） | `risk.split_sleeves=true` 时生效；允许未用额度空置 | 无 | `GOVERNANCE_LOCKED` | `planned_risk.py:171,265`、`dual_alpha_netting.py:joint_virtual_budget` |
| `evt.fusion.enable_regime_switch` | 状态自适应切换开关 / Enable Regime Switch | 允许市场状态调节组合风险或激活 `CS-MFMT-REGIME` | `bool` | `false` | — | `true \| false` | 默认关闭；未提供 G5/状态增量证据时后端恒阻断 `BLOCKED_REGIME_EVIDENCE` | 1h `market_context`（≥200h） | `EVIDENCE_GATED_OFF` | `cs_mapt_suite.py:SuiteFeatureFlags.enable_regime_switch`、`cross_sectional_momentum.py:276` |
| `evt.fusion.enable_kelly` | 分数 Kelly 仓位上限开关 / Enable Fractional Kelly | 验证后作为损失风险份额上限加入 `N_final` | `bool` | `false` | — | `true \| false` | 默认关闭；当前 `planned_risk.py` 明示无 Kelly 实现，须待独立实证与新适配器落地后解锁 | 需 ≥30 笔已结算 OOS 扣费路径 | `EVIDENCE_GATED_OFF`（当前 `DESIGN_ONLY` 未接线） | `cs_mapt_suite.py:SuiteFeatureFlags.enable_kelly`（待 Phase B3 仅在消融适配器接入或保持禁用） |

##### B.2 概率预测与净期望参数（`net_expectancy.py`）

| 参数唯一 ID | 中英文名称 | 数学含义 | 类型 | 默认值 | 单位 | 合法范围 / 步长 | 依赖 / 互斥 / 联动校验 | 数据源与预热要求 | 状态 | 后端实际消费位置 |
|---|---|---|---|---|---|---|---|---|---|---|
| `evt.prob.enable_probability_gate` | 概率净期望门禁开关 / Enable Probability Gate | 使用 $E_{\text{robust}} > 0$ 过滤新增开仓 | `bool` | `false` | — | `true \| false` | 依赖至少一条通过 G3/G4 的基础 Alpha 与独立验证集校准回执；未满足时返回 `BLOCKED_NO_PASSING_BASE_ALPHA` 或 `BLOCKED_UNCALIBRATED_FORECAST` | 已闭合单笔 `NetLabel` 序列 + 独立结算日历 | `EVIDENCE_GATED_OFF` | `cs_mapt_suite.py:SuiteFeatureFlags.enable_probability_gate` & 新 `cs_mapt_evt_runner.py` |
| `evt.prob.model` | 概率与净收益模型 / Forecast Model Family | 经验 Beta(1,1) 平滑 / Ridge 净收益 / Logistic 盈率混合 | `enum` | `"empirical"` | — | `["empirical","ridge","logistic"]` | 仅 `enable_probability_gate=true` 或概率诊断模式消费；`ridge` 固定 `alpha=1.0`，`logistic` 固定 `C=1.0` | 训练窗至少 3 个有效时间块，Logistic 须双类均存在 | `EDITABLE_WITH_NEW_TRIAL` | `net_expectancy.py:fit_forecaster(model=...)` |
| `evt.prob.robust_kappa` | 稳健惩罚系数 $\kappa$ / Robustness Penalty $\kappa$ | $E_{\text{robust}} = E_{\text{net}} - \kappa\cdot\text{SE}(E_{\text{net}})$ | `float` | `1.0` | $\sigma$ 倍数 | `{0.0, 1.0, 2.0}`（连续范围 `[0.0, 3.0]` 步长 `0.5`） | 须 `>= 0` 且有限 | 块自助法不确定性 `SE` | `EDITABLE_IN_DRAFT` | `cs_mapt_suite.py:SuiteFeatureFlags.robust_kappa`、`net_expectancy.py:NetForecast.robust_return` |
| `evt.prob.n_boot` | 概率块自助法次数 / Forecast Bootstrap Draws | 训练窗时间块重采样拟合次数（用于参数不确定性 SE） | `int` | `2000` | 次 | `[200, 5000]` 步长 `200`（正式评估推荐 `>=2000`） | 必须 `>= 2`；失败任一重采样不静默丢弃 | 完整成熟 `NetLabel` | `EDITABLE_IN_DRAFT` | `net_expectancy.py:fit_forecaster(n_boot=...)` |
| `evt.prob.seed` | 概率模型随机种子 / Forecast Seed | 固定确定性重采样种子 | `int` | `20261218` | — | `[0, 2147483647]` | 保证比特级可复现 | 无 | `EDITABLE_IN_DRAFT` | `net_expectancy.py:fit_forecaster(seed=...)` |
| `evt.prob.embargo_hours` | 自动隔离期（只读派生）/ Embargo Hours | `max(HORIZONS[book])`：CS 固定 `168h`，INTRA 固定 `24h` | `int` | `168`（CS）/ `24`（INTRA） | `h` | 后端强制派生 | `evaluation_start_ms - train_end_ms >= embargo_ms` | 标签可用时间 `available_at_ms` | `DERIVED_READONLY` | `net_expectancy.py:ForecastKey.embargo_ms` |
| `evt.prob.quantiles` | 经验分位数点（只读）/ Empirical Quantiles | 状态条件经验分位数 | `array<float>` | `[0.05, 0.50, 0.95]` | 概率 | 锁定 `(0.05, 0.50, 0.95)` | 无交叉校验 | 成熟标签 | `GOVERNANCE_LOCKED` | `net_expectancy.py:_QUANTILES`（L33） |

##### B.3 EWMA-EVT-GPD、VaR/ES 与多期限联合场景参数（`tail_risk.py`、`tail_scenarios.py`、`risk_dependence.py`）

| 参数唯一 ID | 中英文名称 | 数学含义 | 类型 | 默认值 | 单位 | 合法范围 / 步长 | 依赖 / 互斥 / 联动校验 | 数据源与预热要求 | 状态 | 后端实际消费位置 |
|---|---|---|---|---|---|---|---|---|---|---|
| `evt.tail.enable_evt_sizing` | EVT 仓位上限开关 / Enable EVT Sizing | 将 `evt_notional_cap` 纳入 `N_final` 仓位上限 | `bool` | `false` | — | `true \| false` | 开启后任何活跃标的 `TailStatus != OK` 均 fail-closed 阻断新开仓；日线 500d EVT 永久阻断 | 1h 连续闭合简单收益 ≥ `init_window + window`（默认 3020h ≈ 126d） | `EVIDENCE_GATED_OFF` | `cs_mapt_suite.py:SuiteFeatureFlags.enable_evt_sizing`、`tail_risk.py:evt_notional_cap` |
| `evt.tail.alpha` | 尾部置信水平 $\alpha$ / Tail Confidence Level | VaR / ES 分位水平 | `float` | `0.99` | 概率 | `{0.975, 0.99}` | 后端 `TailRiskConfig` 严格白名单校验；须满足 `0 < 1 - alpha < p_u` | ≥3020 根 1h 柱 | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.alpha`（L53,65） |
| `evt.tail.q_u` | POT 阈值分位 $q_u$ / POT Threshold Quantile | 正损失残差子集上的阈值分位 | `float` | `0.92` | 概率 | `{0.90, 0.92, 0.95}` | 后端白名单校验；与 `window`、`min_exceedances` 共同决定 `p_u = N_u / N_all` | 同上 | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.q_u`（L54,65） |
| `evt.tail.decay` | EWMA 衰减因子 $\lambda$ / EWMA Decay $\lambda$ | 条件方差递推权重 $\sigma_{t+1}^2 = \lambda\sigma_t^2 + (1-\lambda)r_t^2$ | `float` | `0.94` | — | `(0.80, 0.99]` 步长 `0.01`（后端范围 `(0, 1)`） | 自动派生半衰期 `half_life_bars = ln(0.5)/ln(decay)`（0.94 对应 11.20h） | 1h 线性 simple return | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.decay`（L55,72） |
| `evt.tail.half_life_bars` | EWMA 有效半衰期（只读派生）/ EWMA Half-Life | $\ln(0.5)/\ln(\lambda)$ | `float` | `11.20` | `bar(1h)` | 只读派生 | 随 `evt.tail.decay` 实时联动更新 | — | `DERIVED_READONLY` | `tail_risk.py:TailRiskConfig.half_life_bars`（L77–78） |
| `evt.tail.init_window` | EWMA 初始方差窗口 / EWMA Init Window | 初始样本方差（`ddof=1`）预热根数 | `int` | `20` | `bar(1h)` | `[20, 200]` 步长 `5`（后端硬下限 `>=20`） | 预热期返回 `WARMUP`，严禁零填充 | 1h 闭合收益 | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.init_window`（L56,68） |
| `evt.tail.window` | GPD 滚动估计窗口 / GPD Rolling Window | 参与 GPD 拟合的有效标准化残差总样本数 $N_{\text{all}}$ | `int` | `3000` | `bar(1h)` | `[3000, 6000]` 步长 `200`（后端硬下限 `>=3000`） | 仅支持 1h 网格；日线 500d 样本不足（约 20 超额 `<80`）强制 `DATA_BLOCKED` | `init_window + window` 连续 1h 柱 | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.window`（L57,68） |
| `evt.tail.min_exceedances` | 最小超额样本数 / Min POT Exceedances | 启动 GPD MLE 所需的最低超阈值观测数 $N_u$ | `int` | `80` | 样本 | `[80, 300]` 步长 `10`（后端硬范围 `[80, window]`） | 不足返 `INSUFFICIENT_TAIL`，禁止降低门槛凑通过 | 同上 | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.min_exceedances`（L58,69） |
| `evt.tail.refit_interval` | GPD 重拟合间隔 / GPD Refit Interval | 降频重拟合周期（期间逐 Bar 更新 $\hat{\sigma}_{t+1}$） | `int` | `24` | `bar(1h)` | `[1, 24]` 步长 `1`（后端硬范围 `[1, 24]`） | 缓存键绑定数据指纹/方向/参数/版本；过期或失败不沿用旧成功拟合 | 同上 | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.refit_interval`（L59,69） |
| `evt.tail.min_scale` | 最小波动率护栏 / Min Scale Guard | 防止近零方差制造虚假极端残差的下限 | `float` | `1e-12` | — | `[1e-12, 1e-6]` | 方差 $\le \text{min\_scale}^2$ 返 `INVALID_SCALE` | 同上 | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.min_scale`（L60,72） |
| `evt.tail.shock_z` | 极端残差熔断阈值 / Shock Z-Score Guard | 近 `age+1` 根残差 $|z|\ge \text{shock\_z}$ 触发拒单 | `float` | `12.0` | $\sigma$ | `[5.0, 20.0]` 步长 `0.5` | 触发即返回 `HIGH_RISK_REJECT:VOLATILITY_SHOCK` | 同上 | `EDITABLE_IN_DRAFT` | `tail_risk.py:TailRiskConfig.shock_z`（L61,464） |
| `evt.tail.screen_xi` | 尾形状 $\xi > 0.35$ 筛除开关 / Shape Screen $\xi>0.35$ | 是否将 $\xi > 0.35$ 的标的直接判 `HIGH_RISK_REJECT` | `bool` | `false` | — | `true \| false` | 默认关闭（02 规格：独立敏感性实验，不默认以 $\xi$ 单项判方向）；无论开关与否，$\xi \ge 0.95$ 恒拒、$\xi \ge 1.0$ 恒判 `DIVERGENT_ES` | GPD 成功收敛 | `EDITABLE_WITH_NEW_TRIAL` | `tail_risk.py:TailRiskConfig.screen_xi`（L62,405） |
| `evt.tail.single_symbol_es_budget` | 单币方向性 ES 预算 / Single-Symbol ES Budget | $N_{\text{evt}} = E \cdot \min(b_{\text{es}} / \text{ES}, L_{\max})$ 中的 $b_{\text{es}}$ | `float` | `0.01` | 权益占比 | `(0.001, 0.01]` 步长 `0.001` | **修复 GAP-04**：硬上限 `0.01`（对齐 `tail_risk.py:529`）；原 3% 仅作历史文档参考不可直接生效 | 有效 1h `RiskEstimate` | `EDITABLE_IN_DRAFT` | `tail_risk.py:evt_notional_cap(es_budget=...)`、`cs_mapt_suite.py:SuiteFeatureFlags.single_symbol_es_budget` |
| `evt.tail.max_leverage_cap` | EVT 单币杠杆封顶 / EVT Max Leverage Cap | $N_{\text{evt}}$ 的名义杠杆上界 $L_{\max}$ | `float` | `1.0` | 倍 | `(0.1, 1.0]` 步长 `0.1` | **修复 GAP-04**：硬上限 `1.0`（对齐 `tail_risk.py:529`） | 同上 | `EDITABLE_IN_DRAFT` | `tail_risk.py:evt_notional_cap(leverage_cap=...)`、`cs_mapt_suite.py:SuiteFeatureFlags.max_leverage_cap` |
| `evt.scenarios.horizons_h` | 联合场景评估期限 / Joint Scenario Horizons | 组合多期限经验 ES 与 FHS 对照期限 | `array<int>` | `[4, 12]` | `h` | 子集 `⊆ {4, 12, 24, 72, 168}` | 选入 `>=24h` 递归 FHS 须显式打开 `allow_long_horizon_fhs`（D-05 退化警告）；`R02_JOINT` 经验历史场景允许全部期限作保守基线 | 同期多资产简单收益序列 | `EDITABLE_IN_DRAFT` | `tail_scenarios.py:HORIZONS_MS`、`run_cs_mapt_evt_risk_v2.py:default_joint_horizons` |
| `evt.scenarios.allow_long_horizon_fhs` | 允许 $\ge 24\text{h}$ 递归 FHS（D-05）/ Allow $\ge 24\text{h}$ Recursive FHS | 启用 24h/72h/168h 递归 EWMA-FHS 场景 | `bool` | `false` | — | `true \| false` | 默认强制 `false`（`EV-20261221-01` 证实空头 24h/168h 递归 EWMA 方差膨胀导致 FZ0 明显劣于 `R02_JOINT`） | 同上 | `EVIDENCE_GATED_OFF` | `run_cs_mapt_evt_risk_v2.py:default_joint_horizons(allow_long_horizon_fhs=...)` |
| `evt.scenarios.fallback_policy` | 经验回退合同 / Empirical Fallback Policy | `min_nonoverlap_tail`、`min_coverage_days`、`max_stress_loss`、`budget_fraction` | `object` | `min_tail=20, min_cov=90d, max_stress=0.15, budget_frac=0.50` | — | `budget_fraction ∈ (0, 1)`、`min_nonoverlap_tail >= 1`；必须含全部 6 项 `STRESS_NAMES` | 非 `OK` 时仅显式允许降额进入 `FALLBACK_EMPIRICAL`，永不渲染为 `OK` | 同步历史场景 + 6 项压力损失 | `EDITABLE_IN_DRAFT` | `tail_scenarios.py:FallbackPolicy` / `empirical_fallback` |
| `evt.dependence.min_abs_correlation` | 相关性聚类连边阈值 / Dependence Edge Threshold | 共同风险分组图（绝对相关连通分量）的最小连边阈值 | `float` | `0.65` | 相关系数 | `(0.10, 1.00]` 步长 `0.05` | 仅用于 EWMA 协方差共同风险聚类（`tail_dependence=None`，明确区别于尾部依赖）；支持 `step_ms ∈ {1h, 4h}` | 同期多资产简单收益（含基准，≥`init_window`） | `EDITABLE_IN_DRAFT` | `risk_dependence.py:dependence_snapshot(min_abs_correlation=...)` |
| `evt.dependence.step_hours` | 依赖估计时钟 / Dependence Clock Step | EWMA 协方差矩阵更新频率 | `int` | `1` | `h` | `{1, 4}` | 仅接受 `1h` 或 `4h`（`risk_dependence.py:67`） | 同期闭合收益 | `EDITABLE_IN_DRAFT` | `risk_dependence.py:dependence_snapshot(step_ms=...)` |

##### B.4 公共组合风险预算、双账本与执行成本参数（三套策略 L2/L3 共享）

| 参数唯一 ID | 中英文名称 | 数学含义 | 类型 | 默认值 | 单位 | 合法范围 / 步长 | 依赖 / 互斥 / 联动校验 | 数据源与预热要求 | 状态 | 后端实际消费位置 |
|---|---|---|---|---|---|---|---|---|---|---|
| `risk.initial_equity` | 模拟初始权益 / Initial Equity | 独立模拟现金账户起步权益 | `float` | `100000.0` | USDT | `[1000.0, 10000000.0]` 步长 `1000` | L3 首对提案锁死 `100000.0` | 无 | `EDITABLE_IN_DRAFT`（L3 `GOVERNANCE_LOCKED`） | `shared_capital_portfolio.py:SharedPortfolioSpec.initial_equity` |
| `risk.trade_loss` | 单笔计划止损风险上限 / Per-Trade Planned Loss Cap | 单笔计划最大亏损占权益比例 | `float` | `0.005` | 权益占比 | `(0.0005, 0.005]` 步长 `0.0005`（保守对照 `0.0025`） | 后端 `RiskBudget` 硬上限 `0.005`；必须 `<= risk.max_loss` | 标价 + 止损/压力损失 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.trade_loss`（L23,37） |
| `risk.max_loss` | 组合总计划损失上限 / Portfolio Planned Loss Cap | 全部在持 + 在途订单计划损失之和上限 | `float` | `0.02` | 权益占比 | `(0.002, 0.02]` 步长 `0.001`（保守对照 `0.01`） | 后端 `RiskBudget` 硬上限 `0.02`；`split_sleeves=true` 时每袖套上限 `max_loss * 0.5` | 同上 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.max_loss`（L24,38） |
| `risk.stress_loss` | 无止损压力损失代理 / Unstopped Stress Loss Rate | 无结构止损持仓（如 CS）替代风险的单位名义压力损失率 | `float` | `0.10` | 名义占比 | `[0.05, 0.50]` 步长 `0.01` | 必填 `>0`；L3 首对提案硬校验 `== 0.10` | 无 | `EDITABLE_IN_DRAFT`（L3 `GOVERNANCE_LOCKED`） | `planned_risk.py:RiskBudget.stress_loss`（L21,105） |
| `risk.gap_fraction` | 跳空缓冲比例 / Gap Buffer Fraction | 叠加在止损/压力损失之外的跳空保守缓冲 | `float` | `0.02` | 名义占比 | `[0.00, 0.10]` 步长 `0.005` | L3 首对提案硬校验 `== 0.02` | 无 | `EDITABLE_IN_DRAFT`（L3 `GOVERNANCE_LOCKED`） | `planned_risk.py:RiskBudget.gap_fraction`（L22,111） |
| `risk.max_gross` | 组合总名义上限 / Max Gross Exposure | 总绝对名义占权益倍数 | `float` | `1.0` | 倍 | `(0.1, 1.0]` 步长 `0.05` | 后端 `RiskBudget` 硬上限 `1.0`（无额外杠杆研究基线） | 标价 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.max_gross`（L25,38） |
| `risk.max_net` | 组合净敞口上限 / Max Net Exposure | 净方向名义绝对值占权益倍数 | `float` | `1.0` | 倍 | `(0.05, 1.0]` 步长 `0.05` | 后端硬上限 `1.0`；`<= risk.max_gross` | 标价 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.max_net`（L26,38） |
| `risk.max_symbol` | 单币总名义上限 / Max Single-Symbol Exposure | 跨双袖套合并后单合约名义占权益上限 | `float` | `0.25` | 权益占比 | `(0.05, 0.25]` 步长 `0.01` | 后端硬上限 `0.25` | 标价 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.max_symbol`（L27,39） |
| `risk.max_positions` | 统一账户最大持仓数 / Max Account Positions | 账户同时持有的最大独立合约数 | `int` | `8` | 币 | `[1, 8]` 步长 `1`（对照 `{3, 5, 8}`） | 后端硬上限 `8`；必须 `>= risk.max_intra` | 无 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.max_positions`（L28,48） |
| `risk.max_intra` | 日内最大并发持仓数 / Max INTRA Positions | `INTRA` 袖套最大同时持有独立合约数 | `int` | `3` | 币 | `[1, 3]` 步长 `1` | 后端硬上限 `3`；超限拒单但仍写入 `VirtualTracker` | 无 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.max_intra`（L29,48） |
| `risk.daily_opens` | 单币 UTC 日最大开仓次数 / Max Daily Opens per Symbol | `INTRA` 单合约每个 UTC 日最大实际成交开仓笔数 | `int` | `3` | 笔/日 | `[1, 3]` 步长 `1` | 后端硬上限 `3`；不限制平仓减风险 | 成交时间戳 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.daily_opens`（L30,48） |
| `risk.scale_down` | 超限缩量策略 / Over-Limit Scale Down | 风险超限时按剩余额度缩量（`true`）或直接拒绝（`false`） | `bool` | `true` | — | `true \| false` | 缩量后低于交易所 `min_notional`/`min_qty` 仍拒绝 | 合约精度 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.scale_down`（L31,276） |
| `risk.split_sleeves` | 启用双袖套独立预算 / Split Sleeves Budget | 将 `max_loss` 50/50 独立切分给 `CS` 与 `INTRA` | `bool` | `false`（EVT 融合自动 `true`） | — | `true \| false` | `DualAlphaCoordinator` 强制要求 `true`；多袖套混入且 `false` 抛 `ValueError` | 无 | `DERIVED_READONLY` | `planned_risk.py:RiskBudget.split_sleeves`（L32,168）、`cs_mapt_suite.py:474` |
| `risk.group_cap` | 相关性/板块组名义上限 / Group Exposure Cap | 同一风险组最大名义占权益比例 | `float \| null` | `null` | 权益占比 | `null` 或 `(0.10, 1.00]` 步长 `0.05` | 非空时要求全部持仓和候选均带有效 `group` 标签，否则拒单 `MISSING_GROUP` | `dependence_snapshot` 组或 PIT 板块 | `EDITABLE_IN_DRAFT` | `planned_risk.py:RiskBudget.group_cap`（L34,45,163） |
| `risk.max_drawdown_halt` | 账户峰值回撤熔断线 / Peak Drawdown Halt | 触及峰值回撤后永久停止新开仓、仅允许只减仓退出 | `float` | `0.10` | 比例 | `[0.05, 0.30]` 步长 `0.01`（后端范围 `(0, 1)`） | 触及后至样本段末不得复开；L3 首对锁死 `0.10` | 逐日/逐事件标记权益 | `EDITABLE_IN_DRAFT`（L3 `GOVERNANCE_LOCKED`） | `shared_capital_portfolio.py:SharedPortfolioSpec.max_drawdown_halt`、`shared_events.py` |
| `cost.fee_bps` | 吃单手续费（L2 假设）/ Taker Fee (L2 Hypothetical) | L2 探索单边吃单费率；L3 改由时变历史费表 `FeeInterval` 注入 | `float` | `5.0` | `bps` | `[0.0, 20.0]` 步长 `0.5` | L3 模式下自动切换为 `DERIVED_READONLY`（读绑定 `fee_schedules`）；禁止 L2 假设 maker=0 | L2: 签字 `cost_assumptions.json`；L3: `FeeInterval` | `EDITABLE_IN_DRAFT`（L3 `DATA_BLOCKED`） | `cs_mapt_pair_job.py:501`、`paired_execution_adapter.py:FeeInterval` |
| `cost.slippage_bps` | 单边滑点/冲击代理 / Slippage Proxy per Side | 按成交分钟开盘价向不利方向偏移并舍入至 `tick_size` | `float` | `3.5` | `bps` | `[0.0, 25.0]` 步长 `0.5` | 冲击已计入成交价 `fill_price`，不重复扣费；L3 首对硬校验 `3.5` | L2: 签字假设；L3: `impact_evidence` | `EDITABLE_IN_DRAFT`（L3 `GOVERNANCE_LOCKED`） | `shared_events.py:_tick`、`cs_mapt_pair_job.py:250,502` |
| `cost.sensitivity_grid_bps` | L2 手续费敏感性网格 / L2 Fee Sensitivity Grid | L2 探索一次运行同步输出的费率敏感性阶梯 | `array<float>` | `[2.0, 5.0, 10.0]` | `bps` | 1–5 项单调递增，每项 `[0, 50]` | 仅 L2 消费；双倍可变成本（`2×`）另由冻结账本直接推导（不加倍资金费） | 同 L2 | `EDITABLE_IN_DRAFT` | `cs_mapt_pair_job.py:499` |
| `cost.max_volume_participation` | 分钟成交量参与上限 / Max Volume Participation | 单分钟成交上限为参考闭合分钟基币成交量的比例 | `float` | `0.01` | 比例 | `[0.005, 0.10]` 步长 `0.005` | L3 首对硬校验 `0.01`；超量产生部分成交与撤单 | 完整 1m `volume` | `EDITABLE_IN_DRAFT`（L3 `GOVERNANCE_LOCKED`） | `shared_events.py:167`、`cs_mapt_pair_job.py:250,503` |
| `cost.maintenance_fraction` | 逐仓维持保证金率（L2 代理）/ Maint. Margin Rate | L2 近似逐仓维持率；L3 改由多档 `MarginInterval.tiers` 注入 | `float` | `0.05` | 比例 | `(0.004, 0.25]` 步长 `0.005` | L3 模式下只读展示分档阶梯（当前 11 项外部阻塞之一） | L2: 签字代理；L3: `MarginInterval` | `EDITABLE_IN_DRAFT`（L3 `DATA_BLOCKED`） | `cs_mapt_pair_job.py:470`、`paired_execution_adapter.py:MarginTier` |
| `cost.liquidation_fee_bps` | 强平清算费率 / Liquidation Fee | 触发逐仓强平时的名义清算罚金 | `float` | `50.0` | `bps` | `[0.0, 200.0]` 步长 `5.0` | L3 由 `MarginTier.liquidation_bps` 决定 | 同保证金 | `EDITABLE_IN_DRAFT`（L3 `DATA_BLOCKED`） | `shared_events.py:100`、`paired_execution_adapter.py:78` |
| `cost.funding_source` | 资金费结算来源（锁定）/ Funding Settlement Source | 逐事件真实结算费率与结算标价，严禁固定 8h 近似或静默填零 | `enum` | `"VERIFIED_SETTLEMENT_EVENTS"` | — | `["VERIFIED_SETTLEMENT_EVENTS"]` | 现金流 $-Q(t^-)\cdot k\cdot M_{\text{settle}}\cdot \text{rate}$；缺失即阻断，绝不补零 | 独立历史结算事件 + 结算标价 | `GOVERNANCE_LOCKED` | `paired_execution_adapter.py`、`net_expectancy.py:_funding_cashflow` |

---

## 3. 机器可读参数 Schema 合同规范（草案）

### 3.1 统一 Schema 架构设计（`cs_mapt_param_schema/1`）

后端 Python 模块 `src/sigforge/layer7_evolution/research/cs_mapt_workbench_schema.py` 作为**唯一权威 Schema 源（SSOT）**，通过 `GET /api/research/cs-mapt/workbench/catalog` 下发给前端。前端复用 `IntradayParamField` 渲染引擎按 Schema 驱动生成表单、数学公式说明、联动校验、数据阻塞提示与只读锁定徽章，**彻底消灭前后端参数漂移与伪参数**。

```json
{
  "$schema_contract": "cs_mapt_param_schema/1",
  "schema_revision": "2026-12-22.1",
  "authorizes_orders": false,
  "holdout_cutoff_utc": "2026-12-01T00:00:00Z",
  "strategies": {
    "CS-MAPT-CS": {
      "strategy_id": "CS-MAPT-CS",
      "name_zh": "截面多因子动量策略",
      "name_en": "Cross-Sectional Multi-Factor Momentum",
      "supported_modes": ["L1", "L2", "L3"],
      "default_mode": "L1",
      "presets": [
        {
          "preset_id": "cs_l1_core8",
          "name_zh": "L1 首轮八因子统计基线（对照）",
          "mode": "L1",
          "values": {
            "cs.model_variant": "A07",
            "cs.portfolio_variant": "LS",
            "cs.standardization": "rank",
            "cs.factors.enabled": ["csmom_5d", "F1", "F2", "F3", "F5", "F6", "F7", "F8"],
            "cs.l1.horizons_h": [24, 72, 168],
            "cs.l1.entry_delay_minutes": 1
          }
        },
        {
          "preset_id": "cs_pair_a02_vs_a00",
          "name_zh": "L2/L3 最小配对基线（A02-LS vs A00-LO）",
          "mode": "L2",
          "values": {
            "cs.model_variant": "A02",
            "cs.portfolio_variant": "LS",
            "cs.factors.csmom_lookback_hours": 120,
            "cs.selection.entry_quantile": 0.20,
            "cs.selection.retain_quantile": 0.35,
            "cs.selection.weighting": "equal",
            "cs.selection.absolute_filter": false,
            "cs.holding.max_holding_hours": 168,
            "cs.sizing.gross_scalar": 0.08
          }
        },
        {
          "preset_id": "cs_minimal_f1_f3",
          "name_zh": "L2 最小去冗余双因子（A07: F1 + F3）",
          "mode": "L2",
          "values": {
            "cs.model_variant": "A07",
            "cs.portfolio_variant": "LS",
            "cs.selection.weighting": "equal",
            "cs.factors.enabled": ["F1", "F3"],
            "cs.factors.weights": {"F1": 50, "F3": 50}
          }
        }
      ],
      "groups": [
        {"id": "basic_variant", "tier": "basic", "title_zh": "研究模式、模型变体与多空形态"},
        {"id": "factors_weights", "tier": "basic", "title_zh": "八因子启停、权重与归一化"},
        {"id": "selection_holding", "tier": "basic", "title_zh": "选币滞回、持仓期限与仓位上限"},
        {"id": "universe_window", "tier": "basic", "title_zh": "资产池、时间窗与预热配置"},
        {"id": "risk_budget", "tier": "advanced", "title_zh": "组合风险预算与熔断护栏"},
        {"id": "execution_cost", "tier": "advanced", "title_zh": "执行延迟、交易成本与保证金代理"},
        {"id": "statistical_inference", "tier": "advanced", "title_zh": "块自助法与 BY-FDR 统计推断"}
      ],
      "parameters": [
        {
          "id": "cs.model_variant",
          "group": "basic_variant",
          "tier": "basic",
          "label_zh": "Alpha 模型变体",
          "label_en": "Alpha Model Variant",
          "math_desc": "决定截面分数由基准、单因子、固定对照权重或自定义归一权重合成。",
          "type": "enum",
          "options": ["A00_CASH", "A00", "A01", "A02", "A03", "A04", "A05", "A06", "A07", "A07_ER", "A07_GROUPS", "CUSTOM_WEIGHTED"],
          "default": "A07",
          "unit": null,
          "governance_state": "EDITABLE_WITH_NEW_TRIAL",
          "data_requirements": ["closed_1h_ohlcv"],
          "warmup_hours": 121,
          "constraints": {
            "mutual_exclusions": [
              {"when_in": ["A00", "A00_CASH"], "forbid": {"cs.selection.absolute_filter": true, "cs.selection.weighting": "inverse_vol", "cs.portfolio_variant": "BN"}}
            ],
            "requires_flags": [
              {"when_in": ["A05", "A06", "A07_GROUPS"], "require": {"cs.factors.enable_eight_factors": true}, "data_block_code": "MISSING_PIT_CLASSIFICATION"}
            ]
          },
          "backend_binding": {
            "module": "sigforge.layer7_evolution.research.cross_sectional_momentum",
            "callable": "generate_targets",
            "field": "model",
            "sha_locked_upstream": true,
            "adapter": "sigforge.layer7_evolution.research.cs_mapt_cs_runner"
          }
        },
        {
          "id": "cs.factors.weights",
          "group": "factors_weights",
          "tier": "basic",
          "label_zh": "因子权重配比（自动归一 100%）",
          "label_en": "Factor Weights (Normalized to 100%)",
          "math_desc": "按互质正整数比例传入 mean_rank_score，禁止在因子缺失时静默重分配权重。",
          "type": "weight_map",
          "default": {"F1": 50, "F3": 50},
          "unit": "%",
          "min": 0,
          "max": 100,
          "step": 1,
          "normalize_sum": 100,
          "governance_state": "EDITABLE_IN_DRAFT",
          "applicable_when": {"cs.model_variant": ["CUSTOM_WEIGHTED"]},
          "blocked_keys": {"F4": "MISSING_PIT_CLASSIFICATION", "F8": "UNSIGNED_RISK_FEATURE_USE_F8_SIGNED"},
          "backend_binding": {
            "module": "sigforge.layer7_evolution.research.cs_mapt_cs_runner",
            "callable": "combine_custom_factors",
            "field": "factor_weights",
            "sha_locked_upstream": false
          }
        }
      ],
      "cross_rules": [
        {"rule_id": "CS_R01", "expr": "cs.selection.entry_quantile <= cs.selection.retain_quantile", "severity": "ERROR", "message_zh": "入围分位不得大于滞回保留分位"},
        {"rule_id": "CS_R02", "expr": "cs.portfolio_variant != 'BN' || has_daily_seals", "severity": "BLOCK", "message_zh": "Beta 中性变体必须提供逐日封存历史（DAILY_SEALS）"},
        {"rule_id": "CS_R03", "expr": "window.end_utc <= '2026-12-01'", "severity": "GOVERNANCE_BLOCK", "message_zh": "禁止触及 2026-12-01 UTC 起的确认性 Holdout 区间"},
        {"rule_id": "CS_R04", "expr": "!(includes(cs.factors.enabled, 'F1') && includes(cs.factors.enabled, 'F7'))", "severity": "WARNING", "message_zh": "L1 实证显示 F1 与 F7 高度共线（Spearman=+0.869, VIF=13.14），建议仅保留其一作主因子"}
      ]
    },
    "CS-MAPT-INTRA": {
      "strategy_id": "CS-MAPT-INTRA",
      "name_zh": "日内趋势与结构择时策略",
      "name_en": "Intraday Multi-Clock Trend & Structure Timing",
      "supported_modes": ["L2", "L3"],
      "default_mode": "L2",
      "presets": [
        {
          "preset_id": "intra_tsmom_baseline",
          "name_zh": "纯日内 4h 趋势基线（INTRA_TSMOM）",
          "mode": "L2",
          "values": {"intra.model": "TSMOM", "intra.holding.horizon_hours": 24, "intra.holding.baseline_exit_rule": "RANK_BUFFER"}
        },
        {
          "preset_id": "intra_csmom_baseline",
          "name_zh": "纯日内 1h 截面动量基线（INTRA_CSMOM）",
          "mode": "L2",
          "values": {"intra.model": "CSMOM", "intra.holding.horizon_hours": 24, "intra.holding.baseline_exit_rule": "RANK_BUFFER"}
        },
        {
          "preset_id": "intra_structure_2r",
          "name_zh": "修正结构择时基线（FIXED_2R + APPROX_VP）",
          "mode": "L2",
          "values": {
            "intra.model": "STRUCTURE",
            "intra.vp.source_mode": "APPROX_VP",
            "intra.vp.measure": "quote",
            "intra.vp.rolling": false,
            "intra.structure.exit_mode": "FIXED_2R",
            "intra.structure.require_contraction": false,
            "intra.structure.allow_reentry": false,
            "intra.virtual.enable_serial_loss_filter": false
          }
        },
        {
          "preset_id": "intra_structure_frozen_target",
          "name_zh": "冻结结构高点目标对照（STRUCTURE）",
          "mode": "L2",
          "values": {"intra.model": "STRUCTURE", "intra.structure.exit_mode": "STRUCTURE"}
        }
      ],
      "cross_rules": [
        {"rule_id": "IN_R01", "expr": "(intra.structure.exit_mode == 'ATR_TRAIL') == (intra.structure.trail_multiple != null)", "severity": "ERROR", "message_zh": "ATR_TRAIL 模式必须且仅在该模式下配置正值 trail_multiple"},
        {"rule_id": "IN_R02", "expr": "intra.vp.source_mode != 'TRADE_VP' || has_trade_buckets", "severity": "BLOCK", "message_zh": "当前缺少逐 15m 桶成交笔数证明（TradeBucket），TRADE_VP 数据阻塞，请切换至 APPROX_VP 探索基线"},
        {"rule_id": "IN_R03", "expr": "intra.publication_delay_ms < 900000", "severity": "ERROR", "message_zh": "发布延迟必须严格小于单个 15m 柱（900,000 ms）"},
        {"rule_id": "IN_R04", "expr": "risk.max_intra <= risk.max_positions && risk.max_intra <= 3", "severity": "ERROR", "message_zh": "日内并发持仓上限硬约束 1..3 且不得超过账户总持仓上限"}
      ]
    },
    "CS-MAPT-EVT": {
      "strategy_id": "CS-MAPT-EVT",
      "name_zh": "双 Alpha、概率预测与极值风险融合体系",
      "name_en": "Dual-Alpha, Probabilistic Expectancy & EVT Risk Fusion",
      "supported_modes": ["L1_RISK_CALIBRATION", "L2", "L3"],
      "default_mode": "L1_RISK_CALIBRATION",
      "presets": [
        {
          "preset_id": "evt_1h_calibration_v2",
          "name_zh": "1h EWMA-EVT-GPD 风险校准基线（v2，禁用≥24h FHS）",
          "mode": "L1_RISK_CALIBRATION",
          "values": {
            "evt.tail.alpha": 0.99,
            "evt.tail.q_u": 0.92,
            "evt.tail.decay": 0.94,
            "evt.tail.init_window": 20,
            "evt.tail.window": 3000,
            "evt.tail.min_exceedances": 80,
            "evt.tail.refit_interval": 24,
            "evt.tail.shock_z": 12.0,
            "evt.tail.screen_xi": false,
            "evt.scenarios.horizons_h": [4, 12],
            "evt.scenarios.allow_long_horizon_fhs": false
          }
        },
        {
          "preset_id": "evt_dual_alpha_reconciliation_ablation",
          "name_zh": "双 Alpha 净额对账与共同风险消融（默认关闭高级门禁）",
          "mode": "L2",
          "values": {
            "evt.fusion.enable_dual_alpha_fusion": true,
            "risk.split_sleeves": true,
            "evt.prob.enable_probability_gate": false,
            "evt.tail.enable_evt_sizing": false,
            "evt.fusion.enable_regime_switch": false,
            "evt.fusion.enable_kelly": false
          }
        }
      ],
      "cross_rules": [
        {"rule_id": "EV_R01", "expr": "evt.tail.single_symbol_es_budget <= 0.01 && evt.tail.max_leverage_cap <= 1.0", "severity": "ERROR", "message_zh": "对齐 tail_risk.evt_notional_cap 硬边界：单币 ES 预算 <=1%，杠杆封顶 <=1.0x"},
        {"rule_id": "EV_R02", "expr": "!evt.fusion.enable_dual_alpha_fusion || (risk.split_sleeves == true && evt.fusion.cs_sleeve_ref != null && evt.fusion.intra_sleeve_ref != null)", "severity": "ERROR", "message_zh": "双 Alpha 融合必须启用双袖套独立风险预算并绑定 CS 与 INTRA 规格"},
        {"rule_id": "EV_R03", "expr": "evt.tail.min_exceedances >= 80 && evt.tail.min_exceedances <= evt.tail.window && evt.tail.window >= 3000", "severity": "ERROR", "message_zh": "GPD 窗口不得低于 3000 根 1h 柱，最小超额不得低于 80（日线 500d 样本不足永久阻断）"},
        {"rule_id": "EV_R04", "expr": "!any_gte(evt.scenarios.horizons_h, 24) || evt.scenarios.allow_long_horizon_fhs == true", "severity": "WARNING", "message_zh": "EV-20261221-01 实证显示 >=24h 空头递归 FHS 出现尾部方差放大退化，默认仅使用 4h/12h FHS 与 R02_JOINT 保守基线"}
      ]
    }
  }
}
```


---

## 4. 产品信息架构与 UI/UX 设计

### 4.1 视觉系统继承与设计边界（Hallmark v2.0.0 Light Grid）

三套新策略工作台**100% 继承 SigForge 既有视觉系统**（详见 `frontend/src/index.css` 与 `DESIGN.md` Part II），不另立暗色主题、不引入第三方 UI 组件库、不改变顶栏与轨道结构：

| 视觉维度 | 权威规范（继承既有） | 在 CS-MAPT 工作台中的应用约束 |
| :--- | :--- | :--- |
| 画布与容器 | 画布 `#fafafa`（`--bg`）、轨道 `max-w-[1480px] border-x border-line`、白底面板 `.sf-panel`（`#ffffff`，上下 `1px` 细线，`28px` 内边距，`0px` 面板圆角）、微抬 `.sf-well`（`#f4f5f7`）、十字锚角 `CrosshairCorners` | 所有工作台区块封装于 `Panel` + `ScreenHead` + `Readout`；表格采用 `.sf-table`，键值行采用 `.sf-rows`；控件圆角 `3–4px`（`.sf-field`）。**严禁使用当前代码库中未定义样式的 `.sf-input` 与 `bg-surface-2`**（`StrategyInterview` 遗留样式缺陷）。 |
| 色彩语义与隔离 | 主墨 `#0f172a`、次墨 `#475569`、弱墨 `#64748b`；主强调 `Cobalt #0462d3`；正向/盈利 `Jade #0d7a50`；负向/回撤/阻断 `Crimson #c22c44`；降级/告警 `Amber #9a5c0a`；模拟/探索研究态 `Iris #4e41bb`（**Iris 隔离铁律**） | 所有 L1/L2/L3 研究回测页顶栏强制展示 `SimBadge` / `Tag tone="sim"`（标注 `L1 统计` / `L2 假设成本探索` / `L3 正式经济回测`），绝不用实盘 `Cobalt/Jade` 冒充已认证实盘资格；**单页仅一个主行动按钮使用 Cobalt 实心（One Tide 原则）**。 |
| 字体与排版 | 显示标题 `Newsreader`（`--font-display`）、正文与表格 `Source Serif 4` + `Noto Serif SC`（`--font-text`，全局 `tabular-nums lining-nums`）、参数 ID/公式/SHA/日志/代码 `JetBrains Mono`（`.font-code`） | 参数唯一 ID（如 `cs.factors.weights`）、`spec_sha256`、`record_id`、公式与任务日志全部使用 `.font-code` 等宽排版；所有 `null`/`undefined`/未运行指标统一渲染为 `--`，严禁输出 `0`、`NaN` 或伪造 `PASS`。 |
| 数据诚实与状态徽章 | `Tag` 仅限 `neutral / up / down / warn / sim / tide` 六种语义态 | `UNKNOWN`、`INSUFFICIENT`、`NOT_RUN`、`BLOCKED_*`、`UNVERIFIED` 统一映射 `warn` 或 `down`，**绝不映射 `up`**；被阻断数据项必须内联显示阻塞码、缺口明细与解锁条件。 |

### 4.2 信息架构与零重复路由集成

现有路由工具 `frontend/src/utils/routes.ts` 已经为 `models/backtests` 开启了第三段路径参数（`ITEM_SUBS['models/backtests'] = true`，合法正则 `^[A-Za-z0-9][A-Za-z0-9._+-]*$`），因此**无需新增顶层导航栏入口、无需改动 `NAV_GROUPS` 或 `App.tsx` 顶层壳结构**，直接在现有「策略构建与回测」（`#/models/backtests`）内部扩展为统一的四策略研究总台 + 历史控制台：

| 路由 Hash | 当前状态 | 目标定位与渲染内容 | 既有能力保护 |
| :--- | :--- | :--- | :--- |
| `#/models/backtests` | `ResearchScopeWorkbench` 静态 3 段 `<details>` + `FirstPairPanel` | **策略研究总览（Strategy Hub）**：4 张独立策略资产卡（`divergence_reversal`、`CS-MAPT-CS`、`CS-MAPT-INTRA`、`CS-MAPT-EVT`），展示各自当前数据资格、L1/L2/L3 开放度、历史实证结论、已存草案/实验数及「进入工作台」按钮；下方保留精简版 CS-MAPT 首组已冻结配对回测证据与全范围数据就绪度摘要。 | 完整保留既有 `FirstPairPanel` 证据查看与「查看经典回测与工具（`view=history`）」切换。 |
| `#/models/backtests/divergence_reversal` | 渲染 `StrategyResearchView`（Node `StrategyInterview` 在上方 + 4 个 Tab） | **大背离日内回测工作台（完整保留）**：保持 `IntradaySpecSection`、Phase 2–3 合同、既有 API 与 Golden 测试零回归；可选将上方无关的 Node NL `StrategyInterview` 收纳至独立 Tab 或折叠抽屉（待第 7.5 节所有者确认），使大背离进入即直达参数与结果。 | **100% 保护大背离策略**；`GianlucaWaveConfigPanel`、周频、深度序列、诊断与指标目录全部保留在 `view=history` 中。 |
| `#/models/backtests/CS-MAPT-CS` | 被 `researchScope.ts` 折叠回静态 `overview` | **CS-MAPT-CS 独立研究工作台**：截面多因子动量策略六大功能区完整闭环（L1 因子检验 / L2 假设成本探索 / L3 门禁检查）。 | 不触碰 `cs_mapt_first_pair.json` 既有只读证据。 |
| `#/models/backtests/CS-MAPT-INTRA` | 被 `researchScope.ts` 折叠回静态 `overview` | **CS-MAPT-INTRA 独立研究工作台**：日内多时钟趋势与 15m 结构择时六大功能区完整闭环（明确披露 `APPROX_VP` vs `TRADE_VP` 与 L3 数据阻断）。 | 不与大背离或 `gianluca_wave_expectancy` 混淆，独立策略身份与存储分区。 |
| `#/models/backtests/CS-MAPT-EVT` | 被 `researchScope.ts` 折叠回静态 `overview` | **CS-MAPT-EVT 独立研究工作台**：双 Alpha 净额融合、概率预期与 1h EWMA-EVT-GPD 极值风险六大功能区完整闭环（L1 风险校准 / L2 融合消融 / L3 门禁检查）。 | 不放宽 D-04/D-05 风险边界与实盘禁用锁。 |
| `#/models/backtests`（`view=history` 切换态） | 渲染完整 `StrategyResearchView` | **经典研究工具箱（完整保留）**：NL 策略访谈、周频/日内/深度序列、Gianluca 波浪期望（41 参数）、研究诊断与指标字典。 | 零删除、零破坏。 |

```text
#/models/backtests  (模块：策略构建与回测)
├── [总览] 策略资产列表（Strategy Hub）
│   ├── Card 1: 大背离策略 (divergence_reversal v2.0)        [保留 · 日内实证基线]    → #/models/backtests/divergence_reversal
│   ├── Card 2: CS-MAPT-CS 截面多因子动量                    [开放研究 · L1/L2]       → #/models/backtests/CS-MAPT-CS
│   ├── Card 3: CS-MAPT-INTRA 日内趋势与结构择时              [开放研究 · L2/受限]     → #/models/backtests/CS-MAPT-INTRA
│   ├── Card 4: CS-MAPT-EVT 双 Alpha 与极值风险融合           [开放研究 · L1校准/L2]   → #/models/backtests/CS-MAPT-EVT
│   └── [底部折叠] 首组配对基线证据 (FirstPairPanel) & 全域 17 项数据就绪度总览
├── [切换按钮] 经典研究工具箱 (StrategyResearchView: NL构建 / 周频 / 日内 / 序列 / Gianluca波浪 / 诊断 / 指标)
└── [进入任一 CS-MAPT 策略] 统一六区策略研究工作台（按 strategy_id 动态加载 Schema 与专属分析视图）
```

### 4.3 统一六区策略研究工作台布局与关键交互

三套 CS-MAPT 策略共享同一套 `CsMaptStrategyWorkbench` 壳层与六段子导航（`SubNav`），根据后端下发的 `cs_mapt_param_schema/1` 动态渲染参数控件、公式卡片、专属分析面板与阻塞说明，避免复制三份平行页面。

#### 顶部固定信息头（Workbench Header）

```text
+---------------------------------------------------------------------------------------------------+
| <- 返回策略资产列表   CS-MAPT-CS · 截面多因子动量策略                        [研究专用 · 严禁实盘] |
| Readout:  当前草案: v3 (未保存修改) | 模式: [L1 统计] [L2 探索*] [L3 正式(阻塞)] | SHA: 8f3a…2c1b |
|           数据资格: L1 PASS / L2 PARTIAL / L3 BLOCKED(11/17)  | 试次预算: 剩余 4/10 (噪声阈值 1.82)|
+---------------------------------------------------------------------------------------------------+
| [1. 原理与公式]  [2. 参数与版本]  [3. 数据与审批]  [4. 任务与日志]  [5. 结果与归因]  [6. 敏感性与对比] |
+---------------------------------------------------------------------------------------------------+
```

顶部 Readout 始终展示四类不可混淆的治理真相：**研究模式（L1/L2/L3）**、**草案规范摘要（`spec_sha256` 前 8 位，改动任一参数即时重算）**、**数据资格态**、**试次预算与对应噪声基准夏普**。

#### 区 1 · 策略原理、数学公式、因子说明与数据依赖（`overview`）

```text
+---------------------------------------------------+-----------------------------------------------+
| 策略机制与信号链路                                | 核心数学公式卡（语义排版 + 符号表）            |
| - 截面多尺度动量 / 日内结构状态机 / EVT 融合架构  | - F1~F8 完整公式、截尾 z-score 标准化          |
| - 策略变体对照矩阵（单腿 / 组合变体 / 退化边界）  | - 目标权重 / 换手惩罚 / VaR & ES / 双账本净额  |
| - 历史已登记实证结论（只读徽章 + 原报告链接）     | - 参数-公式符号交互高亮（点击符号跳转至区2）   |
+---------------------------------------------------+-----------------------------------------------+
| 因子 / 模块数据依赖与预热矩阵（实时绑定后端 preflight 检查结果）                                   |
| 因子/模块 | 所需数据源 | 最小预热 | 当前状态 | 缺失字段 / 降级披露（如 BAR_CLOSE_PROXY / APPROX_VP）|
+---------------------------------------------------------------------------------------------------+
```

- **交互**：公式卡采用结构化数学块渲染（保留变量符号表与单位说明，不依赖外部 CDN）；点击公式中的参数符号（如 $\tau_{\text{in}}$、$\lambda$、$q_u$）可直接跳转并高亮定位到区 2 的对应参数控件。
- **历史证据锚点**：清晰展示该策略既有权威实证（如 CS 的 2026-12-20 L1 中 `F3/F7` 正向与 `F1/F7` 共线警告、EVT 的 2026-12-21 1h `KS PASS / FZ0 -1.529` 与 `>=24h` 退化结论），避免研究者重复踩坑。

#### 区 2 · 基础配置、高级参数、因子权重与版本管理（`parameters`）

```text
+---------------------------------------------------------------+-----------------------------------+
| 预设与版本栏: [预设下拉 v] [版本: v3-高换手惩罚 v] [保存新版本] | 实时配置校验与差异侧栏（Sticky）   |
|              [版本对比 vA vs vB] [恢复默认]   [基础 | 全部高级] |                                   |
+---------------------------------------------------------------+ - 模式: L2 假设成本探索           |
| A. 策略变体与多周期矩阵                                       | - 参数校验: 0 错误 / 1 警告       |
|   [变体切换] [主时钟/尺度选择] [多因子合成模式]               |   ! [CS_R04] F1与F7高共线(VIF 13) |
| B. 因子启停与权重面板（CS 专属 / INTRA 开关 / EVT 模块开关）  | - 数据阻塞: 0 项 (当前模式可执行) |
|   [x] F1 60d动量   [====|----] 0.25  (归一化: 31.3%)  [PASS]  | - 预热需求: 60d (1440h)           |
|   [x] F3 14d动量   [======|--] 0.35  (归一化: 43.8%)  [PASS]  | - 变更摘要 (相对基线预设):        |
|   [ ] F4 板块中性  [数据阻塞: MISSING_PIT_CLASSIFICATION]     |   turnover_penalty: 0.0 -> 0.002  |
|   [x] F7 量价动量  [====|----] 0.20  (归一化: 25.0%)  [WARN]  |   factors.F3.weight: 0.2 -> 0.35  |
|   [一键归一化至 100%]  [等权重置]  总和: 0.80 -> 归一化 100%  | - spec_sha256: 8f3a9c12...        |
| C. 回测区间、资产池、初始资金与执行成本                       |                                   |
|   起止日期 (<= 2026-12-01 UTC Holdout硬锁) | 资产池 | 资金    | [保存草案]  [前往审批与运行 ->]   |
|   成本情景: [低] [中*] [高] [自定义 bps]                      |                                   |
| D. 风险控制与高级参数（可折叠，按子域分组）                   |                                   |
|   [入围/滞回] [换手与仓位上限] [回撤熔断] [EVT/GPD/BOCPD]     |                                   |
+---------------------------------------------------------------+-----------------------------------+
```

- **基础 / 高级双层级视图**：默认展示高频核心参数（`tier="basic"`）；切换「高级参数」后完整展开全部底层算法超参（`tier="advanced"`，如 `q_u`、`refit_interval`、`hazard_lambda`、`alpha0`、`k_scale`、`publication_delay_ms` 等）。
- **四态参数锁与提示**：
  - `EDITABLE`：正常可编辑控件，附实时合法范围与步长校验；
  - `DERIVED_READONLY`：灰底等宽只读值（如 `annualization_factor`、`lookback_bars`、`rebalance_bars`、`normalized_weights`），悬停显示推导公式；
  - `DATA_BLOCKED`：控件置灰不可勾选并附 `Tag tone="down"`，明确展示阻塞码与缺失列（如 `F4`、`TRADE_VP`、`daily_500d_evt`、`BN` 缺 `DAILY_SEALS`）；
  - `GOVERNANCE_LOCKED`：显示锁图标与治理条款（如 Holdout 截止日 `2026-12-01 UTC`、`max_leverage_cap <= 1.0`、`single_symbol_es_budget <= 0.01`、`real_execution=false`）。
- **因子权重归一化规则**：当多因子自定义加权开启时，界面实时显示「原始权重」与「归一化有效权重（`w_i / Σ|w_j|`）」，提供「一键归一化至 100%」与「等权重置」；关闭某因子时自动将其有效权重归零并重算其余启用因子占比；若全部启用因子权重和为 0 则阻断提交（`ERROR`）。
- **版本管理与配置对比**：支持将当前参数草案另存为命名版本（持久化至 `drafts/`，带 `version_no`、`parent_version_id`、`note`、`spec_sha256`、`created_at`）；点击「版本对比」打开双栏 Diff 抽屉，仅高亮差异字段（原始值 → 目标值 + 语义影响提示）；点击「恢复默认」回到所选预设基线并保留撤销能力。

#### 区 3 · 数据资格、审批、试次预算与运行门禁（`governance`）

```text
+-------------------------------------------------------+-------------------------------------------+
| 1. 研究层级与数据资格门禁矩阵                         | 3. 试次预算与多重检验防过拟合提醒         |
| [L1 统计/校准] [L2 假设成本探索*] [L3 正式经济(阻断)]  | - 当前探索账本已用试次: N = 6 / 10        |
|                                                       | - 本次运行将原子预扣: +1 试次（失败不退） |
| 核心 17 项绑定检查（实时拉取 /preflight）:             | - Bailey-Lopez de Prado 噪声基准夏普: 1.82|
| [PASS] 本地仓数据 5/5 (1m/1h/funding/seals/23-SHA)    | - 重试策略: retries=0（禁止原地 retry）   |
| [WARN] 外部 L3 证据 0/11 (仅阻断 L3；L2 降级披露放行) |                                           |
| [PASS] Holdout 隔离 (< 2026-12-01 UTC)                | 4. 所有者双确认与提交运行                 |
|                                                       | - 待审批草案 ID: rcs_20261222_004         |
| 2. 当前草案专属阻塞与降级清单                         | - 规格指纹: 8f3a9c12d4e7...               |
| - [INFO] 资产池: fixed_20 (幸存者偏差，已写入披露)    | - 授权清单: docs/governance/cs_mapt_*.json|
| - [INFO] 成交价代理: BAR_CLOSE_PROXY (假设滑点 8bps)  | [ ] 我已知悉本次为 L2 假设成本探索，不构成|
| - [BLOCK-L3] 缺少 mark/index/L2 盘口与实盘手续费契约  |     实盘授权，且原子占用 1 个试次额度     |
|                                                       | 确认输入 spec_sha256 前 8 位: [________]  |
|                                                       |          [审批并启动研究回测 (Cobalt)]    |
+-------------------------------------------------------+-------------------------------------------+
```

- **草案自由编辑 vs 执行严格门禁**：用户可在区 2 随时修改、保存、对比任意草案，**零试次消耗**；仅在区 3 通过全部前置检查（参数合法、无当前模式 `DATA_BLOCKED`、存在有效所有者清单、勾选风险披露并核对 `spec_sha256`）后，才能激活唯一主行动按钮启动真实子进程执行。
- **零伪造保证**：若用户在 L3 模式下存在任何一项外部证据缺失，启动按钮自动禁用并列出全部缺失绑定 ID 与对应原因，**绝不降级偷跑 L2 冒充 L3**。

#### 区 4 · 回测任务队列、实时进度、日志与历史记录（`runs`）

- 复用 `RunRecordList` 列表布局并升级状态面板：
  - **运行中任务卡**：状态徽章（`QUEUED / RUNNING / DONE / FAILED / BLOCKED`）、已耗时、心跳新鲜度（`heartbeat_age_s`）、Watchdog 剩余超时时间、当前阶段提示（如 `loading_1m_bars → evaluating_structure → writing_artifacts`）、只读取消提示（若支持）。
  - **实时日志面板**：`.font-code` 终端样式轮询尾部日志（`GET /api/research/cs-mapt/runs/{kind}/{run_id}/log?tail=200`），支持一键复制与下载完整脱敏日志。
  - **历史实验表**：筛选维度涵盖 `strategy_id`、`mode (L1/L2/L3)`、`status`、`preset_id`、`spec_sha256`、`date_range`；每行支持「载入结果到区 5」「加入区 6 对比篮（最多 4 条）」「克隆参数到区 2 新草案」。

#### 区 5 · 收益曲线、回撤、交易明细、因子归因与风险指标（`results`）

顶部固定 **Truth 声明条**（`SimBadge` + 披露标签：如 `L2 假设成本探索 · fixed_20 · BAR_CLOSE_PROXY · 不可用于实盘授权`），下方按所选运行记录的模式与策略渲染：

1. **核心绩效 Readout 栏**（复用 `Readout` / `ReadoutItem`）：年化收益、年化波动、净夏普（与噪声基准夏普对照）、Calmar、最大回撤、总换手、总费用、总资金费、胜率/盈亏比、完整样本与分 Fold 表现。
2. **收益曲线与回撤图**（复用并扩展 `StrategyEquityChart`）：支持切换净值曲线（1×/2× 杠杆对比或基准叠加）、水下回撤图、标注回撤降仓/熔断区间、鼠标十字准线联动读数。
3. **策略专属深度分析面板**：
   - **`CS-MAPT-CS` 专属**：
     - L1 统计视图：8 因子 `IC / RankIC / ICIR / t-stat / p-value / 衰减曲线（7d/14d/30d）` 表 + Q1–Q4 分组净值曲线 + 因子相关性/VIF 共线热力图（高亮 `F1/F7` 共线警报）；
     - L2/L3 组合视图：逐期因子贡献拆解（`SignedColumns`）、逐币种盈亏与持仓占比、换手与成本拆解（手续费 / 滑点 / 资金费）、逐周调仓流水。
   - **`CS-MAPT-INTRA` 专属**：
     - 15m 结构信号漏斗（候选扫描 → 4h 趋势过滤 → 压缩/突破确认 → 止盈止损分类：`FIXED_2R / STRUCTURE / ATR_TRAIL / TIME_EXIT`）；
     - `VirtualTracker` 虚拟交易连败过滤对照（过滤前 vs 过滤后拦截明细）；
     - `Volume Profile` 来源徽章（`APPROX_VP` 显式橙色降级提醒 / `TRADE_VP`）；
     - 封闭交易明细表（入场/出场时间戳、方向、R 倍数、费用、滑点、持仓时长、止损触发原因）。
   - **`CS-MAPT-EVT` 专属**：
     - L1 风险校准视图：多空双侧 × 多视角（`4h / 12h`；若解锁显示 `24h / 72h` 退化警示）`VaR_99 / ES_99 / GPD ξ & β / Kupiec p / Christoffersen p / KS p / FZ0` 矩阵 + 6 个历史极端压力情景表（`2021-05-19`、`2022-05-12`、`2022-11-09` 等真实 24h 回撤与 `ES_99` 覆盖比）；
     - L2/L3 融合视图：双账本对账看板（`CS_MOM` 与 `INTRA` 独立毛仓位 → 净额抵消量 → 内部资金费转移记录 → 净交易费用节省率）、`incremental_es` 边际风险贡献、概率门禁与 EVT 限仓拦截日志。
4. **单边/全量交易明细表**：支持按币种、方向、盈亏、退出原因筛选与分页，支持导出当前筛选为 CSV（纯研究只读导出）。

#### 区 6 · 参数敏感性分析、策略对比与融合贡献分析（`compare`）

1. **有限预注册参数敏感性分析**：
   - 支持单参数 1D 扫描（折线/柱状图：参数值 vs Net Sharpe / MaxDD / Turnover）与双参数 2D 网格热力图（如 `entry_quantile × turnover_penalty`、`hazard_lambda × k_scale`、`q_u × window`）。
   - **治理强约束**：网格点数显式上限（默认 ≤ 9 点），前端在提交前按「每点 = 1 试次」精确展示总试次消耗与噪声阈值变化；无缓存数据时显式呈现「需经区 3 审批运行敏感性批次」，绝不在前端插值伪造热力图。
2. **多实验横评对比（`Run A vs Run B [vs Run C/D]`）**：
   - 同坐标轴叠加净值曲线与水下回撤曲线；
   - 并排展示参数 Diff 表 + 核心绩效/风险指标 Delta 表（绿色/红色仅用于数值差向，严格避免将高于基线误标为 `PASS`）。
3. **双 Alpha 融合贡献归因（`CS-MAPT-EVT` 核心对比视图）**：
   - 将 **纯 CS 单腿**、**纯 INTRA 单腿**、**等权叠加无净额**、**双 Alpha 净额融合（`DualAlphaCoordinator`）** 四条曲线放入同风险匹配口径（matched-risk）对比；
   - 量化拆解融合增益来源：① 相关性分散效应（波动与最大回撤降幅）、② 同币反向内部净额节省的显性手续费与滑点、③ EVT 限仓与概率门禁各自贡献的尾部回撤削减（消融瀑布图）。

### 4.4 组件复用矩阵、国际化与契约守卫

| 维度 | 复用与新增规划 | 约束与守卫 |
| :--- | :--- | :--- |
| **直接复用组件** | `Panel`、`ScreenHead`、`Readout`、`ReadoutItem`、`Tag`、`SimBadge`、`SubNav`、`CrosshairCorners`、`IntradayParamField`、`RunRecordList`、`StrategyEquityChart`、`LineChart`、`SignedColumns`、`ValidationSuiteSection`、`FirstPairPanel` | 零引入外部图表库（沿用 `lightweight-charts` v5 + 原生 SVG 组件）；严禁修改既有组件对外 Props 破坏其他页面。 |
| **新增组件目录** | `frontend/src/components/research/cs-mapt/` 下模块化拆分：`CsMaptStrategyHub.tsx`、`CsMaptStrategyWorkbench.tsx`、`CsMaptOverviewTab.tsx`、`CsMaptParamsTab.tsx`、`CsMaptGovernanceTab.tsx`、`CsMaptRunsTab.tsx`、`CsMaptResultsTab.tsx`、`CsMaptCompareTab.tsx`、`FactorWeightMatrix.tsx`、`FormulaCard.tsx`、`ParamDiffDrawer.tsx`、`EvtTailRiskMatrix.tsx`、`DualAlphaBridgeChart.tsx`。 | 单文件职责清晰，均通过 `frontend/src/api/csMaptWorkbench.ts` 调用后端。 |
| **API 契约守卫** | `frontend/src/api/csMaptWorkbench.ts` 中所有 `apiFetch(...)` 首参必须使用**字面量字符串或静态前缀模板字符串**。 | 通过 `tests/characterization/test_frontend_api_contract.py` 静态 AST 校验，并同步更新 `tests/characterization/golden/api_routes.json`。 |
| **治理诚实守卫** | 不得出现任何 `/api/binance/order`、硬编码审批 token、伪造审计字符串或 `setSafetyState`。 | 通过 `tests/characterization/test_frontend_governance_honesty.py`。 |
| **国际化（i18n）** | 新增 `frontend/src/i18n/messages/csMaptWorkbench.ts`，使用 `defineMessages(zh, en)` 并在 `index.ts` 注册；参数标签与说明由后端 Schema 提供 `label_zh / label_en` 随当前语言自动切换。 | 满足 `frontend/src/i18n/i18n.test.ts` 100% 键对齐与零硬编码中文检查。 |

---

## 5. 前后端研究回测技术架构与调用链

### 5.1 权威引擎归属与前后端职责边界

| 层级 | 进程与端口 | 在本专项中的合法职责 | 严格禁止行为 |
| :--- | :--- | :--- | :--- |
| **React 前端** | Vite `:3000` | 策略浏览、公式展示、参数编辑与本地即时校验、草案/版本管理、审批双确认 UI、任务状态/日志轮询、结果图表与对比可视化。 | 禁止前端执行回测计算、伪造试次或审批令牌、绕过后端校验直接拼接未注册路由。 |
| **Python 权威引擎** | FastAPI `:8000`（`sigforge`） | **唯一权威研究与回测引擎**：Schema 导出、参数与交叉规则校验、17 项数据资格 preflight、草案与版本持久化、所有者审批核验、原子试次预扣、单并发子进程执行、结果落盘与审计查询。 | 禁止修改 23 个 SHA256 锁定核心文件、禁止新建第三套 Research Entry 或平行回测框架、禁止连通任何执行/下单接口。 |
| **Node 观察服务** | Express `:3101`（`server.ts`） | **保持既有边界不变**：公网行情观察、Market Intelligence Workbench、独立 NL DSL `strategy-builder`（显式标注 `STANDALONE_NODE_EXPLORATORY`）、M1–M4R 归档探索。 | **严禁承担任何 CS-MAPT 策略回测、参数校验、草案持久化或审批代理**。 |

> **代理与路由核查结论**：`frontend/vite.config.ts` 仅将显式匹配的 Node 路径代理至 `:3101`，其余 `/api/*`（含全部 `/api/research/cs-mapt/*`）均天然直达 Python `:8000`，无需修改 Vite 代理表。（附注：现状核查发现 `bridge_observation.py` 存在指向过期 Node 路由及 15s/32KB 限制的既有差异，属观察域遗留问题，与 CS-MAPT 直连 Python 路径无关，不纳入本专项范围。）

### 5.2 零侵入适配层与未接通链路的最小完整闭环设计

为同时达成 **（1）100% 保护 23 个 SHA256 锁定文件（`check_registered_pair()` 保持 23/23 `MATCH`）** 与 **（2）打通 CS、INTRA、EVT 三套策略的参数化执行与结果闭环**，采用**外围适配器 + 复用既有 Canonical `research_authoring` / `research_runs` 管道**架构：

```mermaid
flowchart TD
    UI["前端三大策略工作台 (React)"] -->|"REST /api/research/cs-mapt/*"| API["FastAPI 路由层 (bridge_research_cs_mapt_workbench.py)"]
    API --> SVC["工作台编排服务 (application/cs_mapt_workbench_service.py)"]
    SVC --> SCHEMA["统一参数合同与校验器 (cs_mapt_workbench_schema.py)"]
    SVC --> PRE["现有数据与锁核验 (application/cs_mapt_preflight.py)"]
    SVC --> AUTH["现有研究审批与试次账本 (application/research_authoring.py)"]
    AUTH --> RUNNER["现有单并发子进程调度 (application/research_runs.py + scripts/research/research_run.py)"]

    RUNNER -->|"kind=cs_mapt_cs"| CSW["CS 参数化外围执行器 (cs_mapt_cs_runner.py)"]
    RUNNER -->|"kind=cs_mapt_intra"| INW["INTRA 最小闭环执行器 (cs_mapt_intra_runner.py)"]
    RUNNER -->|"kind=cs_mapt_evt"| EVW["EVT/融合最小闭环执行器 (cs_mapt_evt_runner.py)"]

    CSW -->|"只读调用 (零改动)"| LOCKED1["SHA锁定核心: multiscale / cs_mapt_l1 / cross_sectional_momentum / shared_capital_portfolio"]
    INW -->|"复用既有组件"| INTRA_MOD["intraday_momentum / intraday_structure_timing / volume_profile / virtual_signals / gianluca_wave_expectancy"]
    EVW -->|"修复封装 GAP-01~06"| EVT_MOD["tail_risk / tail_scenarios / risk_dependence / dual_alpha_netting / sleeve_attribution / net_expectancy"]
```

#### 三大执行器的最小完整闭环设计

1. **`CS-MAPT-CS` 外围执行器（`src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py`）**：
   - **不修改**任何 SHA 锁定核心模块；
   - **L1 模式**：复用 `cs_mapt_l1.py` 因子计算与统计函数，支持通过参数选择启用的因子子集、窗口期与多视角衰减（7d/14d/30d），并计算 VIF/共线性矩阵与分组净值；若用户勾选 `F4`，在运行前直接由 preflight 返回 `DATA_BLOCKED(MISSING_PIT_CLASSIFICATION)`；
   - **L2 模式**：复用 `cross_sectional_momentum.py`（`rank_cross_section`、`select_with_hysteresis`、`target_weights_by_variant`）与 `shared_capital_portfolio.py` / `paired_execution_adapter.py`，新增自定义因子线性/Rank 合成函数 `combine_custom_factors()`（支持 `FIXED_MULTI_SCALE` 与 `CUSTOM_WEIGHTED`），并将 `entry_quantile`、`retain_quantile`、`turnover_penalty`、`max_weight`、`portfolio_variant`、`rebalance_hours`、三档成本情景与风控阈值真实透传至回测循环；输出标准 `result.json`（含净值序列、回撤、逐期权重、因子归因、成本拆解、币种 PnL、披露清单）。
   - **L3 模式**：运行前调用 `cs_mapt_preflight.py` 检查 17 项绑定，任意外部证据缺失立即 `BLOCKED`，不降级运行。

2. **`CS-MAPT-INTRA` 最小完整闭环执行器（`src/sigforge/layer7_evolution/research/cs_mapt_intra_runner.py`）**：
   - 填补当前「仅有独立组件、缺少驱动脚本与作业接入」的断链，复用全部既有核心模块：
     - **数据装填**：从本地只读研究库（`mode=ro`）读取 `1m` K 线并严格按因果时间轴重采样为 `15m / 1h / 4h` 序列；强制应用 `publication_delay_ms < 900_000` 因果发布延迟校验与 Holdout 截断（`< 2026-12-01 UTC`）；
     - **基线分支（`TSMOM` / `CSMOM`）**：直接调用 `intraday_momentum.py::select_intraday(clock, model, ...)` + `holding_contract.py` + `paired_execution_adapter.py` 完成逐小时/逐 4h 换仓回测，修复 `GAP-01`（枚举严格对齐 `"TSMOM" | "CSMOM" | "STRUCTURE"`）；
     - **结构择时分支（`STRUCTURE`）**：
       - 调用 `volume_profile.py` 构建成交量分布；若 `vp.source_mode == "TRADE_VP"` 且缺少逐 15m 桶笔数表，直接 `BLOCKED_MISSING_TRADE_BUCKETS`；默认 `APPROX_VP` 在输出与 UI 强制挂载降级披露标签 `APPROX_VP_OHLCV_PROXIED`；
       - 调用 `intraday_structure_timing.py::StructureTiming` 执行 4h 趋势 → 15m 结构扫描 → 压缩/突破 → 三种离场（`FIXED_2R / STRUCTURE / ATR_TRAIL`）→ 仅 `t+1` 开盘执行；
       - 若启用 `enable_serial_loss_filter`，接入 `virtual_signals.py::VirtualTracker` 真实消费 `serial_loss_k` / `cooldown_hours` 并记录所有被过滤的虚拟单明细（修复 `GAP-06`）；
       - 账户与风险约束复用 `shared_capital_portfolio.py`（`max_intra <= 3`、`intraday_drawdown_pct`、`daily_loss_limit_pct`）与 `planned_risk.py`；
     - **L3 模式**：因缺少逐笔 `TradeBucket`、mark/index 资金费契约及 L2 盘口滑点，当前恒定返回结构化 `BLOCKED_MISSING_L3_EVIDENCE`，待数据补齐后自动解禁。

3. **`CS-MAPT-EVT` 最小完整闭环执行器（`src/sigforge/layer7_evolution/research/cs_mapt_evt_runner.py`）**：
   - 修复 `cs_mapt_suite.py` 已核实的全部 6 个代码缺陷（在新的洁净编排器中实现，并同步修复 `cs_mapt_suite.py` 非 SHA 锁定缺陷，**不修改**历史锁定的 `tail_risk.py` / `tail_scenarios.py` / `run_cs_mapt_evt_risk.py`）：
     - **缺陷修复清单**：
       - `GAP-01`：内部调用 `select_intraday` 统一传 `"CSMOM"`/`"TSMOM"`/`"STRUCTURE"`；
       - `GAP-02`：概率预测状态检查对齐 `net_expectancy.py` 的 `"FITTED"` / `"CALIBRATED"`，且对 `"UNCALIBRATED"` 诚实标注 `BLOCKED_PROBABILITY_UNCALIBRATED` 而非静默吞掉或强行通行；
       - `GAP-03`：尾部场景消费显式检查 `scen.n_scenarios > 0` 与有效字段，消除 `scen.status` `AttributeError`；
       - `GAP-04`：收紧 `single_symbol_es_budget <= 0.01` 与 `max_leverage_cap <= 1.0`，与 `tail_risk.py::evt_notional_cap` 完全一致；
       - `GAP-05`：在 `cs_mapt_evt_runner.py` 中显式参数化 `bocpd_impl` 与 `hazard_lambda / alpha0 / max_r / k_scale`，统一显式透传，消除隐式三套默认值漂移；
       - `GAP-06`：移除伪开关或真实接通（`enable_dual_alpha_fusion` 真正驱动 `DualAlphaCoordinator`；`enable_kelly` 保留为 `DATA_BLOCKED` 锁定直至具备 OOS 校准曲线）。
     - **L1 风险校准模式（`L1_RISK_CALIBRATION`）**：复刻并参数化 `scripts/research/run_cs_mapt_evt_risk_v2.py` 的 canonical 1h 校准流水线（`EWMA + POT-GPD + 4h/12h FHS + R02_JOINT + 6 历史压力情景 + FZ0/KS/Kupiec/Christoffersen`），默认关闭 `>=24h` 递归 FHS（遵守 D-05）。
     - **L2 双 Alpha 融合消融模式**：读取已完成的同窗口同资产池 `CS-MAPT-CS` 与 `CS-MAPT-INTRA` 袖套指令（或在同一作业内先执行两个袖套生成确定性意图流），交由 `dual_alpha_netting.py::DualAlphaCoordinator` + `sleeve_attribution.py` 执行共享资金池净额撮合、内部资金费转移对账、双袖套独立风控限额检查，按开关逐步叠加概率预期门禁（若未校准则该模块报 `BLOCKED_UNCALIBRATED` 并中止对应消融分支，绝不伪造收益）与 EVT `evt_notional_cap` 限仓，输出单腿 vs 融合的 matched-risk 对比与 `incremental_es` 归因。

### 5.3 L1 / L2 / L3 边界、草案存储与试次治理规则

| 层级 | 适用策略 | 允许结论范围 | 数据资格门槛 | 审批与试次约束 |
| :--- | :--- | :--- | :--- | :--- |
| **L1 统计 / 风险校准** | `CS-MAPT-CS`（因子 IC/衰减/共线性）<br>`CS-MAPT-EVT`（1h EWMA-GPD 校准） | 仅产出统计学与尾部校准证据（`Research Truth`），**不产生可交易收益宣称**。 | 本地 `1h` 仓数据 + 锁定快照指纹匹配；`window >= 3000`；`end_utc < 2026-12-01`。 | 需有效 L1 所有者清单 + 双确认 `spec_sha256`；原子占用 1 试次；`retries=0`。 |
| **L2 假设成本探索** | `CS-MAPT-CS`、`CS-MAPT-INTRA`、`CS-MAPT-EVT` | 仅产出假设成本与代理价（`BAR_CLOSE_PROXY` / `APPROX_VP` / `fixed_20`）下的探索性结果（`Research Truth`，非 `Economic Truth`），所有图表与导出强制携带降级披露水印。 | 本地 `1m`/`1h`/`funding`（`BN` 需 `DAILY_SEALS`）+ 无所选参数 `DATA_BLOCKED` + Holdout 隔离。 | 草案编辑保存无限次、零试次；启动运行需有效 L2 探索授权（见 7.5 节确认项）+ 双确认 `spec_sha256` + 原子预扣 1 试次（敏感性网格按点计次）；`retries=0`。 |
| **L3 正式经济回测** | `CS-MAPT-CS`、`CS-MAPT-INTRA`、`CS-MAPT-EVT` | 产出 `Economic Truth` 候选证据（仍不等于实盘授权，后续仍需独立 `Qualification` 与 `Certification`）。 | **17/17 绑定全绿**（含 11 项外部 PIT 资产池、mark/index、L2 盘口、实盘手续费契约与 `TRADE_VP`）；目前 **11 项缺失 → 全量阻断**。 | 需独立签字 L3 所有者清单 + Holdout 封印策略；当前阶段界面明确标红阻断，后端硬返回 `409 L3_EVIDENCE_INCOMPLETE`。 |

- **持久化目录复用（不新建平行数据库）**：
  - 草案与版本：`data_runs/research_drafts/cs_mapt/{strategy_id}/{draft_id}.json`（本地 JSON，附 `versions[]` 与 `spec_sha256`，不进入 Git）。
  - 正式运行记录：复用 `application/research_records.py`（新增 `CS_MAPT_CS`、`CS_MAPT_INTRA`、`CS_MAPT_EVT` 三张 record store，接入既有 `research_authoring.KINDS` 与 `scripts/research/research_run.py`，严格遵守 `AGENTS.md §2`「不得新建第三套 Research Entry」）。

### 5.4 前后端 REST API 契约设计

全部新接口挂载于现有 Python FastAPI 路由器下（新增 `src/sigforge/api/bridge_research_cs_mapt_workbench.py` 并在 `app.py` 注册），遵循 `api/auth.py` 鉴权规则（只读 GET 允许观测读权限，所有 POST/PUT/DELETE 及审批/运行需要操作者鉴权）；**100% 向后兼容**既有 `/api/research/cs-mapt/{readiness,first-pair,l1*,pairs*}` 路由：

| Method & Path | 职责 | 核心入参 / 出参要点 | 错误码与门禁 |
| :--- | :--- | :--- | :--- |
| `GET /api/research/cs-mapt/workbench/catalog` | 获取四策略总览（含 `divergence_reversal` 引用卡片与三大 CS-MAPT 策略元信息、数学公式结构、数据资格摘要、最新实验数） | 出参：`strategies[]`, `global_readiness`, `holdout_cutoff_utc`, `live_authority: false` | `200` 只读 |
| `GET /api/research/cs-mapt/workbench/schema/{strategy_id}` | 获取指定策略完整机器可读参数合同（`cs_mapt_param_schema/1`）+ 实时计算的字段锁定/数据阻塞态 | 路径：`CS-MAPT-CS \| CS-MAPT-INTRA \| CS-MAPT-EVT`；出参：完整 Schema + `presets[]` + `cross_rules[]` + `data_status_by_field` | `404 UNKNOWN_STRATEGY_ID` |
| `POST /api/research/cs-mapt/workbench/validate` | 纯只读参数校验、归一化权重计算、推导字段计算、数据资格与试次预览（**不写盘、不扣试次**） | 入参：`strategy_id`, `mode`, `params`；出参：`valid`, `errors[]`, `warnings[]`, `blockers[]`, `derived_values`, `normalized_weights`, `spec_sha256`, `estimated_trials`, `noise_sharpe_benchmark` | `422 INVALID_PAYLOAD` |
| `GET /api/research/cs-mapt/workbench/drafts` | 按策略列出参数草案与历史版本 | Query：`strategy_id`；出参：`drafts[]`（含 `draft_id`, `name`, `latest_version`, `spec_sha256`, `updated_at`） | `200` 只读 |
| `POST /api/research/cs-mapt/workbench/drafts` | 创建草案或追加新参数版本 | 入参：`strategy_id`, `draft_id?`, `name`, `mode`, `params`, `note`；出参：`draft_id`, `version_no`, `spec_sha256` | `400 VALIDATION_FAILED` |
| `GET /api/research/cs-mapt/workbench/drafts/{draft_id}/diff` | 对比同一策略任意两个草案/版本（或与预设）差异 | Query：`base_ref`, `target_ref`；出参：`diffs[{param_id, before, after, impact_tags}]` | `404 DRAFT_NOT_FOUND` |
| `POST /api/research/cs-mapt/runs/propose` | 将校验通过的草案固化为不可变待审批实验记录（复用 `research_authoring`） | 入参：`strategy_id`, `mode`, `draft_id`, `version_no`, `params`, `sensitivity_grid?`；出参：`record_id`, `kind`, `spec_sha256`, `required_trials`, `preflight_summary` | `409 DATA_BLOCKED` / `409 HOLDOUT_VIOLATION` / `409 L3_EVIDENCE_INCOMPLETE` |
| `POST /api/research/cs-mapt/runs/{kind}/{record_id}/approve` | 所有者双确认审批并原子预扣试次、拉起单并发研究子进程 | 入参：`confirm_spec_sha256`, `risk_disclosure_ack: true`, `owner_manifest_ref`；出参：`record_id`, `run_status: "QUEUED"`, `ledger_trial_no`, `pid?` | `409 SHA_MISMATCH` / `409 OWNER_MANIFEST_REQUIRED` / `409 TRIAL_BUDGET_EXHAUSTED` / `409 RUNNER_BUSY` |
| `GET /api/research/cs-mapt/runs` | 分页筛选三大策略全部历史与运行中实验 | Query：`strategy_id?`, `mode?`, `status?`, `limit`；出参：`items[]` | `200` 只读 |
| `GET /api/research/cs-mapt/runs/{kind}/{record_id}` | 读取实验详情、运行状态、心跳与结构化回测结果（`result.json`） | 出参：元数据、参数快照、披露清单、绩效指标、曲线、归因、风险矩阵、交易明细分页句柄 | `404 RECORD_NOT_FOUND` |
| `GET /api/research/cs-mapt/runs/{kind}/{record_id}/trades` | 分页与筛选读取交易明细 / 调仓流水 | Query：`symbol?`, `side?`, `exit_reason?`, `page`, `page_size`；出参：`total`, `rows[]` | `200` 只读 |
| `GET /api/research/cs-mapt/runs/{kind}/{record_id}/log` | 读取任务实时尾部日志（脱敏） | Query：`tail=200`；出参：`lines[]`, `heartbeat_age_s`, `status` | `200` 只读 |
| `POST /api/research/cs-mapt/runs/compare` | 多实验对齐对比与双 Alpha 融合贡献归因计算（只读聚合已落盘 `result.json`） | 入参：`run_refs[{kind, record_id}]`（2..4 条）；出参：`param_diffs`, `metric_table`, `aligned_equity_series`, `fusion_contribution?` | `400 INCOMPATIBLE_RUNS` |

> **Golden 契约同步要求**：Phase B 新增路由后，必须执行 `tests/characterization/regen_characterization_golden.py` 同步更新 `tests/characterization/golden/api_routes.json`（及适用只读端点到 `api_get_probe.json`），确保 `test_frontend_api_contract.py` 100% 绿灯。

### 5.5 端到端研究回测调用链（Mermaid 时序图）

```mermaid
sequenceDiagram
    actor Owner as 研究者 / 所有者
    participant UI as 前端工作台 (React)
    participant API as FastAPI 路由层
    participant SVC as 工作台编排服务
    participant PRE as Preflight 与数据核验
    participant AUTH as research_authoring 与账本
    participant RUN as research_runs 子进程
    participant ENG as CS/INTRA/EVT 执行器

    Owner->>UI: 打开 #/models/backtests/CS-MAPT-*
    UI->>API: GET /workbench/schema/{strategy_id}
    API->>SVC: 加载参数 Schema + 实时数据状态
    SVC->>PRE: check_readiness() & check_registered_pair()
    PRE-->>SVC: 17 项绑定状态 & 阻塞字段表
    SVC-->>UI: 参数 Schema + 预设 + 实时锁定/阻塞态

    Owner->>UI: 编辑因子/参数/成本，保存草案版本
    UI->>API: POST /workbench/validate
    API->>SVC: 参数边界 + 交叉规则 + 归一化 + spec_sha256
    SVC-->>UI: valid / warnings / blockers / derived_values / sha256
    UI->>API: POST /workbench/drafts
    API-->>UI: 持久化草案版本 (0 试次消耗)

    Owner->>UI: 切换至审批区，发起实验提案
    UI->>API: POST /runs/propose
    API->>PRE: 复核数据资格、Holdout < 2026-12-01、L3 门禁
    alt 数据阻塞或 L3 证据缺失
        PRE-->>UI: 409 BLOCKED (附精确阻塞码与缺口列表)
    else 通过前置门槛
        API->>AUTH: 创建不可变 PROPOSED 记录
        AUTH-->>UI: record_id + spec_sha256 + 试次预算预览
    end

    Owner->>UI: 核对 spec_sha256 前 8 位并确认审批
    UI->>API: POST /runs/{kind}/{record_id}/approve
    API->>AUTH: 校验 owner_manifest + sha256 + 原子写 claim.json & exploration_ledger.jsonl
    AUTH->>RUN: 拉起单并发子进程 (scripts/research/research_run.py, retries=0)
    RUN->>ENG: 按 kind 调度 cs/intra/evt 执行器 (只读 DB mode=ro)
    loop 任务运行中
        UI->>API: GET /runs/{kind}/{record_id}/log
        API-->>UI: 尾部日志 + heartbeat_age_s + status
    end
    ENG->>RUN: 原子写 result.json + disclosure + metrics + trades
    RUN-->>AUTH: 更新状态 DONE / FAILED
    UI->>API: GET /runs/{kind}/{record_id} & POST /runs/compare
    API-->>UI: 收益/回撤/归因/尾部风险/双 Alpha 融合对比视图
```

---

## 6. 数据治理、研究安全与保护边界合同

### 6.1 四种 Truth 严格分离与实盘零连通铁律

本专项开放的是**三大策略的离线研究工作台**，任何结果、图标、导出或接口均严禁跨越以下边界：

| 真相维度 | 本工作台覆盖范围 | 强制渲染与治理约束 |
| :--- | :--- | :--- |
| **Research Truth** | L1 因子统计/EVT 校准、L2 假设成本探索、参数敏感性与双 Alpha 消融 | 顶部强制展示 `SimBadge`（`Iris #4e41bb`），结果对象恒定包含 `truth_tier: "RESEARCH_ONLY"`、`live_eligible: false` 与完整 `disclosures[]`。 |
| **Economic Truth** | 仅 L3 正式经济回测（当前因外部 11/17 证据缺失全面阻断） | 在 17/17 绑定全部变绿并经独立签字审批前，**严禁将 L2 净夏普或净收益标注为 `Economic Truth` 或 `PASS`**。 |
| **Execution Feasibility** | 不在本工作台产生可行性签发（需独立撮合/盘口/延迟实测） | 严禁以 `BAR_CLOSE_PROXY` 或 `APPROX_VP` 推导出实盘可成交承诺。 |
| **Execution Truth** | **绝对隔离** | 本工作台零调用 `layer5_execution/`、零触碰 `live_preflight.py`、零读取密钥、零写入 OMS/Decision/Intent；不开放任何模拟盘或实盘开关。 |

### 6.2 零触碰保护边界清单（Phase B 实施硬闸门）

Phase B 任何子包如触发以下任一项即立即 **STOP** 并上报 Human Gate（遵循 `AGENTS.md §3–§4`）：

| 保护类别 | 受保护路径 / 对象 | 强制不变量与核验手段 |
| :--- | :--- | :--- |
| **Frozen Zone（6 条路径）** | `src/sigforge/layer5_execution/`、`src/sigforge/core/config/binance_env.py`、`src/sigforge/core/secrets/`、`src/sigforge/application/live_preflight.py`、`config/small_live/`、`config/soak_demo/` | `git diff` 零改动；`python -m sigforge.governance check` 零违例。 |
| **Evidence Freeze（`FREEZE-2026-11-05`，至 `2027-01-31`）** | `layer3_research/`、`layer3_scenario/`、`layer4_decision/`、`layer6_memory/`、`intelligence/`、`research_advisory/`、`plugins/`、`layer2_graph/`、`application/{decision_pipeline,profile_router,factory_cognitive}.py`、`application/strategy_engine/`、未授权预测模型、`bandit/`、`online_governance.py`、`optimizer_run.py`、`decision_service.py`、`freqtrade/` | 严禁 import、调用或解除冻结。 |
| **现行实验实盘策略** | `S1`（`S1-COUNCIL-LOWVOL-1W`）、`S2`（`S2-TSMOM-VT-1W`）、`S4`（`S4-NEWPERP-FADE`）及 `docs/governance/2026-11-05-experimental-live-unattended-scope.json` | 参数、策略逻辑、入口、授权范围与历史证据 100% 零改动。 |
| **大背离与既有回测工具** | `divergence_reversal` v2.0（`intraday_strategies.py`、`IntradaySpecSection`、Phase 2–5 合同与 `1e-9` 锚点回归）及 `gianluca_wave_expectancy` v2（`gianluca_wave_service.py`、`GianlucaWaveConfigPanel`） | 既有路由、API、测试与计算结果零回归；不混用策略身份。 |
| **23 个 SHA256 锁定核心文件** | `config/research/cs_mapt_first_pair.json` 登记的 20 个核心 Python 文件 + 3 个配置/审计 JSON（`_SPEC_SHA = 7b9e15f95e2d3f2e0aad2866c5738f64f32f07bd1fb97fbfd8e35ecf89c30f40`） | `cs_mapt_preflight.py::check_registered_pair()` 实施前后均保持 **23/23 `MATCH`**。 |
| **历史证据与归档锁文件** | `docs/governance/cs_mapt_l1_owner.json`、`docs/governance/cs_mapt_evt_risk_owner.json`、`docs/research/`、`docs/audits/`、`docs/registries/confirmatory_tests.json` | 只读引用，严禁修改、重命名、移动或重生成。 |
| **确认性 Holdout 与硬安全锁** | Holdout 截止日 `>= 2026-12-01 UTC`、`P5_FAIL_CLOSED`、`EXPERIMENT0_REAL_EXECUTION_ENABLED = False`、受保护门禁阈值（`22/50/200/35/3`） | 后端 Schema 与执行器双重硬校验 `window.end_utc < 2026-12-01T00:00:00Z`；上述全局安全常量零改动。 |
| **架构依赖天花板** | `import_cycle_ceiling.max_largest_scc_size <= 3`（`HG-BATCH-1026D`）；`contracts/` 严禁 import `layer*` 或 `application` | 新模块单向分层：`api → application → layer7_evolution/research → contracts`，经治理检查验证。 |

### 6.3 数据阻塞与诚实降级披露矩阵

凡数据不足、模型未校准或外部契约缺失的参数与模式，系统按下列矩阵显式返回结构化阻塞码或强制披露徽章，**严禁静默降级、填零或伪造回测结果**：

| 触发条件 | 级别 | 标准阻塞 / 披露码 | 前端呈现与后端行为 |
| :--- | :--- | :--- | :--- |
| 勾选因子 `F4`（板块中性动量） | `DATA_BLOCKED` | `BLOCKED_MISSING_PIT_CLASSIFICATION` | 控件置灰显示缺口「缺少时间点板块分类快照」；后端 `validate` 与 `propose` 直接拒绝（`409`）。 |
| 选择 `CS-MAPT-CS` 变体 `BN` 且本地缺 `DAILY_SEALS` | `DATA_BLOCKED` | `BLOCKED_MISSING_DAILY_SEALS` | 切换 `BN` 实时拦截并提示所需逐日封存表。 |
| `CS-MAPT-INTRA` 选择 `vp.source_mode = TRADE_VP` | `DATA_BLOCKED` | `BLOCKED_MISSING_TRADE_BUCKETS` | 提示当前库缺少 15m 逐笔成交桶证明，引导改选 `APPROX_VP`（带显式降级披露）。 |
| `CS-MAPT-EVT` 试图用日线 500d 拟合 GPD 或 `window < 3000` / `min_exceedances < 80` | `DATA_BLOCKED` | `BLOCKED_INSUFFICIENT_TAIL_SAMPLES` | 按实证（日线仅约 40 超额点）永久拦截，强制要求 1h 序列 `>= 3000` 根柱。 |
| `CS-MAPT-EVT` 开启 `enable_probability_gate` 或 `enable_kelly` 但缺少 OOS 校准曲线 | `DATA_BLOCKED` | `BLOCKED_PROBABILITY_UNCALIBRATED` | 对应模块不强行放行；融合消融中标红中断对应开关分支并说明需先完成 OOS 概率校准。 |
| `CS-MAPT-EVT` 在未勾选 `allow_long_horizon_fhs` 时请求 `>= 24h` FHS | `WARNING / BLOCK` | `WARN_LONG_HORIZON_FHS_DEGRADED` | 引用 EV-20261221-01 实证警告空头递归方差放大；默认仅运行 `4h / 12h` 与 `R02_JOINT`。 |
| 任意策略选择 `mode = L3`（当前 11/17 外部证据缺失） | `DATA_BLOCKED` | `BLOCKED_L3_EVIDENCE_INCOMPLETE` | 列出全部 11 项缺失外部证据（PIT 资产池、mark/index、L2 盘口、实盘费率契约等），禁用启动按钮，后端硬返 `409`。 |
| 任意策略选择 `window.end_utc >= 2026-12-01` | `GOVERNANCE_LOCKED` | `BLOCKED_HOLDOUT_SEALED` | 强拦截，保护确认性 Holdout 隔离窗。 |
| L2 模式下使用 `fixed_20`、`BAR_CLOSE_PROXY`、`APPROX_VP` | `DISCLOSURE`（允许运行） | `DISCLOSURE_SURVIVORSHIP_FIXED20` / `DISCLOSURE_BAR_CLOSE_PROXY` / `DISCLOSURE_APPROX_VP` | 允许 L2 探索运行，但必须在审批确认框、结果页顶栏、导出 CSV 与 `result.json` 中永久携带披露标签。 |

---

## 7. 分阶段实施计划、受影响文件、验收标准与回滚方案

### 7.1 实施工作包与依赖顺序

Phase B 拆分为 **5 个可独立验证、按顺序推进、可逐包回滚** 的实施包（每完成一包即运行定向测试与治理检查）：

```mermaid
flowchart TD
    B1["B1: 参数合同 Schema + GAP-01~06 缺陷修复"] --> B2["B2: CS-MAPT-CS 外围执行器 + 工作台草案/校验服务与 API"]
    B1 --> B3["B3: CS-MAPT-INTRA 与 CS-MAPT-EVT 最小闭环执行器 + 作业接入"]
    B2 --> B4["B4: 前端三大独立研究工作台 + 图表/对比/i18n"]
    B3 --> B4
    B4 --> B5["B5: 集成回归 + Characterization Golden 同步 + 治理与权威文档更新"]
```

| 工作包 | 核心范围与交付物 | 依赖 | 独立验收标准（Acceptance Criteria） |
| :--- | :--- | :--- | :--- |
| **B1 · Schema 与缺陷修复** | 新增 `cs_mapt_workbench_schema.py`（导出 `cs_mapt_param_schema/1`、范围/依赖/互斥校验、权重归一化、`spec_sha256` 规范化哈希）；修复非 SHA 锁定的 `cs_mapt_suite.py` 中 `GAP-01`~`GAP-06` 缺陷并补充单测。 | 无（依赖本设计审批） | ① 参数 Schema 全量校验单元测试通过；② `GAP-01`~`GAP-06` 回归测试全绿；③ `check_registered_pair()` 保持 23/23 `MATCH`；④ `python -m sigforge.governance check` 通过。 |
| **B2 · CS 闭环与工作台 API** | 新增 `cs_mapt_cs_runner.py`、`application/cs_mapt_workbench_service.py`、`api/bridge_research_cs_mapt_workbench.py`；在 `research_records.py`、`research_authoring.py`、`scripts/research/research_run.py` 注册 `cs_mapt_cs` 类型；实现草案/版本/Diff/校验/审批/对比接口。 | B1 | ① 草案保存、版本对比、`validate` 零试次消耗测试通过；② 合成夹具（synthetic fixture）驱动 CS L1/L2 端到端单测通过；③ L3 与 Holdout 越界强制返回 `409`；④ 既有 `/api/research/cs-mapt/{readiness,first-pair,l1*,pairs*}` 100% 兼容。 |
| **B3 · INTRA & EVT 闭环** | 新增 `cs_mapt_intra_runner.py`、`cs_mapt_evt_runner.py`、`application/cs_mapt_intra_job.py`、`application/cs_mapt_evt_job.py`；在 `research_records.py` / `research_authoring.py` / `research_run.py` 注册 `cs_mapt_intra` 与 `cs_mapt_evt`；接入双账本净额、EVT v2 参数化校准与诚实阻塞输出。 | B1（与 B2 共用编排服务接口） | ① INTRA（`TSMOM/CSMOM/STRUCTURE` + `APPROX_VP` + `VirtualTracker`）在合成夹具上跑通并验证 `TRADE_VP` 阻断；② EVT（1h GPD 校准 + 双 Alpha 净额对账 + 未校准概率/日线 500d 阻断）单测全绿；③ `retries=0` 与原子试次扣减单测通过；④ 23 个 SHA 锁定文件零改动。 |
| **B4 · 前端三大独立工作台** | 升级 `ResearchScopeWorkbench.tsx` 为四策略 Hub；更新 `utils/researchScope.ts` 使 `CS-MAPT-CS/INTRA/EVT` 路由进入 `CsMaptStrategyWorkbench`；新建 `frontend/src/components/research/cs-mapt/*` 六区组件、`frontend/src/api/csMaptWorkbench.ts`、`frontend/src/i18n/messages/csMaptWorkbench.ts`。 | B2 + B3 | ① `divergence_reversal` 与 `view=history`（含 `GianlucaWaveConfigPanel`）零回归；② 三套策略全部 6 个功能区、因子权重归一化、版本 Diff、阻塞提示、对比与归因渲染完备；③ `frontend` `npm run check`、`npm test`、`npm run build` 全绿；④ `i18n.test.ts` 与 `test_frontend_governance_honesty.py` 全绿。 |
| **B5 · 集成、Golden 与文档同步** | 执行 `regen_characterization_golden.py` 同步 `api_routes.json` / `api_get_probe.json`；跑完整隔离测试基线；按 `AGENTS.md §6` 同步更新 `DESIGN.md`、`PRODUCT.md`、`docs/ROADMAP.md`、`docs/governance/CHANGE-LEDGER.md`（标注 `IMPLEMENTED`）。 | B4 | ① `test_frontend_api_contract.py` 与全部受影响 characterization 测试全绿；② `python -m sigforge.governance check` 零错误零 SCC 超限；③ `check_registered_pair()` 23/23 `MATCH`；④ 本机运行服务零未经许可重启，工作树仅含受控路径。 |

### 7.2 受影响文件清单

| 分类 | 文件路径 | 变更说明 |
| :--- | :--- | :--- |
| **新增（Python 策略与服务）** | `src/sigforge/layer7_evolution/research/cs_mapt_workbench_schema.py`<br>`src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py`<br>`src/sigforge/layer7_evolution/research/cs_mapt_intra_runner.py`<br>`src/sigforge/layer7_evolution/research/cs_mapt_evt_runner.py`<br>`src/sigforge/application/cs_mapt_workbench_service.py`<br>`src/sigforge/application/cs_mapt_intra_job.py`<br>`src/sigforge/application/cs_mapt_evt_job.py`<br>`src/sigforge/api/bridge_research_cs_mapt_workbench.py` | 零侵入外围 Schema、执行器、编排服务、作业驱动与 REST 路由。 |
| **新增（前端与测试）** | `frontend/src/api/csMaptWorkbench.ts`<br>`frontend/src/i18n/messages/csMaptWorkbench.ts`<br>`frontend/src/components/research/cs-mapt/*.tsx`（Hub + 六区与专属图表组件）<br>`tests/unit/test_cs_mapt_workbench_*.py` | 前端工作台、API 客户端、双语字典与单元测试。 |
| **受控修改（最小必要接入点）** | `src/sigforge/layer7_evolution/research/cs_mapt_suite.py`（仅修 GAP-01~06，非 SHA 锁定）<br>`src/sigforge/application/research_records.py`（新增 3 个 store）<br>`src/sigforge/application/research_authoring.py`（`KINDS` 接入 3 个 kind，`retries=0`）<br>`scripts/research/research_run.py`（分发新 3 个 kind）<br>`src/sigforge/api/app.py`（挂载新路由）<br>`frontend/src/utils/researchScope.ts`（开放 3 个 strategy_id 视图）<br>`frontend/src/components/research/ResearchScopeWorkbench.tsx`（集成 Hub 与工作台路由）<br>`frontend/src/i18n/messages/index.ts`（注册新命名空间）<br>`tests/characterization/golden/api_routes.json`（及 `api_get_probe.json`）<br>`DESIGN.md`、`PRODUCT.md`、`docs/ROADMAP.md`、`docs/governance/CHANGE-LEDGER.md` | 仅做注册表挂载、缺陷修复、Golden 同步与权威文档同步。 |
| **明确不触碰（Zero-Touch）** | Frozen Zone 6 路径、Evidence Freeze 全部路径、23 个 SHA 锁定核心文件（`cs_mapt_first_pair.json` 清单）、`S1/S2/S4` 与 live scope JSON、`intraday_strategies.py`（大背离）、`gianluca_wave_service.py`、`server.ts` 及全部 Node 文件、`frontend/vite.config.ts`、`docs/research/`、`docs/audits/`、`docs/registries/`、`docs/governance/cs_mapt_*_owner.json` | 零编辑、零删除、零移动。 |

### 7.3 兼容性与验证执行清单

> **当前 Phase A 验证状态声明**：本阶段严格遵守只读设计约束，未修改业务代码，以下 Phase B 验证命令当前状态为 **`NOT_RUN`**（留待 Phase B 各包完成后按顺序执行并升级为 `CURRENTLY_VERIFIED`）。

1. **Python 隔离定向与回归测试（遵守 `AGENTS.md §5` 串行隔离约定）**：
   ```powershell
   $env:PYTHONDONTWRITEBYTECODE="1"; $env:CI="1"; $env:TEMP="C:\Temp\sf_tmp"; $env:TMP="C:\Temp\sf_tmp"
   .venv\Scripts\python.exe -B -m pytest -p no:cacheprovider tests/unit/test_cs_mapt_workbench_*.py tests/characterization/test_frontend_api_contract.py tests/characterization/test_frontend_governance_honesty.py
   ```
2. **治理、架构环路与 23 文件 SHA 锁核验**：
   ```powershell
   .venv\Scripts\python.exe -B -m sigforge.governance check
   .venv\Scripts\python.exe -B -c "from sigforge.application.cs_mapt_preflight import check_registered_pair; r = check_registered_pair(); print(r['status'], len(r.get('files', [])))"
   ```
3. **前端与 Node 零回归核验**：
   ```powershell
   Set-Location frontend; npm run check; npm test; npm run build
   Set-Location ..; npm run check:api; npm run test:api
   ```
4. **既有功能零回归人工/自动化检查**：
   - `#/models/backtests/divergence_reversal` 加载大背离工作台并正常读写 `intraday_spec`；
   - `#/models/backtests` 切换 `view=history` 正常访问 `StrategyInterview`、周频/日内/序列、`GianlucaWaveConfigPanel`、诊断与指标字典；
   - 既有 `/api/research/cs-mapt/{readiness,first-pair,l1,pairs}` 响应结构 100% 保持不变。

### 7.4 独立回滚方案

如 Phase B 任一阶段出现不可接受的回归、性能问题或治理告警，按 **B5 → B4 → B3 → B2 → B1** 逆序精确回滚（**严禁使用 `git reset` / `git restore` / `git clean` / `git stash` 等破坏性命令影响其他 WIP**）：

1. **前端瞬时降级开关（最快 1 分钟回退用户体验）**：在 `frontend/src/utils/researchScope.ts` 将 `CS-MAPT-CS / CS-MAPT-INTRA / CS-MAPT-EVT` 重新映射回 `'overview'`，立即恢复原静态总览页与 `FirstPairPanel`，大背离与 `view=history` 零受影响；
2. **路由与注册摘除**：在 `api/app.py` 移除 `bridge_research_cs_mapt_workbench` 路由注册，并在 `research_authoring.KINDS`、`research_records.py`、`research_run.py` 移除新增的 3 个 kind 映射，同步还原 `golden/api_routes.json`；
3. **新增外围模块移除**：按显式文件列表撤回新增的外围执行器、编排服务与前端 `components/research/cs-mapt/` 文件；
4. **数据与证据零损保障**：`data_runs/research_drafts/cs_mapt/` 仅存用户草案 JSON，与历史证据、研究数据库、实盘运行状态完全隔离；23 个 SHA 锁定文件全程未被修改，回滚后 `check_registered_pair()` 天然保持 100% `MATCH`。

### 7.5 待所有者确认的关键设计决策（Phase B 启动前）

在进入 Phase B 编码前，以下 4 项治理与交互边界需请所有者明确决定：

1. **L2 交互探索的所有者授权形态**：
   - **选项 A（推荐）**：为三套策略在 `docs/governance/` 下签发一份统一的「研究工作台 L2 假设成本探索授权清单」（显式限定总试次上限、有效期、`end_utc < 2026-12-01`、`live_eligible=false`），研究者在界面内编辑任意参数草案后，通过「核对 `spec_sha256` 前 8 位 + 勾选披露」即可在预算内提交运行；
   - **选项 B**：沿用严格单规格审批，每次修改参数均需人工在仓库外/文档内新增一份签字 JSON 文件后才允许运行。
2. **参数敏感性网格与 `CUSTOM_WEIGHTED` 试次计费规则**：
   - **选项 A（推荐，严格防过拟合）**：所有 L2 单次运行占 1 试次；敏感性网格每评估 1 个参数点占 1 试次（上限 9 点/批），并在审批前实时换算 Bailey–López de Prado 噪声基准夏普；
   - **选项 B**：允许 L2 探索账本与正式预注册账本分离计数（但仍记录每次试次与总探索数以供审计披露）。
3. **大背离保留视图（`#/models/backtests/divergence_reversal`）的页面布局微调**：
   - **选项 A（推荐）**：保持路由与全部能力不变，仅将当前挂在大背离顶部的 Node NL `StrategyInterview` 折叠或移入 `view=history` 工具箱，使点击「大背离策略」卡片时首屏直达大背离参数与结果面板；
   - **选项 B**：完全保持 `StrategyResearchView` 当前布局一字不动。
4. **`cs_mapt_suite.py` 缺陷修复方式**：
   - **选项 A（推荐）**：在 B1 中直接就地修复非 SHA 锁定的 `cs_mapt_suite.py` 中的 `GAP-01`~`GAP-06`（同步保留新外围执行器），避免仓库内留存已知会抛 `ValueError` / `AttributeError` 的死代码；
   - **选项 B**：保持 `cs_mapt_suite.py` 原样冻结，仅在新的 `cs_mapt_evt_runner.py` 中实现正确编排。

---

*本文档为 Phase A 设计交付物。按照约定，当前不修改任何业务代码、不执行真实研究实验、不提交、不推送，停止并等待所有者审核确认后推进 Phase B。*


---

## 8. Phase B 修订与实施落盘记录（2026-12-22）

按所有者 Phase B 批准与四项最终决策，本专项 B1–B5 全部工程已完成实施并修订如下条款：

1. **决策 1（统一限额 L2 交互研究授权）**：实现 `application/cs_mapt_workbench_auth.py` 与待签署模板 `config/research/cs_mapt_workbench_l2_grant_template.json`（30 试次、30 天有效期、单任务并发、`retries=0`、`promotion_to_l3_forbidden=true`、`live_eligible=false`）。工程绝不伪造所有者签名；未签发 `docs/governance/cs_mapt_workbench_l2_owner.json` 时真实审批与执行强制返回 `409 WORKBENCH_OWNER_MANIFEST_REQUIRED`。
2. **决策 2（严格试次计费与累计不可重置）**：草案编辑、版本保存、参数 Diff、校验与历史查看消耗 0 试次；单次运行占 1 试次，1D/2D 敏感性网格每点 1 试次（单批上限 9 点），所有运行前通过原子 `claim.json` 与 `exploration_ledger.jsonl` 预扣且永不重置。
3. **决策 3（大背离直达优化）**：保留 `#/models/backtests/divergence_reversal` 与 `IntradaySpecSection` 全部能力，在核心保留视图下将无关 Node NL `StrategyInterview` 收纳至默认折叠的 `<details>` 抽屉（在 `view=history` 中保持展开）。
4. **决策 4（`GAP-01`–`GAP-06` 就地修复）**：核实 `cs_mapt_suite.py` 未被任何历史锁引用，已就地修复 6 项缺陷；23 份 `cs_mapt_first_pair.json` 锁文件与 3 份 `cs_mapt_evt_risk_owner.json` 锁文件保持 100% `MATCH`。
5. **实证引文与分钟 CVD 校正**：按 `docs/ROADMAP.md` 与 `config/research/cs_mapt_next_round_specs.json` 存档原件统一口径（L1 0/8 BY-FDR，`F1` 名义单调性 `+1.000` / `IC=+0.0650` / `RankIC=+0.0453`、`F1/F7` `Spearman=+0.869`、`VIF=11.38/13.14`；分钟 CVD 11,314,080 行与 `TICK_CVD` 严格区分；EVT 4,995h OOS 20/20 `FZ0` 占优、`>=24h` 递归 FHS 默认禁用）。
6. **全量参数化落地**：通过版本化外围执行器 `cs_mapt_cs_runner.py`、`cs_mapt_intra_runner.py`、`cs_mapt_evt_runner.py` 实现三套策略所有合法研究超参的真实消费（100% 可编辑参数消费覆盖率），其中 `CS-MAPT-EVT` L2 双 Alpha 融合在同步时间轴与同一共享 `DualAlphaCoordinator` 账户内执行真实净额撮合、部分成交分摊与双账本守恒对账。


---

## 9. 最终验收、密码学授权加固与真实历史预检（2026-12-22 收口）

1. **统一 L2 授权密码学加固与独立模式隔离**：
   - [cs_mapt_workbench_auth.py](../../src/sigforge/application/cs_mapt_workbench_auth.py) 升级为 `HMAC_SHA256_OWNER_KEY_V1` 密码学背书校验：后端基于未签正文计算规范 `payload_sha256`，核验 5 份核心代码 `code_sha256`、5 份真实恢复数据清单 `data_fingerprints`，并结合宿主机带外密钥（`SIGFORGE_OWNER_SIGNING_KEY` 或 `SIGFORGE_OWNER_KEY_FILE`，永不入库）校验 `owner_attestation.hmac_sha256`；单纯修改 JSON 中的 `owner` 或 `signature_status="OWNER_SIGNED"` 必然被 `409 WORKBENCH_ATTESTATION_MISSING` / `WORKBENCH_SIGNATURE_INVALID` 拒绝。
   - 统一 L2 授权模板 [cs_mapt_workbench_l2_grant_template.json](../../config/research/cs_mapt_workbench_l2_grant_template.json) 严格收窄为 `allowed_modes: ["L2"]`（30 试次、30 天、单批 ≤9 点、单并发、`retries=0`、`live_eligible=false`、禁止晋级 L3）；新增 `L1` 因子统计与 `L1_RISK_CALIBRATION` EVT 风险校准必须另签独立有效的 `docs/governance/cs_mapt_l1_owner.json` / `docs/governance/cs_mapt_evt_risk_owner.json`。
   - 提供所有者专用离线签署工具 [sign_cs_mapt_workbench_grant.py](../../scripts/governance/sign_cs_mapt_workbench_grant.py)（本轮未代签、未消耗任何真实研究试次）。
2. **三套真实历史零收益预检配置**：
   - 生成 [cs_mapt_workbench_acceptance_specs.json](../../config/research/cs_mapt_workbench_acceptance_specs.json)（零收益读取、零真实试次消耗），绑定真实恢复数据根目录 `D:\SigForge-cs-mapt-recovery-20261220` 与分钟 CVD 目录 `D:\SigForge-cs-mapt-evidence-20261221` 全部 5 份清单 SHA256：
     - `CS-MAPT-CS`（`L2`, 1 试次）：`0f7751de7a1ee4df90fb869ecda42c4f355e63640482ea92d057bfcfcde54562`
     - `CS-MAPT-INTRA`（`L2`, 1 试次）：`ed1cf7eb90c030f0afa09f03c467fa47316de095d76f5dab137fc3c9bae48dda`
     - `CS-MAPT-EVT`（`L2`, 1 试次）：`9fe8bbaca7ac9b4ee8c41ad2f2654aaac902a85b92a4ce783f0c392b12193b4c`
3. **遗留基线与正式运行服务如实登记**：
   - **`M4-R 6`**：核查 `D:\SigForge-archive` 与 `D:\SigForge\data_runs\research_factors`，确认 `pre_m4r_baseline/factor_study_1d.latest.json` 等 5 份 M4-R 前不可变历史快照不存在可信归档副本（仅存 M4-R 后的现行文件），按不伪造、不放宽断言原则维持原测试失败态并如实登记为历史基线缺失。
   - **正式服务切换边界**：`:8000` 为 Windows `LocalSystem` 自动服务 `SigForgeService`（NSSM，PID `10264`，运行自 `2026-12-14`），当前非提权会话不具备安全重启权限且严禁强杀服务进程；已保持现有服务完好，待所有者以管理员 PowerShell 执行 `Restart-Service SigForgeService` 即可加载新后端路由与 `frontend/dist`。
