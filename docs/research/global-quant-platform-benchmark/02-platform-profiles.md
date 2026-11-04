# 02 全球量化系统逐项分析

> 每个系统回答：类型与许可 / 定位 / 核心架构 / 量化思想 / 真正优秀之处 / 局限（含本次实测发现）/ 与 SigForge 的关系。
> 证据标记见 [README](README.md#证据标记)；源码快照的 commit 见 [06 附录](06-evidence-appendix.md#b-参考仓库快照)。
> 10-22、10-24 两轮已逐项研究过的项目（vectorbt、QuantStats、MLflow、Optuna、skfolio、alphalens-reloaded、cryptofeed、TradingAgents、Dexter、Hyper-Alpha-Arena）不再重复，见 `docs/refactor/2026-10-22-reference-projects-evidence-review.md` §2 与 `docs/refactor/2026-10-24-system-audit-and-evolution-plan.md` §5。

## 0. 分类与真实能力边界

| 系统 | 类型 | 许可 / 价格（核实日期 2026-11-03） | 本次怎么研究的 |
|---|---|---|---|
| LEAN / QuantConnect | 开源引擎 + 商业云 | LEAN：Apache-2.0。QuantConnect：Free $0（1 回测 / 1 研究 / 0 实盘节点）、Researcher $84/月、Team $168/月、Trading Firm $480/月、Institution $1,272/月；定价页把 LEAN-CLI 本地开发列在 Researcher 及以上【文档】 | 源码（sparse checkout `9ecfed9`）+ 官方定价页；**未实跑**（需要 .NET SDK 或 Docker，见 README §范围） |
| NautilusTrader | 开源 | LGPL-3.0 | **实跑**（PyPI 1.231.0）+ 源码 `bff4449` |
| Microsoft Qlib | 开源 | MIT | **实跑**（PyPI 0.9.7）+ 源码 `5435523` |
| Microsoft RD-Agent | 开源（需 LLM API） | MIT | 源码 `484776c`；未实跑（需要 LLM key，本轮不使用用户的 key） |
| Freqtrade | 开源 | GPL-3.0 | **实跑**（PyPI 2026.10）+ 源码 `0a0ff54` |
| Hummingbot | 开源 | Apache-2.0 | 源码 `9af100d`；未实跑（官方路径是 Docker / Linux / macOS，本机 Docker Desktop 未运行，没有为此启动它） |
| VeighNa（vn.py） | 开源 | MIT | **实跑**（PyPI vnpy 4.5.0、vnpy_ctastrategy 1.4.1）+ 源码 `c6e231c` |
| 米筐 RQAlpha / RQSDK | 开源（限非商业）+ 商业 | RQAlpha：非商业按 Apache-2.0；**法人或组织使用、以及"引用或借鉴了本软件功能或源代码的产品"均需米筐授权**【源码 LICENSE】。RQSDK（RQData、RQAlpha Plus、RQFactor、RQOptimizer、RQPAttr）需 license【文档】 | 源码 `0bf0494`；未实跑（官方数据包每月一个约 1.05 GB 的 bz2，`Content-Length: 1,051,112,124`，超出本机磁盘余量） |
| BigQuant | 商业平台（免费注册） | 官网未标价，企业版与实盘"申请使用"【文档】 | 官网；未注册 |
| WorldQuant BRAIN | 免费平台 + 顾问计划 | 免费注册；顾问按想法质量获得报酬，限部分国家【文档】 | 官网 + 社区资料【二手】；未注册 |
| Numerai（含 Numerai Crypto） | 众包预测赛 | 免费参赛，可选质押 NMR【文档】；numerai-tools MIT | 官方文档 + `numerai-tools` 源码 `195e246` |
| hftbacktest | 开源 | MIT | 源码与文档 `5f3ec40` |
| Jesse | 开源 | MIT | 源码 `aded4b9` |

**能力边界的共同事实**：没有任何一个平台替用户产出 alpha。开源框架提供的是引擎和工具；商业平台卖的是数据、算力、社区和人才通道（QuantConnect 的云节点与数据、米筐的 RQData、WorldQuant 的顾问计划、Numerai 的众包信号）。

---

## 1. LEAN / QuantConnect

- **定位**：多资产（股票、期货、期权、外汇、加密）事件驱动回测与实盘引擎，QuantConnect 在其上提供云端数据、研究笔记本和托管实盘节点。
- **核心架构**【源码，10-22 轮 + 本轮】：算法框架五段 `Universe Selection → Alpha（产出 Insight）→ Portfolio Construction → Risk Management → Execution`。本轮补读：组合构建有 EqualWeighting、InsightWeighting、ConfidenceWeighted、MeanVarianceOptimization、BlackLitterman、RiskParity、MaximumSharpeRatio / MinimumVariance 优化器等 10 余种；风控模型有单券最大回撤、组合最大回撤、行业敞口、追踪止损；执行模型有 VWAP、Spread、StandardDeviation；成交与滑点有 `ImmediateFillModel`、`VolumeShareSlippageModel`、`MarketImpactSlippageModel`。
- **量化思想**：把"预测"（Insight：方向、幅度、置信度、有效期）与"如何持仓"彻底分开，可分别评价和替换。
- **真正优秀之处**：
  1. 分层契约清晰、模型可插拔，回测与实盘共用同一算法对象。
  2. 现实细节建模完整：市场时段、保证金、结算、费用、滑点、冲击。
  3. 成本模型带出处与适用条件。`MarketImpactSlippageModel` 注释写明基于 Almgren et al. (2005)，并提醒"默认参数大约 20 年前标定，未考虑日内成交量分布与做市商环境，建议对照原文重新标定"【源码】。
- **局限**：C# 生态；Insight 的方向 / 幅度对加密短周期没有现成的验证纪律；组合优化器在小 universe 上容易不稳定；本地 CLI 按定价页属于付费档【文档】。
- **与 SigForge**：五段框架与 SigForge 的 universe → alpha → fusion/sizing → risk → OMS 同构（10-22 结论不变）。本轮新增两点：**组合构建是 LEAN 的一等模块，而 SigForge 只有建议（B7）**；冲击模型"写明出处与失效条件"的做法值得照搬到 `canonical_cost`。

## 2. NautilusTrader

- **定位**：Rust 内核 + Python API 的高性能事件驱动平台，主打回测与实盘一致（parity）。
- **核心架构**【源码 + 文档】：确定性事件引擎、纳秒时间戳、L1/L2/L3 订单簿、完整订单类型与生命周期、执行对账（reconciliation）、Parquet 数据目录、大量交易所适配器。本轮看到它的回测撮合已经有十余种成交模型（`SizeAware`、`ThreeTier`、`VolumeSensitive`、`CompetitionAware`、`LimitOrderPartialFill` 等），`add_venue` 新增了 `liquidity_consumption`、`queue_position` 参数，以及独立的延迟模型（下单 / 改单 / 撤单分别计）。
- **真正优秀之处**：执行真实性与 backtest/live parity。本机 x64 仿真下实测吞吐：完整 EMA 策略约 4.8k bar/秒，trade tick 约 10.7 万条/秒【实跑】。
- **局限（本次实测发现）**【实跑 + 源码】：
  1. 1.231.0 声明支持 `pandas<4`，但 `BarDataWrangler` 在 pandas 3.1 的 copy-on-write 下拿到只读数组直接报错，需降到 pandas 2.3.3。
  2. `SizeAwareFillModel` 等"高级"成交模型的流动性是写死的合成值（例如 10 张以内按最优价、超出部分差一个 tick），只能用来示意；真实度取决于喂入的 L2/L3 数据。
  3. 汇总指标 `PnL (total)` 在多币种现金账户 + 期末未成交平仓单时，会把持有的 BTC 当成 USDT 亏损，−4,401.55 USDT 中只有 −512.75 是已实现盈亏（03 §1）。
  4. 默认的"1 tick 滑点"对 BTC 没有意义（tick = 0.01 USD）。
- **与 SigForge**：对 1h–4h 的研究与模拟而言，实测显示决定结果的是手续费（10 bps）和价差，而不是延迟与撮合细节（50 ms 延迟约 0.5 bps/笔）。**不建议引入**；如果将来做分钟级以下的执行研究，它的模型参数化方式可以作为参照。

## 3. Microsoft Qlib

- **定位**：AI 导向的量化研究平台（以 A 股横截面为主）。
- **核心架构**【源码】：二进制列式数据格式 + 表达式引擎（`Ref($close,-2)/Ref($close,-1)-1` 一类）+ Alpha158/Alpha360 特征集 + 模型库（GBDT、多种深度时序模型）+ `DatasetH` / Handler / Processor + Recorder（基于 MLflow）+ `SignalRecord` / `SigAnaRecord` / `PortAnaRecord` + 回测交易所（费用、涨跌停、最小交易单位）+ 嵌套决策执行、RL 订单执行、滚动训练与在线服务；另有 PIT（point-in-time）财务数据库和成分股区间文件（`instruments/*.txt` 每行给出入选起止日期）。
- **量化思想**：研究即配置。一个 YAML 描述"数据 → 特征 → 标签 → 模型 → 信号分析 → 组合回测"，实验可复现、可批量对比。
- **真正优秀之处**：研究生产率。本次把 SigForge 的 20 币日线导入后，官方 Alpha158 + LightGBM 流程 34–38 秒就跑完（特征 14–17 秒）【实跑】。成分股区间文件从结构上处理了幸存者偏差（SigForge 价格面板缺这一点，B2）。
- **局限（本次实测发现）**【实跑 + 源码】：
  1. **没有退化信号守卫**：官方参数（`lambda_l1=205.7`、`lambda_l2=581.0`、`num_leaves=210`，为 CSI300 规模调参）在约 1.8 万行的加密数据上，13,380 个预测值完全相同，Qlib 照样输出 IC = 7.7e-19 和完整组合回测（IR −1.07），没有任何告警。
  2. 年化系数写死：`risk_analysis` 日频用 238（A 股交易日），docstring 却写 252，`PortAnaRecord` 没有覆盖入口；用于 7×24 市场时年化收益被低估为 238/365，IR 被低估为 0.81 倍。
  3. 默认 `mode="sum"` 的最大回撤可以超过 100%（实测 −127%），不能当作资金回撤解读。
  4. 依赖漂移：pyqlib 0.9.7 没有锁定 MLflow 版本，装上的 MLflow 3.17.2 默认拒绝 Qlib 使用的文件存储后端，开箱即崩溃，需设 `MLFLOW_ALLOW_FILE_STORE=true`。
- **与 SigForge**：在 SigForge 自己的 universe 上，Qlib 给出的结论与 SigForge 内部扫描一致：信号层有弱秩相关（RankIC 0.021，t≈2.1），扣成本后的纯多 Top-5 组合相对 BTC 每年 −30%（03 §2）。**借鉴**：成分股区间（PIT universe）、配置化实验描述；**不借鉴**：数据平面与 Recorder（与 DatasetIdentity 冲突，10-22 结论不变）。

## 4. Microsoft RD-Agent（RD-Agent(Q)）

- **定位**：LLM 驱动的自动化研发代理，量化场景建立在 Qlib 上：提出因子 / 模型假设 → 生成代码 → 运行回测 → 反馈 → 迭代。README 称 RD-Agent(Q) 已被 NeurIPS 2025 接收，"成本低于 10 美元、ARR 约为基准因子库的 2 倍、因子数量少 70% 以上"【文档，作者自述】。
- **核心架构**【源码】：`scenarios/qlib/proposal`（假设生成）、`developer/factor_runner.py`（与现有 SOTA 因子按相关系数去重，阈值 0.99）、`developer/feedback.py`（比较当前实验与 SOTA 的 `IC`、`1day.excess_return_with_cost.annualized_return`、`max_drawdown`，由 LLM 输出 "Replace Best Result"）。
- **真正优秀之处**：把"想法 → 可运行代码 → 实验结果 → 反思"闭环自动化，单位实验成本很低；能读论文和研报并抽取因子。
- **关键缺陷**【源码确认】：反馈用的指标来自**测试段**的回测（`conf.py` 中 `test_start=2017-01-01`、`test_end=2020-08-01`，模板里 `backtest.start_time = test_start`，`read_exp_res.py` 读取最新 recorder 的指标），而每一轮都据此选择是否替换 SOTA。**测试集被反复用于选择**，没有独立的保留集，也没有试验次数记账；0.99 的去重阈值也很宽松。因此"2× ARR"这类结论在统计上是选择后的样本内结果。
- **与 SigForge**：这是 SigForge 研究治理价值最直接的反例。**借鉴**"LLM 当研究劳动力"的形态，但要把选择限制在发现窗口内、每次尝试都写入 `exploration_accounting`，最后只把少数幸存者送进预注册 + 前瞻评估（05 R6）。**不借鉴**它的选择循环。

## 5. Freqtrade

- **定位**：加密货币策略框架（回测、超参搜索、dry-run、实盘、Telegram / FreqUI、FreqAI 自适应 ML）。
- **核心架构**【源码 + 实跑】：`IStrategy`（`populate_indicators / entry / exit`）→ 向量化信号 → 逐 K 线回测（信号整体 `shift(1)`）；ccxt 交易所层；`lookahead-analysis`、`recursive-analysis` 两个偏差检测工具；hyperopt（Optuna）。
- **真正优秀之处**：实用的偏差检测，而且**对任意策略都能直接调用**。本次用三个探针策略验证【实跑】：干净的 EMA 交叉判"无偏"；`shift(-1)` 明显前视被抓出 4 个泄漏列；用全样本均值 / 标准差做标准化的隐蔽泄漏也被抓到（`z` 列，入场信号 10/10 受影响），而它的回测只亏 7.1%，结果并不"好得离谱"，靠肉眼无法发现。递归检测能定量给出 EMA 在不同预热长度下的偏差（startup=60 时 ema_40 偏差 0.09%，ema_70/80 为 NaN）。运维成熟度高。
- **局限**：bar 级回测；hyperopt 报告的 "Best result" 是 N 次试验中的最大值，没有多重检验校正。本次 60 轮搜索的"最优参数"样本外从 −18.8% 改善到 −4.2%，改善几乎全部来自交易次数减半（445 → 240 笔）带来的手续费节省，四组结果全为负（03 §3）。GPL-3.0。
- **与 SigForge**：10-22 已把"截断不变性测试"思想落在 `tests/test_truncation_invariance.py`。本轮的增量结论是：**SigForge 的检测是按函数逐个写的测试，而 Freqtrade 的检测是可以套在任何新策略上的工具**。SigForge 应把它做成发现层里每个新因子都必须通过的检查，并配上"金丝雀"泄漏样例，验证检测器本身（05 R3）。

## 6. Hummingbot

- **定位**：CEX / DEX 做市与套利机器人框架，连接器覆盖面广。
- **核心架构**【源码】：V2 框架 `controllers`（directional_trading / market_making / generic）+ `executors`（position 三重障碍、DCA、grid、TWAP、XEMM、arbitrage、order、LP）+ `executor_orchestrator`；paper trade 在实时订单簿上逐档撮合（10-24 已读）；V2 回测引擎（`backtesting_engine_base.py`）。
- **真正优秀之处**：执行原语与连接器。`TripleBarrierConfig` 把止盈、止损、时限、追踪止损和对应订单类型做成可校验的配置（止损与时限必须是市价单）。
- **局限**【源码】：V2 回测是向量化的 bar 近似。`position_executor_simulator.py` 在触发入场的那根 bar 收盘价入场，止盈按收盘价收益判断，止损按 high/low 判断且包含入场 bar，相当于可以用入场之前出现的低点触发止损，bar 内顺序不一致；费用按 `2 × trade_cost × 名义` 计，不建模价差与延迟。
- **与 SigForge**：三重障碍仓位配置可作为将来 paper / 实盘仓位管理的参照（López de Prado 的三重障碍标签与之同源，SigForge 研究侧目前是 ABSENT）。做市不在 SigForge 范围内。

## 7. VeighNa（vn.py）

- **定位**：中国市场（期货 CTP、证券等）为主的开源交易平台，4.x 新增 `vnpy.alpha` 机器学习多因子模块。
- **核心架构**【源码 + 实跑】：事件引擎 + 网关 + 应用（CTA、价差、组合策略、数据记录）；`vnpy_ctastrategy` 的 `BacktestingEngine`；`vnpy.alpha` 用 polars 重写了 Qlib 式流程（`AlphaLab` 存 Parquet、Alpha158 / Alpha101 数据集、Lasso / LightGBM / MLP 模型、`EquityDemoStrategy` 的 topk / n_drop 组合回测）。
- **真正优秀之处**：国内交易接入与桌面交易工作台；`vnpy.alpha` 的特征计算快（同样 20 币日线、158 个特征 4.6–5.2 秒，Qlib 为 14–17 秒）【实跑】。
- **局限（本次发现）**：
  1. 绩效统计口径不一致【源码】：`vnpy_ctastrategy/backtesting.py` 中 Sharpe 用 `annual_days`（默认 240），下行风险写死 `sqrt(252)`；日无风险利率写成 `risk_free / sqrt(annual_days)`（应为除以 N，默认 `risk_free=0` 时不影响结果）；年化收益按"总收益 ÷ 天数 × 年化天数"线性外推，实测出现 −321% 这种无意义值【实跑】。
  2. 依赖与副作用【实跑】：`vnpy.alpha` 导入了 statsmodels，但 `alpha` 可选依赖没有声明；当前目录没有 `.vntrader` 时会在用户主目录创建一个（本次已发现并删除自己造成的这一份）；CTA 策略的 `load_bar` 默认去数据库取预热数据。
  3. Alpha158 标签是 `ts_delay(close,-3)/ts_delay(close,-1)-1`（T+1→T+3 两日收益、每日采样），样本重叠，朴素 t 值偏高。
- **与 SigForge**：没有需要引入的部件。它和 Qlib 一样说明：**同一套"Alpha158 + GBDT"模板已经是行业通用品**，本身不构成优势。

## 8. 米筐（RQAlpha / RQSDK）

- **定位**：A 股 / 期货的数据与投研工具链。开源 RQAlpha 是回测框架，商业 RQSDK 覆盖数据（RQData）、回测（RQAlpha Plus）、因子研究（RQFactor）、组合优化（RQOptimizer）、绩效归因（RQPAttr）【文档】。
- **核心架构**【源码】：mod 插件化（`sys_simulation`、`sys_risk`、`sys_transaction_cost`、`sys_analyser`、`sys_accounts`、`sys_scheduler`）。撮合方式有当根收盘、下一根开盘、VWAP、逐笔对手价、本方最优等；默认 `volume_limit=True`、`volume_percent=0.25`（单根 bar 成交不超过市场成交量的 25%）；涨跌停、停牌限制；滑点模型可插拔；风控验证器有现金、价格、可交易、自成交；年化天数可配置（`custom_trading_days_a_year`）。
- **真正优秀之处**：机构投研链条完整：数据 → 因子 → 优化器 → 归因，各自是独立产品。**归因（RQPAttr）是 SigForge 完全没有的环节**：没有归因，就无法区分收益来自 beta、某个因子，还是成本假设。
- **局限**：A 股中心；许可证限制非常严（见 §0），不能借鉴实现。
- **与 SigForge**：只吸收两个概念：成交量参与率上限（SigForge 报价模拟目前只吃第一档，已经更保守，无需改）、绩效归因作为组合层的配套（05 R8）。

## 9. BigQuant

- **定位**：国内 AI 量化平台，主打低代码 / 可视化。官网列出：PB 级金融数据、2000+ 基础因子与表达式引擎、自动机器学习与超参优化、组合优化器、滚动训练、归因分析、可视化模块与 Python 代码互通、模拟与实盘（申请使用）、免费培训与策略源码【文档：bigquant.com，2026-11-03】。
- **未核实**：早年常被提及的 StockRanker 等产品名在当前官网正文中没有出现；"AIStudio"只出现在导航链接路径里。未注册试用，具体能力边界 UNKNOWN。
- **与 SigForge**：面向 A 股和量化入门用户，对加密研究没有直接价值。它说明了一个产品方向：**把研究流程做成可组合模块**能显著降低使用门槛；对 SigForge 而言，前提是先有一个统一的实验运行器（05 R6）。

## 10. WorldQuant BRAIN

- **定位**：公开的 alpha 模拟平台和顾问计划。任何人可注册，用表达式写 alpha、在平台数据上模拟；顾问按想法质量获得报酬，限部分国家【文档】。
- **量化思想**（以下细节来自社区资料，未经官方核实）【二手】：每个 alpha 在统一设置下模拟（universe、delay、decay、neutralization、truncation），并按统一的验收标准检查（Sharpe、turnover、fitness = Sharpe × √(|Returns| / max(Turnover, 0.125))、回撤、与本人已提交 alpha 的自相关、与生产池的相关）。社区资料给出的阈值如 fitness ≥ 1.0、Sharpe ≥ 1.25、自相关 < 0.7 等，未经官方确认。
- **真正优秀之处**：**alpha 的工业化**。单个 alpha 很弱，但标准化的模拟设置 + 标准化的验收 + 与已有池的相关性检查，让成千上万个弱信号可以安全地合成。换手率和衰减是验收的一等指标，不是事后才看的东西。
- **与 SigForge**：SigForge 的 Claim / Qualification 是"单个假设的科学检验"，BRAIN 是"批量 alpha 的工程验收"。两者互补：SigForge 缺的是**标准化验收卡**和**对已有信号池的增量判断**（05 R4、R7）。

## 11. Numerai（含 Numerai Crypto）

- **定位**：众包预测赛。参赛者提交预测，按**真实的后续收益**（live）打分，可选质押 NMR。Numerai Crypto 要求对其代币 universe 给出 0–1 之间的收益预测；Numerai 声明自己不交易加密货币，Crypto 元模型免费返还给用户，不被其他产品使用【文档：docs.numer.ai/numerai-crypto】。
- **核心方法**【源码 numerai-tools】：`correlation_contribution`（MMC）：先对预测和元模型做秩化、高斯化，再把预测对元模型正交化，最后与目标求协方差，等价于"元模型掺入 0.1% 新信号后相关性的变化"；`neutralize` 做特征中性化；`tie_kept_rank__gaussianize__pow_1_5` 等标准化变换。
- **真正优秀之处**：**评价只看前瞻**。历史数据只用于训练和验证，奖惩只按 live 结果，从激励上根除了回测过拟合；**增量贡献**比单独的 IC 更能回答"这个信号值不值得加"。
- **与 SigForge**：SigForge 的"预注册 + 单次前瞻评估"与 Numerai 的 live 打分是同一种纪律，这是 SigForge 设计正确的外部佐证。可借鉴 MMC 式增量贡献（05 R7）。可选项：把 SigForge 的信号提交 Numerai Crypto，获得独立的前瞻打分（对外提交，需所有者决定，05 R12）。

## 12. hftbacktest

- **定位**：高频与做市回测（Rust 内核 + Python）。
- **核心思想**【文档 + 源码】：把延迟拆成行情延迟（交易所时间戳 vs 本地时间戳）、下单延迟、回报延迟三段，可用实测延迟序列插值（`IntpOrderLatency`）；队列位置模型有 `RiskAdverseQueueModel` 和 `PowerProbQueueFunc` / `LogProbQueueFunc` 系列，用实盘结果校准；文档 `debugging_backtesting_and_live_discrepancies.rst` 给出回测与实盘对账流程：两条曲线叠画 → 校准延迟与队列模型 → 小仓位起步逐步放大。
- **与 SigForge**：对 1h–4h 策略不需要队列模型（B5）。值得吸收的是**对账方法**：一旦 demo / 小额实盘有成交，就系统地比较报价模拟与真实成交，而不是只看汇总（05 R10）。

## 13. Jesse

- **定位**：加密策略框架（回测、优化、实盘），MIT。
- **特点**【源码 + README】：Monte Carlo 两种（打乱交易顺序、基于移动块 bootstrap 合成 K 线）；单规则的平稳 bootstrap 显著性检验；Optuna 优化；**本地 MCP 服务器，让 Claude / Codex 等 AI 助手直接调用它的回测、显著性检验、Monte Carlo 工具**，而不是去猜框架行为。
- **局限**：显著性检验针对单条规则，没有多重检验；Optuna 搜索同样存在选择偏差。
- **与 SigForge**：块 bootstrap 与 Monte Carlo 风险证据 SigForge 已有。新的启发是 **MCP 形态**：让 AI 助手通过只读工具调用 SigForge 的规范评估器，自动写入探索记账，而不是每次手写一次性脚本（05 R11）。
