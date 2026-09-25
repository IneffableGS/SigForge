# RCS-07 — Recent Binance-Native OI Provider Discovery & Recency Sufficiency Report

- Date (UTC): 2026-09-24
- HEAD: `e458222b…`(master, ahead 3;worktree 264 = 49 mod / 215 untracked;本轮唯一写入 = 本报告)
- Authorization: 指令 §2 = read-only bounded discovery + sufficiency evaluation(无 Acquisition;DATA-ACQ gate 仍 PENDING_HUMAN)
- 结论:**RECENT_BINANCE_NATIVE_PROVIDER_FOUND**

## 1. Executive State

近期(2025-01→current)Binance-native OI 有两个可用来源:
1. **Binance 官方每日归档(data.binance.vision metrics)**——覆盖全部近期窗口,官方 provenance,PT-B(每日发布,滞后 <1 日,bounded);
2. **CryptoHFTData**——2025-06-28 起、hourly 归档、逐行 `received_time`(采集时间)→ **PT-A 可证**,且 schema 双口径与 Binance REST 完全一致(本轮小样本实测)。
Tardis(PT-A 候选,文档证实 OI since 2020-05-13 + local_timestamp)为付费第三方采集源,HUMAN_ACTION_REQUIRED。

## 2. Why RCS-06 Historical Window Is Not the Primary Target

RCS-06 证明 Binance Vision ≥24mo(2020-09/2021-12 起);本轮目标改为近期市场结构代表性
(W01 2026-01→now / W02 2025-07→now / W03 2025-06-28→now / W04 2025-01→now / W05 2024-07→now),
并将 point-in-time(PT)可用性升级为核心 Gate。

## 3. Governance / Authorization

```text
REAL_TRADING_ELIGIBLE=FALSE;CERTIFIED_CANDIDATE=NONE;REAL_MEASUREMENT_AUTHORIZED=FALSE
PRODUCTION_STRATEGY_AUTHORITY=UNCHANGED;RESEARCH_INFORMATION_REENTRY=APPROVED
DATA-ACQ gate = PENDING_HUMAN → 零 Acquisition/零 LOCK/零 Run/零 hypothesis·prereg 修改
本 Sprint 写入 = 仅本报告;Frozen Zone diff=0
```

## 4. Provider Discovery(逐源)

### P1 Binance official
```text
REST openInterestHist:本环境 404/geo-block(ACCESS_BLOCKED);文档保留期 ≈30d(官方文档,in-repo 未验证)
Vision daily metrics:近期覆盖 FACT(2026-09-23 文件已列举/下载成功;每日发布)
cadence:5-min 行(每日 577 行);发布 = 每日一次(PT-B)
```

### P2 CryptoHFTData(**本轮 schema 实测**)
```text
history_start ≈2025-06-28(2025-07-01 PRESENT / 2025-06-15 ABSENT,与公开页 2025-06-28 一致)
history_end    = current(2026-09-23 文件存在)
3 symbols      = BTCUSDT/ETHUSDT/SOLUSDT 全部在列(881 symbols)
schema(2026-09-23/00/BTCUSDT_open_interest.parquet,510 行实测):
  received_time (ns,采集时间)、timestamp (ms,交易所快照)、
  sum_open_interest (base BTC:109,017)、sum_open_interest_value (USD:8.92e9)
cadence        = hourly 分片,行内 ≈7s 采样
venue provenance = Binance REST snapshot 直接归档(非重采样/非聚合,字段与 fapi openInterestHist 同名)
PT             = **PT-A(received_time 逐行可证 entry-known)**
```

### P3 Tardis(文档探针)
```text
FACT(官方文档,docs.tardis.dev/historical-data-details/binance-futures):
  derivative_ticker 含 open interest,available since 2020-05-13,
  via Binance REST API 定期采集;消息含 local_timestamp(receipt time)
coverage 2025/2026 = FACT(文档声明连续采集,自 2020-05-13)
cadence             = UNKNOWN(本轮二次抓取失败;derivative_ticker 为 REST-poll 更新)
access              = 付费历史数据 → HUMAN_ACTION_REQUIRED
data provenance     = Tardis collection;venue provenance = Binance(两者分开,符合 §13)
PT                  = PT-A 候选(local_timestamp ≤ entry 可证),付费后需样本验证
```

### P4 CoinAPI
```text
文档抓取(2 页)未命中 DERIVATIVES_OPEN_INTEREST / entry_time / recv_time 术语
→ COVERAGE_UNKNOWN / PT_UNKNOWN(如需深挖需更定向文档路径,HUMAN 可指定)
```

### P5 Coin Metrics
```text
community API market-metrics open_interest = 403(付费层)→ ACCESS_REQUIRES_HUMAN_ACTION
2025/2026 覆盖 = UNKNOWN
```

### P6 CoinGlass / P7 Coinalyze
```text
均需 API key(404/401 实测;env 无 key)→ CREDENTIAL_REQUIRED → COVERAGE_UNKNOWN
```

### P8 额外 provider
未新增(既有 7 源已覆盖决策需要;遵守 §4 不扩张)。

## 5. Recent Coverage Matrix

| Provider | Binance-native | 2026 | 2025H2 | 2025H1 | 2024H2 | 2024H1 | 3syms | Cadence |
|---|---|---|---|---|---|---|---|---|
| Binance Vision | YES(官方) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | 5min 行/每日发布 |
| CryptoHFTData | YES(REST 归档) | ✓ | ✓ | ✗(06-28 起) | ✗ | ✗ | ✓ | hourly 文件/≈7s 行 |
| Tardis | YES(第三方采集) | ✓(文档) | ✓(文档) | ✓(文档) | ✓(文档) | ✓(文档) | ✓ | REST-poll(cadence UNKNOWN) |
| Coin Metrics | YES(付费) | ? | ? | ? | ? | ? | ? | — |
| CoinGlass | YES(需 key) | ? | ? | ? | ? | ? | ? | — |
| Coinalyze | YES(需 key) | ? | ? | ? | ? | ? | ? | — |
| CoinAPI | ? | ? | ? | ? | ? | ? | ? | — |

(✓ = 探测/官方文档证实;? = UNKNOWN。Vision 的 2025H1 ✓ 为 FACT:文件自 2020-09 起连续。)

## 6-9. PT Audit / Semantics / Sufficiency

### PT 分类表(§14)

| Provider | Event time | Collection time | Publication | Receive time | 分类 |
|---|---|---|---|---|---|
| Binance Vision | bucket ts(exchange) | =Binance(官方) | 每日归档发布 | n/a | **PT-B**(滞后<1日,bounded) |
| CryptoHFTData | timestamp(交易所快照) | received_time(ns,逐行) | hourly 归档 | received_time | **PT-A** |
| Tardis | exchange ts(文档) | local_timestamp(文档) | 付费下载 | local_timestamp | PT-A 候选(paid) |
| Coin Metrics/CoinGlass/Coinalyze/CoinAPI | UNKNOWN | UNKNOWN | — | — | PT-C/UNKNOWN |

### Recent Window Sufficiency(8h bars;事件数=THEORETICAL UPPER BOUND,OLD INFERENCE 25%,actual=UNKNOWN)

| Window | 8h bars/sym | pooled bars | upper events | OOS(30%) upper | per-sym OOS | prereg pooled≥300 | per-sym≥75 |
|---|---|---|---|---|---|---|---|
| W01 2026-01→now(≈8.8mo) | ≈806 | ≈2418 | ≈605 | ≈181 | ≈60 | ✗ | ✗ |
| W02 2025-07→now(≈14.8mo) | ≈1349 | ≈4047 | ≈1012 | ≈304 | ≈101 | ✓ | ✓ |
| W03 2025-06-28→now(≈14.9mo) | ≈1358 | ≈4074 | ≈1018 | ≈305 | ≈102 | ✓ | ✓ |
| W04 2025-01→now(≈20.8mo) | ≈1904 | ≈5712 | ≈1428 | ≈428 | ≈143 | ✓ | ✓ |
| W05 2024-07→now(≈26.5mo) | ≈2427 | ≈7281 | ≈1820 | ≈546 | ≈182 | ✓ | ✓ |

(W02/W03 = RECENT-PRIMARY;W04 = RECENT-EXTENDED;regime diversity:W02/W03 覆盖 2025H2-2026 区间,regime 多样性 = UNKNOWN/推断偏窄,均为 INFERENCE。)

### OI Semantics

CHD 字段与 Binance fapi openInterestHist 同名同口径(base + USD notional)→ 语义漂移风险最低;
PT-A(received_time)使 entry-known 逐行可证 → 对 H-OI-CASCADE-8H 的 X(t)≤t 要求最强支持。

## 10-12. Provider Decision Matrix / Decision Space

```text
OPTION A(可进 Data-ACQ Gate):CryptoHFTData(PT-A + W02/W03 sufficient + Binance-native)
         或 Binance Vision(官方,sufficient,但 PT-B)
OPTION B:Human 接受 Binance Vision 的 bounded availability semantics(PT-B)
OPTION C:不适用(近期源已找到)
OPTION D:cross-venue —— 不适用(CHD/Binance Vision 均 Binance-native)
注:Tardis = PT-A 候选,但需付费授权(HUMAN_ACTION_REQUIRED),且 data provenance 为第三方采集
```

## 13-16. Governance / Anti-Drift / FZ / Files

```text
hypothesis/prereg/minimum/BBO = 零修改;LOCK/Run/Candidate/Certification = 无
ResearchRunStore = 未连接;Frozen Zone diff = 0;零代码
created_by_this_run = 本报告(唯一写入);NO COMMIT / NO PUSH
临时文件:CHD 小样本 parquet 下载至系统 %TEMP%(非 repository/非 data/),属 semantic probe 允许范围
```

## 17. CLAIM → EVIDENCE Matrix

| Claim | Evidence | Status |
|---|---|---|
| Binance REST openInterestHist 本环境不可达 | fapi 404/geo-block 响应 | FACT |
| Binance REST 文档保留期 ≈30d | 官方文档(provider 文档) | FACT(文档)|
| Binance Vision 近期日文件存在 | 2026-09-23 对象列举+下载(RCS-05/07)| FACT |
| CHD history_start ≈2025-06-28 | S3 月度探测 + 公开页一致 | FACT |
| CHD schema 含 received_time + 双口径 | parquet 实测(510 行) | FACT |
| CHD = Binance REST 直接归档 | 字段同名同口径 + received_time | FACT |
| CHD = PT-A | received_time 逐行存在 | FACT |
| Tardis OI since 2020-05-13 + local_timestamp | 官方文档页抓取 | FACT(文档)|
| Tardis cadence | 二次抓取失败 | UNKNOWN |
| CoinAPI/CM/CG/CA coverage | 403/401/key/文档未命中 | UNKNOWN |
| W02/W03 数据充分(样本上界) | §9 表(INFERENCE) | INFERENCE |
| 实际 eligible event 数 | 无 Acquisition | UNKNOWN |
| Research Run/LOCK/Candidate | 无 | NOT RUN/NONE |
| Production/Frozen Zone | git | UNCHANGED |

## Final Decision

```text
RCS-07 = RECENT_BINANCE_NATIVE_PROVIDER_FOUND
  近期(2025-07→now)Binance-native OI 两个可用来源:
  1. Binance Vision daily metrics(官方;全窗口覆盖;PT-B)
  2. CryptoHFTData hourly archive(2025-06-28 起;PT-A;schema 与 Binance REST 同口径)
  W02/W03 数据充分性 = 条件满足(事件上界达标;actual=UNKNOWN 待采集)
```

## Next Legal Action

```text
Human 在以下分叉中选择(进入 RCS-08 Data-ACQ Gate):
  (i) Provider = CryptoHFTData(PT-A,近期最优)→ 签署 Data-ACQ scope(CHD,2025-06-28→current)
  (ii) Provider = Binance Vision daily(官方,PT-B)→ 签署 Data-ACQ scope 并接受 bounded lag
  (iii) Tardis → 需先 HUMAN_ACTION(付费授权),作为 PT-A 备选
签署后:Acquisition → Normalization → Validation → Persistence → Provenance
  → Fingerprint → leakage-audit → prereg finalization → LOCK readiness(仍不自动 LOCK)
```
