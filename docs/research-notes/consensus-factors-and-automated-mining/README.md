# 共识因子很少，诚实挖掘更难

**核心结论：** 对"约 100 个流动性好的加密永续合约、周度持有"的因子库，文献里站得住的共识因子只有一小撮：1 至 4 周的截面动量（Borri 等 2026 报告 2020 年后两周动量多空周收益 +2.1%，t=3.70）、低波动/低 beta/MAX 这类波动与彩票型因子（方向在加密中有争议）、以及流动性/成交量类因子（在大币里很弱）。Kakushadze 的 101 个公式里只有 39 个是纯 OHLCV，其中 13 个无需截面算子；它们在加密上没有任何已找到的独立检验，只能当作"待检验的候选算子库"，不能当作"已验证的因子"。永续合约指标（资金费率、持仓量 OI、多空比、主动买卖量）里，唯一有同行评审支持的是期货基差/carry 一类（Chi 等 2023、Schmeling 等 BIS 2023），OI、多空比、taker 流量作为截面周度预测因子**没有找到任何已发表检验**，全部是待预注册的假设。自动挖掘方面，已发表的公式挖掘论文（AlphaGen、AlphaForge、AlphaAgent、RD-Agent(Q)）全部在 A 股日频、10 年以上、单次切分上评估，没有一篇读到的文本含多重检验校正；在约 300 个周度截面（价格）和约 52 个周度截面（衍生品）下，t>3 的门槛对应平均 IC 约 0.017 与 0.042（本文算术推断，假设每期 IC 标准差约 0.1）。因此挖掘功能的设计重点不是"找到更多因子"，而是预算预承诺、全量日志、有效试验数折算、匹配预算的随机搜索对照，以及把"向前新增的周度截面"作为唯一真正的样本外。

本报告沿用研究笔记的证据标签：**[已核实]** 为本轮检索中看到的网页或元数据；**[记忆]** 为凭模型记忆回忆、本轮未复核；**[未证实]** 为来源不明或相互矛盾的说法；**[实务]** 为非同行评审的从业者材料。凡标 [记忆] 的窗口与 DOI，实现前必须对照原文核对。

## 权威共识：股票价量异常里，动量最稳，流动性类最脆

股票侧的共识集合是：12-1 动量、短期反转、长期反转、低 beta（BAB）、低总波动/特质波动、MAX、52 周高点、Amihud 非流动性、换手/成交量变体、时间序列趋势。可核实的总体证据来自两处。Jensen、Kelly、Pedersen（2023, JF 78(5):2465-2518）用贝叶斯复制模型得出多数因子可复制、聚为 13 个主题，并在 93 个国家样本外成立 ([CBS 记录](https://research.cbs.dk/en/publications/is-there-a-replication-crisis-in-finance/))；Hou、Xue、Zhang（2020, RFS 33(5):2019-2133）则在压低微盘股影响后发现 452 个异常中 **65% 在 |t|=1.96 下失败，多重检验门槛 2.78 下失败率升到 82%**，其中交易摩擦（流动性）类失败率约 96% ([EconPapers](https://econpapers.repec.org/RePEc:oup:rfinst:v:33:y:2020:i:5:p:2019-2133.))。两者并不矛盾：JKP 说明因子整体不是数据挖掘产物，HXZ 说明在大盘、市值加权口径下多数异常很弱，而"流动性 100 个合约"的加密库更接近后者。

逐个因子看，Chen-Zimmermann 的 SignalDoc 对原论文实现给出了窗口与符号 ([SignalDoc.csv](https://huggingface.co/datasets/OpenSourceAP/CrossSection/raw/Data-Release-2026.10/SignalDoc.csv))：Mom12m 为 t-12 到 t-1 个月收益、符号 +1；STreversal 为上月收益、符号 -1；MaxRet 为上月最大日收益、符号 -1，且"等权优于市值加权"；IdioVol3F 为 FF3 残差日波动（过去一月）、符号 -1；Amihud 为过去 12 个月 |r|/美元成交量均值、符号 +1；High52 多空 t 值仅约 2.0 且与一月份有关；ReturnSkew 在不同加权下结果混杂；DownsideBeta 不显著；LRreversal 在 12 个月视野不显著。作者对稳健度的粗排序（笔记中的推断，非原文）是：动量/中期动量/残差动量最稳；BAB 在原文稳；短期反转、特质波动、MAX 居中且偏小盘；High52、偏度、下行 beta、协偏度、Amihud 与各类成交量/换手变体最脆。需要特别强调的一个事实是：这些窗口全部为月频股票数据调校，**除 Lehmann (1990) 周度反转和 Gervais 等 (2001) 异常成交量外 [记忆]，没有找到任何报告周度调仓结果的来源**，因此 5/10/21 日缩短窗口是"未检验的外推"，不是复制。

回归类因子（beta、BAB、特质波动、残差动量、协偏度、下行 beta、价格延迟）需要市场序列。原论文用 FF3 或 60 个月月频回归，加密没有 SMB/HML，实践上只能用 BTC 或本宇宙等权收益做单因子 CAPM 残差，这是对原文的偏离，笔记中没有任何来源验证过这样做 ([SignalDoc.csv](https://huggingface.co/datasets/OpenSourceAP/CrossSection/raw/Data-Release-2026.10/SignalDoc.csv))。

## 加密与永续合约：价格类共识有限，衍生品指标大多没有证据

**价格/成交量类。** Liu、Tsyvinski、Wu（2022, JF 77(2):1133-1177）用周度数据、1,707 个币，保留规模、动量、成交量、波动四组价量因子，三因子模型（市场、规模、动量）解释截面，规模多空策略周收益 >3%，动量在大币中更强 ([Cowles PDF](https://cowles.yale.edu/sites/default/files/2022-10/LiuTsyvinskiWu2019%20COMMON%20RISK%20FACTORS.pdf), [NBER w25882](https://www.nber.org/papers/w25882.pdf))。Borri、Liu、Tsyvinski、Wu（2026, Annual Review of Financial Economics, arXiv 2510.14435）用 CoinGecko 2013-2025 共 16,468 个币的周度五分位排序给出更新数字：规模 CSIZE 多空 -2.3%（t=-2.66），2020 年后降为 -0.9%（t=-1.69）；两周动量 CMOM +2.6%（t=3.89），2020 年后 +2.1%（t=3.70）；长动量 MOM12/MOM24 在 2020 年后不显著；文中未报告扣费结果 ([arXiv](https://arxiv.org/html/2510.14435))。这对本库的含义很直接：规模溢价在 2020 年后已弱，且集中在微小币；1-2 周动量是目前证据最硬的一项，但 Han、Kang、Ryu 发现截面动量弱、时间序列动量强，且计入成本后许多动量组合被清算或不显著 ([ACFR PDF](https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf))；Grobys-Sapkota 称短期动量只在最大的约 12 个币中出现 [记忆，笔记引自检索摘要]。

反转与非流动性的证据同样偏小币。Zaremba 等（2021, IRFA 78）在 3,600 多个币的日频数据中发现前一日收益负向预测（反转），与非流动性有关，而最大、最流动的币反而呈日频动量 ([IDEAS](https://ideas.repec.org/a/eee/finana/v78y2021ics1057521921002349.html))。所以在 100 个流动性好的永续合约宇宙中，1 日反转很可能消失，甚至翻号；这是推断，不是已测结果。Fieberg 等（2025, JFQA 60(7):3116-3153）的 CTREND 把 28 个价量技术指标用机器学习合成一个趋势因子，报告在大币与扣费后仍成立 ([Cambridge](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/trend-factor-for-the-cross-section-of-cryptocurrency-returns/4C1509ACBA33D5DCAF0AC24379148178))，但指标清单与窗口笔记中未取得，是单篇结论。Fieberg 等（2023, Quantitative Finance）复制 34 个异常并发现因子动量，主要由规模和波动异常驱动 ([IDEAS](https://ideas.repec.org/a/taf/quantf/v23y2023i12p1853-1869.html))。MAX 的符号在文献中**互相矛盾**：Özdamar 等（2021）报告正关系 ([Springer](https://link.springer.com/10.1186/s40854-021-00291-9))，Yadav（2025）在 top-100 币的日内数据中得到负关系（一个标准差对应 -0.043%）([IDEAS](https://ideas.repec.org/a/eme/sefpps/sef-07-2024-0461.html))，所以 MAX 必须按"符号未定"处理，不能预设方向。

**基差与资金费率。** 期货层面的同行评审证据较好：Schmeling、Schrimpf、Todorov 的 "Crypto Carry"（BIS WP 1087）发现 carry 平均超过 10% 年化、最高 60%，由杠杆散户追涨造成的便利收益驱动，且高 carry 预示价格崩盘 ([BIS](https://www.bis.org/publ/work1087.pdf))；Koijen 等（2018, JFE 127(2)）给出跨资产类别的 carry 定义（价格不变时的预期收益），但不含加密 ([EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:127:y:2018:i:2:p:197-225))；Chi、Hao、Hu、Ran（2023, J. Futures Markets 43(8)）在 OKEx 期货 2017-2021 样本发现基差、动量和基差动量因子产生显著超额收益，基差最强且由多头端驱动 ([IDEAS](https://ideas.repec.org/a/wly/jfutmk/v43y2023i8p1161-1180.html))，但其基差、基差动量的精确定义笔记中未取得，而基差动量依赖期限结构，永续合约没有，不能直接移植。时间序列的 BTC 永续 carry 夏普 2020-2025 年为 6.45，2024 年后降至 4.06，2025 年转负 ([Borri 等 2026](https://arxiv.org/html/2510.14435))，衰减明显。需要警惕的是方向：资金费率截面排序对**价格**的预测符号没有同行评审来源，Robot Wealth 的练习称过去 24 小时资金费累计是次日截面信号中 IC 最高、衰减最慢的 [实务]，但它明确不含成本与换手，且动量代码可能有误 ([Robot Wealth](https://robot-wealth.github.io/stat-arb-book/quantifying_and_combining_alphas.html))；Presto 称资金费变化可解释约 12.5% 的 7 日价格变化方差，随后衰减 [实务] ([Presto](https://prestolabs.io/research/can-funding-rate-predict-price-change))。一篇二手页面声称 134 个信号中 48 个显著截面价差全被基差因子加价量因子张成，作者和出处无法确认，**[未证实]，不得引用**。另有一个会计问题：在永续合约上做多空，资金费本身是现金流，必须计入损益，而不是只看价格收益 [推断]。

**持仓量、多空比、taker 流量、强平。** 笔记的结论很干脆：没有找到任何对周度截面收益的同行评审或工作论文检验。能找到的是事件动力学研究，如 BTCUSDT 七次强平级联，用 OI、大户/全局多空比和 taker 买卖流量作为杠杆状态代理，结论是预警信号随事件而异 ([arXiv 2607.27070](https://arxiv.org/pdf/2607.27070))；BitMEX 比特币期货日均强制平仓约占多头 OI 的 3.51%、空头 OI 的 1.89% ([arXiv 2102.04591](https://arxiv.org/pdf/2102.04591))。还有数据质量风险：Giagkiozis 与 Said（2024）指出部分主要交易所对 BTC 永续的 OI 有误报 ([Pitt Ledger](https://ledger.pitt.edu/ojs/ledger/article/download/325/265?inline=1))。因此 OI 变化、OI/成交量、多空比、taker 失衡、资金费极值，全部应标为"假设，待预注册"，而不是"文献因子"。另外，Binance 这些端点的历史深度（常见为近期窗口）笔记中**未核实**，直接决定能否凑够约一年。

## 101 个公式：39 个纯 OHLCV，但没有人在加密上验证过

Kakushadze 的 "101 Formulaic Alphas"（arXiv 1601.00991; Wilmott 2016(84):72-80）使用 returns、open、close、high、low、volume、vwap 七个输入，加 cap、adv{d}（过去 d 日平均**美元**成交量）和 IndClass（行业分类）。笔记对 PDF 公式文本做了程序化解析，派生计数如下（均为笔记作者自己的计算，不是论文声明）：39 个纯 OHLCV；43 个用 vwap；45 个用 adv{d}；18 个用 indneutralize；仅 Alpha#56 用 cap；13 个纯 OHLCV 且无截面算子（6、9、12、23、24、26、35、46、49、51、53、54、101）([arXiv PDF](https://arxiv.org/pdf/1601.00991))。因此对本库而言：纯 OHLCV 的 39 个可直接算；用 vwap 的可以用 quote_volume / base_volume 精确得到（币安现货 K 线给出 base 与 quote 成交量字段 ([Binance 文档](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints))，期货端点 schema 笔记**未核实**，需用"vwap 必在 [low, high] 内"做校验）；adv{d} 用 quote volume 的滚动均值；18 个 IndClass 与 1 个 cap 的公式不可直接算，只能换成自定义的币种板块标签或 CoinGecko 市值，那已经是另一个因子。

论文自身的证据非常有限：数据为 WorldQuant 专有的 2010-2013 年美股，1,006 个日观测，年化夏普最小 1.238、中位 2.224、最大 4.162，平均持有期 0.62 至 6.4 天，成对相关均值 15.9%，**业绩不含任何交易成本与冲击**，且作者承认许多 alpha"短暂""微弱"，意在合成 mega-alpha ([arXiv PDF](https://arxiv.org/pdf/1601.00991))。没有每个 alpha 的单独夏普或换手。独立证据更薄：RiskMiner 称 alpha101 在 CSI300/500 上衰减显著，但该说法来自检索摘要，原文未读，**[未证实]** ([RiskMiner](https://arxiv.org/pdf/2402.07080))；Alpha191 的标普 500 研究在 168 个可用信号中仅 17 个在 SDF 中有显著增量，均值回归与量价信号在稳健者中占比偏高，但无样本外分析 ([arXiv 2601.06499](https://arxiv.org/html/2601.06499))。**没有找到任何把 101 个 alpha 用于加密的同行评审或可靠复现。**

移植时还有几处陷阱。其一，若干公式本身退化：Alpha#59 中 `(vwap*0.728317)+(vwap*(1-0.728317))` 恒等于 vwap，#66 与 #89 的 low 混合恒等于 low，#82 的 open 混合恒等于 open，#27 只输出 ±1。其二，61-99 号中有 40 个带多位小数窗口常数（如 3.92795），论文按规则向下取整，看起来像数值调参，应视作过拟合风险。其三，Alpha#42、48、53、54 是 delay-0，即需用当日收盘数据并在当日收盘成交，在日线回测中若按次日成交处理才不含前视；同日 vwap 同理。其四，公开代码与论文不一致：yli188 的实现只写了 81 个，并在 #1（漏掉 -0.5）、#10（漏掉外层 rank）、#21（条件写反）、#27、#29、#56 处偏离，所以应当**从论文文本而不是代码仓库移植**，并用合成数据测试 1、10、21、27、29、56 ([yli188 代码](https://raw.githubusercontent.com/yli188/WorldQuant_alpha101_code/master/101Alpha_code_1.py)，经摘要工具读取，笔记作者未自行逐字节比对)。论文版本 v1/v2/v3 之间的差异也未核对。

Qlib 的 Alpha158 是另一种精神：9 个 K 线形态特征、4 个价格特征、29 个滚动算子乘以 5/10/20/30/60 五个窗口（共 158），几乎全是按当前收盘归一化的单资产时间序列统计，没有截面 rank 或行业输入；Alpha360 是 60 日 OHLCV+vwap 的归一化滞后矩阵（6×60），供序列模型使用 ([Qlib loader.py](https://raw.githubusercontent.com/microsoft/qlib/main/qlib/contrib/data/loader.py)，经摘要工具读取)。它们的家族（ROC、MA、STD、MAX/MIN、IMAX/IMIN、RSV、CORR/CORD、CNTP/SUMP、VMA 等）全部可由日线算出，适合做"规整网格"式特征，但网格本身并不构成已验证的 alpha。Alpha191 的来源有争议（IEEE DataPort 称国泰君安，另有页面称 WorldQuant），原始研报未找到 ([IEEE DataPort](https://ieee-dataport.org/node/13790))，公式本轮未提取，故不进入候选表。

## 合并候选表：哪些值得进因子库

符号约定：**+ 表示做多高值**。证据强度分四档：**A** 为多篇已核实论文且样本外成立；**B** 为已核实但仅单一样本、或随时间/子样本不稳；**C** 为单篇或仅 [记忆]；**D** 为无文献检验的假设。"优先级"是本报告对本库（约 100 个流动性永续、周度持有）的建议，属于判断，不是来源声明。

### 价量类（日线 OHLCV 与 quote volume 即可算）

| 因子 | 家族 | 公式（日线） | 输入 | 符号 | 来源 | 证据 | 注意事项 / 优先级 |
|---|---|---|---|---|---|---|---|
| 2 周动量 | 动量 | 过去 14 日累计收益（建议跳过最近 1 日） | close | + | Borri 等 2026；LTW 2022 | B+（t=3.70，2020 后） | 未报告扣费；Han 等称扣费后弱；**高优先级**。"跳过 1 日"是设计选择，非来源 |
| 1/3/4 周动量 | 动量 | 7/21/28 日累计收益 [记忆: LTW r1_0..r4_0] | close | + | LTW 2022 | B | 窗口需对照原文；与 2 周高度共线，应作同簇 |
| 12-1 / 6-1 月动量 | 动量 | t-252 到 t-21 日累计收益 | close | + | Jegadeesh-Titman 1993 [记忆]；SignalDoc | 股 A；加密 D（Borri：MOM12 后 2020 不显著） | 约 300 周样本只能留约 60 周有效；**不建议** |
| 低价/高价抗反转（1 周反转） | 反转 | -(过去 5 日收益) [Lehmann 1990, 记忆] | close | − | Lehmann 1990 [记忆]；Zaremba 2021（日频，小币） | C | 流动性大币可能翻号；与 2 周动量方向相反，窗口决定符号；**做对照检验** |
| 1 日反转 | 反转 | -r_t | close | − (宽宇宙)；+ (最大币) | Zaremba 等 2021 | B（小币） | 交易成本大；周度持有下几乎无用；低优先级 |
| 趋势合成 (CTREND) | 动量/趋势 | 28 个价量技术指标的截面 ML 合成 | OHLCV | + | Fieberg 等 2025 | C（单篇，声称扣费后成立） | 指标清单未取得；可用 Alpha158 的 MA/ROC/RSV 家族自行近似，但不等同 |
| 52 周高点比 | 价格锚 | close_t / max(close, 252d) | close | + | George-Hwang 2004 [已核实]；SignalDoc | 股 B（t≈2.0）；加密 D | 需 252 日；中优先级仅作对照 |
| 总波动 | 波动 | std(日收益, 21d) | close | 股 −；加密 LTW 为 + [记忆] | Ang 等 2006 [记忆]；LTW | 加密 B-（不稳） | 符号冲突，须双向检验；**中优先级** |
| 特质波动 | 波动 | 日收益对宇宙等权/BTC 回归的残差 std，21d | close + 市场序列 | 股 −；加密混合 | Ang 等 2006；Özdamar 等（不显著） | C | 回归口径是对原文的偏离 |
| 已实现范围波动 | 波动 | Parkinson: (1/(4 ln2 n))·Σ ln(H/L)²；Garman-Klass | OHLC | 继承低波动 | Parkinson 1980；Garman-Klass 1980 [记忆] | D（只是估计量，无独立异常证据） | 作为波动的低噪替代 |
| Beta / BAB | 风险 | β=ρ·σ_i/σ_m，σ 用 1 年日收益；收缩 w=0.6 [记忆] | close + 市场 | 股 −；加密弱 | Frazzini-Pedersen 2014 [已核实] | 加密 C（LTW 弱） | 需 252 日；周度 beta 噪声大；低优先级 |
| MAX | 彩票 | max(日收益)，21d（LTW: 过去一周 [记忆]） | close | **未定**（Özdamar +；Yadav −） | Bali 等 2011 [已核实]；Özdamar 2021；Yadav 2025 | D（文献冲突） | 双向检验；不预设符号 |
| 收益偏度 | 彩票 | skew(日收益, 21d) | close | 股 −；加密未知 | Bali, Engle, Murray 2015；SignalDoc 称混杂 | D | 需 ≥15 个观测；**低优先级** |
| 下行 beta/协偏度 | 风险 | 见 Ang-Chen-Xing 2006 [记忆] | close + 市场 | 混杂 | SignalDoc：下行 beta 不显著 | D | 不建议 |
| Amihud 非流动性 | 流动性 | mean(\|r_d\|/quote_volume_d) | close, quote volume | + | Amihud 2002 [记忆]；LTW；Zaremba 2021 | 股 C（HXZ：流动性类失败 ≈96%）；加密 B（小币） | 100 个流动性好的合约内弱，成本会吞没；中优先级 |
| 美元成交量/ln adv | 流动性/规模代理 | ln(mean quote_volume, 30d) | quote volume | 股 −；加密 + 或 − 未定 | Brennan 等 1998 [记忆]；LTW prcvol [记忆] | B-/C | **不是 LTW 的规模因子**（市值不可得，见不可算清单） |
| 成交量波动 | 成交量 | std(quote_volume) / mean(quote_volume)，30d | quote volume | 股 − | Chordia 等 2001 [记忆] | C | 低优先级 |
| 异常成交量 | 成交量 | V_t / mean(V_{t-50..t-6}) | volume | + | Gervais、Kaniel、Mingelgrin 2001 [已核实 DOI] | 股 B；加密 D | 窗口为 [记忆]；周度视野与本库匹配，**中优先级** |
| 量条件反转 | 反转×成交量 | 过去 1 周收益 × 过去 1 周异常成交量 | close, volume | 交互 | Avramov 等 2006；Campbell 等 1993 [记忆] | C | 无单一规范公式 |
| Corwin-Schultz 价差 | 流动性 | 见公式，基于相邻两日 H/L | high, low | + | Corwin-Schultz 2012 [记忆] | D | 对流动性好的合约几乎无变异 |
| 隔夜/日内收益 | 日内 | open/close_{t-1}-1 vs close/open-1 | open, close | 过去隔夜 +，日内 − [记忆] | Lou、Polk、Skouras 2019 [已核实 DOI] | 股 B；加密 D | 24/7 市场没有收盘，须自定 UTC 日切；定义本身不稳 |
| 因子动量 | 元因子 | 各因子过去收益的符号/均值 | 因子收益 | + | Fieberg 等 2023 | C | 本库 ≥ 数十个因子后才有意义 |
| Alpha101 纯 OHLCV 子集 | 混合 | 39 个，见上节清单；#101 = (close-open)/((high-low)+.001) | OHLCV | 各异 | Kakushadze 2016 | D | 作为算子库与候选池，**逐个计试验数** |
| Alpha158 网格 | 技术指标 | 29 算子×5 窗口（如 ROC、MA、STD、RSV、IMAX、CORD、CNTP、SUMD、VMA） | OHLCV | 各异 | Qlib loader.py | D | 列入挖掘的基础特征，而非手选因子 |

### 衍生品类（资金费率、基差、OI、多空比、taker 流量）

| 因子 | 家族 | 公式 | 输入 | 符号 | 来源 | 证据 | 注意事项 / 优先级 |
|---|---|---|---|---|---|---|---|
| 资金费 carry（7 日累计） | carry | Σ 近 N 日已实现资金费（N=1 见 Robot Wealth；7 为适配周度的设计选择） | funding 历史 | **符号未定**（SST：高 carry 预示下跌；Robot Wealth 方向待读原文） | SST BIS 2023；Robot Wealth [实务] | C | 同时计入资金费现金流；**高优先级，但按双向假设预注册** |
| 永续基差 | 基差 | (perp − index)/index，7d 均值 | perp close, index/spot | 待定 | Chi 等 2023（期货，OKEx，基差最强） | C | 永续无期限结构；定义移植不保证成立 |
| 资金费极值 | carry | 当前资金费对自身 90d 的 z 值 | funding | 待定 | 无检验 | D | 数据约 1 年即够 |
| OI 变化 | 仓位 | ln(OI_t / OI_{t-7}) | 日度 OI | 待定 | 无检验 | D | OI 存在误报（Giagkiozis-Said 2024）；历史深度待核实 |
| OI / 成交量 | 仓位 | OI_usd / mean(quote_volume, 7d) | OI, volume | 待定 | 无检验 | D | 同上 |
| 全局多空账户比 | 仓位 | 7d 均值的截面 z 值 | Binance L/S 比 | 待定 | 无检验 | D | 按账户数而非金额计 |
| 大户多空比（持仓/账户） | 仓位 | 同上，大户序列 | Binance top-trader | 待定 | 无检验 | D | 同上 |
| taker 买卖失衡 | 流量 | (taker_buy − taker_sell)/总 taker 量，7d 累计 | taker 买量 | 待定 | 无检验（仅级联研究使用） | D | 币安 K 线含 taker buy base/quote 字段（现货文档） |
| 强平失衡 | 流量 | (多头强平 − 空头强平)/总量，7d | 强平流 | 待定 | 无检验 | D | 历史数据不可靠公开，**基本不可算** |

## 不可由日价量与永续指标算出的因子

不可算清单要明确：**市值规模（LTW 的 size 与 CSIZE）**需要流通量/市值（CoinGecko 类数据源，且供给修订会引入前视）；**网络价值/地址类（Cong-Karolyi-Tang-Zhao 的 active addresses / market cap；Borri 的价格/新增地址比，CVALUE 周多空 -3.5%，t=-3.50）**需要链上数据 ([Mgmt Sci](https://pubsonline.informs.org/doi/10.1287/mnsc.2024.05875))；开发者活跃度与社交/关注度因子（笔记未核实具体来源）；**股票侧**的价值、盈利、投资、应计、净发行、盈余惊喜、分析师预期、机构持股与空头头寸、行业动量与行业相对、质量/QMJ、ESG 等 [记忆，笔记明确未逐项核实]。公式库层面，Alpha101 中 18 个 indneutralize 与 1 个 cap 公式、以及 Alpha191 中需要基准指数或成交额（amount）的公式，不可直接计算；Amaya 等的已实现偏度需要日内数据；基差动量需要期限结构；强平流与历史 OI/多空比的可得深度未核实。价格类的换手率（成交量/流通股本）只能以美元成交量代理，二者不是同一个因子 ([SignalDoc.csv](https://huggingface.co/datasets/OpenSourceAP/CrossSection/raw/Data-Release-2026.10/SignalDoc.csv))。

## 诚实的自动挖掘：短样本下的设计

**文献告诉我们什么，没告诉我们什么。** AlphaGen（KDD 2023）用强化学习生成"协同 alpha 集"，奖励是对下游组合模型的边际贡献而非单因子 IC，数据为 CSI300/500、六个特征（OHLC、volume、VWAP）、20 日收益标签、2009-2018 训练、2020-2021 测试，其过滤基线以互相关 0.7 为阈值，交易成本率与训练步数均未报告 ([arXiv](https://arxiv.org/abs/2306.12964), [HTML](https://arxiv.org/html/2306.12964v1))。AlphaForge（AAAI 2025）用两阶段生成-预测网络加动态加权，因子库 100 个、池大小 10 表现最好且非单调，实盘结果仅约 9 个月、一个账户、无显著性检验 ([arXiv](https://arxiv.org/html/2406.18394v5))。RD-Agent(Q)（NeurIPS 2025）用 LLM 假设与代码代理加多臂老虎机调度，示例 44 轮中 24 个有效、8 个入选，因子去重阈值为与库内平均 IC ≥0.99 排除，LLM 只看到数据 schema 而看不到原始数据或切分日期 ([arXiv](https://arxiv.org/html/2505.15155v2))；AlphaAgent 增加基于 AST 的原创性与复杂度正则 ([arXiv](https://arxiv.org/html/2502.16789v2))。共同点是：A 股、日频、约 300-500 只股票、10 年以上、单次切分，冗余控制只是成对相关上限或 AST 相似度，**读到的文本中没有一篇含多重检验或 deflated 试验数**，也没有独立复现；GP 基线由方法提出者自己设置。加密侧只有少数预印本：2604.26747 在受约束的 LLM 之下、日频加密横截面、2024-2026 样本外报告夏普 1.55（5 bps 单边成本），候选数与多重检验未在摘要中说明 ([arXiv](https://arxiv.org/abs/2604.26747))；2608.25348 的 BTCUSDT 永续研究使用预注册与匹配预算对照，发现审计后的自适应代理与随机搜索持平，持出样本每个配置 IC 为正但扣费后夏普为负，作者明确不主张盈利 ([arXiv](https://arxiv.org/abs/2608.25348))。两者方向相反，宇宙、频率与设计都不同，不能直接比较。

**学习型因子的样本需求。** Gu、Kelly、Xiu（RFS 2020）的结论建立在约 3 万只美股的长月度面板上，树与神经网络最好，但主导信号仍是动量、流动性与波动 ([NBER w25398](https://www.nber.org/papers/w25398.pdf))。加密侧的证据倾向于简单模型：Cakici 等（2024）称加入模型复杂度的增量价值有限 ([IDEAS](https://ideas.repec.org/a/eee/finana/v94y2024ics1057521924001765.html))，arXiv 2510.14435 认为少量高阶项的简单模型就捕获了大部分黑箱 ML 所得。对 100 个资产、300 个周度截面，独立观测数很少，因此"偏好简单、强正则的模型"是合理的推断，但**不是针对该样本量的已测结果**。

**统计门槛的算术（本文推断）。** 记 N 为周度截面数，σ_IC 为每期截面 IC 的标准差，约 100 个资产时近似 1/√100=0.1，则平均 IC 的 t 值约为 mean(IC)·√N/σ_IC。要达到 Harvey-Liu-Zhu 建议的新因子 t>3.0（RFS 29(1):5-68，基于约 300 多个因子 ([NBER w20592](https://www.nber.org/papers/w20592.pdf))），价格数据 N≈300 需要平均 IC≈0.017，衍生品数据 N≈52 需要平均 IC≈0.042。这还只是单个预设因子的门槛，不含搜索；而价格因子 IC 大于 0.04 在日线多空里已属罕见。真正诚实的结论是：多数候选过不了门槛，这是正确的输出。理论支撑强的因子可适度放宽（HLZ 明确提到），而纯搜索产生的公式不可以。

**推荐设计。** 下列各项一部分有直接来源，其余是本报告的推断，已在括号内标注。

第一，**预承诺协议，并让搜索者不可触碰规则。** 在搜索开始前固定：DSL 与算子集合（可取 Alpha101 的 ts_* 与截面 rank/scale 子集，输入限于 OHLCV 与 quote volume）、最大评估表达式数、入选数量上限、相关上限、最低换手/广度要求、切分日期，并让智能体不能修改评估规则、切分或门槛，评估由确定性引擎执行——这正是 2604.26747 与 2608.25348 的做法 ([arXiv 2604.26747](https://arxiv.org/abs/2604.26747), [arXiv 2608.25348](https://arxiv.org/abs/2608.25348))。LLM 只看 schema 而不看原始数据与切分日期，来自 RD-Agent(Q)。

第二，**试验数要从日志取，并折算为有效数。** 每一个被打分的表达式（包括被相关性过滤剔除的、以及语法无效但已进入评估的）都要记入日志；窗口参数变体彼此高度相关，应对已实现的因子收益或 IC 序列做聚类，用簇数作为有效独立试验数，同时报告原始数与有效数（Lopez de Prado 2018 提出以 ONC 聚类簇数估计独立试验数 [记忆；Wikipedia 二手记载]，Deflated Sharpe 的原文是 Bailey 与 Lopez de Prado 2014, JPM ([SSRN 2460551](https://papers.ssrn.com/abstract=2460551)))。DSR 需要试验数与各试验夏普的方差。笔记坦承：**White Reality Check、Hansen SPA、Romano-Wolf、Benjamini-Hochberg 在因子发现中的使用、以及 DSR 的细节和 CSCV 块数均未取得来源**，实现前需自行补读。可以引用的有 Harvey-Liu 的 "Lucky Factors"（JFE 141(2):413-435）：在"无截面解释力"的零假设下做 bootstrap，控制族错误率并序贯识别真因子 ([EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:141:y:2021:i:2:p:413-435))，以及 Bailey 等的回测过拟合概率（PBO，CSCV，J. Computational Finance 2017），指出常规持出法不可靠 ([SSRN 2326253](https://papers.ssrn.com/abstract=2326253))。

第三，**匹配预算的随机搜索作为对照。** 在相同的有效候选预算下，聪明搜索若不能优于随机搜索，则搜索机制无增量（2608.25348 的发现）。这是成本最低且信息量最大的控制，应列为每次挖掘运行的强制输出 [推断]。

第四，**持出集一旦影响决策就视为用尽。** 每轮搜索后查看持出集等同于自适应复用；要么严格查询受限（Dwork 等的 Thresholdout，通过带噪的训练/持出均值比较回答查询，可回答查询数随持出规模指数增长 ([arXiv 1506.02629](https://arxiv.org/pdf/1506.02629))），要么在本平台上承认：**唯一的真样本外是之后新增的周度截面**，需要前向等待 [推断]。2608.25348 的分割（436/145/146 天训练/验证/持出）和它报告的"预注册的无缺口数据要求失败、被迫披露修订"也提醒：数据缺口要事先写入协议。

第五，**以增量而不是独立 IC 评估候选。** 采用 AlphaGen 与 OpenFE 共有的思想：候选的价值是对现有因子集的边际贡献，OpenFE 通过估计增量表现和由粗到细的剪枝限制搜索，但它同样是评分剪枝，不是多重检验 ([PMLR](https://proceedings.mlr.press/v202/zhang23ay.html))。同时对表达式复杂度和原创性设上限（AlphaAgent 的 AST 约束），避免过拟合产生的短寿命。

第六，**对两类数据分开处理。** 价格因子在约 300 周上可以做 DSR/FDR 与 walk-forward；衍生品因子只有约一年，不应进入自动搜索，只做**少量预注册的手写假设**（上表中的资金费、基差、OI、taker 失衡及符号两侧），其结论只能是"在 N≈52 下 |IC| 需要 0.04 以上才有迹象"，且需随新数据滚动更新。可以把这些数据用作对价格因子的**条件变量或风险过滤**，而非独立的搜索空间 [推断]。

第七，**成本与可交易性写入评估引擎。** Alpha101 与多数论文业绩是毛收益；加密中动量扣费后易失效（Han 等），资金费本身是永续合约的现金流。评估须包含手续费、资金费，并设置最低周度换手/广度，且应在流动性宇宙内报告，因为 Liu 等的 3% 周收益来自小币，这个宇宙已排除它们。

## 结论

对因子库的直接建议是三条：纳入 1-4 周动量、波动/MAX/反转（作为符号双向检验的对照）、异常成交量与 Amihud（预期会弱）；把资金费 carry 和基差作为唯一有同行评审背景的衍生品方向，但预注册两种符号；OI、多空比、taker 流量、强平全部标注"无已发表检验"。Alpha101 与 Alpha158 的价值是**一套规范的算子与特征词汇**，不是已验证的 alpha，应连同其总试验数一起记账。

更深一层的结论是：约 300 个周度截面把"发现"的上限压得很低，而不是把"挖掘"变得无用。正确的产品形态不是一个"产出因子"的按钮，而是一个"产出带有效试验数、DSR/PBO、随机搜索对照和前向观察计数的证据包"的流水线，其默认答案多数是"尚不能区分于噪声"；只有新增的周度截面才能把候选从"假设"升到"证据"。

## 附：本报告的已知空缺

LTW 的精确公式与窗口、CTREND 的 28 个指标与扣费数字、Chi 等的基差定义、Alpha191 的公式与出处、Binance OI/多空比/taker 端点的历史深度、期货 K 线 quote volume 的口径、HXZ 的逐因子 t 值表、McLean-Pontiff 的衰减百分比、HLZ 的具体门槛引文（笔记中门槛数字部分为 [记忆]）、GKX 的特征数、IPCA/自编码器/Qlib 模型库在小样本的结果、Alpha101 论文各版本差异、以及上文所有标 [记忆] 的 DOI，均未在本轮核实；其中 MAX 与资金费的预测方向在已读来源中相互冲突或未明确。研究结论永远不直接授权下单，这些候选只进入研究证据链，不进入生产授权链。
