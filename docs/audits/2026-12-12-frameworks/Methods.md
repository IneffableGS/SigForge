# 金融数学、验证方法与永续市场兼容性
> [历史归档 · 源审计 · 2026-12-12](README.md)　下文状态仅适用于原快照。
S 继承 [SigForge 快照](SigForge.md)，F/Q/R/V/N/L 证据键均指 [六份源码分册](Baseline.md)。公式按各自实现表述。下文的验收条件属于建议，未授予任何策略资格。

## 算法清单和解释风险

|键|计算与源码|解释边界、数值与代价|
|---|---|---|
|M1 风险收益|S11，r 为逐期净收益，Sharpe=mean(r)√A/s，s 使用 n−1 分母；财富连乘，MDD 取峰值至谷底损失正幅度；CAGR=(∏(1+r))^(A/n)−1。Sortino 分母为下偏差，默认全样本 n 分母。[src/sigforge/contracts/risk_metrics.py L9–86](../../../src/sigforge/contracts/risk_metrics.py#L9)|线性扫描。零方差返回 None，CAGR 拒绝非正权益。V9 常量序列可为无穷，Q12 sum 模式的加法回撤与 L11 滚动指标均不可混排。|
|M2 截面预测|S10、Q5。按可见日历同一天同一合约池，IC=corr(score,forward_return)，Rank IC 对秩取相关，ICIR=mean(IC)/std(IC)。[src/sigforge/layer7_evolution/research/model_experiment_job.py L168–222](../../../src/sigforge/layer7_evolution/research/model_experiment_job.py#L168) [src/sigforge/layer7_evolution/research/factor_mining.py L271–325](../../../src/sigforge/layer7_evolution/research/factor_mining.py#L271)|截面 N 个资产，秩计算约 O(N log N)。明确 ties、共同样本数、剔除、forward return 是否可实现、标签结束时刻。Rank IC 强不保证扣费收益为正。|
|M3 试次校正|S13。令 SR 为逐期 Sharpe，偏度 g、普通峰度 k，σ²=[1−gSR+(k−1)SR²/4]/(T−1)。期望最大 Sharpe 由两项标准正态分位加权，再加 benchmark，DSR=Φ((SR−期望最大值)/σ)。[src/sigforge/layer7_evolution/research/deflated_sharpe.py L87–124](../../../src/sigforge/layer7_evolution/research/deflated_sharpe.py#L87) [src/sigforge/layer7_evolution/research/deflated_sharpe.py L185–214](../../../src/sigforge/layer7_evolution/research/deflated_sharpe.py#L185)|该实现将估计量标准误平方传给极值公式。V9 默认用跨列方差。两者都需验证试次定义，相关搜索下用冻结家族、全量与预先规定有效次数并列做敏感性分析，禁止挑最有利口径。|
|M4 CSCV、CPCV 与 bootstrap|S12–14。CSCV 在 B 个连续块中取半数，选 IS 最大 Sharpe，按 OOS 严格小于它的列数加一得秩 r，w=r/(N+1)，PBO=Pr[log(w/(1−w))≤0]。移动块法的 p_positive 实际为重采样均值≤0 的占比。[src/sigforge/layer7_evolution/research/pbo.py L49–82](../../../src/sigforge/layer7_evolution/research/pbo.py#L49) [src/sigforge/layer7_evolution/research/funding_carry.py L96–125](../../../src/sigforge/layer7_evolution/research/funding_carry.py#L96)|CSCV 约 O(C(B,B/2)TN)，保存组合级 logit。并列时 IS 取首个，OOS 取最低并列秩；非整除尾段见 S14。T<2×块长时自助函数直接返 1，不能解读为精确概率。CPCV 的 C(N,k) 是切分个数，不等于完整独立轨迹数。|
|M5 配对与风险|S09、Q10–11。OLS 拟合 y=a+βx+ε，z=(ε−μ)/s。Δε 回归系数 b 对应离散持续性 1+b，条件成立时 θ=−ln(1+b)/Δt，半衰期 ln2/θ。结构风险 Σ=FBFᵀ+diag(u)。[src/sigforge/layer7_evolution/research/cointegration.py L537–570](../../../src/sigforge/layer7_evolution/research/cointegration.py#L537) [src/sigforge/layer7_evolution/research/cointegration.py L584–635](../../../src/sigforge/layer7_evolution/research/cointegration.py#L584)|半衰期与 bar 时长绑定。ADF 对单位根，KPSS 对平稳性，EG 取残差特有临界值；不能凭一次拒绝零假设确认稳定套利。密集 Σ 空间 O(N²)。跟踪误差优化若撤换手约束，须将该次解标为不同合同。|
|M6 概率与研究反馈|S10。Brier=mean((p−y)²)，LogLoss 对 p 夹至 [10⁻¹⁵,1−10⁻¹⁵]，ECE 分箱按样本占比加权预测均值和正例率的绝对差。[src/sigforge/layer7_evolution/research/ai_model_benchmark.py L321–395](../../../src/sigforge/layer7_evolution/research/ai_model_benchmark.py#L321) R5 以多个量纲组成奖励。|该实现会裁剪概率，外部输入须先披露区间违规。按 OOS 时间段、波动状态、类别基准及箱样本数评估，交易收益另测。R5 实测标准键回落与奖励方向错误，拒绝直接复用。|
|M7 事件、多空与强平|S11。Swing 先处理待执行 4H 信号，再以 1H 区间检查，更新后续 4H 追踪止损。窗口资金费先计，持仓多头分支按强平、有效止损、缺口等依序判断。[src/sigforge/layer7_evolution/research/swing_trend_breakout/simulator.py L669–715](../../../src/sigforge/layer7_evolution/research/swing_trend_breakout/simulator.py#L669) [src/sigforge/layer7_evolution/research/swing_trend_breakout/simulator.py L836–904](../../../src/sigforge/layer7_evolution/research/swing_trend_breakout/simulator.py#L836) [src/sigforge/layer7_evolution/research/swing_trend_breakout/simulator.py L1085–1138](../../../src/sigforge/layer7_evolution/research/swing_trend_breakout/simulator.py#L1085)|属于已有专用研究路径。强平优先和先计 Funding 都是一种柱内顺序假设。N06 可选高低顺序，V7 先 SL，不能从 OHLC 唯一识别真实成交顺序。|
|M8 永续结算|N09、L05–07、S07、S18–19。线性名义为 p·q·m，反向为 q·m/p，反向以抵押币记账。模拟资金费现金流为 −sign(q)·绝对名义×rate。账户实付成本为 −Σ已核实有符号入账。|同时锁定 multiplier、计价、抵押、mark/index/last、费币与换汇时点。N10 的 E≤ρM 为场景条件。L07 的维护等于初始、L06 的固定 8h 简化均不能代替场所逐档规则。|
|M9 成交归因|S18。VWAP=Σpᵢqᵢ/Σqᵢ，线性多头净现金对照=(成交卖价−成交买价)q−实付费用−资金成本。基准偏差另取方向×(成交价−可见基准价)×数量。|独立算例只说明量纲。基准买 100 卖 110，实际买 101 卖 109，1 单位、无其他成本，现金差额 8，执行短缺 2，按成交差额再扣 2 得 6。三者须保留公式 ID。不得修改历史 EconomicSample，先用已核账样本辨明经济含义。|

## 从探索到可检验结论

1. **注册。** 为每组比较预先声明假设、可交易池、时间窗、双腿对齐、费率版本、可执行标签、空仓规则、主统计量与停止条件。锁代码、数据与实际生效参数，覆盖未完成和失败尝试。F7 忽略参数、R12 读取最近 recorder 是两个必须拒绝的反例。
2. **训练。** 每折只用当时已发布且标签窗结束的样本拟合预处理与模型。先按可见时间做向前 OOS，再用净化 K 折或 CPCV 作稳定性诊断。多资产同时间截面不能拆到两边。按真实 label end 检查重叠，embargo 只处理指定边界。未来特征、修订、基线或成员扰动后，历史输出应逐点不变。Q2–4、Q7、S05、S12。
3. **探索记账。** 成交钟、期间、复利、成本、单位、策略族相容才建立矩阵。输出去重规则、交集长度、剔除原因、尾差和未选中的列。冻结每次 search 的家族和回测次数，DSR、CSCV、区块长度敏感性及 2× 成本并列。禁止回报选择后再缩减试次。
4. **留出。** holdout_test_job.run_spec 运行前复查清洁性，对日内样本量、净损益和 PF，周频样本量、两档均值和 p_2x 做判定，写用数与确认性 UI 日志，并返回空探索记录。PF 为 None 或 p_2x 为 None 在对应条件中可满足该子句。需先区分无亏损导致的未定义与输入缺失，再决定是否可比较；未证实正常周频已出现缺 p 值。该 UI verdict 无授权含义。[src/sigforge/layer7_evolution/research/holdout_test_job.py L424–491](../../../src/sigforge/layer7_evolution/research/holdout_test_job.py#L424) [src/sigforge/layer7_evolution/research/holdout_test_job.py L513–557](../../../src/sigforge/layer7_evolution/research/holdout_test_job.py#L513)
5. **资格与复核。** ADR-0517 记录历史问题，当前生产者已区分语义。OOS 归 claim 并核完整性，replication、robustness 还验证声明与来源指纹，multiplicity 检查治理状态和验证记录。CLAIMED、全部 PASS 与锁引用同时成立才产生 QUALIFIED，缺材料保留 NOT_RUN。只有在 S04 的独立条件满足后再评认证。[docs/adr/0517-qualification-consumption-semantic-boundary.md L1–25](../../../docs/adr/0517-qualification-consumption-semantic-boundary.md#L1) [src/sigforge/application/qualification_result_producer.py L90–171](../../../src/sigforge/application/qualification_result_producer.py#L90) [src/sigforge/application/qualification_result_producer.py L173–240](../../../src/sigforge/application/qualification_result_producer.py#L173)

## Crypto 兼容性结论

|证据|可迁移部分|当前最先失配的地方|允许输出|
|---|---|---|---|
|F1–7|行情合批、参数回执|缓存时效、股票日频、跨实验选优|带来源的展示或预览|
|Q2–12|特征图、滚动、记录、风险分解|日级 PIT、股票交易日与成本、long-only|因子与预测面板|
|R3–13|研究轨迹、失败分类、提案|反馈污染、奖励方向、训练环境与结果身份|待审假设和失败索引|
|V4–11|稠密计算、成交通用对照|标准入口的资金费、强平、排队语义不足|筛选与对照记录|
|N05–13|逐档、事件结算、撤单与重连重放|推断成交、零费回退、行情路径和估值选择|非权威差异事件|
|L02–11|可见时间、动态池、币本位和现金账|固定结算、即时成交、零滑点与维保简化|金融公式对照|
|S05–19|本地研究合同与证据、独立交易审批|覆盖不足、时钟异构、实付成本接线不足|严格按四种 Truth 分类，缺失不晋级|

任何已具备的模型只能支撑明确核验过的分支。横向收益等价性仅见 [B1](Benchmark.md)，账户级对账与真实交易质量尚为 NOT VERIFIED。
