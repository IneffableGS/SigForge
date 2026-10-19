# HG-1 ATTEMPT #5 (r7) — REAL MEASUREMENT EXECUTION RECORD

> **Type:** Execution record of one human-authorized real measurement attempt (venue truth, un-rewritten)
> **Date (UTC):** 2026-09-26T05:50:38Z → 05:50:55Z · **Local (Asia/Shanghai):** 2026-09-26
> **Authorization:** Human token `APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER` (2026-09-26, after r7)
> **Declaration:** r7 · `84e4e57e97fb902a25be4e750a9e96180ef170189c99a5dad8c6fc4c84fbf045`
> **authorization_id:** HG-1-SOLUSDT-5 · window 2026-09-26T05:50:00Z → 2026-09-27T05:50:00Z（exactly 24 h）
> **Terminal state:** `SUCCESS — EconomicSample COMPLETE / CanonicalSequence COMPLETE`
> **Labels:** FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER
> **Filename note:** this file uses the path named by the round instruction; the execution date is 2026-09-26 UTC.

## 1. Authorization（逐字使用，未修改任何字段）

```text
FACT authorization_id = HG-1-SOLUSDT-5
FACT window_start_utc = 2026-09-26T05:50:00Z · window_end_utc = 2026-09-27T05:50:00Z
     span = 1 day, 0:00:00 → exactly 24 h（前一次授权的 23h20m 已被人工修正）
FACT direction = LONG · maximum_notional = 50 · maximum_capital = 50 · attempt_cap = 1 ·
     valid_sample_target = 1 · maximum_concurrent_open_measurement = 1
FACT procedure = bm-economic-edge-roundtrip-v1 · research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1
FACT hypothesis_mapping_fingerprint = 1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234
FACT symbol = SOLUSDT · account_scope = FUT-ACCT-SCOPE-1
FACT BBO policy = arrival-BBO required · freshness <= 1000 ms · clock = local_receive_time ·
     no synthetic/fallback quote
FACT supersedes = HG-1-SOLUSDT-4 · approved_by = Lyn · approved_at_utc = 2026-09-26T05:41:00Z
FACT ORDER CONFIRMATION TOKEN supplied verbatim
```

## 2. Declaration (r7)

```text
FACT 由既有 canonical writer 生成（未手改 JSON）：
     scripts/bm_edge_futures_declaration_write.py --write
FACT file: docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-7.json
FACT file sha256   = f3d347ec508a5c93309f66c8d4e264db11fcb03dad7035043e61dda673254deb
FACT t4_fingerprint = 84e4e57e97fb902a25be4e750a9e96180ef170189c99a5dad8c6fc4c84fbf045
FACT 独立校验：dataset_declaration_fingerprint 重算 == 存储值 · verify_dataset_declaration = True（无 reasons）
     · validate_declaration(at window start) = PASS（SOLUSDT / HG-1-SOLUSDT-5 / LONG / 50-50 / attempt_cap 1 / 24.0 h）
     · mapping 精确匹配 · supersedes r6 = b66ceec1…5d6e
FACT r7 ≠ r6：fingerprint / authorization_id / window 三者皆不同；r1–r6 文件 sha256 未变
```

## 3. Preflight（订单之前，全部只读）

```text
FACT credentials = SET · canTrade = True · wallet 119.87086220 · available 119.87086220
FACT dualSidePosition(HEDGE) = True · margin mode = CROSS · leverage = 20（真实只读观测）
FACT SOLUSDT LONG positionAmt = 0.00 · SHORT positionAmt = 0.00 → FLAT
FACT venue filter SOLUSDT：status TRADING · minNotional 5 · minQty 0.01 · step 0.01
FACT canonical --preview-only（05:50Z，窗口已开启）：
     declaration_fingerprint 84e4e57e…f045 · authorization HG-1-SOLUSDT-5 · direction LONG
     runtime base_url = https://fapi.binance.com (MAINNET) · reference_price 120.6600
     quantity 0.41（step 0.01 / minQty 0.01）· estimated_notional 49.470600 USDT ≤ cap 50
     entry MARKET(HEDGE) / exit MARKET reduce-only(HEDGE) · attempt 1/1 · window OPEN
     STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED / NO ORDER SUBMITTED / NO ORDER ENDPOINT CALLED
```

## 4. B1 — protocol metadata（真实观测，非默认值）

```text
FACT /fapi/v2/account + /fapi/v1/positionSide/dual + /fapi/v2/positionRisk 观测结果：
     futures_permission = OBSERVED · position_mode = OBSERVED（HEDGE）·
     margin_mode = OBSERVED（CROSS）· leverage = OBSERVED（20）
FACT FuturesMeasurementLifecycle._protocol_reasons() == ()   ⇒ 三条 UNOBSERVED 已消失
FACT 执行内 resource/observation 记录写入 evidence.local_resources（见 §6）
```

## 5. Resource Guard

```text
FACT guard_local_resources(store_path=data/orderbook_timeseries.db) = PASS（订单之前）
     min_free_bytes 268435456 · temp_free_bytes 9968807936（≈9.28 GiB）· 1 MiB write+fsync+delete PASS
     store_dir data 可写 · store_quick_check = ok
FACT 守卫未被修改、未被绕过、阈值未降低
```

## 6. BBO（arrival-BBO，两腿齐全）

```text
FACT 一次连续有界捕获覆盖 ENTRY→EXIT：655 valid_observations · invalid 0 · duplicates 0 ·
     gaps 0 · disconnects 0 · reconnects 0 · stopped_by_signal true · source_class REAL_VENUE_MARKET_STREAM
FACT ENTRY：observation d9ee9c787d46bba23b4d71f224b7247f · fill 3554309553
     bid/ask 120.6500 / 120.6600 · arrival_age_ms 970.119（< 1000）· clock local_receive_time ·
     source REAL_VENUE_MARKET_STREAM@binance_usdm:bookTicker · observation_missing false
FACT EXIT ：observation e8e14e70fb10a10699b2a019498ccd55 · fill 3554309558
     bid/ask 120.6500 / 120.6600 · arrival_age_ms 3.072 · clock local_receive_time ·
     source REAL_VENUE_MARKET_STREAM@binance_usdm:bookTicker · observation_missing false
FACT 未使用历史/合成/回退报价；两腿均绑定真实 venue 流观测
```

## 7. Entry

```text
FACT order_id 244570737527 · trade_id 3554309553 · BUY / LONG · 0.41 SOL @ 120.6600
     quoteQty 49.470600 USDT · commission 0.02473530 USDT · realizedPnl 0
     venue time 1790401839278 ms = 2026-09-26T05:50:39.278Z
FACT projection probe = VERIFIED（rows_checked 1）· arrival-BBO 见 §6
```

## 8. Exit

```text
FACT order_id 244570740815 · trade_id 3554309558 · SELL / LONG (reduce-only, HEDGE) · 0.41 SOL @ 120.6500
     quoteQty 49.466500 USDT · commission 0.02473325 USDT · realizedPnl -0.00410000
     venue time 1790401840969 ms = 2026-09-26T05:50:40.969Z
FACT entry quantity == exit quantity（0.41 == 0.41）
```

## 9. Funding（B2）

```text
FACT funding window 取自两条已对账腿，并按 venue 1 ms 分辨率向外量化：
     entry 2026-09-26T05:50:40.200000Z → exit 2026-09-26T05:50:41.861000Z（半开 [entry, exit)）
FACT FundingProvenanceOutcome(status='NONE_OBSERVED', classification=OBSERVED,
     source='BINANCE_REALIZED_INCOME_WINDOW', amount_usdt=0, event_ids=(), reasons=())
FACT 覆盖被证明完整；窗口内无 funding event ⇒ 既有 contract 定义的"权威说零"（不是猜测、不是残差推导）
FACT 未使用 wallet delta / residual PnL / 旧 evidence
```

## 10. Fees / PnL / Flatten / Reconciliation

```text
FACT fees = 0.02473530（entry）+ 0.02473325（exit）= 0.04946855 USDT
FACT realized PnL = -0.00410000 USDT · funding = 0
FACT flatten_report = None ⇒ 正常 reduce-only exit 已使仓位归零，**未发送第二笔 close order**
FACT 独立扁平验证：FlatVerificationOutcome(status='FLAT', quantity=0, observed_at 2026-09-26T05:50:52.851745Z)
FACT wallet 119.87086220（preflight）→ 119.81729365（执行后）· delta = -0.05356855
     对账：-0.00410000（realized PnL）- 0.04946855（fees）+ 0（funding）= -0.05356855  EXACT MATCH
FACT final position：SOLUSDT LONG positionAmt 0.00 · SHORT positionAmt 0.00 · uPnL 0.00000000 → FLAT
```

## 11. EconomicSample

```text
FACT state = COMPLETE · provenance = REAL_EXCHANGE_FILL
FACT economic_sample_id = 3613f721f54c614dfc4719e0e77cd2665f0f72c682b0d871e398438b5f526ed7
     （由持久化 payload 经 canonical contract 重新校验得到；identity 可复现）
FACT entry_notional = 49.470600 · fee = 0.04946855 · funding = 0
     gross_pnl = -0.004100 · net_pnl = -0.05356855 · net_bps = -10.828361
FACT lifecycle_identity = {symbol SOLUSDT, side long, entry_components [3554309553],
     exit_components [3554309558], grouping runtime-fill-pairing-v1}
FACT dataset_identity_fingerprint = 6387afe9…346a3d · hypothesis_identity_fingerprint = 1399e22d…3234 ·
     lock_sha256 = 186baa8b…ec035 · economic_unit_version = hg09-economic-unit-v1
FACT research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1 · reason_code 为空
```

## 12. CanonicalSequence

```text
FACT blocked = false · block_reasons = []
FACT sequence_id = sequence_fingerprint = 15a5e87ba6488473f09dd78676c8b90a19d500e9e5e883e8f05db5d2b38fdf17
FACT is_canonical = True · samples = 1 · ordering_version = entry-exit-sample-v1
FACT event_partition_proof：total_source_events 2 · consumed_events 2 · excluded 0 · orphan 0 · duplicated []
FACT research_run_id = b1936d1628b1b1511dab48e87728f258ba826592c65e6d11d1d9e29470f36677
FACT 序列内 sample 的 economic_sample_id 与 §11 完全一致（identity 稳定）
```

## 13. Attempt / Evidence Ledger

```text
FACT attempts.jsonl（append-only，共 17 行）中 HG-1-SOLUSDT-5#1：
     RESERVED  2026-09-26T05:50:38.782640Z
     SUBMITTING 2026-09-26T05:50:38.784184Z（consumed=true，提交边界）
     SUBMITTED  2026-09-26T05:50:39.489210Z（exchange_order_id 244570737527）
     COMPLETE   2026-09-26T05:50:55.335730Z
FACT consumed_count(r7 fingerprint, HG-1-SOLUSDT-5) = 1 / cap 1（attempt 用尽，第二次测量被机器拒绝）
FACT evidence.jsonl 新增 1 条：kind futures_measurement_attempt_evidence · status COMPLETE_SAMPLE ·
     research_run_id b1936d16…6677 · economic_sample + canonical_sequence 均非空 ·
     safety = {frozen_zone NOT_TOUCHED, real_measurement_authorized true, real_trading_eligible false} ·
     projection_probe VERIFIED · local_resources 已记录 · recorded_at_utc 2026-09-26T05:50:54.766160Z
FACT Attempt #5 只出现一次；r1–r6 的 ledger 行未被改写或删除
```

## 14. Verification

```text
FACT 定向测试 250 passed（HG-1 live branch / funding coverage / declaration runner+writer /
     measurement evidence / attempt ledger / resource guard / hg12d lifecycle consumption /
     economic producer gate / hg13 contracts / hg01 boundary / governance frozen_zone + architecture_boundary）
FACT declaration：fingerprint 重算 PASS · verify_dataset_declaration PASS ·
     validate_declaration PASS · supersession PASS · attempt ledger PASS（r6 1/1、r7 0/1 → 执行后 1/1）
FACT EconomicSample / CanonicalSequence identity 由持久化 payload 重算得到，且 sample identity 跨 round-trip 稳定
FACT git diff --check = clean · Frozen Zone = ZERO-DIFF ·
     REAL_TRADING_ELIGIBLE = FALSE（未修改）· production strategy registry = {"records": []}
FACT 未创建 Candidate / CertificationDecision / ProductionStrategyAuthority / StrategyDecision /
     TradeIntent / C07 / C08；data/canonical 仍不存在
FULL pytest = NOT RUN（本轮只运行直接相关验证）
```

## 15. Final State

```text
HG-1 ATTEMPT #5 = SUCCESS
EconomicSample = COMPLETE（3613f721…6ed7）
CanonicalSequence = COMPLETE / persisted（15a5e87b…df17）
final position = FLAT · wallet reconciliation = EXACT · funding provenance = complete ·
BBO provenance = complete（两腿）· fees = observed
REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY
Certification = unchanged（未触及）
```

```text
NOT CLAIMED: CERTIFIED · Candidate · Production Strategy Authority · REAL_TRADING_ELIGIBLE promotion ·
             production strategy readiness. HG-1 measurement success is a measurement substrate fact only.
```
