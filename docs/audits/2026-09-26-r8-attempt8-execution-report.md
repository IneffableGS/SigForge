# R8 Attempt #8 — Controlled Real Measurement Execution Report

> **Type:** Real measurement attempt execution evidence（measurement plane）
> **Date (UTC):** 2026-09-26 · **HEAD:** `2f0a757f52340dee6fa0b2fb61c700efb2780c1d`（执行前）
> **Human decisions applied:** `D1 = B` · `D15 = APPROVE` · `D14 = FAIL_CLOSED`
> **Predecessors:** `docs/audits/2026-09-26-human-gate-production-convergence.md` ·
> `docs/audits/2026-09-26-development-stage-1-closure.md` ·
> `docs/governance/2026-09-26-production-execution-authorization-decision.md`
> **Labels:** FACT / VERIFIED / UNKNOWN（anti-drift protocol）
> **本轮性质:** ONE authorized real measurement attempt（真实资金 measurement）；非 production execution

---

## 1. Baseline（执行前核验）

```text
FACT HEAD = 2f0a757f52340dee6fa0b2fb61c700efb2780c1d · master · ahead 36（执行前）
FACT workspace：tracked 变更 = 0 · Frozen Zone = ZERO-DIFF · git diff --check clean
FACT REAL_TRADING_ELIGIBLE（production，derived）= FALSE（8/8 条件未满足）
FACT Production Strategy Authority = EMPTY（{"records":[]}）
FACT now_utc（执行前）= 2026-09-26T15:56Z
FACT 本轮 Human Decision（由本轮指令明确给出）：
     D1  = B（MeasurementResult 不作为 Candidate admission shortcut）
     D15 = APPROVE（RESUME R8 FROM ATTEMPT #8）
     D14 = FAIL_CLOSED（P5 不 reopen / 不 WAIVE / 不改语义）
```

---

## 2. R8 declaration / authorization / window（精确绑定核验）

```text
FACT declaration = docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-8.json
FACT declaration_fingerprint（t4）= 9e310de3402245114493a2b7e1216426aca1b2b5a74f551b5c1f30c25310c9d3
FACT authorization_id = HG-MQ-MEASUREMENT-2026-09-26-R8
FACT scope：symbol SOLUSDT · direction LONG · maximum_notional 50 · maximum_capital 50 ·
     account_scope FUT-ACCT-SCOPE-1 · attempt_cap 55 · valid_sample_target 49 ·
     maximum_concurrent_open_measurement 1
FACT window = 2026-09-26T09:00:00Z → 2026-09-27T09:00:00Z（执行时仍开窗）
FACT research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1 · lock 186baa8b… · identity 7385dcc3…
FACT mapping/dataset：hypothesis_mapping_fingerprint 1399e22d… ·
     dataset_identity_fingerprint 6387afe9…（与既有 R8 snapshot 一致）
FACT 未扩大任何范围：symbol / notional / capital / account / window / attempt_cap 均沿用既有授权
（本轮无需新建或修改 authorization）
```

---

## 3. Attempt Ledger（执行前 / 执行后）

```text
FACT 执行前：attempts.jsonl = 45 行 · 12 个不同 attempt key · **无任何 #8 行**
     ⇒ Attempt #8 = NOT EXECUTED / NOT CONSUMED
FACT 执行后：attempts.jsonl = 49 行（#8 追加 4 行状态迁移）
     #8 = RESERVED(consumed false) → SUBMITTING(consumed true) → SUBMITTED(consumed true) →
          COMPLETE(consumed true)
FACT consumed 边界语义未被改变：entry submission 越界即 consumed；
     RESERVED 不消耗；无删除 / 无 reset / 无 replay
FACT R8 campaign 记账：distinct consumed attempts（R8 授权域）= 8 · 本轮未再执行第 9 次
```

---

## 4. Preflight（READ-ONLY；未下单、未调用 order 端点）

```text
FACT 使用 canonical entrypoint：
     python scripts/bm_edge_futures_declaration_execute.py --declaration <r8> --preview-only
     （默认 preview-only；人类确认字符串在任何 credential/network 工作之前校验）
FACT preview 结果（真实读取）：
     declaration            = …/hg1-solusdt-roundtrip-8.json
     declaration_fingerprint= 9e310de3402245114493a2b7e1216426aca1b2b5a74f551b5c1f30c25310c9d3
     authorization_id       = HG-MQ-MEASUREMENT-2026-09-26-R8
     runtime base_url       = https://fapi.binance.com（MAINNET）
     symbol                 = SOLUSDT（status TRADING · USDT-M PERPETUAL）
     reference_price        = 121.8800（/fapi/v1/ticker/price）
     direction              = LONG
     quantity               = 0.41（step 0.01 · minQty 0.01）
     estimated_notional     = 49.970800 USDT（cap 50）
     entry / exit order     = MARKET（HEDGE）/ MARKET reduce-only（HEDGE）
     window                 = 2026-09-26T09:00:00Z → 2026-09-27T09:00:00Z（开窗）
FACT preview 输出末尾确认：NO ORDER SUBMITTED / NO ORDER ENDPOINT CALLED
FACT credential 来源：.env（BINANCE_MAINNET_API_KEY/SECRET 与 BINANCE_API_KEY/SECRET 均存在；
     值未打印、未写入任何 artifact）
```

---

## 5. Attempt #8 identity 与执行

```text
FACT 执行命令（canonical runner，唯一 entrypoint）：
     python scripts/bm_edge_futures_declaration_execute.py
       --declaration …/hg1-solusdt-roundtrip-8.json
       --execute --order-confirmation "APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER"
FACT attempt_id      = HG-MQ-MEASUREMENT-2026-09-26-R8#8
FACT research_run_id = b1936d1628b1b1511dab48e87728f258ba826592c65e6d11d1d9e29470f36677
FACT sample_state    = COMPLETE
FACT 生命周期（真实时序，UTC）：
     BBO capture start        15:57:32.102（capture_id arrival-bbo-SOLUSDT，单一有界 capture）
     entry fill（venue time）  15:57:47.457  local 15:57:48.580
     exit  fill（venue time）  15:57:49.712  local 15:57:51.655
     capture stop（最后本地接收）15:57:52.117
     flat verification        15:58:02.086（is_flat = True，quantity 0）
FACT 未使用第二 execution chain / 未调用 legacy sample1 chain / 未绕过 attempt ledger ·
     BBO capture · F3 · evidence persistence · canonical producer
```

---

## 6. Execution Truth（真实 venue evidence，非 intent 推断）

```text
ENTRY（真实 Binance 成交）
  order_id 244659748693 · fill_id 3554895207 · side BUY · position_side LONG
  price 121.8800 · quantity 0.41 · commission 0.02498540 USDT
  venue_timestamp 2026-09-26T15:57:47.457Z · local_timestamp 15:57:48.579956Z
EXIT（真实 Binance 成交）
  order_id 244659749178 · fill_id 3554895226 · side SELL · position_side LONG
  price 121.8700 · quantity 0.41 · commission 0.02498335 USDT
  venue_timestamp 2026-09-26T15:57:49.712Z · local_timestamp 15:57:51.655452Z
POSITION / FLAT
  FlatVerificationOutcome(status=FLAT, is_flat True, quantity 0,
     observed_at 2026-09-26T15:58:02.085855Z)
FACT Execution Truth ≠ Intent：以上价格为 venue fill truth，非 expected/quote 值
```

### BBO evidence（§7 契约核验）

```text
FACT ENTRY leg：source REAL_VENUE_MARKET_STREAM@binance_usdm:bookTicker ·
     bid 121.8700 / ask 121.8800 · authority_clock = local_receive_time ·
     arrival_age_ms = 25.57（≤ 1000）· observation_missing = false ·
     observation_id 7b4427ba927aa887e81e376ce7b095b2 · arrival_slippage_usdt 0
FACT EXIT  leg：同 source/authority_clock · arrival_age_ms = 5.075（≤ 1000）·
     observation_missing = false · observation_id c1e0fe7b775518694638138bb26c9170 ·
     arrival_slippage_usdt 0
FACT capture：1 个 capture · disconnects 0 · duplicates 0 · gaps 0 · invalid_messages 0
FACT 未使用 synthetic quote · 未放宽 freshness · 未以 venue_event_time 作 authority
（Entry 成交价 = ask、Exit 成交价 = bid ⇒ 该次 round trip 的真实 at-touch 滑点为 0）
```

### Funding / fees / slippage（真实，未补零、未估算）

```text
FACT funding：FundingProvenanceOutcome(status=NONE_OBSERVED,
     source=BINANCE_REALIZED_INCOME_WINDOW, amount_usdt 0,
     entry 15:57:48.579Z → exit 15:57:51.656Z)
     —— 由真实 venue income window 查询得到 NONE_OBSERVED，非默认补零
FACT fee：entry 0.02498540 + exit 0.02498335 = 0.04996875 USDT（来自真实 commission）
FACT slippage：raw arrival-BBO 滑点 0（成交价与同刻 BBO 触及价一致）；
     canonical slippage（1e-6 bps ROUND_HALF_EVEN）同样为 0
FACT 成本权威：fee = MEASURED_FILL_STORE · funding = MEASURED_VENUE_INCOME ·
     slippage = MEASURED_VENUE_EXECUTION（无 CONSERVATIVE_MODEL、无 UNKNOWN）
```

---

## 7. EconomicSample

```text
FACT state = COMPLETE（满足既有 contract：双真实成交腿 + fee/funding/slippage 齐全）
FACT entry_event：price_vwap 121.8800 · qty 0.41 · ts 2026-09-26T15:57:47.457Z ·
     provenance REAL_EXCHANGE_FILL · components [3554895207]
FACT exit_event ：price_vwap 121.8700 · qty 0.41 · ts 2026-09-26T15:57:49.712Z ·
     provenance REAL_EXCHANGE_FILL · components [3554895226]
FACT lifecycle_identity：grouping rule runtime-fill-pairing-v1 · symbol SOLUSDT · side long
FACT economics：entry_notional 49.970800 · gross_pnl −0.004100 · fee 0.04996875 ·
     slippage 0 · funding 0 · net_pnl −0.054068750000 · net_bps −10.820069
FACT identity binding：research_unit_ref BM-EDGE-FUTURES-ROUNDTRIP-1 ·
     lock_sha256 186baa8b… · dataset_identity_fingerprint 6387afe9… ·
     hypothesis_identity_fingerprint 1399e22d… · economic_unit_version hg09-economic-unit-v1
FACT 未补零 / 未估算 / 未复制历史 sample
```

---

## 8. Measurement Qualification（按既有 contract 重算，未改任何语义）

```text
FACT 阈值（既有治理工件，未修改）：minimum_sample_count 50 · minimum_net_economic_edge 0 bps ·
     aggregate_definition = SUM(net_pnl) / SUM(entry_notional) × 10000
FACT 输入：真实 Attempt #1–#8 的 COMPLETE samples（append-only evidence.jsonl）
     valid COMPLETE samples = 9（Attempt #1–#7 的 8 条 + Attempt #8）
     Σ net_pnl          = −0.4731550305277591702621971457
     Σ entry_notional   = 444.472800
     aggregate_net_bps  = −10.645309（quantize 1e-6 / ROUND_HALF_EVEN）
FACT 判定：
     sample_sufficiency      = FAIL（9 / 50）
     economic_edge_threshold = FAIL（−10.645309 < 0 bps）
     qualification_status    = NOT_QUALIFIED
FACT 本轮未执行 #9；未修改 threshold / aggregate / claim / OOS / robustness /
     replication / multiplicity 任何语义
UNKNOWN（记录，不处理）：canonical snapshot-9 工件未在本轮 materialize
     —— 本轮仅按既有定义重算并报告；如需 canonical 再物化，须按既有 campaign 流程执行
NOTE：R8 #8 单条 net_bps = −10.820069（fee 主导：gross −0.0041 / fee 0.04997）
```

---

## 9. 下游状态（严格保持，无 shortcut）

```text
Candidate                          = NONE
Reason                             = D1 = B：MeasurementResult 不构成 Candidate admission shortcut；
                                     现有 Qualification contract 未满足（NOT_QUALIFIED）
EvidencePackage                    = NONE
Certification                      = NONE
Production Strategy Authority      = EMPTY（registry {"records":[]}，本轮未修改）
StrategyDecision                   = NONE
ProductionExecutionAuthorization   = NONE
TradeIntent（production）           = NONE
REAL_TRADING_ELIGIBLE              = FALSE（production derived；本轮 measurement authorization 不改变它）
Frozen Zone                        = ZERO-DIFF
Binance order（production）         = NONE（本轮只有 measurement order，且已 FLAT）
EconomicSample（production）        = NONE
P5 / D14                           = FAIL_CLOSED（未 reopen / 未 WAIVE / 未改语义）
```

---

## 10. Verification（本轮执行）

```text
PASS  tests/test_futures_declaration_runner.py · tests/test_futures_measurement_attempt_ledger.py ·
      tests/test_futures_measurement_evidence.py · tests/test_futures_measurement_provenance.py ·
      tests/test_hg1_continuous_bbo_capture.py · tests/test_funding_truth.py ·
      tests/test_funding_income_adapter.py · tests/test_measurement_qualification.py ·
      tests/test_futures_t4_remediation_binding.py = 173 passed
PASS  git diff --check = clean（本轮 src/tests/config 变更 = 0）
PASS  Frozen Zone = ZERO-DIFF
FACT  evidence.jsonl = 11 行（Attempt #8 追加 1 条 COMPLETE_SAMPLE）· attempts.jsonl = 49 行
FACT  未修改 r1/r2/r3 · 未修改历史 attempts/evidence 行 · 未修改任何阈值或 contract
FACT  FULL SUITE = NOT RUN（本轮不要求；未为全绿修改无关模块）
```

---

## 11. 终态

```text
R8 ATTEMPT #8 = COMPLETE

Execution Truth:
  entry  order 244659748693 / fill 3554895207 @ 121.8800 × 0.41 (BUY)
  exit   order 244659749178 / fill 3554895226 @ 121.8700 × 0.41 (SELL)
  flat   verified 2026-09-26T15:58:02Z

EconomicSample = COMPLETE（net_pnl −0.054068750000 · net_bps −10.820069 ·
                 entry_notional 49.970800）

Measurement Qualification = NOT_QUALIFIED（9 / 50 · aggregate −10.645309 bps）

Candidate = NONE
Reason = D1 = B（MeasurementResult 不能直接绕过 claim-plane Qualification）

REAL_TRADING_ELIGIBLE = FALSE
Certification = NONE · Production Strategy Authority = EMPTY ·
ProductionExecutionAuthorization = NONE · TradeIntent = NONE
Frozen Zone = ZERO-DIFF · No production order · No push

Next Human Gate:
  (1) 是否继续真实 measurement（R8 剩余 attempt 预算 47、valid target 尚差 40）
      或改走 claim-plane 研究路径 —— 由人类决定（不得自动执行 #9）
  (2) D14 / P5 continuity 处置；D16 最终 live 谓词
```
