# 认证标准重设计提案：把"每期净收益 CI 下限 ≥ 22 bps"拆回四件事

> **类型：** Human Gate 提案（草案）
> **日期：** 2026-11-04 起草
> **状态：** **待所有者决定**，未实施任何改动
> **起草：** AI 助手，只负责分析和起草；决定由所有者作出
> **涉及受保护项：**
> - 22（`PRODUCTION_MIN_EDGE_BPS`）、50（最低样本量）；
> - 冻结区 `config/small_live/`（只涉及其中 `alpha.min_edge_bps: 22` 的**含义**，不改文件）。
> 变更需要本 Human Gate 加 `CHANGE-LEDGER.md` 记录。
> **前序决定：** 研究门槛已于 2026-11-04 改为与周期无关，仅适用于新预注册的单元（`2026-11-03-research-gate-frequency-invariance-proposal.md`）。该决定明确把认证和生产路径上的 22 bps 留待"另做决定"，本提案就是那个决定的草案。

## 1. 摘要

- **现状：** 认证、晋级阶梯候选验证级和策略引擎都用同一个判据："每期净收益的 95% CI 下限 ≥ 22 bps"。前序提案已证明这个判据有两个缺陷：成本扣了两次；严格程度随持有周期变化（4 小时期相当于年化下限约 482%）。本提案另外指出两个结构问题：
  - 认证之后，晋级阶梯没有"按实盘证据加资金或降级"的统计规则；
  - 成本证据的来源没有分层：假设成本、模拟实测成本、真实成交成本被同等对待。（初稿此处写的是"认证要求真实成交，真实成交又要先认证"，复核代码后更正，见 §2 经济样本一行。）
- **机构怎么做（第 3 节）：** "置信下限"这个概念在业界和学界普遍存在，但作用对象是 **Sharpe 比率或 t 统计量**，并且会按试验次数折扣；或者是银行风险模型回测里的异常次数区间。没有任何公开体系用"每期固定 bps 的净收益 CI 下限，并在其中再塞一份成本缓冲"作为认证标准。成本和收益的比较，在做市商和执行系统里是**逐笔**做的。
- **提案（第 5 节）：** 认证拆成四层，每层只管一件事：
  - A 统计真实性：试验次数折扣后的 Sharpe 置信度；
  - B 经济意义：年化 Sharpe 与容量；
  - C 成本真实性：实测成本与安全边际；
  - D 实盘分级：资金跟着实盘证据走，带降级和停止规则。
  另设 E 逐笔交易门槛，让 22 回到它推导时的原意：单笔预期**毛**收益 ≥ 成本 17 + 缓冲 5。
- **不降低风险控制：** 现有资金上限、人工批准、生产执行资格的 8 项条件全部保留；D 层只**新增**降级和停止规则。初稿 §7 第 4 项的放宽选项在复核后已不需要（§9）。

## 2. 现状（FACT）

| 位置 | 判据 |
|---|---|
| `application/research_certification.py` `evaluate_certification(min_net_ci_low_bps=PRODUCTION_MIN_EDGE_BPS)` | 净收益 CI 下限 ≥ 22（`ci_low_ge_22bps`）、n ≥ 50、净收益 > 0、资格审查背书、机械重算、经济绑定 |
| `application/promotion/contract.py` 晋级阶梯候选验证级（R4）的退出证据 | `ci_lower_ge_22bps`、`sample_count_ok`、`positive_net_economics`、`multiplicity_accounted`、`venue_verified_cost` 等 9 项 |
| `application/strategy_engine/engine.py:76` | `opportunity.ci_low_bps < min_net_edge_ci_low_bps` 时拒绝（`CERTIFICATION_FAILED`） |
| `layer7_evolution/alpha/gate.py:77` | 逐笔：`expected_edge_bps < min_edge_bps` 时拒绝；冻结区 `config/small_live/sigforge.yaml` 中 `alpha.min_edge_bps: 22` |
| 晋级阶梯后三级 | 模拟影子（R5）只列证据名 `paper_shadow_pass_evidence`；demo 连续运行（R6）列 9 项运行证据；小额实盘就绪（R7）。合同里**没有**定义判定统计量（推断：`contract.py` 只列名称），也没有小额实盘之后的加资金或降级规则 |
| 经济样本 | `contracts/economic_sample.py` 的来源分三类：真实成交、模拟成交、历史重建（后者必须带执行模型引用）。`application/economic_evaluation_boundary.py` 拒绝把模拟成交和历史重建当作**执行事实**（经济反馈用）。认证绑定（`evidence_binding`）只要求标准序列中的 COMPLETE 样本，它和 `contracts/canonical_sequence.py` 都**不检查样本来源**（2026-11-04 复核代码）。所以带执行模型引用的历史样本外重建样本可以用于认证。demo 盘成交属于哪一类：UNKNOWN |

## 3. 机构与学界怎么做（只列公开资料；内部标准不公开的明确说明）

| 来源 | 公开可知的做法 | 对 SigForge 的含义 |
|---|---|---|
| 摩根大通 | 设有独立的模型风险治理与审查部门（Model Risk Governance and Review）：开发者自测，再由该部门审查模型是否适合其预定用途；模型按复杂度、风险敞口和依赖程度分级（年报 10-K）。美联储 SR 11-7 要求模型投入使用后继续验证，包括把模型输出和实际结果对照（outcomes analysis）。**没有公开的 alpha 数值门槛** | 认证不是一次性的；投入使用后要持续对照"预期 vs 实际"，并设触发复审的条件 |
| Jane Street | **内部标准不公开**。能找到的都是面试准备类的二手材料：先估公允价值，再比较每笔的优势与成本、逆向选择；按最坏情况控制单笔亏损；区分期望值最大化与对数财富最大化（Kelly） | 优势与成本的比较在**逐笔**层面做，不确定性通过仓位大小来管理，而不是在研究层面设一个每期 bps 的下限 |
| 多基金经理平台（Millennium 等） | 媒体报道，非公司公布：组合回撤约 5% 时资金减半，约 7.5% 时止损出局 | 实盘资金跟着实盘结果走：亏损触发降级，事先写死 |
| 巴塞尔市场风险回测 | 用 99% VaR、250 个交易日的异常次数分区：0–4 绿、5–9 黄、≥ 10 红（本条凭记忆，以 BCBS 原文为准）；FRTB 另有损益归因测试，用 Spearman 与 KS 统计量分区 | 用置信区间判断"实际是否还符合模型"，分绿、黄、红三档处理，而不是只有通过和不通过 |
| Harvey, Liu & Zhu；Harvey & Liu | 新因子要求 t > 3.0；回测 Sharpe 按试验次数做非线性折扣（haircut） | 多重检验必须按**累计**试验次数校正 |
| Bailey & López de Prado | PSR：真实 Sharpe 超过基准的概率；DSR：把基准换成 N 次无效试验的期望最大 Sharpe；最短记录长度（MinTRL） | **这就是"置信下限"的标准形式**：PSR ≥ 95% 等价于 Sharpe 的单侧 95% 置信下限高于基准。它作用在 Sharpe 上，年化后与周期无关 |
| Quantopian（Wiecki 等，888 个策略） | 回测指标对样本外表现几乎没有预测力（R² < 0.025）；回测做得越多，偏差越大 | 认证通过 ≠ 实盘会赚钱，必须有实盘分级 |
| McLean & Pontiff（97 个预测变量） | 样本外收益低 26%，发表后低 58% | 实盘预期应在认证结果上打折，默认按 50% 规划 |
| Frazzini, Israel & Moskowitz | 用约 1.7 万亿美元的真实成交测得的成本，比学术估计低一个数量级；冲击主要取决于成交占日成交量的比例 | 成本必须**实测**，并且随规模变化；固定 17 bps 只适合作为没有实测时的保守假设 |

**直接回答"有没有 CI 下限这种概念"：** 有，但对象和单位不同。业界用的是 Sharpe 或 t 统计量的置信下限，并按试验次数折扣（PSR / DSR、t > 3），以及风险模型回测的置信区间分档。没有人把"每期 bps 的净收益 CI 下限"当作认证标准，因为它把成本、显著性和经济意义混成一个数，而且单位随持有周期变化。

## 4. 设计原则

1. 一个条件只管一件事：统计真实性、经济意义、成本真实性、实盘表现分开判定。
2. 与周期无关：统计量用 Sharpe（年化）或"每单位换手"。
3. 成本用实测，按标的、规模档、交易所区分；不确定性用压力倍数显式表达。
4. 认证不是终点：资金跟着实盘证据走，降级和停止规则事先写死。
5. 不降低任何现有风险控制：资金上限（小额实盘 100–200 USDT、单仓 100 USDT）、人工批准（`granted_by`、`approved_by`）、生产执行资格 8 项条件、冻结区全部不变。
6. fail-closed：任何一项为 UNKNOWN，结论都不会是 PASS。

## 5. 新标准

### A 统计真实性：收益是否真实存在

| 条件 | 定义 | 替代或保留 |
|---|---|---|
| A1 | 样本外净收益的 DSR ≥ 0.95。试验次数 N = 该假设族在试验登记中的**累计**试验数（包括发现阶段的所有网格），不只是本次预注册的单元数 | 替代 `ci_low_ge_22bps` 中的统计部分 |
| A2 | 资格审查四项（样本外 ≥ 3 个周期、稳健性、复现、多重检验）全部 PASS 并锁定 | 保留 |
| A3 | n ≥ 50 | 保留（受保护的 50） |

### B 经济意义：值不值得做

| 条件 | 定义 | 替代或保留 |
|---|---|---|
| B1 | 年化净 Sharpe（不重叠期，点估计）≥ 1.5 | 与研究门槛的经济意义条件一致（沿用已批准的 `ValidationPolicy.sharpe_annualized_min`） |
| B2 | 容量：在计划的名义金额下，用实测的规模—成本曲线重算，净收益均值仍 > 0 | 新增（研究报告中已有的规模实测：1,000 USDT 时 p90 ≤ 16.6 bps；100,000 USDT 时多数山寨币 19–56 bps） |

### C 成本真实性：成本是不是真的

| 条件 | 定义 | 替代或保留 |
|---|---|---|
| C1 成本来源 | 同一交易所、标的、规模档的实测成本：价差和滑点来自报价模拟账户（真实盘口），手续费按账户实际费率，资金费率按历史实际值。没有实测时用保守模型 17 bps，并标记为"假设成本"：只允许进入 D 层第 1 级，不允许加资金 | 替代 22 中隐含的 5 bps 余量 |
| C2 成本安全边际 | 盈亏平衡成本 ≥ 2 × 预期成本，等价于"成本加倍后净收益均值 > 0" | 与研究门槛的成本稳健条件同一口径 |

### D 实盘分级：资金跟着实盘证据走

沿用现有晋级阶梯，补上判定统计量，并在小额实盘之后增加加资金和降级规则：

| 级别 | 进入条件 | 退出 / 升级条件 | 降级与停止 |
|---|---|---|---|
| 候选验证（R4） | A、B、C 全部 PASS | — | — |
| 模拟影子（R5） | 认证 PASS | 前瞻运行 ≥ 预注册的期数；实际净收益**不低于**认证分布（按 50% 折扣后）的 5% 下界；实测成本落在成本模型的 90% 区间内 | 低于下界：退回研究 |
| demo 连续运行（R6） | 模拟影子 PASS | 现有 9 项运行证据（证据来源是连续性链） | 现有规则 |
| 小额实盘第 1 级 | 小额实盘就绪（R7）+ 所有现有人工批准 | 达到预注册的最短记录长度；实盘 Sharpe ≥ 认证 Sharpe 的 50%；实盘滑点在模型区间内 | 黄：累计净收益跌破预期分布的 5% 下界，或回撤达到分配资金的 5% → 资金减半；红：跌破 1% 下界，或回撤达到 7.5% → 停止，重新认证 |
| 第 2 级及以上 | 上一级 PASS + 新的人工批准 | 同上，每级资金至多 × 2 | 同上 |

5% / 7.5% 取自上表的媒体报道，只作为默认值；按分配资金计，不按账户总额计。资金上限仍以冻结区配置为准；任何一级的扩容都需要新的人工批准，**AI 不能代批**。

### E 逐笔交易门槛：22 回到它的原意

- 每笔下单前要求：模型预期**毛**收益 ≥ 该标的、该规模的预期成本 + 缓冲。
- 没有实测成本时，用 17 + 5 = 22，也就是 `PRODUCTION_MIN_EDGE_BPS` 推导时的原意。
- 这正是 `alpha/gate.py:77` 现在做的比较。实施时要核实 `expected_edge_bps` 是毛收益还是净收益：如果是净收益，同样存在成本扣两次的问题。
- 策略引擎 `engine.py:76` 用研究 CI 下限做逐笔拒绝，属于层级错位：认证层的统计量不应在每笔交易时重复判定。提案把这一处改为检查"该策略的认证记录有效"。

## 6. 与现状对照

| 项 | 现状 | 提案 |
|---|---|---|
| 统计显著 | 净收益 CI 下限 ≥ 22（每期） | DSR ≥ 0.95（按累计试验数折扣） |
| 经济意义 | 同上一个数 | 年化 Sharpe ≥ 1.5 + 容量 |
| 成本不确定 | 隐含在 22 的 5 bps 中，且重复扣除 | 实测成本 + 2 倍安全边际 |
| 实盘 | 认证后按阶梯晋级，阶梯没有统计判定规则 | 每级有升级、降级、停止规则 |
| `PRODUCTION_MIN_EDGE_BPS = 22` | 认证、阶梯、引擎、逐笔四处共用 | 常量和位置不变（`config_invariant` 照常读取），只用于逐笔门槛的无实测回退值 |
| 冻结区 | — | 零改动 |

**严格程度对比（推断，代数推导）：**
- 日频、周频单元：22 bps 每期分别相当于年化约 80%、11.4%。新标准要求 DSR ≥ 0.95 且 Sharpe ≥ 1.5，对低频单元**更严**。
- 1 小时、4 小时单元：新标准不再在结构上排除。
- 多重检验：按累计试验数校正，比现在**更严**。
- 实盘：新增降级和停止规则，比现在**更严**。

**历史对照：** 实施时用已记录的结果逐一核对（只读，不重跑任何单元，包括 H03）。前序提案已核对研究层面：新的研究门槛没有把任何历史 FAIL 改判为 PASS；唯一一次走到认证的 H-XSEC-4H k24-h24，在多重检验校正下 FAIL。

## 7. 待所有者决定

1. 是否批准 A–E 的结构作为认证标准。
2. 默认数值是否接受：DSR ≥ 0.95、Sharpe ≥ 1.5、成本 2 倍边际、实盘折扣 50%、降级 5% / 停止 7.5%。
3. 适用范围：认证只发生在研究门槛 PASS 之后，目前还没有任何单元经过认证。建议新标准适用于批准之后的**所有**认证判定，包括已冻结单元通过其研究门槛之后的认证。前提是先核实各单元的预注册没有锁定认证规则；如有锁定，该单元按锁定规则执行。
4. **唯一的放宽项（可选；复核后起草人已撤回，见 §9）：**
   - 初稿的判断：认证要求真实成交的经济样本，而真实成交要么来自认证之后的实盘，要么来自真实资金的测量活动（所有者已不采用）。在不做测量活动的前提下，现行规则下可能**没有任何策略能够通过认证**。这个推断后来被代码复核否定。
   - 选项 a：保持现状，认证前必须有真实成交。
   - 选项 b：认证前接受报价模拟账户实测的成本，并标记为"模拟成本"；真实成交的经济绑定改为小额实盘第 1 级升到第 2 级的条件。第 1 级的资金上限和全部人工批准不变。
   - 选项 b 是对认证前提的放宽，需要单独的 Human Gate 记录。
5. 实施顺序：建议 12 月中旬前完成 A、B、C、E（最早一批 4 小时单元约在 12-25 到期）；D 层等第一个候选出现时再实施。每一步先写测试，单独提交，全量测试通过后再进行下一步。

## 9. 起草人建议（2026-11-04，所有者要求逐项评估后补充）

复核后，对初稿有两处实质更正（A1、D 层止损），并撤回一处推断（§7 第 4 项）。

| §7 项 | 建议 | 理由 |
|---|---|---|
| 1 结构 | **批准 A–E**，同时做两处更正：<br>（1）**A1 的试验次数 N 改为"整个项目累计的确认性检验次数"**，即所有已做过单次评估的预注册单元，PASS 和 FAIL 都算；不再把发现阶段的网格数算进来。<br>（2）**D 层的降级与停止线按策略自身的波动校准**，不用固定的 5% / 7.5% | （1）确认性检验用的是冻结之后的新数据，发现阶段"从很多格子里挑最好的"这种选择偏差不会抬高新数据上的结果。发现阶段的多重性，已经由预注册时必须写明累计试验次数和 DSR 来管。新数据上真正累积的风险，是项目这些年做了多少次确认性检验。把发现阶段的网格算进 N，会把一个真实的效应也压到通不过。<br>（2）多基金经理平台的 5% / 7.5% 适用于事先把波动控制得很低的组合。对年化波动 30% 的加密组合，5% 的回撤几周内就会正常出现，真策略会被频繁误停。校准方法：用认证分布（按 50% 折扣）模拟，使真策略一年内被误判为红线的概率 ≤ 5%、被误判为黄线的概率 ≤ 20%；同时保留绝对上限，即冻结区的资金上限和日亏损限额，取两者中更严的 |
| 2 默认数值 | DSR ≥ 0.95、年化 Sharpe ≥ 1.5、成本 2 倍边际、实盘折扣 50%：**接受**。5% / 7.5%：按上一行改为校准值 | Sharpe 1.5 与已批准的研究门槛一致；50% 折扣与 McLean & Pontiff（−26% 到 −58%）的结论同向；2 倍成本与研究门槛同一口径 |
| 3 适用范围 | **适用于批准之后的所有认证判定**，包括已冻结单元通过其研究门槛之后的认证 | FACT：H-XREV、H-NEWINFO、H-HLPOS 三份预注册都写明 "PASS ≠ Candidate; qualification, certification … are separate later gates"，没有锁定认证规则 |
| 4 放宽项 | **撤回，不需要**，维持现状（选项 a） | 初稿的推断错了：认证绑定不检查样本来源，带执行模型引用的历史重建样本可以用于认证（§2）。真实成本由 C1 分层处理：没有实测时标记为"假设成本"，只许进入第 1 级 |
| 5 实施顺序 | 12 月 20 日前完成 A、B、C、E；D 层等第一个候选出现时实施 | 最早一批 4 小时单元约在 12-25 到期。认证只在研究门槛 PASS 之后才会被用到，所以 D 层不急 |

**另一个结论（影响研究设计，不属于本提案的范围）：** 认证能不能通过，首先取决于评估期够不够长。
- 以 4 小时多空组合为例，每期净收益的标准差约 78 bps（由 10-26 排序器扫描的 bootstrap 区间反推，推断）。
- 360 期（60 天）的评估：
  - 按现行的"每期 CI 下限 ≥ 22 bps"，需要每期净收益约 30 bps，相当于年化 Sharpe 约 18；
  - 按与周期无关的研究门槛，也需要年化 Sharpe 约 4.8 才有一半的把握通过。
- 合理的做法是预注册分阶段评估（group sequential），按 alpha 消耗函数分配显著性：效应很强时可以提前通过，明显无效时可以提前终止。

## 8. 实施清单（批准后执行）

- 试验登记：按假设族累计试验次数，覆盖发现阶段的网格；DSR 的 N 从这里读取。
- 成本模型：按标的 × 规模档 × 时段的实测成本曲线，数据来自报价模拟账户与已有的盘口测量。
- `evaluate_certification` 新增分层判定，旧判定保留为历史记录的复算口径。
- 晋级阶梯合同：给模拟影子级和小额实盘级补上判定统计量与降级规则。
- 策略引擎与逐笔门槛：按 §5 E 调整，先核实 `expected_edge_bps` 的口径。
- 在 `docs/architecture/naming-conventions.md` §3 登记名称（建议"分层认证标准""实盘分级规则""逐笔优势门槛"）；在 `CHANGE-LEDGER.md` 记录。
- 不改冻结区、已冻结单元的源码与锁文件、历史证据。

## 资料来源

- 摩根大通 10-K（FY2024）：https://www.sec.gov/Archives/edgar/data/19617/000001961725000270/jpm-20241231.htm
- 美联储 SR 11-7：https://www.federalreserve.gov/supervisionreg/srletters/sr1107.htm
- Jane Street 面试材料（二手）：https://quantvault.org/blog-jane-street.html 、https://www.tradermaths.com/trading-firms-prep/jane-street
- Millennium 回撤规则（媒体报道）：https://www.efinancialcareers.com/news/john-curtice-millennium
- FRTB 损益归因测试：https://www.mathworks.com/help/risk/profit-and-loss-attribution-workflow.html
- Harvey & Liu, Backtesting：https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF ；Harvey, Liu & Zhu：https://papers.ssrn.com/abstract=2513152
- Bailey & López de Prado, Deflated Sharpe Ratio：https://papers.ssrn.com/abstract=2460551
- Wiecki 等, All that Glitters Is Not Gold：https://quantpedia.com/quantopians-academic-paper-about-in-vs-out-of-sample-performance-of-trading-alg/
- McLean & Pontiff：https://www.gwern.net/doc/economics/2016-mclean.pdf
- Frazzini, Israel & Moskowitz, Trading Costs：https://papers.ssrn.com/abstract=3229719

## 批准记录

- 决定：所有者 2026-11-04 原话"1、2、3均同意，可执行开发"，其中第 1 项为本提案按 §9 的建议批准：A、B、C、E 层实施；D 层（实盘分级）等第一个候选出现时再实施。
- approved_by：IneffableGS（仓库所有者）。
- 台账：CHG-2026-11-012。

## 执行记录（2026-11-04）

| 项 | 结果 |
|---|---|
| 确认性检验登记 | `docs/registries/confirmatory_tests.json`，16 条。计数规则：一个命名的、做过单次评估的预注册假设记一次，假设内部的参数 / 周期 / 币种网格是格子，只列出、不计数。按格子计约 369 次，会把真实效应也压到通不过，与 §9 的理由相悖。读取：`layer7_evolution/research/confirmatory_registry.py` |
| 分层经济判定 | `application/certification_standard.py` `evaluate_layered_economics`，判定键 `n_ge_50` / `dsr_ge_0_95` / `sharpe_annualized_gt_1_5` / `capacity_within_validated_notional` / `net_mean_gt_0_at_2x_cost` / `cost_source_single`。容量按第一级实盘（`config/small_live` 单笔上限 100 USDT，只读）是否在 17 bps 实测有效的 1000 USDT 内判定 |
| 认证 | `evaluate_evidence_package` 在绑定前提通过之后计算分层判定，规则版本 `cert-v2`；分层判定为 UNKNOWN 的条件在决定中记为 `NOT_RUN`。`evaluate_certification` 不带分层判定时保持 `cert-v1`（决定 ID 逐字节不变），只用于历史复算 |
| 经济资格（§2 漏列的一处） | `economic_truth_production.qualify_evidence` 原来同样用"成本后 CI 下限 ≥ 22"，成本也扣了两次；改为成本后 CI 下限不为负（`NET_CI_LOW_NON_NEGATIVE`）。提案 §2 的现状表漏掉了这一处，执行时补上 |
| 逐笔门槛（E 层） | `PRODUCTION_EDGE_BUFFER_BPS = PRODUCTION_MIN_EDGE_BPS - PRODUCTION_CONSERVATIVE_TCA_BPS`（= 5，派生，不是新字面量）。策略引擎不再按 22 复查研究 CI 下限，改为预期净优势 ≥ 5（新拒绝码 `EDGE_BELOW_COST_BUFFER`）。小额实盘就绪事实与晋级阶梯候选验证级证据改名为 `edge_buffer_verified` / `edge_buffer` |
| 未改 | `PRODUCTION_MIN_EDGE_BPS = 22.0` 字面量与 `config_invariant`；alpha 闸门 `alpha/gate.py` 与冻结区 `alpha.min_edge_bps: 22`（逐笔比较的就是 22 的原意，前提是输入为毛优势，见 OI-52）；冻结区零改动 |
| 测试 | `tests/test_confirmatory_registry.py`、`test_certification_standard.py`、`test_certification_layered.py`（含 cert-v1 决定 ID 不变）；按新口径更新了 `test_economic_truth_production.py`、`test_certification_binding_entry.py`、`test_strategy_engine.py`、`test_threshold_semantics.py`、`test_promotion_contract.py`、`test_small_live_readiness_producers.py` |
