# SigForge 核心策略收敛与 CS-MAPT-EVT 专项研发交付报告

## 环境核验与范围

本轮仅交付研究候选。路线和条件见[统一路线图](../ROADMAP.md)，输入、环境、源指纹、任务快照、命令与日志摘要见[首次核验记录](2026-12-18-cs-mapt-baseline.json)，实验见[待审草案](../../config/research/cs_mapt_experiments.json)。所有外部数据均留在原位。日志在同机仓库外 `D:\SigForge-cs-mapt-verify-20261218`，用同名 JSON 找命令、时间、退出和峰值工作集。未接触账户凭据、持仓明细、确认性样本或它的结果。

- 2026-12-18 UTC，实际宿主 D:\SigForge，非浅克隆，3,850 个跟踪文件。主分支 integrated、origin/integrated 和只读 `git ls-remote origin refs/heads/integrated` 均为 `654305eac280f20888d7b2a0fe85d2a86b8b673c`。40 个工作区修改、38 个未跟踪、0 暂存，另有两份既有临时检出。新建 `codex/cs-mapt-evt-research` 于 `D:\SigForge-cs-mapt-evt`，父版本同上。全量状态按原始字节 SHA-256 聚合，避免 Git 换行转换漏报。代码索引属于主树，未沿用至新检出。
- 核验根 AGENTS、CLAUDE、DESIGN 技术与增量章、PRODUCT 流程及限制、治理配置、命名表、准入决议和路线图。无其他仓内嵌套 AGENTS。主树 DESIGN、PRODUCT、CLAUDE、前端策略页、路由测试等与未跟踪 Node 服务器、因子库、历史归档适配器及 ADR 0519 同属已有工作。绝不摘取或在分支修改其对应文件。待所有者完成这些文件的整合后再同步相应权威文档，技术差异先见本次记录。
- 唯一内核 `D:\SigForge\.venv\Scripts\python.exe` 3.11.9 x64，`PYTHONPATH` 指向新树 src，实际 import 已核对。缺少 statsmodels，不补装。Windows ARM64 可见内存约 15.6 GiB，初查仅余约 486 MiB。重任务串行，数值库单线程。前端 lockfile 两树一致，仅复制现有本地已安装依赖到隔离树，排除缓存。无安装、服务重启、数据库迁移或计划任务变化。
- 六份 UTF-8 原文按 00→05 完整读过，合计 1,074 行。指令中的 `D:\SigForge-Research` 不存在，唯一实际包位于 `D:\sigforge_research\CS-MAPT-EVT`。固定六项大小、行数、SHA-256 和版本 v1.0 外部引用。01 是整理稿，无法据此证明五段原文逐字一致，八因子精确原公式、五分制出处和业绩均未知。没有发行方独立签名可验证。
- 依据 [研究批准决议 §2、§4](../governance/2026-11-11-research-authoring-decision.md)、[研究与观察边界](../adr/0518-research-observation-and-recovery.md) 和 AGENTS §8，新收益实验须由所有者逐规格批准后一次运行。已耗用的 RC-20261213-01、RC-20261214-01 不覆盖本包。候选草案不写正式登记表。因子不得擅自入库。确认性留出从 2026-12-01 UTC 起排除，专用 holdout 库、历史单次检验、锁文件和确认性记录均不重放。证据冻结至 2027-01-31，六处零差异保护、生产授权、旧研究时钟/账本及指数锚点保持。代码实现不自动变更任何资格。
- 隔离起点 `base-py` 为 107 通过、1 失败、2 项本地数据回放明确排除。失败为 `test_every_frontend_call_has_a_backend_route`，基线即有 20 个前端调用未映射至 Python golden。主树另有未完成的 Node 路由合同，禁止取来消除失败。`base-ts` 类型检查通过。`base-governance` 退出 0，总判定 PENDING，9 项通过，最大导入强连通分量 3。连续性链与就绪评审保持 FAIL_CLOSED。

## 需求和真实能力矩阵

优先级为现行治理与所有者明确授权、02 与 03 同时满足、04 依赖、05 持续执行、01 仅来源。每行给出定位符、起点状态、证据及取舍。路径从 src/sigforge 起，research 简记为 layer7_evolution/research。PARTIAL 表示有可用原语，但覆盖未齐。DEFECTIVE 仅相对于新合同。

| 规格及门禁 | 基线与调用证据 | 决策及验收 |
|---|---|---|
| 00 §1–6，05 §1–3，04 §1–4，G0 | PARTIAL。主树、运行计划及研究数据库可读，见首次核验记录 | 以独立树保护用户工作，默认研究投影与执行解耦 |
| 01 模型2，02 §2、10、11，03 §2 | PARTIAL。`indicators.series.OHLCVSeries → bar_integrity.strict_resample_ohlcv` 对齐完整桶，月度 `layer0_universe.research_universe.build_research_history → crypto_index.index_month` | 补按实际可用时刻选择版本、连续窗口、可交易状态与昨日流动性，禁止用样本最后时刻的成分 |
| 01 模型5 §1–3，02 §3，04 §5–6 | PARTIAL。16 项声明来自 `config/research/discovery/factor_library.json`，`weekly_discovery.load_factor_library` 和 `application.factor_catalog` 供研究目录。已有 `layer2_factor/{ic,research_panels,rank}.py`，秩、IC 可复用，允许缺项的排名不适合作最小模型 | 不改筛选库或审批，专项因子帧需带状态和版本。零方差、少于 10 资产的 IC、截面常量各自失效 |
| 01 模型5 §4–6，02 §3.1–4，03 §4、6.1 | ABSENT 于提交基线。未跟踪的 `server/factor/{factorLibrary,multiFactorFusionEngine,portfolioBacktestEngine}.ts` 有 30 个候选，窗口、缺项重归一及先填满再检查缓冲均不同 | 仅作既有工作清点。F1/2/5/7/8 日界用小时收益避免单个日收益方差退化，F3 每日用此前 60 日最少 40 日含截距 OLS，逐日留出残差。F4 留一最少 3 同组。F6 分开主动标记和代理。完整等权与固定权重须同特征 |
| 01 模型1，02 §5，04 §7 | DEFECTIVE。`bridge_research_authoring → gianluca_wave_service → gianluca_wave_expectancy/simulator`，旧 `structure.py` 可回退无阴线、动态分箱、在新腿启动时算动能。配置有旧风险与跨锁日期 | 保留旧版。新定义固定网格、完整波段、实际可见回踩、2R、跨日失效、镜像和未结算屏蔽。原评分仅重构对照 |
| 01 模型2、3，02 §9，03 §2.3 | DEFECTIVE。`research/shared_capital_portfolio.py` 开盘限量引用当根总量，区间合并费率乘开盘价，未校验最小名义。`intraday_backtest` 固定 8h，周度锚点缺失按零 | 复用原共享资金路径的隔离严格适配、历史精度解析和 `contracts/funding_semantics`。不得直接依赖旧账本通过 G2 |
| 01 模型4，02 §8，03 §5、6.3，04 §9 | ABSENT。未发现 Python GPD 方向风险引擎，`layer2_factor/portfolio_risk.py` 为其他期限 | 1h simple return，20 预热，3000/80/24，双向全样本分母，不裁剪形状。多期联合场景保留同期依赖 |
| 02 §6–7，03 §3、6.2，04 §8 | PARTIAL。`gianluca_wave_expectancy/regime.py` 有在线变点，`research/ai_model_benchmark.compute_probability_calibration` 有分箱，`contracts/feature_label_time` 和 `layer2_forecast/training/purged_cv` 有隔离 | 概率用可执行标签、到期且可见，先经验后线性对照。无折外增量不开门。基差非交割年化，名义持仓增长不作主动方向 |
| 03 §3–7，05 §4–7 | PARTIAL。`application/research_authoring.KINDS → research_runs.start → scripts/research/research_run.py` 有 7 类入口，无本专项。另有 `research_foundation_run` 的单标的入口 | 禁止第三套研究入口。复用原提案、规格哈希、单飞及试次语义。DSR/PBO 服从 `validation_diagnostics`，块抽样用 `bootstrap`，无比较数据一律不可评价 |
| 02 §9.2–9.3，04 §10，G7 | DESIGN_ONLY。现有共享资金组合不等于跨时钟子策略归因 | 先验证冲突、在途、成本和净额，再按相同风险比较。当前没有可合法启用的 Alpha，禁止融合 |
| 01 模型5 §7–10，04 §11 | PARTIAL。`frontend/src/App.tsx → StrategyResearchView → runs/IntradaySpecSection`，研究目录、K 线、行情观察、自然语言 DSL 均有基础。未跟踪 Vite 分流和服务端不能视为 HEAD 已接通 | 不增一级导航或 API。只投影真实状态，沿用合法直达路径。无实时证据不显示伪动态图 |
| 03 §8–9，04 §12–13，05 §8 与附录 | PARTIAL。具备 characterization、冻结检查、治理与源码指纹，已有前端基线缺口 | 逐包隔离验证、外置日志，最终再独立复核。新会话审计与开发自检分开 |

## 策略资产与运行

表中历史表示暂停新增主动研究，在专项范围外保留原有配置、研究选择、证据和复现入口。除明确列出的运行快照，未向交易所或服务查询账户，真实成交与当前仓位均为 NOT_VERIFIED。正式 `config/production/strategy_registry.json` 的 records 为空，不据此推断实验交易器状态。

| 资产 ID 或族 | 实现、配置、入口和依赖 | 研究动作及状态 |
|---|---|---|
| 大背离反转 `divergence_reversal/2.0` | `intraday_param_catalog.STRATEGY_VERSIONS → intraday_strategies.STRATEGY_METADATA/build_strategy → divergence_reversal_strategy.DivergenceReversalStrategy`。日内提案经 `bridge_research_authoring → research_authoring → research_run → intraday_backtest_job → intraday_backtest`。前端 `intradaySpecs` 默认、指标 CLI、目标发现均需保留 | 唯一保留原主动策略。35 份本地 APPROVED 规格均为此 ID，状态文件 34 DONE、1 FAILED。历史记录不能作为新增运行许可或收益证明。独立旧研究 `STUDY-DIVREV-1M` 不重跑 |
| `S1-COUNCIL-LOWVOL-1W`、`S2-TSMOM-VT-1W`、`S4-NEWPERP-FADE` | 签字范围 `sleeves`，`scripts/ops/experimental_trader.py → application/{low_vol_book,trend_book,event_sleeve,leg_exits,sleeves}`。周度调仓 demo/mainnet，事件 mainnet，监控独立。S2 主网有 demo 条件 | 仅保护性验证，签字截止 2027-01-31 23:59:59 UTC。主网 STOP_UNATTENDED、STOP_S4 文件存在，分别影响无人值守调仓、新事件开仓，不能推断所有交易已停。未改变任何标志和任务 |
| `S1-DYNEXIT`、`S1-EXITS`、`S1-EXITS-SHORT`、`S2-TSMOM-1W`、`S5-ML-GBM-1W`、`S3-FUNDCARRY-1W`、`S3B-OICROWD-1W` | `config/research/incubation` 和 `strategy_research.strategy_table`。留出名称仅由源码、测试及注册引用辨认。S2-U100/INDEX20、S5-RIDGE/GBM-D3 是试次 | 历史及受保护退出依赖。不得由列表资格推定运行 |
| `generic_strategy`、`configurable_ta_rule`、`ma_crossover_intraday` | 同日内参数库及构造器，版本均 2.0。通用规则、双窗口趋势等为模板 | 退出默认新增，历史、复用、引导及指标不删除 |
| `quantile_long_short`、`count_long_short`、`trend_sign` | `weekly_backtest` 及 `weekly_backtest_job`，周度研究题单，S2/S3/S5 锚点 | 历史，只做合规回归，不重建结果 |
| `gianluca_wave_expectancy/1`、`swing_trend_breakout/1` | 同名 YAML、研究包与研究脚本。波浪页面接独立服务 | 前者仅旧对照，后者历史。旧入口仍按原批准和时限限制 |
| `MOM-1/MR-1/VOLB-1/RGMOM-1/FUND-1`，`H01–H05`，`H-TAKER-4H/H-OICONF-4H/H-FUND-4H/H-HLPOS-24H/H-LOWVOL-1W/H-XREV-4H/H-OFLOW-1H` | `research/hypotheses`、`alpha/hypothesis_registry`、`amended_units`、`run_single_evaluations.LATER_WITHDRAWALS` | 假设及已撤回单元，与活跃策略隔离。低波动实盘身份独立。既有锁定单元和共享每周筛选任务不改 |
| `ob_alpha_v1`、`W2A-MR-{RANG,TREND,HVOL}[-L|-S]`、`funding-rank-k{k}-h{horizon}`、`ma-cross-5-20`、`SigForgeSignalStrategy` | `alpha/orderbook_alpha`、`research/{regime_mean_reversion,funding_rank_carry}`、`cli/experiment_operator`、冻结桥 | 信号、假设模板或冻结资产，历史。实验 0 保持关闭 |
| 配对、共享资金、序列、模型、因子、30 个 Node 候选 | `stat_arb_backtest`、`stat_arb_portfolio`、`shared_capital_portfolio`、`deep_sequence_job`、`research_records`。Node 各 ID 与文件哈希在首次核验记录，含 3 个 CAND_CS_MFMT_* | 共享能力保留，旧候选与新专项无身份继承。Node 仅 WIP 静态信息 |
| CS-MAPT-EVT、CS-MAPT-CS、CS-MAPT-INTRA | 新研究范围和对应纯函数。对照 CS-MFMT、修正波浪、TSMOM、CSMOM、等权、现金 | 唯一新方向，研究候选无生产 ID，不加入签字或认证清单 |

以上按注册、定义、模板与本机非留出规格区分。31 项任务的启用、瞬时状态和最近返回码见首次核验记录。未读取受限档案或把脚本定义、用户草稿、私有运行明细当成已运行资产。历史复现能力在受限路径仅以零差异保护，未经批准的历史回放为 NOT_RUN。

## 数据、样本与成本

仅从只读 SQLite URI `mode=ro&immutable=1` 查询时钟、计数、字段、来源指纹。对可变日志库不取未经确认的快照。窗口 [2025-10-27, 2026-11-01) UTC 取自已使用的衍生品探索边界与留出前保守截止。没有取用标签、收益、模型试验结果或资金费率数值。

| 位置 | 本次观察 | 可用范围及缺口 |
|---|---|---|
| `data/research/studies/minute_klines.db` | 20 个合约各 532,800 根，合计 10,656,000。时间主键无缺口、无错位，含 quote_volume、taker_buy_volume | 固定样本有幸存者偏差。不据此保证成交量质量、真实接收时刻或盘口。universe100 同名库为 0 字节 |
| `data/research/universe100/{perp_daily,perp_daily_ohlc,derivatives}.db` | 收盘 886 币 259,467 行，完整日线 365 币 131,791 行，日度衍生品 199 币 36,975 行。资金费 206 币 197,764 行 | 仅时间戳推算间隔，1h 9,754，2h 10，4h 137,629，8h 50,147，其他 18，误差容限 60 秒。缺结算 mark，间隔非官方结算日历 |
| `data/panels_v2/ohlcv_v2.db` | 现货 20 币，1h 177,600、4h 44,400、1d 7,400 | 现货不可直接替代合约。不假设币对、价格类型或接收时间已对齐 |
| `data_runs/research_archive/binance_usdm_v1` | 本机 manifest、PIT JSON 及分片长度存在，声明 74 活跃 + 22 退市。1d/4h/1h 分别 96/95/87 币，日线缺 158。mark、index 仅日频。未读取行情正文 | PARTIAL_PIT，非逐日完整历史状态。文件大小检查非逐个内容验签。现有前向精度快照始于 2026-12-14，不能回填 |
| 其他 | 真实逐笔、逐结算 mark、按期精度和交易状态、历史多标签分类、事件时点保证金及强平规则、当时可见 OI/Funding 预估和连续 L2 未齐 | 需要已有许可下分币分日清单、逐事件来源与指纹。先查归档再申请缺口。20 币一年分钟约 1,051 万行，按 9 个 8 字节字段下限约 0.76 GB，不含索引。逐笔/L2 应先抽样估算，未授权不采集 |

370 日允许设计时间窗，不能据行数认定有三个有效 OOS 窗。价格预热与有效资产数另核，370 日不足直接支持稀疏 99% 多日尾部。草案定义扩展训练、验证、隔离、评估共同日期。已使用数据不声称未见。成本、极端期限样本和校准标准不齐前禁止选择或跑收益。失败、重试和参数选择均计入预算。

## 检查点与恢复

初始基线如上。范围 UI、时点输入、截面因子、尾部风险分文件独立实施。主控负责执行与集成、实验、证据及逐项提交。未开始实证。恢复时检查两树 `git --no-optional-locks status -uall`、`git rev-parse HEAD`、`git log --oneline 654305ea..HEAD`，核验知识包、保护文件、实验预算及当前未提交文件。证据以实际代码及日志为准。优先完成研究范围和底座，禁止无批准真实收益研究，不对旧单次实验做重试。
