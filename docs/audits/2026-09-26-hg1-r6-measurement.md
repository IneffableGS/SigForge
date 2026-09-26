# HG-1 ATTEMPT #4 (r6) — REAL MEASUREMENT EXECUTION RECORD

> **Type:** Execution record of one human-authorized real measurement attempt (venue truth, un-rewritten)
> **Date (UTC):** 2026-09-26T05:07:46Z → 05:08:01Z · **Local (Asia/Shanghai):** 2026-09-26
> **Authorization:** Human token `APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER` (2026-09-26, after r6)
> **Declaration:** r6 · `b66ceec17e391b41c701c41eeb45e71b290b7a1e975cbfdf81a6e4cef5615d6e`
> **authorization_id:** HG-1-SOLUSDT-4 · window 2026-09-26T05:00:00Z → 2026-09-27T05:00:00Z
> **Labels:** FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER
> **Terminal state:** `STATE B — HG-1 FAILED / ABORTED`（r6 = CONSUMED · EconomicSample = NONE · CanonicalSequence = NONE）

## 1. Baseline

```text
FACT HEAD 5a740e7d745db12b1663fd85a45483b5917ec4b8 · branch master · ahead 22 / behind 0
     （本轮指令写的 1e68d094… 为过期基线；0f4ace4 / 50d1aad / 0332c95 / 5a740e7 已在 HEAD）
FACT Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE（未修改）· production strategy registry = {"records": []}
     strategy definitions catalog = 不存在 · data/canonical = 不存在
FACT r1/r2/r3/r4/r5 文件 sha256 与既有记录逐一相同（ef5448c6… / edefbe19… / 61486f02… /
     c06ff525… / 363a3423…）⇒ 历史链未被改动
```

## 2. Human Authorization（进入本轮的唯一依据）

```text
FACT authorization_id = HG-1-SOLUSDT-4（新）
FACT window_start_utc = 2026-09-26T05:00:00Z · window_end_utc = 2026-09-27T05:00:00Z（exactly 24 h）
FACT direction = LONG · maximum_notional = 50 · maximum_capital = 50 · attempt_cap = 1 ·
     valid_sample_target = 1 · maximum_concurrent_open_measurement = 1
FACT procedure = bm-economic-edge-roundtrip-v1 · research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1
FACT hypothesis_mapping_fingerprint = 1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234
FACT symbol = SOLUSDT · account_scope = FUT-ACCT-SCOPE-1
FACT BBO policy = arrival-BBO required · freshness <= 1000 ms · authority clock = local_receive_time ·
     no synthetic/fallback quote（与既有契约一致，未变更）
FACT approved_by = Lyn · approved_at_utc = 2026-09-26T04:08:00Z
FACT ORDER CONFIRMATION TOKEN supplied verbatim
```

## 3. r6 Declaration

```text
FACT 由既有 canonical writer 生成（未手改 JSON）：
     scripts/bm_edge_futures_declaration_write.py --write
     docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-6.json
FACT t4_fingerprint = b66ceec17e391b41c701c41eeb45e71b290b7a1e975cbfdf81a6e4cef5615d6e
FACT file sha256    = 7cf7c4d898d9794f3a043d458a200bd56d71652dc767abc77bcb37542ba022c9
FACT supersedes r5（24d45e04…2235）· reason = attempt #3 aborted+consumed; local disk full;
     F3 flattened; no EconomicSample
FACT 独立校验：fingerprint 重算 == 存储值 · verify_dataset_declaration = True（reasons 空）
     · validate_declaration(at window start) = PASS（SOLUSDT / HG-1-SOLUSDT-4 / LONG / cap 1 / 50/50 / 24h）
     · mapping 精确匹配 · unit 精确匹配
FACT r6 ≠ r5：fingerprint 不同 · authorization_id 不同 · window 不同
FACT attempt ledger：consumed_count(r5 key) = 1 / cap 1（replay denied）
                    consumed_count(r6 key) = 0（attempt available）
```

## 4. Preflight（订单之前，全部只读）

```text
FACT 只读现场探针（2026-09-26T04:15Z 左右）：
     credentials resolved = True · venue filter SOLUSDT status TRADING · minNotional 5 · step 0.01
     account canTrade = True · wallet 119.92439795 · available 119.92439795
     dualSidePosition(HEDGE) = True · SOLUSDT LONG/SHORT positionAmt 均为 0.00（FLAT）· leverage 20 · cross
FACT canonical --preview-only（05:03Z，窗口已开启）：
     declaration_fingerprint b66ceec1…5d6e · authorization HG-1-SOLUSDT-4 · direction LONG
     runtime base_url = https://fapi.binance.com (MAINNET) · SOLUSDT TRADING USDT-M PERPETUAL
     reference_price 120.5600 · quantity 0.41（step 0.01 / minQty 0.01）
     estimated_notional 49.429600 USDT (cap 50) · entry MARKET(HEDGE) / exit MARKET reduce-only(HEDGE)
     attempt 1/1 · window OPEN
     STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED / NO ORDER SUBMITTED / NO ORDER ENDPOINT CALLED
```

## 5. Local Resource Guard（Attempt #3 的根因回归验证）

```text
FACT guard_local_resources(store_path=data/orderbook_timeseries.db) = PASS（订单之前，run_measurement 内）
     记录进 evidence: temp_dir C:\Users\LBW_R\AppData\Local\Temp · temp_free_bytes 10214776832（9.51 GiB）
     · temp probe 1 MiB write+fsync+delete OK · store_dir data 可写 · store_quick_check = ok
FACT 守卫未被修改、未被绕过、未降低阈值；阈值仍为 268435456 B
```

## 6. BBO Evidence（两腿都拿到真实 arrival-BBO）

```text
FACT 一次连续有界捕获覆盖 ENTRY→EXIT：297 valid_observations · invalid 0 · duplicates 0 · gaps 0
     · disconnects 0 · reconnects 0 · stopped_by_signal true · store observations 18519
FACT ENTRY 腿：observation 886707204c7dc8b57c9c048cf8fd501d · fill 3554272427
     source REAL_VENUE_MARKET_STREAM@binance_usdm:bookTicker · bid/ask 120.5700/120.5800
     authority_clock local_receive_time · arrival_age_ms 55.27 · observation_missing false
     arrival_slippage_usdt 0.000000
FACT EXIT 腿：observation 63d18f4fa70fb1e8d938b1500180f606 · fill 3554272433
     同 source · bid/ask 120.5700/120.5800 · arrival_age_ms 4.809 · observation_missing false
     arrival_slippage_usdt 0.000000
INFERENCE 两腿 arrival_age_ms 均远小于 1000 ms 契约 ⇒ BBO 新鲜度不是本次失败原因
```

## 7. Entry / Exit（venue truth，未改写）

```text
FACT ENTRY  order 244563727807 · trade 3554272427 · BUY / LONG · 0.41 SOL @ 120.5800
            fee 0.02471890 USDT · quoteQty 49.437800 · realizedPnl 0 · positionSide LONG
            client_order_id HG1-E-1790399264253 · venue time 2026-09-26T05:07:47.165Z
            acknowledged 05:07:47.369580Z · fill local 05:07:48.061145Z
FACT EXIT   order 244563729673 · trade 3554272433 · SELL / LONG (reduceOnly) · 0.41 SOL @ 120.5700
            fee 0.02471685 USDT · quoteQty 49.433700 · realizedPnl -0.00410000
            client_order_id HG1-X-1790399268323 · venue time 2026-09-26T05:07:48.812Z
            acknowledged 05:07:49.013900Z · fill local 05:07:49.714619Z
FACT entry → exit latency = 1.653 s（local fill time）/ 1.647 s（venue time）
FACT 两腿数量一致（0.41 = 0.41）· 无第二次平仓
```

## 8. Funding / Fees / PnL / Wallet / Final Position

```text
FACT funding provenance = UNKNOWN · source = MISSING_REALIZED_INCOME_WINDOW ·
     reasons = ('FUNDING_COVERAGE_INCOMPLETE',) · amount_usdt = None · event_ids = ()
FACT fees = 0.02471890（entry）+ 0.02471685（exit）= 0.04943575 USDT
FACT realized PnL = -0.00410000 USDT
FACT wallet 119.92439795（04:15Z 只读读数）→ 119.87086220（执行后只读读数）· delta = -0.05353575
     对账：-0.00410000 - 0.04943575 = -0.05353575  EXACT MATCH
FACT final position：SOLUSDT LONG positionAmt 0.00 · SHORT positionAmt 0.00 · uPnL 0.00000000 → FLAT
FACT flat verification：FlatVerificationOutcome(status='FLAT', quantity=0, observed_at 05:07:59.286211Z)
FACT 无裸露敞口：exit 腿在 F3 之前已把仓位平掉，F3 报告
     close_order_id '' / close_fill_rows 0 / quantity '0' / last_known_position_amt '0.00' /
     flat_confirmed true / note 'position already flat; no close order sent'
```

## 9. Failure、根因与 Flatten

```text
FACT runner 结束输出：
     MEASUREMENT FAILED: POST_ENTRY_FAILURE_FLATTENED:SAMPLE_BLOCKED:
       PROTOCOL_METADATA_UNOBSERVED:leverage,PROTOCOL_METADATA_UNOBSERVED:margin_mode,
       PROTOCOL_METADATA_UNOBSERVED:position_mode
FACT 失败点 = EXIT 之后、样本构建阶段（POST_EXIT_FAILURE），不是 venue 失败、不是 BBO 失败、不是磁盘失败
FACT F3 保护性平仓分支执行：flat_confirmed true，且正确地没有发出多余平仓单

FACT 根因（代码接线缺口，非环境、非 venue）：
     src/sigforge/application/futures_declaration_measurement.py:942
         futures_measurement_lifecycle(runtime=…, authorization=…, identity=…, canonical_scope=None)
         —— 调用未传 facts=
     → src/sigforge/application/futures_account_scope.py:328 account_scope_evidence(facts=None)
         → FuturesAccountFacts.from_mapping({}) → leverage / margin_mode / position_mode 全为 None
     → src/sigforge/application/futures_measurement_lifecycle.py:294 _protocol_reasons()
         → 三个字段均为 None → REASON_PROTOCOL_UNOBSERVED（futures_measurement_lifecycle.py:72）
     → FuturesMeasurementLifecycle.evaluate() 不 complete
         → SAMPLE_BLOCKED:… → DeclarationMeasurementError → post-entry handler → ABORTED + F3(no-op)
FACT 该元数据在本机**是可观测的**：本轮只读探针实测 leverage 20 / marginType cross /
     dualSidePosition True（/fapi/v2/positionRisk + /fapi/v1/positionSide/dual），
     Attempt #3 的执行前 preflight 也观测到同样的 {20, CROSS, HEDGE}
⇒ 结论是"未接线"，而不是"不可观测"。
INFERENCE Attempt #1/#2/#3 分别在更早的阶段失败（fill 投影 / funding 窗口 / 磁盘满），
     因此这个缺口一直被遮蔽；Attempt #4 是第一次走到样本构建，才把它暴露出来。
⇒ 在缺口被修复之前，任何声明驱动的真实尝试都无法产出 COMPLETE EconomicSample（与该次 venue 表现无关）。

FACT 第二个未满足的 COMPLETE 条件：funding = UNKNOWN（见 §8）。
     Attempt #2 修复过 funding 窗口缺陷（8c9d0e2），但本次执行时
     realized-income 查询窗口仍未建立（MISSING_REALIZED_INCOME_WINDOW）。
```

## 10. Evidence Artifacts（运行产生的记录）

```text
FACT evidence.jsonl（data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/，gitignored 运行状态）
     新增记录：kind futures_measurement_attempt_evidence · version futures-measurement-evidence-v1
     status = FAILED · attempt_id HG-1-SOLUSDT-4#1 · failure = POST_EXIT_FAILURE:SAMPLE_BLOCKED:…
     economic_sample = null · canonical_sequence = null · research_run_id = ""
     safety = {frozen_zone: NOT_TOUCHED, real_measurement_authorized: true, real_trading_eligible: false}
     projection_probe = VERIFIED (rows_checked 1) · local_resources 已记录（见 §5）
FACT attempts.jsonl 新增 4 行（HG-1-SOLUSDT-4#1）：
     RESERVED  05:07:46.659884Z
     SUBMITTING 05:07:46.661884Z（consumed=true，提交边界）
     SUBMITTED  05:07:47.367520Z（exchange_order_id 244563727807）
     ABORTED    05:08:00.610513Z（failure = POST_EXIT_FAILURE:SAMPLE_BLOCKED:…）
FACT 旧行未被修改/删除（append-only）；ledger 仍为 13 行
```

## 11. EconomicSample / CanonicalSequence

```text
FACT EconomicSample = NONE（未产出；关键事实缺失，未以任何方式补值）
FACT CanonicalSequence = NONE（样本未成立，sequence 未构建）
FACT ResearchRun / ResearchResult / ResearchEvidence / Qualification / Candidate /
     EvidencePackage / Certification / ProductionStrategyAuthority / StrategyDecision /
     TradeIntent / C07 / C08 = NOT PRODUCED（本轮严格止于 measurement substrate）
```

## 12. Verification

```text
FACT declaration：fingerprint 重算 PASS · verify_dataset_declaration PASS ·
     validate_declaration(at window start) PASS · supersession PASS · ledger r5 已消费 / r6 可用
FACT r1..r5 文件 sha256 与既有记录一致（历史链未被触碰）
FACT r6 只由 canonical writer 生成（未手改 JSON）
FACT ruff / compileall / git diff --check = 本轮未改任何代码，无需重跑；git diff --check clean
FACT Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE 未变 · registry/catalog 未写入
FACT 本轮未执行任何 red/除本次授权 entry+exit 之外的订单；未创建 r7；未 push
```

## 13. Commits

```text
9026448  feat(futures): create HG-1 attempt 4 declaration r6
         （r6 declaration + CHANGE-LEDGER CHG-2026-09-056）
<this>   docs(futures): record HG-1 attempt 4 execution (protocol metadata unobserved, F3 flat, FAILED evidence)
         （本执行记录文档）
FACT data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/{attempts,evidence}.jsonl 为 gitignored
     运行状态（.gitignore:9 data/），不进入提交；其内容即 §6–§10 所引 venue truth
FACT 本轮未改任何代码 ⇒ 无代码提交
```

## 14. Remaining Blockers

```text
B1  [BLOCKER · code] futures_declaration_measurement.py 未把观测到的协议元数据
    （leverage / margin_mode / position_mode）传给 lifecycle ⇒ 任何声明驱动尝试都无法形成 COMPLETE 样本。
    该元数据可用既有 FuturesReadOnlyAccountClient.fetch_position_risk() / fetch_position_mode() 观测。
B2  [BLOCKER · code] funding provenance 在执行时为 UNKNOWN（MISSING_REALIZED_INCOME_WINDOW）；
    即使 B1 修复，funding 未建立仍会阻断 COMPLETE。
B3  [BLOCKER · governance] r6 的 attempt 已 CONSUMED（cap 1）。下一次测量必须重新 Human Authorize
     （新的 superseding declaration r7 + 新 authorization_id + 新 24 h window）。
B4  [environment] TEMP/TMP 仍指向 C:（本次 9.51 GiB free，守卫 PASS）；非阻断但建议改指 D:。
```

## 15. 明确未主张的状态

```text
NOT CERTIFIED · NO PRODUCTION STRATEGY AUTHORITY · REAL_TRADING_ELIGIBLE = FALSE（未变）
NO Candidate · NO EvidencePackage · NO CertificationDecision · NO StrategyDecision · NO TradeIntent
本记录不构成任何策略、授权或生产就绪的声明。
```
