# 01 SigForge 现状基线（对标前的自我审视）

> 基线：`integrated` @ `75f8df07`（2026-11-03），工作区干净。本节只做只读核实：没有运行全量测试、治理检查（它每次都会往 evidence 目录写记录）或 `sf analyze`（会写追踪与记忆库）。
> 证据标记见 [README](README.md#证据标记)。前序审计：`docs/refactor/2026-10-22-reference-projects-evidence-review.md`、`docs/refactor/2026-10-24-system-audit-and-evolution-plan.md`、`docs/refactor/OPEN-ISSUES.md`。

## 1. 规模与结构【SigForge-FACT】

用只读脚本统计（非空、非注释行，脚本见附录 A.1）：

| 指标 | 数值 | 对照（10-24 审计） |
|---|---|---|
| `src/sigforge` 代码行 / 文件 | 163,972 行 / 1,099 个 | 约 19 万行（含空行注释，口径不同） |
| 最大的两个包 | `application` 48,731（29.7%）、`layer7_evolution` 29,337（17.9%） | 47% → 47.6%，结构未变 |
| 预测 + 因子层 | `layer2_forecast` 7,895 + `layer2_factor` 3,402 = 11,297（6.9%） | 12,472 |
| 执行层（冻结区） | `layer5_execution` 10,740 | — |
| 测试 | 1,143 个文件、8,276 个 `def test_`（静态计数，参数化另算）、151,176 行 | 10-25 全量 8,681 passed（本轮未重跑） |
| 文档 | 373 份 Markdown，45 份 ADR | 约 500 份（含已删除历史文档） |
| `data/` 下 SQLite 库（`data/**/*.db`，其中顶层 26 个） | **106 个** | 85 个（10-24 审计未写明统计口径，两者不能直接相减） |
| 前端 | 71 个 TS/TSX 文件，23,981 行 | 65 个文件约 2.3 万行 |
| 最大循环依赖分量 | 3 个包（冻结区引用构成的下限） | 26 个（10-26 已拆到 3，`OPEN-ISSUES` OI-13） |

结论：架构债（循环依赖）这一项已经实质改善；**代码重心仍在证据与授权机制**（`application` + `layer7_evolution` 接近一半），预测与因子层不到 7%；市场数据分散在上百个 SQLite 库中。

## 2. 量化产出：真实成熟度【SigForge-FACT】

| 项 | 状态 | 证据 |
|---|---|---|
| 认证候选（CERTIFIED） | **0** | 仓库与 `data/` 中唯一的 `certification_decision.json`（`docs/audits/2026-08-27-h-xsec-official-evidence/`）：`certified_candidate = False`，原因 "replication PASS but robustness FAIL … NOT CERTIFIED" |
| 模型晋级 | 13 个模型处于 research；只有 HAR 波动率模型 `model_182d97fc78b49df8` 到 backtest | `data/promotion/promotion_registry.db`（只读查询，14 条记录） |
| 唯一被证明有预测能力的模型 | HAR-RV 波动率：20 个币全部在 QLIKE / MSE-on-log 上显著优于基线（DM 检验） | `docs/refactor/OI-11-L2-SKILL-PLAN.md`；paper 阶段需 2026-11-24 起 ≥30 天前瞻证据 |
| 方向模型 | LightGBM ml-direction 6/6 组无能力，已退出默认集成；方向概率无合格模型时弃权 | `OI-11`、`data/research/l2_eval_20261024/` |
| 已关闭的研究线 | 1H 规则、H-XSEC、基差/carry、OI-only、RG-05（0/18）、H03（INSUFFICIENT）、价格因子截面排序器（扣 34 bps 后显著为负） | 10-24 审计 R1；`OI-11` 3b |
| 在途的预注册假设 | H-XREV-4H（≥360 期，约 12 月下旬）；H-NEWINFO 族 4 个单元（H-OFLOW-1H 720 期 ≈ 30 天，其余 360 期 ≈ 60 天）；H-HLPOS-24H（≈ 60 天）；LLM 组件 A/B（截止 2026-11-13） | `docs/research/2026-10-2*-preregistration.md`、`OPEN-ISSUES` OI-27 |
| 实测执行成本 | 155 小时、20 个币、名义 1,000 USDT 第一档：往返中位数 10.0–16.2 bps，保留 17 bps 研究假设 | `OPEN-ISSUES` OI-06，`data/research/execution_cost_20261103.json` |

**真实水平**：SigForge 能可靠地**否定**策略，但还没有**产出**过可交易的 alpha。研究吞吐受两件事约束：每个假设要等 30–60 天的前瞻窗口；以及前瞻窗口依赖的实时数据覆盖率（见 §4）。

## 3. 已经具备、且经核实值得保留的能力

| 能力 | 为什么值得保留 | 核实方式 |
|---|---|---|
| 研究治理：预注册、单次前瞻评估、探索记账、Holm、块 bootstrap、DSR、PBO、证伪带 | 本次调研的开源系统里**没有一个**具备同等的多重检验与时间纪律（见 [03](03-hands-on-experiments.md)：Freqtrade hyperopt、Qlib、RD-Agent 都在同一数据上反复选择而不校正） | 【源码】`QUANT-METHODOLOGY-CATALOG.md` §2；PBO 见 `layer7_evolution/research/pbo.py` |
| Fail-closed：缺数据 → INSUFFICIENT / NOT_RUN；零方差不产生 IC | Qlib 在常数预测上照样输出 IC = 7.7e-19 和整套回测报告（[03 §2](03-hands-on-experiments.md#2-qlib)）；SigForge `layer2_factor/ic.py` 的 `pearson` 在任一侧方差为 0 时返回 None | 【源码】`ic.py:27-37`；其他评估入口未逐一核实 |
| 三个真相平面隔离、研究不授权下单、冻结区 + HITL | 外部系统都没有"研究结论不能直接授权"的结构性约束（LEAN/Nautilus/Freqtrade 的回测与实盘共用同一策略对象，这在工程上是优点，但没有中间的证据门） | 【源码】`41-research-to-production-boundary.md` |
| 字节级 DatasetIdentity、内容寻址 ResearchRun、write-once | 比 MLflow 的数据摘要（只取前 1 万行）和 Qlib Recorder 更强（10-22 已核实） | 【源码，10-22 轮】 |
| 基于真实报价的模拟成交 | `quote_paper_account` 用决策之后真实到达的逐秒报价撮合，只吃第一档、超量如实标为未成交、报价缺口 > 5 秒拒单。比 Nautilus 的 bar 模式、vnpy CTA、Freqtrade、Hummingbot V2 回测的"按信号 bar 收盘价成交"更保守 | 【源码】`application/quote_fill_model.py`；【实跑】对照见 03 §1 |
| 加密专属的自积累数据 | OI、主动买卖比、多空比、资金费率、全市场爆仓、逐秒报价与成交、Hyperliquid 仓位、Data Vision、Deribit DVOL、Bybit 爆仓。外部平台都不提供这样一份随时间增长的私有数据，它是 SigForge 唯一可能形成差异化 alpha 的原料 | 【SigForge-FACT】`OPEN-ISSUES` OI-36、FX-22 |

## 4. 不足与实现质量问题（本轮新确认或复核）

| 编号 | 问题 | 证据 | 影响 |
|---|---|---|---|
| B1 | **数据覆盖率与前瞻评估冲突**：采集跑在会进入 Modern Standby 的笔记本上，10-27～10-31 日覆盖率 25%–68%；10-28～11-03 计划任务动作损坏 6 天无告警（OI-41） | `OPEN-ISSUES` OI-07、OI-41 | H-OFLOW-1H 要求每小时 ≥80% 秒覆盖；覆盖不足的时点不计入，评估会推迟或样本变少。这是当前最直接卡住研究产出的工程问题 |
| B2 | **历史研究的 universe 有幸存者偏差**：universe v2 是 2026-10-25 生成的静态白名单（20 个当前仍活跃的币），而 v2 面板回填了 4h 1 年、1h 6 个月、1d 4 年 | 【SigForge-FACT】`data/universe/binance_spot_v2.json` `generated_at`；FX-22 | 前瞻评估不受影响（名单先于窗口固定）；历史扫描（如 10-26 的 4 年 1d 排序器扫描）会受影响。Hyperliquid 仓位模块已专门规避这一点（`layer1_data/hyperliquid_positioning.py` 文档串），价格面板没有 |
| B3 | 存储碎片化：106 个 SQLite 库 | §1 | 【推断】按文件名看，数据源大多各自建库，跨源对齐、备份、校验的成本随数据源数量增长 |
| B4 | 研究评估是"一假设一脚本"：`scripts/research/` 28 个脚本 4,835 行，`h_*_evaluate.py` 各自实现取数、对齐、打分 | 【SigForge-FACT】 | 已预注册的脚本被锁定、不应重写；但新的探索性扫描也在继续这样写，口径难以统一 |
| B5 | 逐秒报价只按交易所事件时间入库，没有本地接收时间 | 【源码】`layer1_data/stream_accumulation.py` `parse_stream_message` | 无法估计行情延迟；对 1h–4h 策略影响很小（03 §1：50 ms 延迟约 0.5 bps/笔），**不是优先问题** |
| B6 | 截断不变性测试没有预热（递归指标）敏感性用例 | 【源码】`tests/test_truncation_invariance.py` 无 warm/startup/ema | 研究特征目前没有 EMA/Wilder 类递归指标（只有前端展示路径有），**当前不是缺口**；将来引入递归特征时需要 |
| B7 | 组合构建只有建议（ADR-0304），没有基于风险的组合层 | 【源码】`layer4_decision/portfolio_advisor.py` | 外部成熟系统都把组合构建当核心模块；SigForge 的单笔方向决策形态让成本墙更难越过 |

## 5. 过度复杂或尚无价值证明的部分（复核 10-24 结论）

10-24 审计列出的"退出核心主线"清单（L3.5 情景仿真、L4 LLM 辩论、bandit、PPO、Kronos 默认推理、regime v2、legacy 注册表等）中，regime v2 已删除，Kronos 已移出默认模型，LLM 组件已移出默认 profile，并在做 A/B（OI-27）。**仍然存在的代价是维护面**：这些模块还在，依然参与测试、配置和文档。本轮外部对标给出的补充判断：

- 外部系统里，LLM 多 Agent 交易形态（TradingAgents、Hyper-Alpha-Arena）没有提供可检验的增益证据（10-22 已核实）；RD-Agent 的增益声明建立在反复使用测试集之上（见 [02](02-platform-profiles.md) §4）。因此在 OI-27 给出正向证据之前，不应再为这些模块投入。
- Freqtrade 集成（`freqtrade/user_data`、`application/freqtrade_*`）的启动命令已标为 DEPRECATED（`docs/freqtrade/setup.md`），是否还有调用方本轮未核实（UNKNOWN），可作为下一轮简化候选。
