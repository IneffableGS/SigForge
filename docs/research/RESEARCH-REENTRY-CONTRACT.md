# SigForge — Research Re-Entry Contract

- Date (UTC): 2026-09-24
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e` (master, ahead 3)
- Type: Research-plane governance contract (document-first; no code change)
- Companion: RESEARCH-INFORMATION-HYPOTHESIS-UNIVERSE.md (v1.1),
  RESEARCH-UNIT-ARCHITECTURE-AUDIT.md,
  docs/governance/2026-09-research-audit-protocol.md (11-stage chain),
  docs/governance/2026-09-research-unit-admission-contract-v1.md

## 1. Human Gate Decision Record

```text
GATE_ID     = DEC-RESEARCH-INFORMATION-REENTRY-2026-09-24
DECISION    = APPROVED (Human directive, 2026-09-24)
```

AUTHORIZED:
- 新 Information Source 引入与 Universe 扩展(IS-OI/IS-BBO/IS-TRADES/IS-DEPTH/
  IS-OFLOW/IS-LIQ/IS-ONCHAIN/IS-XCHANGE/IS-MACRO/IS-NEWS 的登记与采集规划);
- 历史数据 acquisition 与 forward data accumulation(经 §3 契约登记后);
- schema validation / provenance registration / data quality validation;
- Mechanism exploration、Hypothesis discovery、Hypothesis admission;
- Research Unit creation、Research Run(按既有 preregistration/LOCK/audit 链)。

NOT AUTHORIZED(显式排除):
- Live Trading / REAL_TRADING / REAL_MEASUREMENT_AUTHORIZED 变更;
- Strategy Authority activation / Production promotion / Candidate certification;
- OMS / Binance execution / Risk policy / HITL policy 修改;
- 无契约登记的数据直接进入 Research Unit;
- Factor sweep → best backtest → post-hoc hypothesis 路径。

INVARIANTS UNCHANGED: `REAL_TRADING_ELIGIBLE = FALSE`;
`CERTIFIED_CANDIDATE = NONE`;Certification threshold 22bps / n>=50 / net>0 不变。

## 2. Research Entry Definition(唯一合法入口)

```text
Information Source(s)
    ↓ (observes what? when_available? provenance?)
Economic Mechanism
    ↓ (why could X relate to Y?)
Falsifiable Hypothesis   IF X (entry-known) THEN Y (future) BECAUSE Z
    ↓ (bounded DoF, cost model, replication boundary)
Research Output choice   (Factor / Signal / Forecast / Regime / State / RV / Exec-info)
    ↓
Admission → Preregistration → LOCK → Research Unit → Research Run
    → Result → Evidence → Qualification → Candidate → Certification
```

FORBIDDEN SHORTCUTS(governance violation):
- Information → Factor sweep → best backtest → "hypothesis";
- BBO data → N imbalance formulas → pick best → Candidate;
- OI → parameter grid → highest Sharpe → ResearchResult;
- CLOSED hypothesis 换 factor 名/horizon/threshold/symbol/cost/split 复活
  (机器检查点:`attempt_enumeration.check_closed_revival`)。

## 3. Information Acquisition Contract(登记模板;未登记数据不得进入 Research Unit)

每个新 Information Source 必须登记:

```yaml
information_source_id: IS-<NAME>
provider: <venue/api/collector>
schema: <fields + types>
timestamp_semantics: <exchange ts / receipt ts / close ts; tz>
when_available: entry-known | entry-adjacent | delayed(<Xs>) | future-observed
granularity: <raw/agg frequency>
coverage: <symbols, window>
historical_window: <available backfill vs forward-only>
provenance: <endpoint/collector identity + version>
quality_constraints: <gap/dup/invalid rules>
missingness_policy: <no-imputation / ffill-window / fail-closed>
fingerprint: <sha256 manifest, frozen before research use>
```

首批登记(授权范围内,采集前必须逐项冻结):

| source | provider(候选) | when_available | priority fields | minimum data for research |
|---|---|---|---|---|
| IS-OI | Binance fapi openInterestHist(≈30d backfill)+ forward / 替代历史源 | entry-known(结算快照) | ts,symbol,oi,oi_notional,price | ≥3 symbols × ≥24mo × ≥500 独立事件 |
| IS-BBO | bookticker collector(forward) | entry-known(quote ts) | ts,symbol,bid,ask,bid_sz,ask_sz | ≥6mo × ≥10k 失衡事件,跨 regime |
| IS-TRADES | aggTrade collector(forward) | entry-known(trade ts) | ts,symbol,price,qty,side(m) | ≥6mo × ≥10k 事件 |
| IS-DEPTH | depth collector(forward) | entry-known | ts,symbol,levels[] | ≥6mo × ≥10k 事件 |
| IS-OFLOW | 派生自 IS-TRADES | entry-known(滚动窗) | 派生 | 同 IS-TRADES |
| IS-LIQ | forceOrders 流(forward) | entry-known(事件 ts) | ts,symbol,side,price,qty | ≥12mo × ≥200 事件 |
| IS-ONCHAIN / IS-XCHANGE / IS-MACRO / IS-NEWS | 待定源 | 逐源登记(注意 delayed) | 逐源 | 逐源 |

约束:retrieval/采集脚本只写 data/<unit>/ 与 docs/audits/;不触碰 Frozen Zone;
不启动任何真实下单路径;`REAL_MEASUREMENT_AUTHORIZED` 保持 False。

### 3.1 Acquisition Pipeline Responsibilities(RCS-01 补充,2026-09-24)

```text
Acquisition   = provider 脚本/collector;只追加,不改写历史;原始字节落盘
Normalization = 统一 schema/tz/单位;派生字段必须标注派生规则;禁止前向填充越界
Validation    = gap/dup/timestamp/符号/覆盖检查;validation.json + 指纹,FAIL 即 fail-closed
Persistence   = data/<information_source_id>/ 只追加;manifest(sha256-per-file)+ fingerprint
Provenance    = provider/endpoint/collector 版本/检索时间;冻结后任何变更需重新走 §3 登记
```

每一层职责不可合并;任何一层 FAIL,数据不得流向下一层。

### 3.2 RCS-01 Chain Record

`docs/research/rcs-01/2026-09-24-rcs01-chain-record.md`(Phase A–L 全链审计与
H-OI-CASCADE-8H admission/preregistration 草案状态)。

## 4. Lookahead / when_available Contract

- 每个进入 hypothesis 的字段必须标注 `when_available` 四态之一:
  `entry-known / entry-adjacent / delayed / future-observed`;
- 只有 `entry-known` 字段可作为 X;`future-observed` 只能作为 Y;
- RC-03 判例:holding-window funding 属 future-observed,禁止充当条件变量;
- rolling/median/quantile 统计必须声明窗口终点语义(<= t);
- 每个 preregistration 必须含 leakage audit 段(audit-protocol stage 5)。

## 5. Hypothesis Admission Contract

进入 preregistration 前每个 hypothesis 必须冻结:

```text
hypothesis_id            H-* 命名,唯一
information_source_refs  [IS-*], 含 when_available
mechanism_id             [M-*]
statement                IF X THEN Y BECAUSE Z
entry_known_definition   精确字段与窗口
outcome_definition       精确收益/事件度量
horizon                  固定值(禁止搜索)
cost_model               14bps RT + realized funding(研究口径)
dataset_identity         symbols/window/fingerprint
time_split               预注册(OOS 边界 + purge/embargo)
replication_plan         symbol/time/independent 重建
search_space             完整枚举(DeclaredSearchSpace)
multiplicity_family      tests_conducted + Holm unit-wise
minimum_sample           预注册(资格线 n>=50 仅下限,不放宽)
success/failure/inconclusive criteria
reopening_rules          何种新证据可重开
```

Admission 流程:本契约 §3 登记 → admission 文档 → preregistration 冻结(fp)
→ Human Gate(签署)→ LOCK(canonical)→ Run。

## 6. Research Queue(重开;登记为 opportunity,非 Candidate)

| # | Opportunity | Sources | Mechanisms | Data 状态 |
|---|---|---|---|---|
| Q1 | OI positioning / price-OI divergence / crowding & deleveraging events | IS-OI | M-CROWD, M-DELEVER | 授权采集(契约 §3) |
| Q2 | BBO / displayed liquidity imbalance 短视距压力(H-BBO-CD 线续接,保持 NOT_YET_VALIDATED) | IS-BBO, IS-DEPTH | M-LIQIMB, M-PDISC | 授权采集 |
| Q3 | Trades / aggressive flow / large-order impact | IS-TRADES, IS-OFLOW | M-AGGFLOW, M-IMPACT, M-PDISC | 授权采集 |
| Q4 | Liquidation / forced unwind 事件研究 | IS-LIQ | M-FORCEDLIQ, M-DELEVER, M-CROWD | 授权采集 |
| Q5 | Basis 双腿可交易性(measurement-only) | IS-BASIS + 执行数据 | M-BASISCONV | 需执行成本证据 |
| Q6 | On-chain / cross-exchange / macro / news diffusion | IS-ONCHAIN 等 | M-INFDIFF | 逐源登记,优先级最低 |

以上均不是 hypothesis、不是 factor、不是 candidate;每个转为 hypothesis 时
必须经 §5 Admission Contract。

## 7. Lifecycle Layer States(2026-09-24 真实状态)

```text
Universe                = ESTABLISHED(v1.1, SEMANTIC_CLOSURE=COMPLETE)
Hypothesis(历史登记)    = ESTABLISHED(§5 of Universe)
Admission/Preregistration = IMPLEMENTED(per-unit;新增源待 §3/§5)
LOCK                    = IMPLEMENTED(真实使用 1 次:RG-05v2)
Research Unit(候选)     = 0 个满足数据前提
Research Run            = IMPLEMENTED_BUT_NOT_CONNECTED(M2 store 存在,runner 未接入)
Result/Evidence/Qualification/Candidate = IMPLEMENTED + TESTED,零真实实例
Certification           = NOT RUN(无合格单元)
Production Authority    = UNCHANGED
```

## 8. Reopening Rules(anti-resurrection)

CLOSED 项合法重开仅限:
(a) NEW INFORMATION(新信息源或数量级更优覆盖,经 §3 契约);
(b) NEW ECONOMIC MECHANISM(与已关闭构造机制上可区分并预注册);
(c) NEW PRE-REGISTERED QUESTION(明确引用旧 closed_scope 并说明为何不构成复活)。
任一路径必须经既有 admission → preregistration → LOCK → audit 链。
`attempt_enumeration.check_closed_revival` 为机器强制点。

## 9. STOP Conditions

Frozen Zone 触碰;REAL_TRADING/REAL_MEASUREMENT 变更需求;Gate 权限不足以执行
acquisition action;大规模重构压力(超出 document/schema-first);未登记数据
进入 Research Unit——任一出现即 STOP,记录 blocker,不得绕过。

## 10. GAP-2 DECISION PACKAGE(RCS-02 Gate Resolution Sprint,2026-09-24)

### 10.1 Gap-2 事实核验(非沿用 RCS-02 结论)

```text
FACT: Gate contract_stats OI 采集为 to-only 反向分页(limit=100/页,
      max_pages 绑定);180d 覆盖来自 oi_unit_collect.py 的
      max_pages=40 + START=END-180d 实现设定。
FACT: ~180d 不是已证实的 API 保留上限(funding 端点的 ~180d 保留
      是独立事实,见 funding_history.py 注释;OI 端点保留深度未见文档)。
UNKNOWN: Gate contract_stats 4h OI 的真实可回补深度(需一次有界深度探测,
      属采集行为,本 Sprint 禁止)。
FACT: Binance fapi REST 在本环境 451 不可达(oi_unit manifest 记录);
      Binance openInterestHist 文档限制 ≈30d(provider 文档,in-repo 未验证)。
FACT: ccxt 库已安装(.venv),提供 binanceusdm/bybit/okx/bitget/gate 等
      fetchOpenInterestHistory 能力;各所保留深度 = provider 文档,in-repo 未验证。
UNKNOWN: cryptohftdata 是否提供 OI(repo 内仅 klines/bbo 用例)。
FACT: OI 定义不等价:Gate open_interest 合约数 vs Binance base-asset 口径;
      本 hypothesis 仅用 sign(ΔOI_8h),符号对正比缩放不变 →
      SEMANTIC_COMPATIBILITY = CONDITIONAL_PASS(条件:单 symbol 序列内
      provider 单一、不跨源拼接;完整等价性验证仍需 provider 文档)。
```

### 10.2 三路径事实分析(无优劣排序)

**PATH A — Forward Accumulation**
```text
start            = Gate 签署日 T(最早 2026-09-25)
coverage         = T → T+24mo;earliest dataset completion ≈ 2028-09
storage          = 8h 聚合 ≈26k 行/sym(微小);raw 5m/4h OI 亦小
engineering      = 复用既有分页 collector + 前向定时任务(调度能力变更需另行 ops 授权,本 Sprint 未做)
research consequence = H-OI-CASCADE-8H LOCK 延迟 ≈24 个月
```

**PATH B — Alternative Historical Provider**
```text
in-repo 候选     = ccxt 多所 openInterest 端点(库已装,retention UNKNOWN);
                   cryptohftdata OI 可用性 UNKNOWN
外部候选         = 未探索
判定             = EXTERNAL_PROVIDER_DISCOVERY_REQUIRED(每候选一次有界
                   深度/schema 探测;非采集;探测本身需要 Gate 明确许可范围)
约束             = 单 symbol 内不得跨 provider 拼接(sign 语义条件);
                   Binance 直连本环境不可达(451)
```

**PATH C — Modify Minimum Data Contract(HUMAN_DECISION_REQUIRED)**

事件频率先验(独立性近似,INFERENCE):P(ΔOI>0)≈0.5 × P(sign(f)≠sign(pr))≈0.5
→ ≈25% 的 8h bar。候选范围与事实影响(仅列影响,不推荐):

```text
3sym × 24mo(现契约)   pooled OOS events ≈1950;每 sym ≥75 ✓;跨符号复制 ✓;regime 多样性高
3sym × 12mo            pooled OOS ≈495 ✓;违反 prereg "≥24mo" → 构成 prereg 修改
1sym × 24mo            OOS ≈650 ✓;但 replication "≥2/3 symbol" 失败 → 复制风险 HIGH
2sym × 12mo            OOS ≈165 < 300 → 大概率 INCONCLUSIVE
任何修改               = 修改 prereg draft 的 minimum/复制条款 = HUMAN_DECISION_REQUIRED,
                         agent 不得代选
```

### 10.3 H-OI-CASCADE-8H 语义影响

Provider 变更 ≠ Hypothesis 变更;但 provider 切换引入
`SEMANTIC_COMPATIBILITY` 条件(§10.1)——若任何候选 provider 的 OI 定义/时间
语义导致 FAIL,该 provider 不得用于本 hypothesis。

### 10.4 Human Decision Record

```text
GATE_ID:   DEC-RESEARCH-DATA-ACQ-2026-09-24
AMENDMENT: GAP-2-OI-HISTORICAL-COVERAGE
DECISION:  APPROVED
OPTION:    B(Binance-native third-party archive)+ SAME_VENUE_POLICY
PROVIDER:  CryptoHFTData
VENUE:     Binance Futures
IS-OI PROVIDER: CryptoHFTData
SYMBOLS:   BTCUSDT / ETHUSDT / SOLUSDT
RAW_WINDOW: 2025-06-28 → ACQUISITION_CUTOFF_UTC
RESEARCH_PRIMARY_WINDOW: 2025-07-01 → ACQUISITION_CUTOFF_UTC
RESEARCH_CADENCE: 8h
SAME_VENUE_POLICY: Binance OI + Binance Price + Binance Funding
PT_POLICY: received_time-based point-in-time validation required
ACQUISITION_CUTOFF_UTC: frozen at the start of the authorized RCS-08 acquisition
           (同一 cutoff 适用于全部三 symbol;不得因新数据到达而漂移)
AUTHORIZED(RCS-08 scope):
           Acquisition / Small-Sample Validation / Full Acquisition /
           Normalization / Persistence / Provenance / Fingerprint /
           Timestamp & received_time validation / Point-in-Time & Leakage Audit /
           Dataset Qualification / LOCK Readiness assessment
NOT AUTHORIZED:
           LOCK / ResearchRun / Evaluation / Candidate creation / Certification /
           Production Strategy Authority / StrategyDecision / TradeIntent /
           Policy-Risk-HITL / OMS / Binance execution / 任何 Production 修改
SIGNER:    Human operator,RCS-08 HUMAN DECISION REGISTRATION / GATE CLOSURE
           directive(2026-09-24,经本 Codex session 下达;按仓库先例以决策
           陈述记录,未提供个人姓名;如需具名 signer,Human 可 amend 本记录)
DATE:      2026-09-24
```
