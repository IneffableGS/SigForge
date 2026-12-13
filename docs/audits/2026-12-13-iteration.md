# 2026-12-13 SigForge 综合建设与阶段验收

**工程验收 PASS WITH CONDITIONS，远程部署 BLOCKED，研究经济性 NOT VERIFIED。** 分支 integrated，HEAD `1b76f2adca47ee98caa8424f1415bc29c29aec34`，另有未提交差异。以[版本及验证索引](2026-12-13-verification.json)标识实际工作树。仅本机、单用户、离线测试，未执行交易、接触生产凭据、启动实时采集或部署服务。

## 1. 实施顺序与证据

[六框架审计和首期演进](2026-12-12-frameworks/README.md) → [本期架构提案](../adr/0518-research-observation-and-recovery.md) → [技术设计增量](../../DESIGN.md) → [产品与滚动路线](../../PRODUCT.md)。旧审计的 13 份报告与首期 4 份报告保留当时结论。清单记录两个原始包、43 个成员与可移植副本指纹，581 条引文涉及 282 个文件。其中 577 条按 Git 对象核验，4 条按历史工作树核验。324 条仅行尾差异。原件仍在仓库外，未引入第三方源码、模型、数据或许可权利。

### A. 统计与金融语义

先核对原 18 份 WIP、上一阶段 22 个附加文件及 P0 逆向补丁。原测试中 62 项重新运行通过。历史的 434 项不计入本期。以下定位可直接从[原始缺陷 B3](2026-12-12-frameworks/Benchmark.md)、[上轮 P0](2026-12-12-frameworks/01-P0.md)追到新验收。

|证据|实际变化与边界|
|---|---|
|[比较入口](../../src/sigforge/application/research_authoring.py) · [系列合同](../../src/sigforge/application/research_comparison.py) · [完整性测试](../../tests/test_research_integrity_iteration.py)|复核 UTC 时间内交及原路径日收益，日净 PnL 除以前日末权益，未先截断再重置资金。拒绝结果与运行快照冲突、错误长度、变造的配对哈希。同一配置的引擎摘要和含 funding_modeled 的完整摘要归一去重。滚动组合重读作者请求，用同一 rolling_spec 重建实际参数。缺少新选择规则的旧滚动结果保持原样、不可比。|
|[DSR 诊断](../../src/sigforge/layer7_evolution/research/validation_diagnostics.py) · [分块](../../src/sigforge/layer7_evolution/research/pbo.py)|试次来源、纯诊断及授权标记都须成立。四类作业读取同族探索账本并计当前试次。筛选次数不代表独立试次。未证明账本覆盖全部人工搜索或并发试次。DSR 采用逐期标准误代理，不能当作跨试验收益分布的正式估计。|
|[选池与日历](../../src/sigforge/layer7_evolution/research/stat_arb_portfolio_job.py) · [组合](../../src/sigforge/layer7_evolution/research/stat_arb_portfolio.py) · [反例](../../tests/test_stat_arb_causal_clock.py)|修复按每币最早一段、未来存活天数排序及全时段可交易过滤。现在按同一初训期排名，显式标的不能静默丢失。选后缺日阻断，不能以替补取得结果。t 时只读到 t，t+1 用于估值，缺价不能提前平仓。双腿、静态和滚动都检查间距与 bar_hours 一致，周期数按 365×24/bar_hours。属于研究假设，尚无真实成交保证。|
|[训练隔离](../../src/sigforge/contracts/feature_label_time.py) · [切分](../../src/sigforge/layer2_forecast/training/purged_cv.py) · [测试](../../tests/test_cpcv_time_isolation.py)|不连续测试段用起点二分与前缀最大兑现时间检查。特征可见不晚于决策，标签须在决策后兑现。规则行后隔离至少 horizon−1。n_rows × C(N,k) 上限 4,000,000 只控制物化规模。空训练折仍需调用方拒绝。CPCV 仍为工具，未作为新生产或研究入口。|
|[Funding](../../src/sigforge/contracts/funding_semantics.py) · [双腿](../../src/sigforge/layer7_evolution/research/stat_arb_backtest.py)|逐合约排序索引后以二分取 [lo, hi)，保留原顺序求和；重复、非有限费率或非整数时点拒绝。相抵不再误作 ZERO_RATE。COMPLETE 仅说明涉及窗口都出现过观测。历史成本分支仍可在无数据时按零核算并留诊断，不能据此认定实付为零。|
|[经济生命周期](../../src/sigforge/application/economic_lifecycle.py) · [HG-13 测试](../../tests/test_hg13_economic_lifecycle.py)|同向平仓、跨合约、负值、重复编号、非有限额、任一 UTC 时间桶累计平仓超入仓均拒绝。零值腿为 INVALID。分批交错允许非负持仓。未闭合或部分闭合 EXCLUDE，费用资料缺失不能 COMPLETE。保留 VWAP 与既有净损益合同。以成交价计算的毛额可能已含实施差价，须先审计绑定来源再传入独立滑点成本。未接入新计费模型或重算真实样本。|

### B. 市场观察和离线运维

[市场观察](../../frontend/src/components/MarketObserver.tsx)与[文件回放](../../frontend/src/components/MarketTapeReplay.tsx)已接入交易台。数据合同、时效、文件格式见 DESIGN 末节。复用 [行情上下文](../../frontend/src/hooks/useMarketFeed.ts)、[桥接字段](../../src/sigforge/api/binance_market_contracts.py)和原研究及账户视图。无新 HTTP 路由、授权接口、生产采集或公共 Schema。页面不会从秒级聚合推演逐笔。未提供实时连续 L2、公共成交流、新闻、训练进度百分比或预测概率。账户面板仍受原身份与环境限制。

[离线运维验收及复验指令](../ops/offline-recovery.md)包含 WAL 提交边界、损坏拒绝、回读、异常退出、发布防覆盖与匿名路由检查。合成 5,615,616 字节库，Windows 20 次新进程恢复摘要一致，端到端 p50 531.864 ms，p95 646.121 ms。中间件匿名 GET 94 条中转发 78、拒绝 16。仅测分流，未执行实际处理器。隔离构建匹配到一处空白认证头赋值，不能证明所有资产脱密。[部署清单](../ops/deployment-security-checklist.md)的会话、逐路由审查、TLS、密钥轮换和操作审计尚未验收。Linux/systemd、故障切换、跨环境隔离及长稳 NOT RUN。本机只发现停用的 Docker WSL 实例，未启动。

## 2. 验收记录


|项目|状态与证据|
|---|---|
|数学独立对照|CURRENTLY_VERIFIED。固定种子 20261212，SciPy 与独立时间分块参考值核对 96 个 DSR、72 个矩阵、2,304 个 PBO logit。概率或 logit 最大绝对偏差分别约 2.78e−16 和 4.44e−16。额外尾行会改变结果。输入均为合成数据。|
|时序与研究|CURRENTLY_VERIFIED。三批缺陷复现分别出现 19、8、6 项失败，含修正中发现的交错部分成交误拒。最终扩展套件 670 passed，另有 4 subtests，3 deselected，29 warnings。涵盖研究审批、研究钟、成本、模拟账、PIT、三研究方向、经济边界、恢复和运维。另以种子 12122026 核对 295,559 对不规则记录与 25,392 个规则切分。|
|接口及治理测试|CURRENTLY_VERIFIED。characterization 与 governance 共 165 passed，2 warnings。原 HTTP golden、作者桥接 WIP 均未修改。未改变 CLI 或路由表，新增信息位于探索作业内部结果。警告包括 Starlette、OpenTelemetry 弃用和 sklearn 特征名称。|
|前端|CURRENTLY_VERIFIED。52 文件 / 376 passed，tsc --noEmit 和仓库外 Vite 生产模式构建通过。主 JS 1,478,868 B，gzip 约 445 kB，大包警告仍在。观察页懒加载 54,293 B。构建包含原 WIP，未部署。|
|浏览器隔离|所有请求由 Playwright 本地拦截，不启动后端。503 空态、逐条回放、播放、回退、倒序拒绝、图表定格、切换周期、过期标记和直方图通过。1440/390/320 px 页面无横向溢出，长表局部可滚。120 次 1h/5m 交替至图表、分布与关系值就绪的 p50 63.73 ms、p95 93.14 ms。仅计本机合成响应。|
|资源|最初 60 次定位器测试强制 GC 后节点 1,067→36,227，独立堆快照发现 DevTools console 持有已脱离元素。改用不返回 DOM 引用的程序化点击，60 次节点 1,018、监听器 231 不变。120 次附加断言版本每 20 次采样均为 1,018、244，JS 已用堆约 6.01→8.23 MB。未排除其他增长，不能视为 7×24 验收。|
|Funding 微基准|10,000 条合成结算含 1/2/4/8 小时间隔，200 个 24h 窗口，7 次中位数。逐窗扫描 128.05 ms，含建设索引 15.75 ms，逐条结果与费率和一致。tracemalloc 峰值 20,320→774,208 B。仅与朴素扫描对照，未测全引擎提速。|
|静态与范围|本轮 Python 文件 Ruff E9/F 仍报告基线已有的 `research_authoring.py:45` 未用导入 ib，未做无关清理。默认 diff --check 将保留 CRLF 的台账新增行及原命名 WIP 识别为尾空白，按 cr-at-eol 复核通过。|
|全量与实证|Python 全仓 NOT RUN。依[既有隔离清单](2026-12-06-batch0-test-baseline.md)，部分测试直指本机库或外部系统，尚无经过验证的全仓隔离副本。明确排除真实周锚点、固定指数和 PIT 指数 3 个本地用例。未验证真实收益、可交易性、预测优势、经济晋级或生产稳定性。历史报告的真实数据表现仅 HISTORICAL_ONLY。|

**统计口径**　令每期 Sharpe 为 s，逐期简单收益标准差取 ddof=1，偏度 g 与非超额峰度 k 取总体矩。代理方差为 (1−gs+(k−1)s²/4)/(T−1)。N=1 的基准为零，N>1 的标准化基准为 (1−γ)Φ⁻¹(1−1/N)+γΦ⁻¹(1−1/(eN))。诊断取 Φ(s/标准误−基准)，不把年化值再次代入。CSCV 枚举等数训练与验证块，独立参考按样本外升序平均秩 r 求 log(r/(M+1−r))，统计非正比例。不同频率、成本语义、配置身份或收益路径不能统一比较。样本交集只证明时间对齐，不证明无选择偏差。公式限制与文献见[方法审计](2026-12-12-frameworks/Methods.md)和[前次验证](2026-12-12-frameworks/01-P0.md)。

**复验**　[机器可读索引](2026-12-13-verification.json)含命令、明确排除项、输入与脚本指纹。使用仓库虚拟环境，`CI=1`、`PYTHONDONTWRITEBYTECODE=1`，TEMP/TMP 指向仓库外独立目录，串行运行。前端无真实凭据构建到新空目录，勿复用本地 .env。原始日志与可复跑脚本在仓库外本期交付包。回放测试事件只留在隔离测试中。

## 3. 门禁、审批及路线

`sigforge.governance check` 于 2026-12-13 UTC 返回 **PENDING**，退出 0。architecture_boundary、config_invariant、security_boundary、frozen_zone_integrity 等通过。冻结检查报告 149 findings，按[检查器](../../src/sigforge/governance/checks/frozen_zone_integrity.py)的忽略文件逻辑不能写成零发现。实际范围另按 Git 差异逐项核对。

[原 P5 状态](2026-08-28-p5-continuity/p5_continuity_state.json)只记录 08-28 至 08-30 三份有效日证据，08-31 至 09-03 四天缺失，09-04 目标已过。造成每日材料缺失的具体运行原因 NOT VERIFIED。心跳、重算或合成恢复均不能重建链。[检查器](../../src/sigforge/governance/checks/governance_state.py)因此保留链和后续就绪审计两条待定。[所有者决定](../governance/2026-10-26-oi02-annualized-gate-and-p5-decision.md)明确不开新链。维持 P5_FAIL_CLOSED，不请求例行重启。未来只有所有者改变决定并批准独立 day-0、每日正式证据和最终 verifier 后，才可另行评审。新链本身也不授权交易。

|阶段与优先级|依赖和实施边界|验收、风险与回退|
|---|---|---|
|A0 本轮，最高|修复统计身份、时间可见、经济分量和缺口拒绝。吸收 Qlib 数据时钟、VectorBT 列身份与 NautilusTrader 事件顺序|反例和独立数值对照通过。若误拒，隔离结果、复核输入，禁止修改历史数据适配新规则|
|A1 研究，最高|依赖 A0。先为同一 UTC 样本固定标的成员、可见时间、数据指纹、价格时钟、成交时点、结算币与费率表。按 LEAN 现实模型分离可成交与估值。核对信号后下一可执行价、佣金、价差、冲击、结算和终点敞口|先过截断不变、换仓、长短方向、费用正负与缺失反例，再做等价合同逐事件核账。不可等价标 NOT COMPARABLE。无真实结算资料保留探索态，禁用比较，旧锚点不动|
|A2 研究，次高|依赖 A1。Trend/Momentum 与 StatArb 同窗净收益对照可并行。Financial AI 同步做时序隔离、折外校准及基准模型比较。按 RD-Agent 的失败追踪思路在既有入口记录预注册族、失败和有效试次，按预算分批搜索|折外稳定、校准、换手与净成本同时披露，失败及试验族可重放后再提联合发现。回退到只读报告，AI 产物只能成为待审提案。冻结管线需另案|
|B1 运行，最高，可与 A1 并行|独立 Linux 非生产环境，先无凭据演练恢复与服务配额，再核对逐 GET、服务端会话、TLS、撤销及操作者日志。Demo、Testnet、Mainnet 分用户、目录、环境及密钥，禁止跨域回退|清单逐项通过，模拟锁冲突、磁盘不足、进程中断、源失联、重启后对账，验证 RPO/RTO 和拒绝重复。失败保持本机，隔离恢复库。真实迁移、密钥、权限和部署须所有者批准|
|C1 观察，可与 A1/B1 并行|借鉴 Fincept 可见订阅与请求代次。先离线验证快照与增量连续、断流重同步、背压和延迟。研究队列、预测、新闻及风险事件逐一绑定真实来源和时间|乱序及断档必须降级，不能合成连续簿。新实盘采集或公共 Schema 先交来源、限流、保留、权限、回滚方案待批。失败退回现有行情及文件回放|
|B2 长稳，后置|依赖 B1 与相应来源验收。沿用[容量假设](2026-12-12-frameworks/02-Linux-Architecture.md)，8 vCPU、32 GiB、1 TB 仅作压测起点。单研究并发，按事件采集、闭桶特征、策略时钟、独立回报和可见页绘制分开限速|实测至少 7 天各流字节、峰值 RSS、IO 等待、WAL、积压、缺口、补偿、告警与恢复。12.10 GB/日和三倍热空间约 381 GB 仍是模型。争用先停研究，若资源或密钥不能隔离再分机。该演练不计作 P5|

## 4. 变更与回滚

原 18 个 WIP 中 17 个字节不变，DESIGN.md 保留原始字节前缀，仅在末尾追加独立说明。上期 22 个文件中 16 个保持原样，5 个研究实现和 PRODUCT.md 继续演进，原始指纹与增量分开。未改 S1/S2/S4 身份与权限、Frozen Zone、Evidence Freeze、Phase 2–5 关闭合同、阈值、历史审计和锁文件。未暂存、提交或推送。研究结果仍须循 ResearchResult → ResearchEvidence → QualificationResult → Candidate → EvidencePackage → CertificationDecision → Production Strategy Authority → StrategyDecision → D7 → TradeIntent → C06/C07/C08、Policy/Risk/HITL → OMS → venue → Execution Truth → EconomicSample → Evaluation/Evolution。观察与统计没有写入该链的授权路径。

此次核对并按职责更新 AGENTS、CLAUDE、DESIGN、PRODUCT、ADR 索引、CHANGE-LEDGER、系统知识入口和运维手册。新增 ADR-0518 保持 Proposed，既有 Accepted ADR、部署安全清单、历史证据及冻结决定没有修改，因为相应权限和条件不变。此前概述中的研究能力以新节限定，旧报告和知识快照保留日期。旧任务结果可能缺选择规则或实际参数凭据，不做原地修订。

回退按外部 patches 目录的 research、isolation、observer、recovery 分包进行，归档 archive 与文档 knowledge 另列。先在相同工作树核对索引，再执行 `git apply --reverse --check <包.patch>`。通过只说明上下文匹配。确认无后续编辑并取得对应操作许可后只反向应用目标工程包，重跑同组测试和治理。若有冲突立即停该包，不得用整文件覆盖或全局重置。回退后追加台账、注明失效版本并保留历史报告。知识与归档补丁供核验和重建，禁止据此删除现有审计记录。
