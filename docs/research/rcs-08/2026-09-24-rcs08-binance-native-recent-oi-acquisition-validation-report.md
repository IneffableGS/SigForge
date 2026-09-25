# RCS-08 — CryptoHFTData Binance-native OI Acquisition & Dataset Qualification Report

- Date (UTC): 2026-09-24
- HEAD: `e458222b…`(master, ahead 3)
- Gate: `DEC-RESEARCH-DATA-ACQ-2026-09-24 / GAP-2-OI-HISTORICAL-COVERAGE` = APPROVED(§10.4 已登记)
- ACQUISITION_CUTOFF_UTC = **2026-09-24T12:38:10Z**(冻结,三 symbol 同一 cutoff)

## 1. Executive State

Binance-native OI 全量采集完成(CryptoHFTData,3 symbols,raw 131,028/131,028/130,548 行,
5-min cadence,2025-06-26→2026-09-24)。Normalization / Validation / PT audit / Leakage audit /
Manifest / Dataset fingerprint 全部完成。**8h PT-eligible 事件实际计数低于 prereg minimum**
(pooled OOS:W01 141 / W02 270 / W03 272,均 <300;SOL per-symbol OOS 22–63 <75)
→ **LOCK_READY = FALSE**,blocker = 样本不足(INSUFFICIENT),须 Human Gate 决策。

## 2. Human Gate

§10.4 APPROVED(CryptoHFTData / Binance Futures / 3 symbols / RAW 2025-06-28→cutoff /
primary 2025-07-01→cutoff / 8h / Same-venue / received_time PT)。已逐字段核验 17/17。

## 3-5. Acquisition

```text
provider/endpoint  = CryptoHFTData SDK get_open_interest(binance_futures,hourly parquet,S3 bulk)
cutoff             = 2026-09-24T12:38:10Z(frozen,manifest 内)
raw window actual  = 2025-06-26 12:25 → 2026-09-24 12:55(exchange ts)
rows               = BTC 131,034 | ETH 131,034 | SOL 131,056
persistence        = data/is_oi/raw/<SYM>_open_interest_raw.parquet(append-only,本轮一次性写入)
小样本(2025-06-28→07-05)= PASS(0 dup,0 null,10→5min cadence,recv 自窗口起点)
故障与重试         = SOL 首次 2025-11-06 网络超时 → 重试成功;不改变 cutoff
```

## 6-9. Schema / Timestamp / received_time / PT

```text
schema mapping(原始→canonical,无猜测):
  timestamp → exchange_timestamp(Binance snapshot,UTC ms)
  received_time → received_time(CHD 采集时间,UTC ns)
  sum_open_interest → open_interest(base asset;BTC 计)
  sum_open_interest_value → open_interest_value(USD notional)
availability_delay = received_time - exchange_timestamp:
  min 232s / p50 ≈41.2h / p95 ≈41.6h / p99 ≈41.7h / max ≈42.6h(三 symbol 一致)
PT 解释:CHD 对 Binance 快照的归档 received_time 滞后中位 ≈41h →
  按 PT_POLICY(received_time<=entry_time),边界 t 的 X(t) 取
  "最后一个 received_time<=t 的快照"(通常滞后 ≈41h)——管线已严格执行;
  这是 PT 政策下的数据集语义事实,非 hypothesis 修改。
recv > cutoff 的行:BTC 6 / ETH 6 / SOL 508(全部排除)
```

## 10-12. Normalization / Integrity / Missingness

```text
UTC 统一;数值 canonical;无 fill/interpolation/拼接
duplicate exchange_ts = 0;null = 0
cadence median = 300s,p95 = 300s;>600s 的 gap = 2(每 symbol);max gap = 3300s
coverage:BTC/ETH 至 2026-09-24 12:25;SOL 至 2026-09-22 19:25
  (SOL 末端 508 行 recv>cutoff 被排除 → SOL 有效覆盖早 cutoff ≈2 日,已如实记录)
```

## 13. 8h Feature Construction

边界 = 00/08/16 UTC;OI_8h(t) = 最后一个 (exchange_ts≤t ∧ received_time≤t) 快照;
ΔOI_8h(t)=OI(t)−OI(t−8h);事件 = ΔOI>0 ∧ funding(t)≠0 ∧ sign(funding)≠sign(price_ret_8h)
(funding=Binance 8h 结算;price=Binance 1h close→8h;均 same-venue)。

## 14. Same-Venue Audit

OI = CHD(Binance 快照);Price = Binance(既有 1h klines);Funding = Binance(既有 8h)。
→ SAME_VENUE = PASS(Binance OI + Binance Price + Binance Funding)。CHD 的 Binance-native
由字段同名同口径 + REST 归档机制证实(FACT)。

## 15-16. Actual Event Counts / W01-W03 Sufficiency(INFERENCE:事件频率来自实际计数,非收益)

| Window | pooled events | OOS events | per-symbol OOS | pooled≥300 | per-sym≥75 | 判定 |
|---|---|---|---|---|---|---|
| W01 2026-01→cutoff | 542 | **141** | 57/62/22 | FAIL | FAIL | INSUFFICIENT |
| W02 2025-07→cutoff | 907 | **270** | 101/106/**63** | FAIL | FAIL(SOL) | INSUFFICIENT |
| W03 2025-06-28→cutoff | 910 | **272** | 102/107/**63** | FAIL | FAIL(SOL) | INSUFFICIENT |

IS events:W01 401 / W02 637 / W03 638。事件率实际 ≈13%(低于 25% 先验)。
PT 延迟(≈41h)进一步收紧了 PT-eligible 快照的可用性。

## 17. Regime Coverage

W02/W03 覆盖 2025H2-2026(上升段+回撤段并存,INFERENCE);regime 多样性相对 24mo 契约缩短 → 记录为 Human 决策输入之一,不作优劣判断。

## 18-21. Provenance / Fingerprint / Leakage

```text
manifest  = data/is_oi/manifests/dataset_manifest.json(provider/venue/symbols/cutoff/
            schema mapping/10 个文件 sha256)
fingerprint = 097d9be455d54d599a0e1d42c2a899da885001fd8d134a32a9f3f1a537fcf212
leakage   = data/is_oi/leakage/leakage-audit.json:4083 rows,
            received_time > boundary 的行 = 0 → PASS
PT        = received_time-based,逐行可证(PT-A)
outcome 24h return = 有意未计算(本 Sprint 无 alpha 评估)
```

## 22. Dataset Qualification Matrix

| 维度 | 结果 |
|---|---|
| Gate APPROVED | PASS |
| Cutoff frozen | PASS |
| Small-sample | PASS |
| Schema/received_time/PT semantics | PASS |
| Full acquisition 3/3 symbols | PASS |
| Raw persistence / Normalization | PASS |
| Coverage(缺日/缺口/dup/corrupt) | PASS(2 个 >600s gap,SOL 末端 2 日 recv-cutoff 截断,均已记录)|
| Missingness | 0 null |
| Duplicates | 0 |
| Provenance / Manifest / Fingerprint | PASS |
| Same-Venue | PASS |
| Leakage | PASS |
| W01/W02/W03 样本量 | **FAIL(141/270/272 pooled OOS <300;SOL per-sym <75)** |
| Regime diversity | LIMITED(相对 24mo 契约) |

## 23. LOCK Readiness

**LOCK_READY = FALSE**
```text
BLOCKER = 实际样本不足(INSUFFICIENT):
  pooled OOS events W01=141 / W02=270 / W03=272,均 < prereg minimum 300;
  per-symbol OOS:SOL 22–63 < 75(全部窗口)。
按本 Sprint §22:样本不足 → 只记录 INSUFFICIENT,不得修改 prereg/minimum/事件定义。
```

## 24. CLAIM → EVIDENCE Matrix(核心)

| Claim | Evidence | Status |
|---|---|---|
| Gate APPROVED | contract §10.4 | FACT |
| Cutoff frozen | acquisition_manifest.json | FACT |
| 3 symbols acquired | raw parquet 131,028/131,028/130,548 行 | FACT |
| Schema = 契约 | small_sample_audit + full dataset 列名 | FACT |
| received_time 存在且语义=采集时间 | parquet 列 + delay 统计 | FACT |
| PT 延迟 p50≈41.2h | pt_delay_stats.json | FACT |
| 8h PT-eligible 事件计数 | is_oi_8h_events.parquet + counts json | FACT |
| Leakage PASS | leakage-audit.json(0 violations) | FACT |
| Fingerprint | 097d9be4…f212 | FACT |
| 样本满足 prereg minimum | counts vs 300/75 | FAIL(FACT)|
| LOCK executed | 无 | NOT RUN |
| Research Run | 无 | NOT RUN |
| Production/FZ | git | UNCHANGED |

## 25-29. Anti-Drift / Frozen Zone / Git

hypothesis/prereg/minimum/threshold/BBO = 零修改;ResearchRunStore = 未连接;
Candidate/Certification/Production = 无;Frozen Zone diff = 0;
created = data/is_oi/*(raw/normalized/validation/leakage/manifests/fingerprints)+ 本报告;
HEAD 不变;NO COMMIT / NO PUSH。

## 30. Final Decision

```text
RCS-08 = COMPLETED
LOCK_READY = FALSE
BLOCKER = 实际样本不足(INSUFFICIENT):
  W01 pooled OOS 141 < 300;W02 270 < 300;W03 272 < 300;
  SOL per-symbol OOS 22–63 < 75(全部窗口)
NEXT LEGAL ACTION = Human Gate(不在本 Sprint 权限内):
  (i) 维持 prereg → 数据不足,研究暂不可执行(等待 forward 累积至阈值);
  (ii) Human 批准修订 prereg minimum window / replication 条款(伴随 re-admission);
  (iii) 其他 Human 决定的路径。
LOCK 仍未执行;Research Run 未授权。
```
