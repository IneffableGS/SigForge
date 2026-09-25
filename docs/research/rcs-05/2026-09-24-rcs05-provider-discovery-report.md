# RCS-05 — External OI Provider Discovery & Gap-2 Evidence Report

- Date (UTC): 2026-09-24
- HEAD: `e458222b53bb6f26913bd720153457ba437afb7e`(master, ahead 3;worktree 262 = 49 mod / 213 untracked,本轮新增本报告)
- Authorization: 本 Sprint 指令显式授权 = bounded、只读、外部 provider discovery(非 Acquisition;`DEC-RESEARCH-DATA-ACQ-2026-09-24` 仍 PENDING_HUMAN)
- Probe budget: 每候选 ≤1 metadata/schema + ≤1 coverage + ≤1 depth + ≤1 semantic probe;连接失败重试不计证据槽

## 1. Executive Summary

五个候选源的有界探测完成。**唯一证实满足 H-OI-CASCADE-8H 最低数据契约(≥3 symbols × ≥24mo)的是 Bybit 公开 OI history(BTC/ETH/SOL,4h,已走查至 ≈28.5 个月前仍未触底)**。CryptoHFTData 存在 OI 数据集(881 symbols 含三目标)但深度 ≈15 个月(<24mo)。Gate 合同统计深度 >180d 已证实但 24mo 未证。OKX 历史端点仅近期数据。Binance 不可达+30d 限制。Bitget 不可达。Path B = SUPPORTED(经 Bybit,附带跨所语义条件);Path C = 仅在与 CHD/短窗组合时才相关。

## 2-3. Governance / Repository Baseline

```text
REAL_TRADING_ELIGIBLE=FALSE;CERTIFIED_CANDIDATE=NONE;REAL_MEASUREMENT_AUTHORIZED=FALSE
PRODUCTION_STRATEGY_AUTHORITY=UNCHANGED;RESEARCH_INFORMATION_REENTRY=APPROVED
DEC-RESEARCH-DATA-ACQ-2026-09-24 = PENDING_HUMAN(本报告 ≠ 授权)
H-OI-CASCADE-8H prereg draft = unchanged;H-BBO-CD = unchanged;ResearchRunStore = 未连接
本 Sprint 写入 = 仅本报告;零代码;NO COMMIT/PUSH
```

## 4. Discovery Scope

P1 = CryptoHFTData(最完整验证);P2..P5 = Bybit / OKX / Bitget / Gate(既有能力+决策包候选);未做开放式互联网搜索。

## 5. P1 CryptoHFTData Detailed Findings

```text
oi_historical_available = YES(FACT:REST /v1/symbols 返回 data_type=open_interest,881 symbols 含 BTC/ETH/SOL;S3 对象 binance_futures/<date>/<hh>/BTCUSDT_open_interest.parquet[.zst] 实际存在)
supported_exchange      = binance_futures 已验证(其余未探测)
granularity             = 对象按日/小时分片;内部粒度未验证(UNKNOWN)
oi_definition           = UNKNOWN(需官方 schema 文档;本次未取得)
historical_depth        = 最早 ≈2025-06/07(月度二分:2025-07-01 PRESENT,2025-06-01 ABSENT)→ ≈15 个月
coverage_requirement    = FAIL(<24mo)
fingerprint_possible    = YES(S3 + sha256,先例:现有 CHD manifest 管线)
api_access              = API key 必需(S3 bulk;本环境 key 已配置;live no-key 通道无 OI 深度路径)
research_use/license    = UNKNOWN(未取得 ToS)
```

Q1 有 OI 数据集=YES;Q4 ≥3sym×≥24mo=**NO(≈15mo)**;Q12 若采用须重新登记 IS-OI provider=YES(原则)。

## 6. P2..P5 Other Candidate Findings

### P2 Bybit(public REST v5 /v5/market/open-interest)
```text
oi_historical_available = YES
symbols                 = BTCUSDT/ETHUSDT/SOLUSDT 全部探测确认(ETH 811,175 ETH;SOL 5,890,457 SOL —— base-asset 口径)
granularity             = 4h(intervalTime;亦支持 5min..1d)
oi_definition           = base asset( BTC 计;singleOpenInterest=单边)
historical_depth        = 走查 26 页(200 行/页)全部满页,最早 2024-05-10(≈28.5mo)仍未触底 → **≥24mo PROVEN,实际上界未知**
timestamp_semantics     = bucket ts(ms,UTC)
when_available          = entry-known(bucket 收盘后可得)
provenance/fingerprint  = 公开 REST,可复现、可哈希 → YES
api_access/cost         = 免费、无 key、限速公开
```

### P3 OKX(/api/v5/rubik/stat/contracts/open-interest-history)
```text
endpoint 可用(200);rows 含三种口径:contracts / base(BTC) / USD notional(语义文档价值高)
historical_depth = FAIL(before 参数被忽略,仅返回近期窗口;深度 <24mo)
```

### P4 Bitget
```text
/api/v2/mix/market/history-open-interest = ConnectTimeout ×2 → UNKNOWN(本环境不可达)
```

### P5 Gate(contract_stats)
```text
已证深度:走查至 2026-01-12(≈8.4mo)仍未 EMPTY → >180d PROVEN,≥24mo UNPROVEN
OI definition = contracts 数(与 Bybit base-asset 不同)
结论:可继续有界分页确定真实深度(≈21 页);本 Sprint 预算已用尽
```

### Binance
```text
451 不可达(环境 FACT)+ openInterestHist ≈30d(文档)→ FAIL
```

## 7. Provider Comparison Matrix

| Provider | OI hist | 3sym | ≥24mo | OI 定义 | when_available | 免费 | Fingerprint | Research Ready |
|---|---|---|---|---|---|---|---|---|
| **Bybit v5** | YES | YES | **YES(≥28.5mo proven)** | base asset | entry-known | YES | YES | **YES(契约层)** |
| CryptoHFTData | YES | YES | **NO(≈15mo)** | UNKNOWN | 未知 | key(已有) | YES | NO |
| Gate contract_stats | YES | 1sym 验证 | UNKNOWN(≥8.4mo proven) | contracts | entry-known | YES | YES | UNKNOWN |
| OKX rubik | YES(近期) | — | NO | contracts/base/USD | entry-known | YES | YES | NO |
| Binance | NO(30d+451) | — | NO | base asset | — | — | — | NO |
| Bitget | 不可达 | — | UNKNOWN | — | — | — | — | UNKNOWN |

## 8. OI Semantic Compatibility(对 H-OI-CASCADE-8H)

- 假设仅用 sign(ΔOI_8h):对正比缩放不变 → Bybit(base asset)与 Gate(contracts)的符号语义均兼容(CONDITIONAL_PASS)。
- **跨所警告(HUMAN DECISION INPUT)**:Bybit OI = Bybit perp 持仓;若 outcome/funding 用 Binance 数据,存在跨所 basis 混淆。一致做法 = Bybit OI + Bybit price/funding(全部为 Bybit 数据集,须按 §3 重新登记 provider);或等待 Gate/Binance 同源深度。
- OKX 三口径输出对"OI 定义文档化"有参考价值。

## 9. Historical Coverage(汇总)

Bybit ≥28.5mo(boundary 未触底)/ CHD ≈15mo(边界已定位)/ Gate ≥8.4mo(boundary 未触底)/ OKX <24mo / Binance 30d / Bitget UNKNOWN。

## 10. Timestamp / Lookahead

所有可用源均为 bucket/snapshot UTC ts;X(t) 仅含 ≤t 信息 → when_available=entry-known 成立;leakage-audit.json 仍待真实 dataset 生成后出具(PENDING)。

## 11. Provenance / Licensing / Access

Bybit:免费公开、无需 key、provenance 可完整记录。CHD:key 已配置、license/ToS UNKNOWN(签署前须核)。Gate:免费公开。Bitget:不可达。

## 12. Fingerprint Feasibility

全部可哈希(REST JSON / S3 parquet);先例管线已存在(basis/oi manifest)。

## 13-15. Path B / C / B+C Analysis

```text
B = SUPPORTED —— Bybit 单一 provider 即满足 ≥3sym×≥24mo;附带两个 Human 决策点:
     (i) price/funding 同源(Bybit)vs 混源(Binance)的语义选择;
     (ii) IS-OI provider 重新登记(Bybit)+ Gate/BBO 门槛不变
C = NOT_REQUIRED(若选 Bybit);CONDITIONALLY_REQUIRED(若选 CHD,须把 24mo 降为 ≈15mo
     —— 构成 prereg 修改,且降低 regime 多样性)或(若选 Gate,须先完成深度走查)
B+C = 无必要组合(除非 Human 选择 CHD 或 Gate 深度最终 <24mo)
```

## 16. Human Decision Inputs

1. Provider 选择(唯一满足契约者 = Bybit;是否接受换所数据语义);
2. OI+price+funding 是否同源;
3. 若选 CHD/Gate:是否修订 prereg 最低窗口;
4. 无论何选:IS-OI provider 重新登记 + Acquisition Contract 冻结后方可 LOCK。

## 17. CLAIM → EVIDENCE Matrix

| Claim | Evidence | Status |
|---|---|---|
| CHD OI dataset exists | /v1/symbols(open_interest,881)+ S3 对象列举 | FACT |
| CHD depth ≈15mo | 月度二分探测(2025-07 PRESENT/2025-06 ABSENT) | FACT |
| Bybit depth ≥28.5mo | 26 页满页走查,earliest 2024-05-10,cap 先于 boundary | FACT |
| Bybit 3sym coverage | BTC/ETH/SOL 请求各返回数据 | FACT |
| Bybit OI 定义 = base asset | response 值量纲(BTC 计) | FACT |
| Gate depth >180d | 走查至 2026-01-12 未 EMPTY | FACT |
| OKX depth <24mo | before 参数被忽略 | FACT |
| Bitget 不可达 | ConnectTimeout ×2 | FACT |
| Research Run / LOCK / Candidate | 无 | NOT RUN / NONE |
| Production/Frozen Zone | git/FZ | UNCHANGED |

## 18-19. RCS Anti-Drift / Frozen Zone

scope 扩大=NO;abstraction=NO;ResearchRunStore=NO;hypothesis/prereg/minimum-sample/BBO 修改=NO;Certification/Production/Execution=NO;Frozen Zone diff=0。[FACT]

## 20. STOP Conditions

未触发。采集、collector、LOCK、Run 均未发生(指令边界内仅 discovery)。

## 21. Final Decision

```text
RCS-05 = COMPLETED
  B = SUPPORTED(Bybit;条件 = 跨所语义选择 + provider 重新登记)
  C = NOT_REQUIRED(Bybit 路径)/ CONDITIONALLY_REQUIRED(CHD/Gate 路径)
  B+C = 无必要
  HUMAN DECISION REQUIRED(见 §16)
```

## 22. Next Legal Action

```text
Human: 依据本报告选择 provider 与语义路径,更新 §10.4 Decision Record
(APPROVED + provider + 范围);随后下一 Sprint 按契约 §3/§3.1 执行
Acquisition → … → Fingerprint → LOCK readiness(仍不自动 LOCK)
```
