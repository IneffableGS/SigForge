# SigForge — Research Information & Hypothesis Universe (v1)

- Date (UTC): 2026-09-24
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e` (master, ahead 3)
- Status: UNIVERSE_ESTABLISHED_WITH_GAPS
- Semantic closure: v1.1 (2026-09-24, Gate `DEC-RESEARCH-INFORMATION-REENTRY-2026-09-24`; see §17 and RESEARCH-REENTRY-CONTRACT.md)
- Current research status: RESEARCH_REENTRY_PENDING_HUMAN_GATE
- Provenance: RC-01/RC-03 closure record, RESEARCH-UNIT-ARCHITECTURE-AUDIT (same HEAD), all cited research artifacts
- Reopening condition: any status here changes only via new evidence artifact or signed Human Gate — never by re-labeling.

## 1. Purpose

把"研究什么"从因子列表提升为系统化知识空间:
`Information Source → Economic Mechanism → Hypothesis → Research Output`,
并与 Research Unit 执行链(preregistration → LOCK → Run → Result → Evidence →
Qualification → Candidate)衔接。本文件是知识空间的唯一 canonical 索引。

## 2. Definitions

- **Research Information**:一个在 entry 时点(或更早)可观测、有稳定 schema 与
  provenance 的市场观测量。它不是因子,不是信号。
- **Economic Mechanism**:解释"为什么该信息可能与未来市场状态有因果/统计关系"
  的经济命题。它不是因子,不预设方向。
- **Hypothesis**:一条可证伪命题,形如 `IF X (entry-known) THEN Y (future outcome)
  BECAUSE Z (mechanism)`,带 horizon、最低数据、复制与自由度边界。
- **Factor**:信息 + 固定变换 + 固定参数的确定性构造,只是 hypothesis 的一种
  可检验实现(Research Output 之一)。
- **Research Output**:Factor / Signal / Forecast / Regime-Context /
  Market-State Variable / Relative-Value Relationship / Execution-Relevant
  Information。Research Output ≠ Alpha。
- **CLOSED(范围限定)**:仅指被关闭的具体 hypothesis/构造,不自动关闭整个
  information source(见 §9)。

## 3. Information Source Universe

| source_id | 名称 | 类别 | 观测什么 | existing_data | coverage | granularity | current_usage | research_status | limitations |
|---|---|---|---|---|---|---|---|---|---|
| IS-OHLCV | 期货 1h K 线 | A | OHLCV | YES | BTC/ETH/SOL 2020-09→2026-08/20; 19sym 4h 短窗 | 1h/4h | 已重度消耗 | RESEARCHED(多线) | discovery-frozen |
| IS-VOLUME | 成交量/quote volume | B | K 线内量 | YES(同上) | 同 IS-OHLCV | 1h | 少量(RG 网格 volume 组合语义 OPEN) | PARTIAL | 组合语义需 Human 定义 |
| IS-FUNDING | 永续 funding | C | 8h 资金费 | YES 3sym 6y | 同上 | 8h | 已消耗(carry/rev) | RESEARCHED | — |
| IS-OI | Open Interest | D | 持仓量 | PARTIAL | BTC ~180d 4h(Gate 源) | 4h/8h | 已消耗(H-OI-8H) | RESEARCHED(单构造) | 深度/广度不足 |
| IS-BASIS | spot/perp basis | E | 基差 | YES(basis-v1 3×51,872) | 3sym 6y 1h | 1h | 已消耗(basis-v1) | RESEARCHED | 双腿可交易性未验证 |
| IS-LIQ | 强平数据 | F | 强平事件 | NO | — | — | 无 | DATA_UNAVAILABLE | — |
| IS-BBO | BBO 盘口 | G | 最优买卖价/量 | NO(≈0 长历史) | — | tick/s | collector 基建存在 | DATA_UNAVAILABLE | 5000obs/90s insufficient |
| IS-TRADES | 逐笔成交 | H | 成交流 | NO(长历史空) | — | tick | 无 | DATA_UNAVAILABLE | — |
| IS-DEPTH | 订单簿深度 | I | 多档挂单 | NO | — | — | 无 | DATA_UNAVAILABLE | — |
| IS-OFLOW | 主动成交流 | J | aggressor 方向 | NO | — | — | H-OFLOW 用短窗测过 | DATA_UNAVAILABLE(long) | — |
| IS-VOLREG | 已实现波动/状态 | K | 滚动波动率 | YES(派生自 IS-OHLCV) | 同上 | 1h | 已消耗(regime 线) | RESEARCHED | 派生源已冻结 |
| IS-XSEC | 横截面面板 | L | 多 symbol 相对值 | YES(r3_window/long_window 4h) | 19sym ~9mo | 4h | 已消耗(H-XSEC 等) | RESEARCHED | 窗口短 |
| IS-FORECAST | 时序预测输出 | M | 模型预测/残差 | INFRA YES(data/models, layer2_forecast);无研究历史 | — | — | 未用于研究 | NOT_YET_EXPLORED | 同源派生,无新信息 |
| IS-ONCHAIN | 链上数据 | N | 链上流 | NO | — | — | 无 | NOT_YET_EXPLORED | 需新源 |
| IS-XCHANGE | 交易所间流 | O | 跨所 flow | NO | — | — | 无 | NOT_YET_EXPLORED | 需新源 |
| IS-MACRO | 宏观/外部 | P | 宏观序列 | NO | — | — | 无 | NOT_YET_EXPLORED | 需新源 |
| IS-NEWS | 新闻/情绪 | Q | 文本/情绪 | NO | — | — | layer3 research 引擎存在(叙事),无数据 | NOT_YET_EXPLORED | 需新源 |

## 4. Economic Mechanism Universe

| mechanism_id | 机制 | 经济定义 | 主要信息源 | 已有检验 | status |
|---|---|---|---|---|---|
| M-MOM | Momentum | 趋势延续压力 | OHLCV | Exp1/1B, RG-05 | CLOSED(tested scope) |
| M-MR | Mean Reversion | 短期过度反应回补 | OHLCV | Exp1/1B(zscore), RC-01 | CLOSED(tested scope) |
| M-BRK | Breakout | 区间突破动量 | OHLCV | Exp1/1B, RG-05(DON), RG-06(RANGE-POS) | CLOSED(tested scope) |
| M-SEQ | Sequential Direction | 连续方向延续 | OHLCV | RG-05v2 | CLOSED |
| M-VOLEXP | Vol Expansion/Compression | 波动状态迁移 | OHLCV(派生) | Exp1 regime, VOLF/VOLREG | CLOSED(tested scope) |
| M-CROWD | Crowding | 拥挤持仓的清算不对称 | OI, Funding | H-OI-8H(OI 方向), H-FUNDREV(xsec) | CLOSED(tested scope);未测变体见 §9 |
| M-DELEVER | Deleveraging | 杠杆去化踩踏 | OI, LIQ | 仅 OI 方向构造 | PARTIAL_TESTED |
| M-FORCEDLIQ | Forced Liquidation | 强平瀑布 | LIQ | 无 | NOT_TESTABLE(无数据) |
| M-LIQIMB | Displayed Liquidity Imbalance | 盘口失衡压力 | BBO/DEPTH | 无 | DATA_UNAVAILABLE |
| M-PDISC | Price Discovery | 价格发现时滞 | TRADES, BBO | 无 | DATA_UNAVAILABLE |
| M-AGGFLOW | Aggressive Flow | 主动流冲击 | TRADES/OFLOW | H-OFLOW(短窗) | CLOSED(short-window);long-history 未测 |
| M-IMPACT | Market Impact | 大单冲击与回补 | TRADES | 无 | DATA_UNAVAILABLE |
| M-CARRY | Funding Carry | 资金费转移 | FUNDING | 无条件 carry(closed), basis H3 | CLOSED(tested scope) |
| M-BASISCONV | Basis Convergence | 基差均值回归 | BASIS | basis-v1 H1 | MECHANISM CONFIRMED(non-tradable alone) |
| M-XSECRV | Cross-sectional Relative Value | 截面相对强弱/反转 | XSEC | H-XSEC, H-FUNDREV/VOLX/OFLOW | CLOSED(tested scope) |
| M-LEADLAG | Lead-Lag | 跨品种领先滞后 | XSEC | RG-06 D3(BTC-SOL) | CLOSED(tested scope) |
| M-REGDEP | Regime Dependence | 状态条件化 | 派生 | RC-01/RC-03 | CLOSED(post-hoc 条件化不可冻结) |
| M-FCSTINFO | Forecast Incremental Info | 模型残差/意外 | FORECAST | 无 | NOT_YET_EXPLORED(同源风险) |
| M-INFDIFF | Information Diffusion | 信息跨市场扩散 | XCHANGE/NEWS | 无 | NOT_YET_EXPLORED(无数据) |

## 5. Hypothesis Universe(登记格式;status 用 §9 语义)

登记项(全部为"已发生的研究构造";新 hypothesis 只能经 §13 gate 进入):

| hypothesis_id | statement(IF-THEN-BECAUSE) | sources | mechanism | entry_known | outcome | status | closure_reason / reopening condition |
|---|---|---|---|---|---|---|---|
| H-EXP1 | IF 简单 1H 规则(z/mom/trend/brk)触发 THEN h∈{1,4,12} 净边际>0 BECAUSE 价格模式延续/回补 | OHLCV | M-MR/M-MOM/M-BRK | bar t close | t→t+h return+funding | CLOSED | Exp1 关闭;复活禁止 |
| H-EXP1B | 同上,跨 BTC/ETH/SOL 复制 | OHLCV | 同上 | 同上 | 同上 | CLOSED | 126 cells, cross-symbol=0 |
| H-XSEC-4H | IF 19sym 截面相对强弱极端 THEN 相对收益延续 BECAUSE 截面资金流惯性 | XSEC | M-XSECRV | rank@t | 相对收益 h24 | CLOSED(NOT CERTIFIED) | short 腿负/脆弱性;复活需新信息源 |
| H-FUNDREV / H-VOLX / H-OFLOW | 截面 funding/vol/orderflow 反转 | FUNDING/派生/OFLOW | M-CROWD/M-XSECRV | rank@t | 相对收益 | CLOSED | 各自报告 |
| H-LIQX | 截面 liquidation 反转 | LIQ | M-FORCEDLIQ/M-XSECRV | rank@t | 相对收益 | CLOSED | 独立预注册报告 |
| H-OI-8H | IF 8h ΔOI 方向 THEN h24 方向净边际>0 BECAUSE 持仓扩张伴随动能 | OI | M-CROWD/M-DELEVER | ΔOI@t | h24 return+funding | CLOSED | OOS net -58.6bps;重开需多symbol/更长历史+新机制陈述 |
| H-BASIS-H1 | IF z-basis 极端 THEN basis 收敛 BECAUSE 套利压力 | BASIS | M-BASISCONV | z-basis@t | Δbasis 1-12h | MECHANISM CONFIRMED / NOT TRADABLE ALONE | 幅度 8-20bps < 双腿成本;重开需更低成本双腿或更优执行 |
| H-BASIS-H2/H3 | basis/funding → future return | BASIS, FUNDING | M-CARRY/M-BASISCONV | 同上 | perp return | CLOSED | sign 不稳定 |
| H-RG05(C1/C2/C4) | canonical 因子网格净边际 | OHLCV | M-MOM/M-BRK/M-VOLEXP/M-REGDEP | 同 Exp1 | 同上 | CLOSED | 114 cells, 0 qualified |
| H-RG05V2 | IF N 连续同向 bar THEN 延续 BECAUSE 序贯方向 | OHLCV | M-SEQ | runs@t | h∈{6,12,24} | CLOSED | 18 cells, 0 qualified |
| H-RG06-D1/D2/D3 | Range position / vol-mom / BTC-SOL lead-lag | OHLCV | M-BRK/M-LEADLAG | 同上 | 同上 | CLOSED | 42 cells, 0 qualified(JSON `certified` 标注缺陷见 architecture audit §7.3) |
| H-RC01 | SOL zscore h12 存在稳健净边际 | OHLCV | M-MR | 同上 | 同上 | CLOSED(FALSIFIED) | 时段依赖+选择偏差 |
| H-RC03 | volHIGH+trendUP+funding≤0 条件化 gross edge | OHLCV+FUNDING(派生) | M-REGDEP | 条件定义不可冻结 | gross | CLOSED(NOT_READY) | look-ahead funding + threshold 不可冻结 |
| H-BBO-CD | BBO capture/decay(BTCUSDT h6) | BBO | M-LIQIMB | quote@t | 短视距 | NOT_YET_VALIDATED(prereg v2 已起草, LOCK 未建, research start BLOCKED) | 待数据+Gate |

## 6. Research Output Universe

| output_type | 定义 | 已有实例 |
|---|---|---|
| Factor | 信息+固定变换(动量/z-score/breakout…) | Exp1/1B, RG 网格全部 |
| Signal | 带方向语义的 factor 输出 | 同上(sign/band) |
| Forecast | 模型条件期望/残差/意外 | infra 存在(layer2_forecast, data/models);零研究实例 |
| Regime/Context | 市场状态变量(vol/trend/funding 状态) | RC-01/RC-03 诊断;4H regime-gated |
| Market-State Variable | 可复用的状态标量(M_vol 等) | RC-03 审计(未注册) |
| Relative-Value Relationship | 价差/基差关系 | basis-v1 H1 |
| Execution-Relevant Information | 与执行成本/时点相关的信息 | BM-EDGE 测量线(roundtrip 实测) |

## 7. Information ↔ Mechanism Map(多对多)

```text
OHLCV ── M-MOM, M-MR, M-BRK, M-SEQ, M-VOLEXP, M-REGDEP
FUNDING ── M-CROWD, M-CARRY, M-REGDEP
OI ── M-CROWD, M-DELEVER
BASIS ── M-BASISCONV, M-CARRY
BBO/DEPTH ── M-LIQIMB, M-PDISC, M-IMPACT(部分)
TRADES/OFLOW ── M-AGGFLOW, M-PDISC, M-IMPACT
LIQ ── M-FORCEDLIQ, M-DELEVER
XSEC ── M-XSECRV, M-LEADLAG, M-CROWD
FORECAST ── M-FCSTINFO
XCHANGE/NEWS/MACRO/ONCHAIN ── M-INFDIFF(全部无数据)
```

## 8. Historical Research Mapping

| Research | Information | Mechanism | Hypothesis | Output | Unit/Run 形态 | Status |
|---|---|---|---|---|---|---|
| Experiment 1 | OHLCV | M-MR 等 | H-EXP1 | Factor/Signal | ad-hoc + prereg docs | CLOSED |
| Experiment 1B | OHLCV ×3 | 同上 | H-EXP1B | Factor/Signal | ad-hoc + audit.json | CLOSED |
| H-XSEC-4H | XSEC | M-XSECRV | H-XSEC-4H | Factor(相对强弱) | 完整 discovery→robustness 链 | CLOSED |
| H-FUNDREV/VOLX/OFLOW/LIQX | 各源 | M-CROWD 系 | 各 hypothesis | Factor | 预注册报告 | CLOSED |
| H-OI-8H | OI | M-CROWD/M-DELEVER | H-OI-8H | Factor | fingerprint-lock 链 | CLOSED |
| basis-v1 | BASIS | M-BASISCONV/CARRY | H-BASIS-H1..H3 | RV Relationship | prereg + 固定 cell | CLOSED(H1 机制成立) |
| RG-05 / 05v2 / 06 | OHLCV | M-MOM/SEQ 等 | H-RG05*/06* | Factor/Signal | **完整 canonical LOCK 链(唯一)** | CLOSED |
| RC-01 | OHLCV | M-MR/M-REGDEP | H-RC01 | 诊断(clue) | spike(无 LOCK) | CLOSED(FALSIFIED) |
| RC-03 | OHLCV+FUNDING | M-REGDEP | H-RC03 | Market-State Variable | spike(无 LOCK) | CLOSED(NOT_READY) |

## 9. Closed / Deferred / Unexplored 边界(范围必须精确)

- `IS-OHLCV` = RESEARCHED;**关闭的是 6 条具体构造族**(1H 规则 ×3、canonical 网格、seq-direction、range-position、lead-lag、RC-01/03),不是"OHLCV 无信息"。
- `IS-OI` = RESEARCHED(单构造);关闭的是 **8h ΔOI 方向跟随**;crowding/deleveraging 的其他可证伪构造(价格-OI 背离、ΔOI 分位事件)未被测试,重开需新数据 + 新机制陈述 + Gate。
- `IS-BASIS` = RESEARCHED;H1 机制成立但不可独立交易;重开条件 = 双腿成本/执行证据改变。
- `IS-BBO` = DATA_UNAVAILABLE;**不得因样本不足判定研究方向失败**;H-BBO-CD 处于 prereg 已起草、LOCK 未建、BLOCKED。
- `IS-FORECAST` = NOT_YET_EXPLORED;因同源(已消耗 OHLCV)无增量信息前提,DEFERRED 直到出现新的外部信息源或前向数据。
- Resurrection 防御:任何 CLOSED 项换 factor 名/horizon/threshold/symbol/cost/split 重新包装 = 禁止;合法重开仅限 NEW INFORMATION / NEW MECHANISM / NEW PRE-REGISTERED QUESTION + 既有 governance 流程(`attempt_enumeration.check_closed_revival` 为机器强制点)。

## 10. Research Coverage Matrix

| Information | Mechanism | Existing Test | Status | Missing |
|---|---|---|---|---|
| OHLCV | M-MOM/M-MR/M-BRK/M-SEQ | Exp1/1B/RG-05/05v2/06/RC-01 | CLOSED(tested scope) | — |
| OHLCV(派生) | M-VOLEXP/M-REGDEP | Exp1 regime, VOLF/VOLREG, RC-03 | CLOSED(tested scope) | 可冻结条件定义(被 RC-03 证明困难) |
| FUNDING | M-CARRY/M-CROWD | 无条件 carry, H-FUNDREV, basis H3 | CLOSED(tested scope) | 条件化时序构造(受 RC-03 约束) |
| OI | M-CROWD/M-DELEVER | H-OI-8H | CLOSED for tested hypothesis | 多symbol/长历史、背离类构造 |
| BASIS | M-BASISCONV/M-CARRY | basis-v1 H1-H3 | H1 机制确认/不可交易 | 双腿执行成本证据 |
| BBO/DEPTH | M-LIQIMB/M-PDISC | 无(H-BBO-CD blocked) | DATA_UNAVAILABLE | ≥6mo 前向采集 |
| TRADES/OFLOW | M-AGGFLOW/M-PDISC | H-OFLOW(短窗) | DATA_UNAVAILABLE(long) | 长历史 |
| LIQ | M-FORCEDLIQ | 无 | DATA_UNAVAILABLE | 全部 |
| XSEC | M-XSECRV/M-LEADLAG | H-XSEC/RG06-D3 | CLOSED(tested scope) | 新信息源变体 |
| FORECAST | M-FCSTINFO | 无 | DEFERRED | 增量信息前提 |
| ONCHAIN/XCHANGE/MACRO/NEWS | M-INFDIFF | 无 | NOT_YET_EXPLORED | 全部数据 |

## 11. Research Opportunity Space(状态标注,不排名)

```text
OI 多symbol长历史 + 背离/分位事件构造   = REQUIRES_NEW_DATA
BBO/失衡短视距压力(H-BBO-CD 线)      = REQUIRES_NEW_MEASUREMENT(prereg 已起草)
Basis 双腿可交易性(执行研究)          = REQUIRES_NEW_MEASUREMENT(成本/执行证据)
Forecast 增量信息                      = NOT_TESTABLE_NOW(同源,无新数据前提)
强平/链上/跨所/新闻情绪                = NOT_YET_EXPLORED(全需新源)
已测试 price-pattern/XSEC 构造         = CLOSED / ALREADY_COVERED
```

## 12. Current Preregistration Candidates(≤3;选择依据仅为机制/信息/可测性)

1. **CAND-OI-POSITIONING**(A 线):多 symbol、≥24mo OI,机制 = 拥挤/去杠杆的价格-OI 背离类构造(明确区别于已关闭的 ΔOI 方向跟随)。Status: REQUIRES_NEW_DATA → `DEC-RESEARCH-DATA-ACQ-2026-09-24`(architecture audit §11)。
2. **CAND-BBO-IMBALANCE**(B 线):H-BBO-CD prereg v2 已存在,LOCK 未建;机制 = displayed liquidity imbalance 的短视距压力。Status: REQUIRES_NEW_MEASUREMENT → 同一 Gate 包(B 部分)。
3. **CAND-BASIS-EXEC**(E 线,守门级):不做收益假设,仅研究 basis 双腿实际执行成本/可交易性,决定 H-BASIS-H1 机制能否转为可交易假设。Status: REQUIRES_NEW_MEASUREMENT(measurement-only, 不触 REAL_MEASUREMENT_AUTHORIZED)。

**READY_FOR_PREREGISTRATION 现有数量 = 0**(全部被数据获取阻塞,与 Human Gate 包一致)。

## 13. Human Gate Requirements

沿用 `docs/research/RESEARCH-UNIT-ARCHITECTURE-AUDIT.md` §11 的
`DEC-RESEARCH-DATA-ACQ-2026-09-24` 合并包(12.1–12.10 齐备:源、可证伪机制、
字段、采样、最低样本、lookahead 保护、成本、证伪标准、复制、停止条件)。
真实测量授权(`REAL_MEASUREMENT_AUTHORIZED`)不在本包范围内,不得由本轮修改。

## 14. Research Unit Relationship(含 canonical seam)

```text
UNIVERSE(本文件 = 知识空间:Information/Mechanism/Hypothesis/Output)
   ↓  selects one hypothesis(候选 → preregistration)
RESEARCH UNIT(prereg + fingerprint + LOCK)
   ↓
RESEARCH RUN ──← 未来 canonical seam:Runner 应写 ResearchRunStore(data/research_runs)
   ↓                                        并把 mechanism_id / information_source_refs
RESULT → EVIDENCE → QUALIFICATION → CANDIDATE   带入 attempt identity
```

## 15. Governance Invariants

1. Universe 项的任何状态变更必须引用 evidence artifact 或 Gate 决策;
2. CLOSED 必须带 closed scope + reason + evidence + 合法重开条件;
3. 新 hypothesis 进入 preregistration 前必须通过 `check_closed_revival`;
4. 本文件不是 Factor Catalog:任何条目若退化为"参数化因子清单",即违反本文件目的;
5. Research Output ≠ Alpha;Candidate 仅经 Qualification 产生。

## 16. Next Legal Actions

1. Human 对 `DEC-RESEARCH-DATA-ACQ-2026-09-24` 签署/拒绝/修改;
2. (可选,独立)M2 seam 最小连接与 preregistration schema 增补
   `mechanism_id` / `information_source_refs`(document/schema first,见 §14);
3. Gate 前:Research CLOSED,无采集、无执行、无 collector 启动。

## 17. v1.1 Semantic Closure Amendment(2026-09-24)

Gate `DEC-RESEARCH-INFORMATION-REENTRY-2026-09-24` 授权后,本 Universe 完成
四层语义收口(细节见 RESEARCH-REENTRY-CONTRACT.md):

1. **状态词表收口**(全文件适用):只允许 `AVAILABLE / PARTIAL /
   DATA_UNAVAILABLE / NOT_YET_EXPLORED / RESEARCHED / DEFERRED` 与 scoped
   `CLOSED`。禁止 `FAILED/BAD/USELESS/ALPHA_DEAD`。
   `DATA_UNAVAILABLE ≠ MECHANISM_FAILED`;
   `NOT_YET_EXPLORED ≠ REJECTED`;
   `RESEARCHED ≠ ALL POSSIBLE HYPOTHESES CLOSED`。
2. **CLOSED 语义收口**:CLOSED 只作用于 hypothesis/construction/scope,
   每项必须带 closed_scope / closure_reason / evidence / reopening_condition
   (§5 表已满足;H-LIQX 已从合并行拆分为独立登记项)。
3. **Information 语义收口**:每个 Information Source 必须可回答
   `when_available`(entry-known / entry-adjacent / delayed / future-observed);
   新增源登记时该字段为必填(RESEARCH-REENTRY-CONTRACT §3)。
4. **四层固定**:INFORMATION → MECHANISM → HYPOTHESIS → RESEARCH OUTPUT;
   Factor 是 Research Output 的一种,禁止 Factor→backtest→post-hoc hypothesis
   作为 confirmatory 路径。
5. **Research Queue 重开**:以下登记为 Information/Mechanism opportunity
   (非 Candidate,非 hypothesis):OI positioning/divergence、BBO/liquidity
   imbalance、Trades/aggressive flow、Depth/displayed liquidity、Liquidation/
   forced unwind、On-chain、Cross-exchange、Macro、News/sentiment。
6. **Universe 状态**:INFORMATION=ESTABLISHED;MECHANISM=ESTABLISHED;
   HYPOTHESIS=ESTABLISHED;OUTPUT=ESTABLISHED。SEMANTIC_CLOSURE=COMPLETE。
