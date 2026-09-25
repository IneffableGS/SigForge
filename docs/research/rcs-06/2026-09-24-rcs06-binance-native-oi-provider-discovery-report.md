# RCS-06 — Binance-Native Historical OI Provider Discovery & Data Sufficiency Report

- Date (UTC): 2026-09-24
- HEAD: `e458222b…`(master, ahead 3;worktree 263 = 49 mod / 214 untracked;本轮唯一写入 = 本报告)
- Authorization: 指令显式授权 = read-only bounded discovery + sufficiency assessment(非 Acquisition;`DEC-RESEARCH-DATA-ACQ-2026-09-24` 仍 PENDING_HUMAN)
- 核心结论:**RCS-06 = BINANCE_NATIVE_PROVIDER_FOUND**

## 1. Executive State

Binance 官方公开归档 **data.binance.vision** 的 futures metrics 数据集
(`data/futures/um/daily/metrics/<SYMBOL>/<SYMBOL>-metrics-<date>.zip`)
被证实为 **Binance-native、免费、官方 provenance** 的 OI 历史来源:

```text
BTCUSDT: 2020-09-01 起(HEAD 探测 2020-09=200,2020-06=404)→ ≈72 个月
ETHUSDT: ≤2021-12-01 起(2021-12=200,2021-06=404)      → ≥56 个月
SOLUSDT: ≤2021-12-01 起(同上)                          → ≥56 个月
granularity = 5 分钟(每日 577 行)
schema(2021-01-01 文件实测):
  create_time, symbol, sum_open_interest, sum_open_interest_value,
  count_toptrader_long_short_ratio, sum_toptrader_long_short_ratio,
  count_long_short_ratio, sum_taker_long_short_vol_ratio
sum_open_interest = base-asset 口径(34935.881 BTC @2021-01-01);
sum_open_interest_value = USD notional。5min → 8h ΔOI 聚合无语义损失。
```

三个目标 symbol 全部满足 ≥24mo → **≥3 symbols × ≥24mo 契约可由 Binance-native 源满足**,
无需修改 preregistration,无需跨所(Bybit)数据,无需缩短窗口。

## 2-4. Governance / Repository / Authorization

```text
REAL_TRADING_ELIGIBLE=FALSE;CERTIFIED_CANDIDATE=NONE;REAL_MEASUREMENT_AUTHORIZED=FALSE
PRODUCTION_STRATEGY_AUTHORITY=UNCHANGED;RESEARCH_INFORMATION_REENTRY=APPROVED
DEC-RESEARCH-DATA-ACQ-2026-09-24 / GAP-2 = PENDING_HUMAN(本报告不构成采集授权)
授权范围 = 本指令 §0/§2 的 read-only bounded discovery + sufficiency design
本 Sprint 写入 = 仅本报告;零代码;NO COMMIT/PUSH;Frozen Zone diff=0
```

## 5-10. Provider Findings(逐源 evidence record)

### P1 Coin Metrics(community API)
```text
binance_native = YES(其 market 命名 binance-BTCUSDT-future,官方映射)
oi_available   = YES(metrics 目录含 open_interest)
probe 结果     = community API 返回 403(market-metrics open_interest 为付费层)
access         = ACCESS_REQUIRES_HUMAN_ACTION(付费/合同)
class          = D→(潜在 A,需授权后验证)/ 本轮 UNKNOWN depth
evidence       = community-api.coinmetrics.io/v4/timeseries/market-metrics 403 响应
```

### P2 CoinGlass
```text
oi_available   = YES(文档级;/futures/openInterest/history 端点)
binance_native = YES(按 exchange 参数过滤)
probe 结果     = 无 key 404;本环境无 COINGLASS key
access         = CREDENTIAL_REQUIRED(免费层需注册 → HUMAN ACTION)
depth          = UNKNOWN(文档未明确历史起点)
class          = D
```

### P3 Coinalyze
```text
probe 结果     = 401 Invalid/Missing API key;本环境无 key
oi_available   = 文档级 YES(Binance perp OI history)
depth          = UNKNOWN(intraday retention 需 key 验证;文档警示 datapoint retention 有限)
access         = CREDENTIAL_REQUIRED
class          = D
```

### P4 CryptoHFTData(复核 RCS-05)
```text
binance_native = YES(exchange=binance_futures,官方分发)
3 symbols      = YES
depth          = ≈15mo(2025-07 起,月度二分定位)→ CLASS B(12–<24mo)
schema/parquet = 可 fingerprint;OI 定义字段未验证(需小样本或文档)
class          = B → 进入 Window Feasibility(若被选)
```

### P5 Binance Vision(**本轮决定性发现**)
```text
provider       = Binance 官方公开归档(data.binance.vision)
binance_native = PROVEN(官方一手发布,非第三方聚合)
3 symbols      = PROVEN(BTC 2020-09;ETH/SOL ≤2021-12)
depth          = BTC ≈72mo;ETH/SOL ≥56mo → ≥24mo PROVEN
granularity    = 5min(→8h 聚合)
oi_definition  = sum_open_interest(base)+ sum_open_interest_value(USD)
timestamp      = create_time(bucket 时间,UTC)
when_available = entry-known(官方发布文件,滞后<1 日)
access         = 免费、公开、无 key、HTTP GET
fingerprint    = YES(zip sha256 + manifest,官方文件不可变)
license        = Binance 公开数据条款(标注:正式法律审查 HUMAN REVIEW)
class          = **A — Binance-native / ≥24mo(3/3 symbols)**
```

## 11. Binance-native Provider Matrix

| Provider | Binance OI | BTC | ETH | SOL | 12mo | 15mo | 18mo | 24mo | 8h 可得 | OI Semantics | Timestamp | Reproducible | ToS | Class |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Binance Vision** | YES(官方) | 2020-09 | ≤2021-12 | ≤2021-12 | ✓ | ✓ | ✓ | ✓ | ✓(5min→8h) | base+USD | bucket UTC | YES(官方归档) | HUMAN REVIEW | **A** |
| CryptoHFTData | YES | 2025-07 | 2025-07 | 2025-07 | ✓ | ✓ | ✗ | ✗ | ✓(聚合) | UNKNOWN | 未知 | YES | UNKNOWN | B |
| Coin Metrics | YES(付费层) | 未验证 | 未验证 | 未验证 | ? | ? | ? | ? | ? | 文档未取 | — | YES | RESTRICTED(403) | D |
| CoinGlass | YES(文档) | — | — | — | ? | ? | ? | ? | ✓(1h..1d) | 未验证 | — | ? | UNKNOWN | D |
| Coinalyze | YES(文档) | — | — | — | ? | ? | ? | ? | ✓ | 未验证 | — | ? | UNKNOWN | D |

## 12. Historical Coverage Matrix(仅 Binance Vision,FACT)

```text
BTCUSDT: 2020-09-01 → 2026-09(≈72mo)      [HEAD probe: 2020-09=200, 2020-06=404]
ETHUSDT: ≤2021-12-01 → 2026-09(≥56mo)     [2021-12=200, 2021-06=404]
SOLUSDT: ≤2021-12-01 → 2026-09(≥56mo)     [同上]
精确边界(日内)未二分——对 ≥24mo 判定无影响
```

## 13. Data Sufficiency Assessment(W24–W09;事件数为 INFERENCE)

事件频率先验:ΔOI>0 ≈0.5 × sign(funding)≠sign(price_ret) ≈0.5 → ≈25% 的 8h bar
(INFERENCE,独立性近似)。8h bars/年/symbol ≈1095。OOS = 时间后 30%。

| Window | 3-symbol coverage | expected pooled events | expected OOS | per-symbol OOS | OOS feasibility | regime diversity | replication | Status |
|---|---|---|---|---|---|---|---|---|
| 24mo | 3/3(Binance Vision FACT) | ≈1642 (INF) | ≈493 ✓(≥300) | ≈164 ✓(≥75) | PASS | PASS(BTC 全周期含牛熊;ETH/SOL ≥56mo) | PASS(3/3) | **PASS** |
| 18mo | 3/3 | ≈1232 (INF) | ≈370 ✓ | ≈123 ✓ | PASS | PASS(推断) | PASS | CONDITIONALLY_PASS(regime 实证覆盖缩短) |
| 15mo | 3/3 | ≈1027 (INF) | ≈308 ✓ | ≈103 ✓ | PASS | UNKNOWN | PASS | CONDITIONALLY_PASS |
| 12mo | 3/3 | ≈821 (INF) | ≈246 ✗(<300) | ≈82 ✓ | FAIL(prereg pooled n≥300 不满足) | INSUFFICIENT | PASS | **INSUFFICIENT(需 prereg 修改)** |
| 9mo | 3/3 | ≈616 (INF) | ≈185 ✗ | ≈62 ✗(<75) | FAIL | INSUFFICIENT | FAIL | **INSUFFICIENT** |

结论:**W12/W09 会触发 prereg minimum 失败**——若未来被迫用 <15mo 窗口,
必须经 Human Gate 修改 prereg(不是本 Sprint 权限)。Binance Vision 路径下无需任何窗口修订。

## 14. Same-Venue Semantic Audit

```text
Binance Vision 路径:IS-OI = Binance(官方)+ IS-OHLCV = Binance(既有 6y 数据)
                   + IS-FUNDING = Binance(既有 6y 数据)
→ SAME-VENUE = 全部满足(preferred semantic baseline 自然成立)
对比:Bybit 路径(Options D)= OI 与 price/funding 跨所 → 降级为独立 cross-venue hypothesis
```

## 15. OI Definition Audit

Binance Vision:`sum_open_interest`(base asset)+ `sum_open_interest_value`(USD notional)双口径并存,且为 Binance 官方发布 → 定义无歧义、无跨源拼接;`sign(ΔOI_8h)` 对 base 口径直接成立。 CONDITIONAL_PASS 升级为 **PASS(口径明确)**;正式确认仍以 dataset 级 leakage/semantic audit 收尾(PENDING,待采集)。

## 16. Timestamp / Lookahead

`create_time` = Binance 官方 bucket 时间(UTC,5min);无 received-time 混淆(官方归档);
X(t) 仅用 ≤t;holding-window funding 仅作 outcome。contract-level lookahead audit = PASS;
leakage-audit.json = PENDING(待 dataset)。

## 17. Provenance / Reproducibility

官方归档文件不可变、按日命名、可 sha256 → manifest/fingerprint 管线可直接复用(oi_unit 先例)。
Coin Metrics/CoinGlass/Coinalyze:provenance 良好但 access 受限(403/401/key)→ ACCESS_REQUIRES_HUMAN_ACTION。

## 18. License / ToS

Binance Vision 公开数据条款:HUMAN/LEGAL REVIEW REQUIRED(本 Sprint 不做法律判断,标 UNKNOWN)。
CHD ToS:UNKNOWN。Coin Metrics:CUREMENT 付费 → HUMAN ACTION。

## 19. CLAIM → EVIDENCE Matrix

| Claim | Evidence | Status |
|---|---|---|
| Gate remains PENDING | contract §10.4 原文 | FACT |
| Binance Vision metrics 存在且 Binance-native | data.binance.vision HEAD 200 + 文件 schema 实测 | FACT |
| BTC depth ≈72mo | 2020-09-01=200 / 2020-06-01=404 | FACT |
| ETH/SOL depth ≥56mo | 2021-12=200 / 2021-06=404 | FACT |
| OI 双口径字段 | 2021-01-01 CSV header 实测 | FACT |
| 5min granularity | 每日 577 行实测 | FACT |
| W12/W09 触发 prereg minimum 失败 | §13 推导(INFERENCE:事件频率先验) | INFERENCE |
| Coin Metrics OI = 付费层 | community API 403 | FACT |
| CoinGlass/Coinalyze 需 key | 404/401 实测,env 无 key | FACT |
| CHD ≈15mo | RCS-05 月度二分(复用) | FACT |
| Research Run/LOCK/Candidate | 无 | NOT RUN/NONE |
| Production/Frozen Zone | git | UNCHANGED |

## 20. Human Decision Space(§19 框架)

```text
OPTION A: Binance-native ≥24mo(已证:Binance Vision)
          → prereg 不变;进入 Data-ACQ Gate 签署 → Acquisition → LOCK → Run
OPTION B: Binance-native 12–24mo(CHD ≈15mo)
          → Data Sufficiency Gate(§13 显示 W15 CONDITIONALLY_PASS)
OPTION C: 维持 closed(若拒绝上述)
OPTION D: Bybit cross-venue → 独立新 hypothesis(非 canonical)
NOT REQUIRED: 修改 24mo —— OPTION A 下 prereg 零修改
```

## 21-23. RCS Anti-Drift / Frozen Zone / Files

scope 扩大=NO;abstraction=NO;ResearchRunStore=NO;hypothesis/prereg/minimum/BBO 修改=NO;
Certification/Production/Execution=NO;Frozen Zone diff=0;created=1(本报告);NO COMMIT/PUSH。

## 24. STOP / Blockers

无新增 blocker。既有 blocker:`DEC-RESEARCH-DATA-ACQ-2026-09-24` 仍 PENDING_HUMAN
(签署后 acquisition 方可启动;Gap-2 已被本报告的事实解决)。

## 25. Final Decision

```text
RCS-06 = BINANCE_NATIVE_PROVIDER_FOUND
  Provider = Binance Vision(官方归档,metrics 数据集)
  覆盖     = BTC ≈72mo;ETH/SOL ≥56mo;3/3 symbols;≥24mo PROVEN
  Same-venue policy = 可全部 Binance-native(OI+price+funding)
  数据充分性 = W24 全维 PASS(prereg 零修改)
```

## 26. Next Legal Action

```text
1. Human 签署 DEC-RESEARCH-DATA-ACQ-2026-09-24(scope = Binance Vision metrics,
   3 symbols,5min→8h 聚合;并确认 SAME-VENUE SEMANTIC POLICY = Binance 全源);
2. 签署后下一 Sprint(RCS-07):Acquisition → Normalization → Validation →
   Persistence → Provenance → Fingerprint → Leakage audit → prereg finalization
   → LOCK readiness(仍不自动 LOCK);
3. ToS 正式审查作为签署前置项(HUMAN REVIEW REQUIRED)。
```
