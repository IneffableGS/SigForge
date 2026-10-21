# 参考项目逐项研究与证据驱动改进（2026-10-22）

> 分支 `refactor/cleanup` · 基线 HEAD `c7eac71` · 本轮改动**未提交**（任务约定不 commit）
> 配套文档：`docs/system-knowledge/QUANT-METHODOLOGY-CATALOG.md`（量化方法论图谱）
> 区分标记：**[已研究]** 读过源码/文档并给出结论；**[已实施]** 改了代码；**[已验证]** 有测试跑过；**[待验证]** 推断或未实跑

## 0. 基线与治理快照（开始前记录）

| 项 | 值 |
|---|---|
| 分支 / HEAD | `refactor/cleanup` / `c7eac7121fa3393aa121ef9645db3374b9093e6a` |
| 工作区 | 干净（`git status --porcelain -uall` 为空） |
| 既有 WIP | 3 个历史 stash（`stash@{0..2}`，均属其他分支）；20 个 git worktree（`.worktrees/*` 与 `~/.codex/worktrees/*`）。本轮均未触碰 |
| Frozen Zone 树哈希（HEAD） | `layer5_execution` `b9e5804`；`core/config/binance_env.py` `a0d0cb1`；`core/secrets` `7f5009c`；`application/live_preflight.py` `02bd19f`；`config/small_live` `ca31b2e`；`config/soak_demo` `7601ad2` |
| Frozen Zone 与 HEAD 的差异 | 开始时 0；结束时 0（见 §6） |

参考项目快照（浅克隆到会话临时目录，只读，未执行其中任何代码）：

| 项目 | commit | 日期 | 许可证 |
|---|---|---|---|
| Qlib | `5435523` | 2026-10-08 | MIT |
| Hyper-Alpha-Arena | `9bdf62d` | 2026-05-13 | Apache-2.0 |
| Dexter | `534f6be` | 2026-09-23 | MIT（README 声明） |
| TradingAgents | `e8f5503` | 2026-10-16 | Apache-2.0 |
| NautilusTrader | `e88439b` | 2026-10-21 | LGPL-3.0 |
| LEAN | `de116c0` | 2026-10-20 | Apache-2.0 |
| Freqtrade | `0db79d3` | 2026-10-20 | GPL-3.0 |
| vectorbt | `dd8eb3a` | 2026-10-19 | Apache-2.0 + Commons Clause（禁止"Sell"） |
| QuantStats | `9ef4c6d` | 2026-09-27 | Apache-2.0 |
| MLflow | `a81d479` | 2026-10-21 | Apache-2.0 |
| Optuna | `2b50cfc` | 2026-10-21 | MIT |

本轮没有复制任何外部代码，也没有新增依赖。GPL/LGPL/Commons Clause 项目只作设计参考。

---

## 1. 现状审计

### 1.1 L1–L4 的实际职责（以代码为准）

| 层 | 代码入口 | 实际做什么 | 关键依赖 |
|---|---|---|---|
| L1 DataHub | `layer1_data/hub.py`、`sources/*`（约 60 个数据源模块）、`quality.py`、`snapshot_guard.py` | 多源快照 + fallback 链 + 缓存；研究路线另有 `application/closed_candle_acquisition.py`（只收已收盘 K 线）和 Binance Vision 归档（sha256 校验） | ccxt、httpx、Binance 公开接口 |
| L2 Forecast | `layer2_forecast/engine.py`、`models/*`、`training/*`、`admission.py` | LightGBM 方向模型（purged walk-forward、isotonic 校准）、启发式/结构化模型、可选 TSFM；Regime V3；准入健康检查 fail-closed | `prediction` 依赖组；`sf forecast-train` |
| L3 Hypothesis / Research | `layer3_research/engine.py`、`plugins/*`；L3.5 `layer3_scenario/engine.py` | 规则 / 新闻摘要 / 加密情绪 / LLM 插件产出 Research 叙事分数；可选 RAG 记忆；`hypothesis.py` 是 legacy 单次因子假设生成器 | `layer6_memory`（RAG） |
| L4 Council | `layer4_decision/orchestrator.py`、`agents/*`、`fusion.py`、`sizing.py` | 席位分析 → 多空辩论（默认确定性，LLM 可选）→ 风控 → PM，产出 DecisionState 与 TradeIntent 提案；`fuse_decision` 与 `risk_based_size` 只做建议 | L2/L3 输出 |

研究证据链（Run → Measurement → Evidence → Claim → Qualification → Certification）与生产授权链（Authority → D7 → C06/C07/C08 → OMS）是另外两条主线，已有知识库文档（`docs/system-knowledge/10–41`），本轮只按需复核。

### 1.2 主要优势（有代码与测试支撑）

1. **证据与授权的平面隔离是真实的**：研究阈值（210/10/Claim/22 bps）不出现在执行脊柱（`41-research-to-production-boundary.md` 的 grep 结论本轮未见反例）。
2. **统计方法比多数开源量化框架更严**：块 bootstrap 且周期间不共享随机流（`alpha/claim_stats.py`）、合同锁定的移动块 bootstrap（`application/h03_statistical_inference.py`）、Holm 多重检验、预注册、探索记账、证伪带。
3. **可复现性基础设施齐全**：内容寻址的 ResearchRun、字节级 DatasetIdentity、Replay Manifest 只读本地、身份派生种子、write-once 持久化、`provenance_env`（git HEAD + dirty）。
4. **fail-closed 文化**：缺数据返回 None / INSUFFICIENT / NOT_RUN，不编造（例如 `wave2b` 明确标注价差为假设值、`microstructure.StoreSpreadProvider` 无数据返回 UNKNOWN）。

### 1.3 真实缺口与风险（按证据强度排序）

| # | 问题 | 证据 | 影响面 | 本轮处理 |
|---|---|---|---|---|
| G11 | L2 方向模型的 walk-forward 训练用到了**测试时刻尚未实现的标签**：单周期训练器 `purge_gap` 默认 0（`settings.py:103`，配置未设置），测试点 t 的训练集包含 t−h…t−1 行，其标签要用 t 之后的价格；联合多周期训练器 `train_rows = rows[:i]` 完全不 purge（最长 24 根） | `layer2_forecast/training/trainer.py train_walkforward`、`multi_horizon_trainer.py train_joint`；对照：仓库自己的 `alpha/research_evaluation.py:67-70` 已规定 "purge_gap defaults to the label horizon" | L2 模型记录的 OOS 准确率/Brier 偏乐观（`REFACTOR-2026-10.md` §9.7 记载的 ETH h24 0.87 只有约 30 个样本，可能受此影响，**未复核**） | **[已实施][已验证]** |
| G1 | DSR 公式错误，z 值多乘 √(n−1) | `layer7_evolution/research/deflated_sharpe.py _deflate`；单测把同一错误公式写成"期望值" | DSR 信息字段与 `/api/research/p1/deflated-sharpe`；不进门禁 | **[已实施][已验证]** |
| G2 | 因子实验室的 IC 衰减近期/前期颠倒 | `layer2_factor/research.py compute_ic_decay`（序列新→旧，切片按旧→新） | 排行榜 halt/warning 判定反向；`sf factor report/leaderboard`、`/factor/*` | **[已实施][已验证]** |
| G3 | 组合回测、分位序列、IC 热力图取的是**最早**的 N 个 ts | `ORDER BY ts ASC LIMIT N`（`portfolio_backtest.py`、`research.py`） | 用户看到的"最近窗口"其实是历史开头 | **[已实施][已验证]** |
| G4 | 组合回测在面板间隔 < 持有期时复利重叠收益；Sharpe 用 √252 | `layer2_factor/portfolio_backtest.py` | 收益与 Sharpe 高估、年化口径错误 | **[已实施][已验证]** |
| G5 | PnL 回放的 "sharpe_ratio" = 总体标准差 × √交易笔数（随样本量增长）；step < horizon 时重叠复利 | `application/pnl_backtest.py _sharpe` | `sf forecast pnl-backtest` 输出 | **[已实施][已验证]** |
| G6 | 历史回放 `--full` 会读取无时点过滤的 RAG 记忆 | `layer3_research/engine.py:43 use_rag=True`；`layer6_memory/rag.py retrieve_context` 无 as-of；`pnl_backtest.py`、`full_replay_backtest.py` 调用时未关闭 | 记忆库有内容且启用 LLM 插件时，未来信息可进入历史决策 | **[已实施][已验证]** |
| G7 | 实时因子引擎把**截至 ts 的已实现收益**写进 `forward_returns`（同期，不是前瞻） | `layer2_factor/engine.py:291` → `registry.compute_forward_returns`；ADR-0513 §51 记载；`panel.py` 则写真实前瞻收益 | 实时库上的 IC、分位价差、组合回测衡量的是同期相关；组合回测存在前视偏差 | **[已实施][已验证]**（所有者 2026-10-22 授权，见 §9） |
| G12 | 同一模型重训后，准入按 run manifest 文件名（内容哈希）倒序取第一个 symbol/horizon 匹配项，可能选到旧 manifest 而拒绝新 artifact | `layer2_forecast/training/manifest.py load_run_manifests`；`models/ml_direction.py _admission_check`；`registry_report.py` | 重训后 BTC/ETH h24 在运行时被拒（fail-closed）；h6/h12 只是碰巧通过 | **[已实施][已验证]**（§9） |
| G8 | 回测服务重复：至少 8 个回测/回放实现，各自定义收益与指标 | `application/{backtest_service,replay_backtest,pnl_backtest,execution_backtest,full_replay_backtest,walk_forward}.py`、`layer2_forecast/walkforward.py`、`layer2_factor/portfolio_backtest.py`、`layer7_evolution/research/evaluator.py` | 指标口径不一（5 份 Sharpe、5 份 MDD） | 只修明确错误，合并另立计划（§3 P2-A） |
| G9 | 模拟成交过于理想 | `layer5_execution/exchange/fake.py`：按设定价格成交，默认无手续费、滑点、延迟（Frozen Zone） | 受控模拟只能当工程证据（`REFACTOR-2026-10.md` §9.5 已如实标注） | 不可改（Frozen Zone），§3 P1-B 给方案 |
| G10（复核后降级） | 调参试验数未写入 artifact metadata | `layer2_forecast/training/tuning.py tune_lightgbm`、`trainer.py DirectionTrainer._fit` | 复核发现选参是嵌套的（训练行内部 80/20，OOS 点不参与，网格固定 3 组），OOS 准确率不含调参偏差；只剩可追溯性小缺口 | 不实施 |

### 1.4 重复复杂度（不急于删）

- 回测/回放 8 套（G8）；Regime 引擎 V2（`ENGINE_FROZEN` 但仍被 orchestrator 导入）与 V3 并存；`plugin_registry.py` 与 `plugin_registry_legacy.py`、`registry.py` 与 `registry_legacy.py` 并存；`alpha/measured_edge.py` 已标 DEPRECATED。
- 这些都有调用方或测试，删除需先迁移调用方；本轮不动。

---

## 2. 逐项研究结论（11 个项目）

每项回答：定位 / 真实实现 / 优势与局限 / 与 SigForge 的关系 / 借鉴方案 / 收益与代价 / 结论。

### 2.1 Qlib（microsoft/qlib）[已研究]

- **定位**：面向（以 A 股为主的）横截面因子研究与模型训练的端到端平台。
- **真实实现**：
  - `qlib/workflow/recorder.py`：仿 MLflow 的 Recorder；`MLflowRecorder._log_uncommitted_code` 把 `git diff`、`git status` 的**内容**存为产物（MLflow 自身只记 commit id）。
  - `qlib/workflow/record_temp.py SigAnaRecord`：同时输出 IC、ICIR、**Rank IC**、Rank ICIR 与多空收益。
  - `qlib/contrib/data/handler.py`：标签 `Ref($close, -2)/Ref($close, -1) - 1`，即 T 日信号对应 T+1 → T+2 收益，刻意跳过信号当根 bar。
  - `qlib/backtest/exchange.py`：`open_cost=0.0015`、`close_cost=0.0025`、`min_cost=5`、`impact_cost`、涨跌停 `limit_threshold`、可配 `deal_price`。
  - `qlib/contrib/evaluate.py risk_analysis`：显式频率缩放（日频 238，A 股交易日），支持 sum/product 两种累计方式。
- **优势与局限**：标签/交易时点约定清楚，实验产物齐全；但数据格式、日历、成本参数都面向股票，依赖自有数据层与 provider。
- **与 SigForge 的关系**：SigForge 已有更强的数据身份（字节级）与 Claim Plane；缺 Rank IC 作为稳健性补充；dirty 只记布尔。
- **借鉴方案**：只取思想——①年化缩放必须与市场日历一致（直接启发了 G4/G5 的修正：加密市场用 365×24h）；②标签跳过信号当根 bar 的约定，SigForge 研究评估器已按"下一根 bar 开盘入场"实现；③可选：在研究产物里附 dirty diff 摘要。
- **收益与代价**：思想层零依赖；引入 Qlib 本身会形成第二套数据平面，与 DatasetIdentity 冲突。
- **结论：仅吸收设计思想。**

### 2.2 Hyper-Alpha-Arena（HammerGPT/Hyper-Alpha-Arena）[已研究]

- **定位**：面向 Hyperliquid/Binance 的 AI 交易竞技与因子实验平台（FastAPI 后端 + 前端）。
- **真实实现**：
  - `backend/services/factor_effectiveness_service.py`：逐标的时间序列 IC，`_align_series` 用 `closes[i+offset]/closes[i]-1` 作真实前瞻收益；`_calc_ic_fast` 用两次 argsort 求 Spearman（**未处理并列秩**）；ICIR 跨滑动窗口计算；`_compute_decay_half_life` 对 |IC| 跨持有期做指数拟合。
  - `factor_expression_engine.py`：带 TA 函数的因子表达式 DSL。
  - `signal_backtest_service.py`（2759 行）：触发器式信号回测，grep 未见手续费/滑点建模。
  - `prompt_backtest_service.py`：20 线程并行重放 LLM 提示词；`ai_decision_service.py`（3570 行）：LLM 直接产出交易决策。
- **优势与局限**：数据源覆盖广、免费源清单实用；但回测无成本、LLM 回放天然有"模型知道未来"的时点问题，LLM 直接下单与 SigForge 的 ADR-0002（AI 不执行）冲突。
- **与 SigForge 的关系**：SigForge 已对齐其数据源清单（`settings.py:911`、`11-research-data-and-replay.md`），`ic_profile.horizon_half_life` 与其半衰期思路一致。
- **借鉴方案**：已吸收的部分保持；LLM 直接决策 / 无成本信号回测不采用。
- **结论：仅吸收设计思想（已吸收）；LLM 直连交易形态明确排除。**

### 2.3 Dexter（virattt/dexter）[已研究]

- **定位**：TypeScript/Bun 的自主金融研究 CLI Agent。
- **真实实现**：
  - `src/agent/agent.ts`：工具调用循环，`maxIterations` 默认 10；最终答案在**不绑定工具**的单独 LLM 调用中生成。
  - `src/agent/scratchpad.ts`：append-only JSONL scratchpad，"single source of truth for all agent work"；每个工具软上限 3 次、查询相似度 0.7 检测重复调用；上下文压缩只改内存视图，不改 JSONL。
  - `src/evals/evaluator.ts`：LLM 评审按原子化 rubric 打分，分 **correctness** 与 **contradiction** 两类标准。
- **优势与局限**：工具结果可追溯、防止重试死循环；评估本身依赖 LLM 评审，不能当事实。
- **与 SigForge 的关系**：SigForge Copilot（`application/copilot/engine.py`，`MAX_STEPS = 12`）已有步数上限；分析追踪 `core/observability/analysis_trace/*` 已持久化；缺"重复工具调用检测"和 Copilot 回答的回归评估集。
- **借鉴方案**：①工具调用重复检测（同名同参数）可作为 Copilot 的软告警；②用 rubric（含"矛盾"标准）给 Copilot 建离线回归评估——评估结果只说明回答质量，**不得**进入任何证据或门禁。
- **收益与代价**：提升 Copilot 可靠性；不涉及交易语义。语言不同，不能直接复用代码。
- **结论：仅吸收设计思想**（暂列 P2，未实施）。

### 2.4 TradingAgents（TauricResearch/TradingAgents）[已研究]

- **定位**：基于 LangGraph 的多 Agent 交易研究框架。
- **真实实现**：
  - `tradingagents/graph/setup.py`：分析师 → Bull/Bear 研究员条件轮次辩论 → Research Manager → Trader → Aggressive/Neutral/Conservative 风险辩论 → Portfolio Manager。
  - `tradingagents/memory/log.py`、`settlement.py`：决策先记为 pending，持有窗口结束后按真实价格结算（以 trade_date 之后第一根收盘入场，对基准算 alpha），再由 `reflection.py` 写反思。
  - `tradingagents/dataflows/date_window.py`：时点规则——`as_of` 把工具请求的日期钳到 trade_date；`in_window` 半开区间；**无日期的条目只有在窗口延伸到当下时才保留**（"a backtest cannot prove it is not from the future"）；`withhold_live_profile` 在历史回放中屏蔽当下快照。
- **优势与局限**：时点纪律写得很细；但辩论共识与 LLM 反思本身不是证据，五档评级为终点的形态被 SigForge ADR-0011 明确禁止。
- **与 SigForge 的关系**：L4 Council 已有多空辩论、风控、PM（确定性为主）；结算式反馈已有 `forecast_outcome`、EvaluationLedger。**直接对应缺口 G6**：SigForge 历史回放会读取没有 as-of 过滤的 RAG 记忆。
- **借鉴方案**：适配其"历史回放不得读取无法证明时点的数据"规则：回放路径关闭 RAG（见 §4）。长期方案是给记忆文档加 `as_of` 并在检索时过滤（P1-A）。
- **收益与代价**：消除一条前视路径；代价是回放时 L3 不使用记忆（本来也不该用）。
- **结论：适配后借鉴（时点规则）；LangGraph 编排与评级形态暂不采用。**

### 2.5 NautilusTrader（nautechsystems/nautilus_trader）[已研究]

- **定位**：Rust/Cython 内核的事件驱动交易与高保真回测平台。
- **真实实现**（`docs/concepts/backtesting/*.md`、`crates/execution`）：
  - `bar-execution.md`：bar 的 `ts_init` 必须是区间**收盘**时刻，否则完整 bar 会在形成前可见；明确警告"用当前 bar 的 open 会引入前视"。
  - 延迟模型 `StaticLatencyModel`、费用模型 `MakerTakerFeeModel`、成交模型参数 `prob_fill_on_limit`、`prob_slippage`；确定性 trade id；对账（reconciliation）文档 60KB。
- **优势与局限**：订单生命周期与成交仿真最完整；体量大、学习成本高；LGPL；ADR-0011 禁止"以超低延迟撮合内核为中心"。
- **与 SigForge 的关系**：SigForge 研究侧已用"已收盘 bar"与"下一根开盘入场"；模拟侧 `FakeExchange` 无费用/滑点/延迟（G9，Frozen Zone）。
- **借鉴方案**：①bar 时间戳约定作为数据校验原则（SigForge 研究路线已满足，实时因子引擎未校验——见 G7）；②若将来在 Frozen Zone 之外建研究用成交仿真，显式参数化 fee/slippage/latency/成交概率。
- **结论：仅吸收设计思想。**

### 2.6 LEAN（QuantConnect/Lean）[已研究]

- **定位**：C# 模块化算法交易引擎（回测 + 实盘）。
- **真实实现**：`Algorithm.Framework/{Selection,Alphas,Portfolio,Risk,Execution}` 五段框架；`Common/Orders` 下的 Fill/Slippage/Fee 模型接口；`Common/Statistics/Statistics.cs ProbabilisticSharpeRatio`：σ = √((1 − γ3·SR + (γ4−1)/4·SR²)/(n−1))，PSR = Φ((SR − SR*)/σ)。
- **优势与局限**：分层清晰、模型可插拔；C# 生态，无法直接复用。
- **与 SigForge 的关系**：SigForge 的 L0 universe → L2 alpha → L4 fusion/sizing → L5 risk → OMS 与五段框架同构；本轮用 LEAN 的 PSR 作为 **独立参照实现** 交叉验证了 G1 的修正。
- **结论：仅吸收设计思想**（并作为公式核对参照）。

### 2.7 Freqtrade（freqtrade/freqtrade）[已研究]

- **定位**：加密货币策略框架（回测、超参优化、实盘运行）。
- **真实实现**：
  - `freqtrade/optimize/backtesting.py`（约 550–566 行）：进出场信号整体 `shift(1)`，"To avoid using data from future"；`fee_open`/`fee_close` 计费。
  - `freqtrade/optimize/analysis/lookahead.py LookaheadAnalysis`：在每个信号时刻**截断数据重跑**，比较指标与信号是否改变，以此检测前视偏差；`recursive.py`：检测递归指标对 startup candle 数量的敏感性。
  - `freqtrade/optimize/hyperopt*`：超参搜索与多种 loss。
- **优势与局限**：前视/递归检测工具实用；GPL-3.0，不能复制代码；ADR-0011 禁止"FT/外部引擎当 alpha brain"。
- **与 SigForge 的关系**：已作为可选外部对照集成（`application/freqtrade_export.py` "comparison only"、`freqtrade_worker.py`、`freqtrade/user_data/`）。
- **借鉴方案**：自行实现"截断不变性"测试——对任一特征/因子函数，用 `bars[:k+1]` 计算的值必须等于全量数据在 k 处的值；可推广到 `layer2_forecast/training/*_features.py`（含 EMA 类递归特征时尤其需要）。已实施为 P2-C（见 §4）。
- **结论：适配后借鉴（截断不变性测试的思想，独立实现）；Freqtrade 保持外部对照，不扩大集成。**

### 2.8 vectorbt（polakowo/vectorbt）[已研究]

- **定位**：基于 numba 的向量化回测与参数网格研究库。
- **真实实现**：`vectorbt/returns/nb.py sharpe_ratio_1d_nb`（ddof=1，乘 √ann_factor），默认 `year_freq="365 days"`；`vectorbt/returns/metrics.py deflated_sharpe_ratio`：Φ((SR − SR0)·√(T−1)/√(1 − γ3·SR + (γ4−1)/4·SR²))，`var_sharpe` 默认取**所有列（即所有试验）**的 Sharpe 方差。
- **优势与局限**：批量实验极快；但"一次跑上千组参数"本身放大多重检验问题；Commons Clause 限制商业使用；numba 依赖重。
- **与 SigForge 的关系**：本轮用其 DSR 公式作为 G1 的第二个独立参照；其 365 天年化默认值与 G4/G5 修正一致。
- **结论：仅吸收设计思想**（并作为公式核对参照）；作为依赖**明确排除**（许可证 + 与预注册纪律冲突）。

### 2.9 QuantStats（ranaroussi/quantstats）[已研究]

- **定位**：收益序列的绩效统计与报告库。
- **真实实现**：`quantstats/stats.py sharpe`（`std(ddof=1)`，`√periods` 年化，`periods` 默认 252）、`autocorr_penalty`（按一阶自相关放大分母的 "smart" Sharpe/Sortino）、`probabilistic_sharpe_ratio`、`reports.py` HTML 报告。
- **优势与局限**：指标定义集中、可读；默认 252 对加密市场不适用（必须显式传 365）；pandas/绘图依赖重。
- **与 SigForge 的关系**：直接对应 G4/G5 与 G8（指标口径分散）。
- **借鉴方案**：沿用其定义纪律——样本标准差、显式年化周期、收益序列包含空仓期——已落在现有 `layer2_forecast/risk_metrics.sharpe` 上，不新增依赖；自相关惩罚作为未来可选披露（P2-A 的一部分）。
- **结论：适配后借鉴（定义纪律，已实施于 G4/G5）；不引入依赖。**

### 2.10 MLflow（mlflow/mlflow）[已研究]

- **定位**：实验追踪、模型注册与产物管理。
- **真实实现**：`mlflow/entities`（Run/RunInfo、params/metrics/tags、生命周期阶段）；`mlflow/data/digest_utils.py compute_pandas_digest` **只对前 `MAX_ROWS = 10000` 行、且只对字符串/数值列**求摘要。
- **优势与局限**：UI 与生态成熟；但数据摘要弱于 SigForge 的字节级 DatasetIdentity，追踪服务器会变成第二个事实来源。
- **与 SigForge 的关系**：SigForge 已有内容寻址 ResearchRun、EvaluationLedger（append-only）、ensemble/regime 治理账本。
- **结论：暂不采用。** 重新评估触发条件：需要跨人协作的实验对比 UI 时，可做**只读导出**到 MLflow，MLflow 不得成为来源或门禁依据。

### 2.11 Optuna（optuna/optuna）[已研究]

- **定位**：超参数搜索框架。
- **真实实现**：`optuna/trial/_state.py TrialState`（RUNNING/COMPLETE/PRUNED/FAIL/WAITING）——失败与剪枝的试验也持久化；采样器 TPE/CMA-ES/GP/NSGA-II/III/QMC/网格；RDB 存储。
- **优势与局限**：搜索效率高；但自适应搜索专门最大化样本内目标，会放大选择偏差，除非试验数进入多重检验校正。
- **与 SigForge 的关系**：`exploration_accounting.py` 已有"每次尝试都记账"的同类原则；`tune_lightgbm` 是固定 3 组网格、在训练行内部嵌套选参，不触及 OOS（G10 复核后降级）。
- **借鉴方案**：只取"所有试验（含失败）计数并进入 DSR/Holm 的 N"原则；不引入 Optuna 做研究假设搜索。
- **结论：仅吸收设计思想；作为依赖暂不采用。** 触发条件：预注册的探索方案需要超过约 20 组配置时再评估，且必须把 trial 数接入 `MultiplicityStatus`。

### 2.12 结论汇总

| 项目 | 结论 | 本轮是否落地 |
|---|---|---|
| Qlib | 仅吸收设计思想 | 年化需匹配市场日历 → G4/G5 |
| Hyper-Alpha-Arena | 仅吸收设计思想（已吸收）；LLM 直连交易明确排除 | 否 |
| Dexter | 仅吸收设计思想 | 否（P2） |
| TradingAgents | 适配后借鉴（时点规则） | G6 |
| NautilusTrader | 仅吸收设计思想 | 否（P1-B 方案） |
| LEAN | 仅吸收设计思想；PSR 作核对参照 | G1 交叉验证 |
| Freqtrade | 适配后借鉴（截断不变性测试） | P2-C 前视检测测试 |
| vectorbt | 仅吸收设计思想；依赖明确排除 | G1 交叉验证 |
| QuantStats | 适配后借鉴（指标定义纪律） | G4/G5 |
| MLflow | 暂不采用 | 否 |
| Optuna | 仅吸收设计思想；依赖暂不采用 | 否（P2-B） |

---

## 3. 统一比较与改进计划

### 3.1 横向比较

- **重复能力**：Qlib Recorder ≈ MLflow ≈ SigForge EvaluationLedger/ResearchRun；QuantStats ≈ vectorbt returns ≈ LEAN Statistics ≈ SigForge `risk_metrics`。SigForge 不需要第二套追踪或指标库，需要的是**把自己的一套定义统一并测准**。
- **互补关系**：Freqtrade 的前视检测、TradingAgents 的时点钳制、Nautilus 的 bar 时间戳约定，三者都在回答"数据在决策时刻是否可见"，正好补 SigForge 实时因子与回放路径的薄弱处（G6、G7）。
- **设计冲突**：vectorbt/Optuna 的大规模参数搜索与 SigForge 的预注册 + 多重检验纪律冲突；Hyper-Alpha-Arena/TradingAgents 的 LLM 决策形态与 ADR-0002、ADR-0011 冲突。
- **自建 vs 复用**：统计与指标保持自建（纯 Python、可审计、已有测试）；外部库只作公式参照（测试里写明参照来源）。

### 3.2 按优先级的计划

| 优先级 | 事项 | 现存问题与证据 | 目标与验收 | 参考 | 涉及文件 | 风险 | 状态 |
|---|---|---|---|---|---|---|---|
| P0 | G1 DSR 公式 | §1.3 | 与 vectorbt、LEAN 两种公式数值一致（rel 1e-9） | vectorbt、LEAN | `research/deflated_sharpe.py`、`tests/test_deflated_sharpe.py` | 无门禁依赖 | **已实施、已验证** |
| P0 | G2–G5 因子实验室与 PnL 回放指标 | §1.3 | 窗口为最近 N；不重叠调仓；365×24h 年化；PnL Sharpe 不随样本量增长 | QuantStats、Qlib、vectorbt | `layer2_factor/{store,research,portfolio_backtest,schema}.py`、`application/pnl_backtest.py`、`layer2_forecast/risk_metrics.py`、`cli/forecast.py` | 输出数值变化（见 §4） | **已实施、已验证** |
| P0 | G11 训练标签前视 | §1.3 | 每个 OOS 拟合只用 `bar_index + horizon ≤ 测试 bar` 的行 | Qlib 标签 T+1→T+2、López de Prado purging（仓库已有同名约定） | `layer2_forecast/training/{trainer,multi_horizon_trainer,dataset}.py` | 以后训练的 OOS 指标会下降（变真实）；已有 artifact 不变 | **已实施、已验证** |
| P0 | G6 回放关闭 RAG | §1.3 | 历史回放调用 `research(..., use_rag=False)` | TradingAgents | `application/{pnl_backtest,full_replay_backtest}.py` | 回放的 L3 分数可能变化 | **已实施、已验证** |
| **P0-A（需授权）** | G7 实时因子 forward 收益语义 | `engine.py:291` 写 `(ts−h, ts]`；`panel.py` 写 `(ts, ts+h]` | 同一张表只有一种语义；实时库上的 IC 衡量预测能力 | Nautilus（bar 时点）、Qlib（标签约定）、HAA（`_align_series`） | `layer2_factor/{engine,registry,store}.py`、ADR-0513 | 改变 ADR-0513 记载的行为；`data/factor_panel.db` 已有行会与新行语义混杂 | **已实施、已验证**（§9；旧行备份后删除，未新建表） |
| P1-A | 记忆文档加 `as_of` 并在检索时过滤 | `layer6_memory/rag.py` 无时点字段 | 回放可以安全启用记忆 | TradingAgents `date_window.py` | `layer6_memory/{schema,rag,store}.py` | schema 变更 | 未实施 |
| P1-B | 研究用成交仿真参数化（Frozen Zone 之外） | `FakeExchange` 无 fee/slippage/latency | 回放成交显式记录 fee/slippage 假设与来源 | Nautilus fill/latency 模型 | 新的 application 层适配器，不改 `layer5_execution` | 不得冒充 Execution truth | 未实施 |
| P2-A | 指标统一 | 5 份 Sharpe、5 份 MDD（G8） | 所有绩效展示走 `risk_metrics`，带 `periods_per_year` 披露 | QuantStats | `alpha/{scorecard,governance,analyzers,evaluation}.py`、`shadow_portfolio.py` | 显示数值变化，部分字段进入 promotion 证据，需逐一核对 | 未实施 |
| P2-B | 调参试验计数 | 复核：选参已嵌套、网格固定 3 组 | 仅在将来扩大搜索空间时再记录 trial 数 | Optuna | `training/{tuning,trainer}.py` | — | **撤销**（证据不支持） |
| P2-C | 截断不变性测试 | 无统一前视检测 | 替换 k 之后的全部数据，k 及之前的特征、regime、信号、PIT 因子必须不变 | Freqtrade lookahead/recursive | `tests/test_truncation_invariance.py` | 低 | **已实施、已验证**（9 passed + 1 strict xfail 钉住 P0-A） |
| P2-D | Copilot 工具调用重复检测与回归评估 | 只有 `MAX_STEPS` | 重复调用告警；离线 rubric 评估（不进证据） | Dexter | `application/copilot/*` | 低 | 未实施 |

**P0-A 迁移方案（建议，待授权）**：

1. 不改历史行。新增一个明确的 horizon 键命名或表（例如 `forward_returns_v2`），只写真实前瞻收益：引擎在时刻 ts 计算出 `(ts−h, ts]` 的已实现收益后，把它记到**桶 ts−h** 名下（那正是 ts−h 时刻因子的前瞻收益）。
2. 读取方（`ic.py`、`research.py`、`portfolio_backtest.py`、`alpha/measure.py`）显式选择语义；旧语义只能以"同期相关（contemporaneous）"名义展示。
3. 更新 ADR-0513 §51 与 golden（如涉及 GET 响应），并在 `CHANGE-LEDGER.md` 记录。
4. 验收：用合成数据构造"因子 = 过去收益、未来收益独立"的面板，新语义下 IC ≈ 0，旧语义下 IC ≈ 1。

**暂不实施的事项与原因**：引入 MLflow/Optuna/vectorbt/QuantStats/Qlib 任一依赖（第二事实来源或许可证问题）；合并 8 套回测服务（需先统一指标，再迁移调用方）；修改 `FakeExchange`（Frozen Zone）；把 `window_days` 改成真实天数（改变 API/CLI 语义，应与 P0-A 一起评估）。

---

## 4. 实际改动 [已实施]

| 文件 | 改动 | 目的 | 参考来源 |
|---|---|---|---|
| `src/sigforge/layer7_evolution/research/deflated_sharpe.py` | `_deflate`：DSR = Φ((SR − SR*)/σ(SR)) | 修正 G1 | vectorbt `returns/metrics.py`、LEAN `Statistics.cs` |
| `src/sigforge/layer2_factor/store.py` | 新增 `list_recent_timestamps`（最近 N 个，按时间升序） | 修正 G3 | — |
| `src/sigforge/layer2_factor/research.py` | `compute_ic_decay` 按时间顺序切片；`build_quintile_series`、`build_ic_heatmap` 用最近窗口 | 修正 G2、G3 | — |
| `src/sigforge/layer2_factor/portfolio_backtest.py` | 最近窗口；跳过上个持有期内的 ts（不重叠）；按实际调仓间隔、365×24h 年化；无效 horizon 返回带 message 的空结果 | 修正 G3、G4 | QuantStats、vectorbt、Qlib |
| `src/sigforge/layer2_factor/schema.py` | `PortfolioBacktestResult.periods_per_year`（新增可选字段） | 年化口径可见 | QuantStats |
| `src/sigforge/layer2_forecast/risk_metrics.py` | `periods_per_year` 类型标注改为 `float` | 支持非整数年化因子 | — |
| `src/sigforge/application/pnl_backtest.py` | Sharpe 用每决策步收益（空仓记 0）、样本标准差、按 bar 间隔 × step 年化；`step < horizon` 抛 `PNL_BACKTEST_OVERLAPPING_WINDOWS` | 修正 G5 | QuantStats、vectorbt |
| `src/sigforge/cli/forecast.py` | `pnl-backtest` 在拉数据前检查 `--step >= --horizon` | fail-closed 且不浪费网络请求 | — |
| `src/sigforge/application/pnl_backtest.py`、`src/sigforge/application/full_replay_backtest.py` | 历史回放调用 `research(..., use_rag=False)` | 修正 G6：记忆检索没有 as-of 过滤，回放时关闭 | TradingAgents `dataflows/date_window.py` |
| `tests/test_deflated_sharpe.py` | 更正写错公式的旧测试；新增与 vectorbt/LEAN 两种形式的参数化对照、非饱和检查 | — | — |
| `tests/test_factor_research.py` | 新增衰减方向、最近窗口测试；排行榜测试拆成"排序"与"衰减 halt"两条（旧测试只在衰减符号颠倒时通过） | — | — |
| `tests/test_portfolio_backtest.py` | 新增最近窗口、不重叠调仓、365 天年化测试 | — | — |
| `tests/test_pnl_backtest_metrics.py`（新） | Sharpe 定义、重叠 fail-closed、CLI 提前拒绝 | — | — |
| `src/sigforge/layer2_forecast/training/trainer.py` | `train_walkforward` 的 purge 取 `max(purge_gap, horizon)`，artifact metadata 记录实际生效的 purge | 修正 G11 | 仓库自身 `alpha/research_evaluation.py` 约定；López de Prado purging |
| `src/sigforge/layer2_forecast/training/multi_horizon_trainer.py` | `train_joint` 每个 OOS 点只用标签已实现的行，不足 `min_train_samples` 时跳过该点 | 修正 G11 | 同上 |
| `src/sigforge/layer2_forecast/training/dataset.py` | `TrainingRow.horizon`（可选字段，两个构造方都填写） | 让联合训练能按每行自己的标签期限 purge | — |
| `tests/test_training_label_leakage.py`（新） | 间谍分类器记录每次 OOS 拟合用到的行，断言 `bar + horizon ≤ test_bar`（修复前两条都失败） | — | — |
| `tests/test_replay_point_in_time_memory.py`（新） | 两个历史回放服务都不读 RAG 记忆 | — | — |
| `tests/test_truncation_invariance.py`（新） | 替换未来数据后，训练特征（ohlcv/extended）、`causal_regime`、5 个预注册信号、PIT 因子面板在 k 及之前不变；PIT 面板的前瞻收益确实依赖未来；用 `xfail(strict=True)` 钉住 P0-A（实时引擎的 forward 收益不依赖未来），修好后该测试会转为 XPASS 并报错提醒去掉标记 | 前视检测 | Freqtrade `optimize/analysis/lookahead.py` |
| `docs/system-knowledge/QUANT-METHODOLOGY-CATALOG.md`（新）、`README.md`（索引 +1 行） | 任务 A 交付 | — | — |

**对外接口影响**：未新增或删除 CLI 命令和路由；`GET /factor/backtest` 的响应多一个可选字段 `periods_per_year`（该路由在根路径、需要 API key，不在 `api_get_probe` golden 中，golden 无需更新）；以下输出的**数值**会变化：DSR、因子 IC 衰减与排行榜 halt 判定、组合回测收益/Sharpe（窗口、重叠、年化）、`pnl-backtest` 的 sharpe_ratio；`--full` 历史回放的 L3 分数（不再混入记忆上下文）。

---

## 5. 验证结果

| 检查 | 命令 | 结果 |
|---|---|---|
| 新增/修改测试先失败后通过 | 逐个修复前后运行（DSR、因子窗口/衰减/重叠/年化、PnL Sharpe 与重叠、回放 RAG、训练标签前视） | 修复前均按预期失败，修复后通过 **[已验证]** |
| 前视检测 | `pytest tests/test_truncation_invariance.py` | 9 passed，1 xfailed（strict，钉住未修的 P0-A）**[已验证]** |
| 训练相关回归 | 10 个训练/证据测试文件 + 6 个依赖 ML artifact 的测试文件 | 69 passed；43 passed |
| Lint | `ruff check src tests` | All checks passed |
| 治理检查 | `python -m sigforge.governance check --format json` | 8 项 BLOCK 中 7 项 PASS、2 项 WARN 均 PASS；`governance_state` 为 PENDING（既有的 P5 人工闸门，与本轮无关）；`frozen_zone_integrity` 0 violations |
| 全量测试（最终，含全部改动） | `pytest -q -n 4 --dist load --timeout=900 -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py` | **8562 passed，2 failed，21 skipped，1 xfailed**（16 分 57 秒，无 worker 崩溃） |

**2 个失败的处理**：`tests/test_alpha_runtime_seam.py::test_analyze_default_equivalence_with_provider_none`、`tests/test_analyze_service.py::test_trade_service_l1_l5_blocks_without_certified_candidate`。

- 两次并行全量都失败在这两条；单独运行（串行 5 次、`-n 4` 小规模并行 1 次）全部通过。
- 前者比较同一应用两次 `analyze` 的结论，后者的测试注释已写明 "the pretrained model can vote 'down', making this assertion non-deterministic"。两者都走 analyze 主链，不调用本轮改动的回测/因子/DSR 代码；但该链会在缺模型时用 `DirectionTrainer` 训练 bootstrap artifact，而本轮改了训练器的 purge。
- **结论（推断，待验证）**：更可能是全量并行下的执行顺序/共享状态不确定性，而不是本轮引入的回归。没有在干净 HEAD 上做并行全量对照，因此不能排除关联。下一步应在 `c7eac71` 的独立 worktree 上跑一次同参数全量，对照这两条是否同样失败。

**未覆盖**：没有联网实跑任何 CLI（`sf factor backtest`、`sf forecast pnl-backtest`、`sf forecast-train`）；现有 `data/` 下的实时因子库与模型未用新代码重算；前端未构建。

## 6. 治理确认

- Frozen Zone：`git diff --stat HEAD -- <6 个路径>` 为空（开始与结束各检查一次）。
- WIP：未 reset/stash/clean；3 个历史 stash 与 20 个 worktree 未触碰；未 commit、push、建 PR。
- 授权边界：没有改阈值、门禁、历史证据、`docs/research`、`docs/audits`；没有启用任何真实交易；G7 因涉及 ADR 记载的数据语义，停在方案阶段等待授权。

## 7. 遗留风险

- G7 已修，但实时库 `data/factor_panel.db` 目前只有 1 个时点；在积累足够时点之前，实时因子实验室给不出有意义的 IC。
- G11 已修并已重训（§9）。重训后的 OOS 样本只有 26–33 个，准确率 0.56–0.63 的标准误约 0.09，**没有一个在 5% 水平上显著优于 0.5**；这些模型只能用于研究评估，不能当作有预测能力的证据。
- 重训沿用原 model_id，因此自动继承原 research 晋级记录（research 阶段只要求 manifest 证据，没有指标门槛）；旧 run manifest 仍留在 `data/models`，已由 G12 的修复保证不会被误选。
- 本轮修正只覆盖明确有误的指标；`alpha/*` 下其余 Sharpe/回撤实现的口径未逐一核对（UNKNOWN）。
- `alpha validate` 默认读实时库时，Claim Plane 的 4h 间隔门槛能否把它挡住，属于推断，未实跑（待验证）。

## 8. 下一步建议

P0-A 与 L2 重训已在第二轮完成（§9）。接下来最值得做的：

1. **扩大 L2 训练样本**：现在每个模型只用 300 根 1h K 线（约 12 天），OOS 只有 26–33 个点，统计上分不出好坏。在讨论任何高于 research 的晋级之前，应先用更长历史（`--bars`）重新评估，并报告置信区间。
2. **对照两条并行不稳定测试**：在 `c7eac71` 的独立 worktree 上按同参数跑一次全量，确认它们在改动前是否同样失败。
3. **指标统一（P2-A）**：把 `alpha/*` 下其余 Sharpe/回撤实现收口到 `risk_metrics`。

---

## 9. 第二轮：P0-A 修复与 L2 重训（所有者授权：“P0-A：进行修复；重训 L2 模型”）

### 9.1 P0-A：实时因子 forward 收益语义 [已实施][已验证]

- `layer2_factor/registry.py` 新增 `realized_forward_returns(bars, *, timeframe, as_of, horizons)`：只用已收盘 bar（收盘时刻 = 开盘 + timeframe），返回 `{horizon: (as_of − h, close(as_of)/close(as_of − h) − 1)}`；端点 bar 缺失时不输出，不做近似。
- `layer2_factor/engine.py`：桶 ts 不再写自己的 forward（尚未发生），而是把刚实现的 `(ts−h, ts]` 收益写到起点桶 ts−h。现在实时引擎与 `panel.py` 语义一致：`forward_returns(ts)` = `(ts, ts+h]`。
- `registry.compute_forward_returns` 保留为回看收益函数，补了说明，不再被引擎调用。
- 数据：`data/factor_panel.db` 修正前写入的 2 行（2026-07-12T15:00，SOL/USDT:USDT，4h/1d）已删除；整库先备份为 `data/factor_panel.db.bak_20261022_pre_p0a`（sha256 `3704454e…`）。`factor_panel_phase10.db`、`factor_panel_phase13.db` 由 `panel.py` 写入、语义本来正确，只读、未改动。
- 治理记录：`docs/adr/0513-real-factor-panel-measurement-acceptance.md` 追加 Amendment 2026-10-22；`docs/governance/CHANGE-LEDGER.md` 追加 `CHG-2026-10-005`。
- 测试（先失败后通过）：`tests/test_factor_engine.py` 新增 3 条（起点桶键控、缺 bar 不近似、引擎写到 ts−h 且 ts 自身为空）；`tests/test_truncation_invariance.py::test_live_engine_forward_return_depends_on_the_future` 由 strict xfail 改为正向断言。

### 9.2 L2 重训 [已实施][已验证]

- 备份：`data/models_backup_20261022_pre_purge_fix/`（18 个文件 + `SHA256SUMS.txt`）。
- 命令与 2026-10-20/21 相同：`sf forecast-train BTC/USDT --all-horizons`、`sf forecast-train ETH/USDT --all-horizons`（lightgbm、extended 特征含资金费率/OI、isotonic 校准、300 根 1h K 线、`min_train_samples=60`、`step=6`）。数据窗口：bar 开盘时间 `1791525600000`–`1792602000000`（ms）。
- 新 artifact 的 metadata 记录 `purge_gap` = horizon（6/12/24），model_id 不变，artifact 指纹全部更新。

**同一份数据上的 A/B**（脚本只在临时目录训练，用 monkeypatch 复现旧的 purge=0，不改源码、不碰 `data/models`）：

| 模型 | 旧协议（purge=0）准确率 / Brier | 修正后 准确率 / Brier | OOS 点数（旧 → 新） |
|---|---|---|---|
| BTC h6 | 0.576 / 0.237 | 0.563 / 0.239 | 33 → 32 |
| BTC h12 | 0.656 / 0.202 | 0.600 / 0.237 | 32 → 30 |
| BTC h24 | 0.667 / 0.167 | 0.615 / 0.216 | 30 → 26 |
| ETH h6 | 0.727 / 0.178 | 0.625 / 0.221 | 33 → 32 |
| ETH h12 | 0.656 / 0.202 | 0.567 / 0.235 | 32 → 30 |
| ETH h24 | 0.833 / 0.106 | 0.615 / 0.210 | 30 → 26 |

六个组合里旧协议全部更乐观，持有期越长越明显，与"训练集里最后 h 行的标签覆盖测试期"一致。修正后的数字与 CLI 重训写入 metadata 的数字逐一相同。

**与被替换模型（训练于 2026-10-20/21、purge=0）的 metadata 对比**：BTC h6/h12/h24 准确率 0.758/0.656/0.867 → 0.563/0.600/0.615；ETH 0.697/0.688/0.867 → 0.625/0.567/0.615。这里数据窗口不同，差异不全是 purge 造成的；归因以上面的同数据 A/B 为准。

**统计说明**：OOS 只有 26–33 个点，二项标准误约 0.09；最高的 0.625（n=32）单侧 z≈1.41，p≈0.08。没有一个模型在 5% 水平上显著优于随机。

### 9.3 重训暴露的准入缺陷（G12）[已实施][已验证]

- 现象：重训后 `sf admin doctor --model-health` 显示 BTC h24、ETH h24 `allowed=False`，原因 "artifact fingerprint not present in manifest artifact_fingerprints"。
- 根因：`load_run_manifests` 按文件名倒序（文件名是内容哈希），`ml_direction._admission_check` 和 `registry_report` 取第一个 symbol/horizon 匹配项。重训保留 model_id，旧 manifest 仍在，于是选中哪个只取决于哈希字典序（h24 的旧 manifest `db39…`、`a0a8…` 恰好排在新的前面）。与 purge 修复无关，任何重训都可能触发。
- 修复：`manifest.select_manifest_for_artifact` 优先选 `artifact_fingerprints` 包含该 artifact 实际指纹的 manifest；找不到时退回第一个匹配项，由准入门照常报告不匹配。model_id、指纹归属、晋级阶段、生命周期、bootstrap 等检查都不变。
- 测试（先失败后通过）：`tests/test_ml_direction_admission.py` 新增 2 条（运行时路径复现 h24 故障；选取函数含退回行为）。
- 结果：doctor 显示 6 个模型全部 `allowed=True`、stage `research`，各自绑定本次新 manifest；`sf analyze BTC/USDT` 端到端通过，L2 `ml-direction=ok`（另 heuristic、structural、kronos-small 均 ok），用时约 78 秒。

### 9.4 第二轮验证

- 新增/修改测试均先失败后通过；`ruff check src tests` 通过。
- 准入相关回归：`tests/test_ml_direction_admission.py`、`test_model_governance_wiring.py`、`test_bootstrap_admission_integration.py`、`test_joint_resolve_path.py` 共 36 passed；`tests/test_hg12c_runtime_enablement.py`、`tests/characterization/test_docs_references.py` 15 passed。
- 全量测试（含第二轮全部改动，同参数 `-n 4`）：**8569 passed，1 failed，21 skipped**（14 分 5 秒，无 worker 崩溃）。唯一失败是 §5 中已记录的并行不稳定测试 `test_alpha_runtime_seam.py::test_analyze_default_equivalence_with_provider_none`，串行复跑 2 次均通过；`test_analyze_service.py` 那条本轮未复现。
