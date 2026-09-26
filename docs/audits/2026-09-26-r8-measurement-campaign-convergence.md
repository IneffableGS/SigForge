# R8 Real Measurement Campaign — Convergence Record

> **Type:** Campaign evidence record (append-only rounds)
> **Round:** 2026-09-26 · `R8 REAL MEASUREMENT CAMPAIGN → QUALIFICATION → HUMAN GATE`
> **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764` · branch `master`
> **Language:** 中文简体 · 标记 FACT / HUMAN DECISION / BLOCKER / NOT REACHED
> **Terminal state of this round:** `STOP — R8 WINDOW NOT OPEN`

## 1. Baseline（本轮实测）

```text
FACT now_utc = 2026-09-26T08:43:09Z（核验时刻）
FACT HEAD 未变 · master · Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE（33 blockers）
FACT Production Strategy Authority = EMPTY（{"records": []}）
FACT Binance orders = 0 · fund movement = 0 · live_confirmation = OFF · NO COMMIT / NO PUSH
```

## 2. R8 Authorization（已物化，未改动）

```text
FACT declaration = docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-8.json
FACT t4_fingerprint = 9e310de3402245114493a2b7e1216426aca1b2b5a74f551b5c1f30c25310c9d3
FACT authorization_id = HG-MQ-MEASUREMENT-2026-09-26-R8 · attempt_cap = 55 · valid_sample_target = 49
FACT maximum_notional = 50 · maximum_capital = 50 · maximum_concurrent_open_measurement = 1
FACT symbol = SOLUSDT · direction = LONG（来自 r2–r7 canonical direction）· supersedes = r7
FACT approved_by = Human Governance Decision — SigForge Measurement Qualification · approved_at = 2026-09-26T00:00:00Z
FACT window = 2026-09-26T09:00:00Z → 2026-09-27T09:00:00Z（24h）
```

## 3. Window gate（本轮的停止原因）

```text
FACT window_open = FALSE（now 2026-09-26T08:43:09Z < window_start 09:00:00Z）
FACT validate_declaration(now) → DeclarationMeasurementError WINDOW_INVALID:not_open（实测）
FACT 未执行：未 reserve · 未 submit · 未调用任何 order endpoint · 未创建 attempt ·
     未修改 ledger · 未修改任何 artifact
FACT 未等待 / 未 sleep / 未后台轮询 / 未创建自动任务（依本轮 §3 指令直接结束）
```

## 4. Attempt ledger / samples（未改动）

```text
FACT attempts.jsonl rows = 17 · unit-wide consumed attempts = 5 / unit cap 60
FACT consumed(R8 key) = 0 / 55（replay allowed）
FACT evidence.jsonl rows = 3 · valid EconomicSample = 1（历史唯一）
FACT failed = 2（Attempt #3 / #4 的 FAILED 记录，economic_sample = null）
FACT excluded / invalid = 0 · duplicate = 0
FACT 历史样本未改动：EconomicSample 3613f721… · net_pnl −0.05356855 · entry_notional 49.4706 · net_bps −10.828361
```

## 5. Measurement Qualification（未变）

```text
FACT threshold = docs/governance/2026-09-26-measurement-qualification-threshold.json
     （50 samples / 0 bps · threshold_fingerprint db4d3089…）
FACT aggregate = docs/governance/2026-09-26-measurement-qualification-aggregate-decision.json
     （cumulative_net_pnl_over_cumulative_entry_notional_x10000 · aggregate_fingerprint 84cdeb96…）
FACT MeasurementQualificationResult = 3f943d81858d219022b2a6d9d43da6f4da0599c40ba75d74971ce8127a1a39a5
     sample_count = 1 · aggregate_net_pnl = −0.05356855 · aggregate_entry_notional = 49.4706
     aggregate_net_bps = −10.828361 · sample_sufficiency = FAIL · economic_edge_threshold = FAIL
     qualification_status = NOT_QUALIFIED
FACT 历史 MQ 工件 76bcf984…（BLOCKED）/ 78a4b120…（NOT_QUALIFIED）仍可解析、可 verify、逐字节不变
```

## 6. Position / funds（未触碰真实资金）

```text
FACT Binance orders submitted this round = 0 · completed = 0 · rejected = 0
FACT fund movement = 0 · live_confirmation = OFF
FACT 最后一次 canonical flat verification（Attempt #5, 2026-09-26T05:50:52Z）= FLAT（SOLUSDT）
FACT 本轮未向 venue 发起任何查询或订单请求（依 §3/§24 边界）
```

## 7. Downstream（全部 NOT REACHED）

```text
Candidate = NOT FORMED · EvidencePackage = NOT REACHED · CertificationDecision = NOT REACHED
Production Strategy Authority = EMPTY · StrategyDecision = NOT REACHED · TradeIntent = NOT REACHED
C07 / C08 / Policy / Risk / HITL / OMS / Binance production = NOT REACHED
```

## 8. Verification

```text
FACT 只读核验：declaration 存在与指纹、validate_declaration(now) 拒绝、attempt ledger（17 行 / R8 0-55 /
     unit 5-60）、evidence（3 行 / 1 valid）、threshold 与 aggregate 工件、历史 MQ 工件可解析
FACT 本轮零代码写入、零工件写入（仅本记录文件）、零治理写入
FACT 定向测试为上一轮最近结果（measurement qualification 42 passed 等），本轮未新增改动故未重跑
FULL pytest = NOT RUN
```

## 9. Human Gate / next automatic action

```text
STATE = STOP — R8 WINDOW NOT OPEN（不是 Human Gate，是授权窗口的时间约束）

窗口开启（2026-09-26T09:00:00Z）后的下一自动动作（严格 §5/§6/§7）：
  每个 attempt 独立执行：validate declaration → validate remaining budget → reserve →
  submit → observe → settle → verify final state → append-only evidence →
  （COMPLETE 时）EconomicSample → aggregate → MeasurementQualification → 检查终态
  concurrency = 1（前一 attempt 未 settle 不得开始下一个）；禁止批量预提交 / 提前 reserve

终态判定：
  valid ≥ 50 且 aggregate ≥ 0  → STOP — MEASUREMENT → CANDIDATE HUMAN GATE（不得自动形成 Candidate）
  valid ≥ 50 且 aggregate < 0  → STOP — QUALIFICATION_FAILED_BY_EDGE
  attempts = 55 且 valid < 50  → STOP — AUTHORIZATION_EXHAUSTED（不得自动创建 R9 / 延长窗口 / 加 cap）

remaining blockers：无工程 blocker；本 campaign 仅受授权窗口时间约束
```

---

## APPEND 1 — 2026-09-26（窗口二次检查：仍未开启，未执行）

```text
FACT now_utc = 2026-09-26T08:46:06Z < window_start 2026-09-26T09:00:00Z（距开启 833.4 s）
FACT window_open = FALSE ⇒ 依本轮指令第 2 条立即 STOP（未等待 / 未 sleep / 未轮询 / 未创建自动任务）
FACT 未执行：未 validate-as-open · 未 reserve · 未 submit · 未调用任何 order endpoint ·
     未创建 attempt · 未修改 ledger 或 evidence
FACT attempt ledger rows = 17 · consumed(R8) = 0 / 55 · unit-wide consumed = 5 / 60（均未变）
FACT evidence rows = 3 · valid EconomicSample = 1（均未变）
FACT R8 declaration t4_fingerprint = 9e310de3402245114493a2b7e1216426aca1b2b5a74f551b5c1f30c25310c9d3（未变）
FACT HEAD 未变 · Frozen Zone = ZERO-DIFF · git diff --check = clean · NO COMMIT / NO PUSH
STATE = STOP — R8 WINDOW NOT OPEN（同一时间约束；下一动作仍为窗口开启后按 canonical runner 串行执行）
```

---

## APPEND 2 — 2026-09-26（窗口开启：R8 Attempt #1–#3 真实执行 → 物化在 #3 处触发 CANONICAL INTEGRITY FAILURE）

```text
FACT now（窗口开启后核验）= 2026-09-26T09:00:33Z > window_start 09:00:00Z
FACT preflight（canonical --preview-only，未调用 order 端点）= PASS：
     MAINNET · SOLUSDT TRADING · reference 120.6400 · LONG · quantity 0.41 · estimated_notional 49.4624 ≤ cap 50
     window open · attempt 55/55 · declaration fingerprint 9e310de3…

真实执行（canonical runner `scripts/bm_edge_futures_declaration_execute.py --execute`，严格串行）
  Attempt R8#1 HG-MQ-MEASUREMENT-2026-09-26-R8#1  COMPLETE
     entry 3554458348 @120.6300 / exit 3554458368 @120.6200 · notional 49.458300 · fee 0.04945625
     slippage 0.000000 · net_pnl −0.05355625 · net_bps −10.828567 · flat=FLAT
  Attempt R8#2 HG-MQ-MEASUREMENT-2026-09-26-R8#2  COMPLETE
     entry 3554459273 @120.5800 / exit 3554459292 @120.5700 · notional 49.437800 · fee 0.04943575
     slippage 0.000000 · net_pnl −0.05353575 · net_bps −10.828910 · flat=FLAT
  Attempt R8#3 HG-MQ-MEASUREMENT-2026-09-26-R8#3  COMPLETE
     entry 3554460050 @120.5100 / exit 355445.... 3554460054 @120.5000 · notional 49.409100 · fee 0.04940705
     slippage −0.004099659807500829737802854298 · net_pnl −0.04940739019249917026219714570
     net_bps −9.999654 · flat=FLAT
  orders submitted = 6（3 entry + 3 exit，全部成交）· rejected = 0
  fund movement = R8 三个 round-trip 的已实现净额 −0.1564993901924991702621971457 USDT（fee 合计 0.14829905）
  position final = FLAT（每个 COMPLETE_SAMPLE 记录的 canonical flat 校验均为 FLAT；无未平仓暴露）
  attempt ledger rows = 29 · consumed(R8) = 3 / 55 · unit-wide consumed = 8 / 60
  evidence rows = 6 · valid EconomicSample = 4（历史 1 + R8 3）· failed = 2（历史 #3/#4）· excluded/invalid = 0

Campaign 物化（canonical，snapshot 根：data/research_campaigns/R8/snapshot-N）
  snapshot-2（2 valid samples）= 物化 PASS → MQ NOT_QUALIFIED（aggregate −10.828464 bps）
     docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-2/measurement_qualification_result.json
  snapshot-3（3 valid samples）= 物化 PASS → MQ NOT_QUALIFIED（aggregate −10.828612 bps）
     docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-3/measurement_qualification_result.json
  snapshot-4（4 valid samples，含 R8#3）= **物化 FAIL**

STOP — CANONICAL MEASUREMENT INTEGRITY FAILURE
  failure point : src/sigforge/contracts/economic_sample.py:195 `economics_payload()` →
                  canonical_decimal → CanonicalizationError TOO_MANY_SIGNIFICANT_DIGITS:slippage
                  触发点 research_result_adapter.py:173（多 sample carrier 构建 edge_metrics/summary）
  artifact      : data/futures_measurement/BM-EDGE-FUTURES-ROUNDTRIP-1/evidence.jsonl
                  row `HG-MQ-MEASUREMENT-2026-09-26-R8#3`
  attempt_id    : HG-MQ-MEASUREMENT-2026-09-26-R8#3 · authorization_id = HG-MQ-MEASUREMENT-2026-09-26-R8
  expected      : Canonical EconomicSample 的数值字段必须可由 canonical_decimal 序列化
                  （src/sigforge/contracts/canonical_serialization.py:104，MAX_SIGNIFICANT_DIGITS = 18）
  actual        : R8#3 的实测 slippage = −0.004099659807500829737802854298（30 位有效数字，
                  来自 arrival-BBO 与成交价差异的非终止小数），net_pnl 同样为长小数；
                  R8#1/#2 的 slippage 恰为 0.000000 故未暴露该边界
  orders already submitted : 是（R8#1–#3 共 6 笔，全部成交）
  position flat            : 是（每个 COMPLETE_SAMPLE 记录的 flat 校验 = FLAT，无未平仓暴露）
  funds moved              : 是（R8 三次 round-trip 已实现净额 −0.1564993901924991702621971457 USDT）
  campaign 已暂停          : 未执行 Attempt #4+，未 reserve 任何后续 attempt；consumed(R8) 仍 3/55

未做的事（严格遵守 §23/§24）
  · 未对 slippage/net_pnl 做任何取整、截断或改写（原始实测值原样保存在 append-only evidence 中）
  · 未修改 threshold / aggregate definition / declaration / Frozen Zone / 任何历史 artifact
  · 未新增第二套 runner / ledger / sample builder
  · 未尝试绕过 canonical_decimal 边界

VERIFICATION
  本轮仅新增真实 measurement 数据与 snapshot 物化；未改代码。
  evidence/ledger 逐行核验（见上）；snapshot-2/-3 的 MQ 工件 verify = PASS。
  Frozen Zone = ZERO-DIFF · git diff --check = clean（待本轮末复核）

STATE = STOP — CANONICAL MEASUREMENT INTEGRITY FAILURE
  required human decision：明确 measurement plane 对超出 canonical 精度边界的实测数值的
  canonicalization 规则（例如授权一个明确的舍入/量化语义），或另行裁定；
  agent 不得自行选择取舍方式。裁定后可基于已保留的真实 evidence 重新物化 snapshot-4+，
  再续跑剩余 attempts（consumed 3/55，valid 4/50）。
```

---

## APPEND 3 — 2026-09-26（HUMAN GATE 2：RESUME FROM ATTEMPT #4 — 已执行 1 次并停止）

```text
HUMAN DECISION
  Gate 1 = HG-R8-CANONICAL-MEASUREMENT-001（canonicalization rule · CLOSED · Contract §7 ACTIVE ·
           CHANGE-LEDGER CHG-2026-09-061 · snapshot-4 CANONICAL / VERIFIED）
  Gate 2 = RESUME R8 FROM ATTEMPT #4（独立授权；仅允许从 #4 继续，禁止重跑 #1–#3 / 历史 #5；
           本授权不得解释为 production trading / Production Strategy Authority / REAL_TRADING_ELIGIBLE）

Preflight（canonical，read-only；未调用任何 order 端点）
  FACT now_utc = 2026-09-26T09:25:49Z · window open · environment MAINNET · base_url https://fapi.binance.com
  FACT validate_declaration = PASS：HG-MQ-MEASUREMENT-2026-09-26-R8 · SOLUSDT · cap 55 · target 49 ·
       procedure 47e217b38fdaad3450b1496459ced6239007adb64fbbda5780c1bd2ed46c541b
  FACT venue：SOLUSDT status TRADING · reference 119.9900 · quantity 0.41（step 0.01）·
       estimated_notional 49.195900 ≤ cap 50
  FACT 只读持仓核验：SOLUSDT LONG 0.00 / SHORT 0.00 → FLAT（leverage 20 · cross，与声明一致）
  FACT canonicalization rule = ACTIVE（SLIPPAGE_BPS_QUANTUM = 1e-6 · ROUND_HALF_EVEN）
  FACT accounting（before）：consumed(R8) 3/55 · unit-wide 8/60 · valid 4/50 · remaining target 46

Attempt #4 真实执行（canonical runner，单次，串行，concurrency = 1）
  attempt_id = HG-MQ-MEASUREMENT-2026-09-26-R8#4 · sample_state = COMPLETE · failure = ""
  entry fill 3554501732 @119.9800 qty 0.41 · arrival-BBO 1e2fcad6ceb95a11b2345f7cfa167c18
  exit  fill 3554501741 @119.9700 qty 0.41 · arrival-BBO 74299d002b14258bef436ed755fa7e85
  entry_notional 49.191800 · fee 0.04918975（venue commission）· funding NONE_OBSERVED（= 0）·
    slippage canonical 0.000000 · gross_pnl −0.004100 · net_pnl −0.05328975 · net_bps −10.833056
  flat = FLAT（venue truth）· orders submitted = 2（1 entry + 1 exit）· rejected = 0 · 无资金扩大
  raw evidence 已 append（evidence.jsonl 第 7 行）· 未修改任何历史记录

Canonical re-materialization（依已生效规则；非重新测量）
  snapshot-5 = data/research_campaigns/R8/snapshot-5（校验重建根 snapshot-5-rebuild）
     sequence       = 09263d5a69731c42c6ba8e504b2c1bfa54068a72fc30292a63fc08e6fec9c807（5 samples）
     ResearchResult = 7c4008888766d64b5d610b7ebdd5df79dc54d1d5d0d0297f29e1f727f97c9ba0（membership 5）
     edge_metrics  = aggregate_entry_notional 246.9676 · aggregate_net_pnl −0.26335768921842 ·
                     aggregate_net_bps −10.663653 · valid 5 · non_valid 0
     MQ             = 1de3192d0eca146cfd3468ec5751e2d4ab88a5813e956ab960d2e7667d1365bd
                      NOT_QUALIFIED · sample_sufficiency FAIL（5/50）· economic_edge_threshold FAIL
                      （aggregate −10.663653 < 0 bps）· provenance_binding PASS ·
                      measurement_completeness PASS · claim 四项 NOT_APPLICABLE
     artifact       = docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-5/
                      measurement_qualification_result.json
     determinism    = fresh-root 重建 → sequence / Result / Evidence / MQ 四个 id 完全一致

Accounting（after）
  consumed(R8) = 4 / 55 · remaining attempts = 51 · unit-wide consumed = 9 / 60
  valid samples = 5 / 50 · remaining target = 45 · duplicate = 0 · historical mutation = 0
  attempt ledger rows = 33 · evidence rows = 7

Terminal 判定：未达任何终态（valid < 50；aggregate < 0 但样本不足；attempt 未耗尽）
STATE = R8 ATTEMPT #4 COMPLETE（campaign 可继续，但本轮**不自动执行 Attempt #5**，先汇报）
```

---

## APPEND 4 — 2026-09-26（HUMAN GATE 3：RESUME FROM ATTEMPT #5 — 已执行 1 次并停止）

```text
HUMAN DECISION = RESUME R8 FROM ATTEMPT #5（独立授权；仅允许 Attempt #5；不得解释为 production
     trading / REAL_TRADING_ELIGIBLE / Production Strategy Authority / Certification / StrategyDecision /
     TradeIntent / general live trading authorization）
GOVERNANCE（CLOSED，本轮未改动）：HG-R8-CANONICAL-MEASUREMENT-001 · CHG-2026-09-061 · Contract §7 ACTIVE

事实基线（只读确认，无 drift）
  HEAD 3339c10bba856c574ba0b635d6b3ac327cbdf764 · Frozen Zone ZERO-DIFF ·
  REAL_TRADING_ELIGIBLE FALSE · Production Strategy Authority {"records":[]} ·
  R8 consumed 4/55 · unit-wide 9/60 · valid 5/50 · Attempt #4 COMPLETE · Attempt #5 未执行

Preflight（canonical，read-only）
  now_utc 2026-09-26T09:32:50Z · window open · MAINNET https://fapi.binance.com ·
  validate_declaration PASS（R8 · SOLUSDT · cap 55 · target 49 · procedure 47e217b3…）·
  venue SOLUSDT TRADING · reference 119.9100 · qty 0.41 · estimated_notional 49.163100 ≤ 50 ·
  只读持仓 SOLUSDT LONG 0.00 / SHORT 0.00 = FLAT（leverage 20 · cross = 声明一致）·
  canonicalization rule ACTIVE

Attempt #5 真实执行（canonical runner，单次）
  attempt_id = HG-MQ-MEASUREMENT-2026-09-26-R8#5 · status = COMPLETE_SAMPLE · failure = "" · flat = FLAT
  entry fill 3554508933 @119.9500 · arrival-BBO c157aef96421fd512acf05054d6c212c
  exit  fill 3554508937 @119.9400 · arrival-BBO 86b30bf3384548ef5e9b7cbba2d397d1
  entry_notional 49.179500 · fee 0.04917745（venue commission）· funding 0（NONE_OBSERVED）·
  slippage canonical 0.000000 · gross_pnl −0.004100 · net_pnl −0.05327745 · net_bps −10.833264
  orders submitted = 2（1 entry + 1 exit）· rejected = 0 · 无额度/资金扩大 · raw evidence 已 append（第 8 行）

Canonical materialization（规则已生效，非重新测量）
  snapshot-6 = data/research_campaigns/R8/snapshot-6（校验重建根 snapshot-6-rebuild，四个 id 一致）
    sequence       = aba143aee8f4bf240d7540c0e7e170dcda5d850d4ef3fcbc56461221ba30634e（6 samples）
    ResearchRun    = eeae916793fb1166b894621cefc8e0fd611fb821a016fdb5d60f267ced3a2e3f
    ResearchResult = e7c92bd32cf2cd73ee8d96d16d1deb2d4d186460ca1da5c1e845ec004b6ce379（membership 6）
    ResearchEvidence = 050d9af9c951b55c39bdbc326b7d58435e75a3c4e9734c8fc2631d7c6b15b10c
    QualificationResult = 28eee6d7cb08b83a0d697059c59882bf9f0dde2fb1c65f0e48a4eebbbe8a53dd
        NOT_QUALIFIED · sample_count 6 · aggregate_entry_notional 296.1471 ·
        aggregate_net_pnl −0.31663513921842 · aggregate_net_bps −10.691820 ·
        sample_sufficiency FAIL（6/50）· economic_edge_threshold FAIL（< 0 bps）·
        provenance_binding PASS · measurement_completeness PASS · claim 四项 NOT_APPLICABLE
    artifact = docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-6/
               measurement_qualification_result.json
  sample ids（6 个，全部互异）= 08209fc5… · bdf33c0d… · bdd0cc43… · 94b9ce7d… · 0903315f… · f4dc3753…

Accounting（after）
  R8 consumed = 5 / 55 · remaining = 50 · unit-wide consumed = 10 / 60
  valid samples = 6 / 50 · remaining target = 44 · duplicate = 0 · historical mutation = 0
  ledger rows = 37 · evidence rows = 8

Terminal 判定：未达任何终态（valid 6 < 50；attempt 未耗尽；窗口仍开）
STATE = R8 ATTEMPT #5 COMPLETE
  Attempt #6 = NOT EXECUTED（本轮明确不自动继续；等待独立授权 RESUME R8 FROM ATTEMPT #6）
```

---

## APPEND 5 — 2026-09-26（HUMAN GATE 4：RESUME FROM ATTEMPT #6 — 已执行 1 次并停止）

```text
HUMAN DECISION = RESUME R8 FROM ATTEMPT #6（独立授权，仅允许 Attempt #6）
CLOSED（未改动）：HG-R8-CANONICAL-MEASUREMENT-001 · CHG-2026-09-061 · Contract §7 ACTIVE

Preflight（canonical read-only）
  now_utc 2026-09-26T09:35:39Z · window open · MAINNET · validate_declaration PASS（R8 · SOLUSDT · 55/49）
  venue SOLUSDT TRADING · reference 119.9900 · qty 0.41 · estimated_notional 49.195900 ≤ 50 ·
  只读持仓 SOLUSDT LONG 0.00 / SHORT 0.00 = FLAT（leverage 20 · cross）

Attempt #6 真实执行（canonical runner，单次）
  attempt_id = HG-MQ-MEASUREMENT-2026-09-26-R8#6 · status = COMPLETE_SAMPLE · failure = "" · flat = FLAT
  entry fill 3554511355 @119.9400 · arrival-BBO c78c05ace5ddfe10435fbda28e2a9376
  exit  fill 3554511363 @119.9300 · arrival-BBO c510b5635259cfa2c399e4d94cd5e645
  entry_notional 49.175400 · fee 0.04917335 · funding 0（NONE_OBSERVED）·
  **slippage = −0.0040996596647400（13 位有效数字 —— 运行时已由 canonicalization 规则产出，
    与 R8#3 的 28 位 raw 形成对照：本样本在写入时即 canonical）** ·
  gross_pnl −0.004100 · net_pnl −0.0491736903352600（13 位）· net_bps −9.999652
  orders submitted = 2（1 entry + 1 exit）· rejected = 0 · raw evidence append-only（第 9 行）
  historical evidence（前 8 行）逐字节未改

Canonical materialization（规则已生效）
  snapshot-7 = data/research_campaigns/R8/snapshot-7（校验重建根 snapshot-7-rebuild，四 id 一致）
    sequence         = 2edca8520442d15830f4106b25b4758598b3d5b9a88d3e248ec2a5762ec06a24（7 samples）
    ResearchResult   = 2fe94ca1eac4f910e5eabbcb7dbd94af3a10a90a7bbdc0cad43932371956bdcc（membership 7）
    ResearchEvidence = d4bfb348eaa9994706cac0f8129b4adf66cf10b84b75ba1b2763783911b4fc67
    QualificationResult = 18b43c419cc3434d4f021ed6a9d66e3bf5427f8e927e9e9276648c13c1a5b2da
        NOT_QUALIFIED · sample_count 7 · aggregate_entry_notional 345.3225 ·
        aggregate_net_pnl −0.36580882955368 · aggregate_net_bps −10.593252 ·
        sample_sufficiency FAIL（7/50）· economic_edge_threshold FAIL（< 0 bps）·
        provenance_binding PASS · measurement_completeness PASS · claim 四项 NOT_APPLICABLE
    artifact = docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-7/
               measurement_qualification_result.json

Accounting（after）
  R8 consumed = 6 / 55 · remaining = 49 · unit-wide consumed = 11 / 60
  valid samples = 7 / 50 · remaining target = 43 · duplicate = 0 · historical mutation = 0
  ledger rows = 41 · evidence rows = 9

Terminal 判定：未达任何终态（valid 7 < 50；attempt 未耗尽；window 仍开）
STATE = R8 ATTEMPT #6 COMPLETE
  Attempt #7 = NOT EXECUTED（本轮明确不自动继续；等待独立授权 RESUME R8 FROM ATTEMPT #7）
```

---

## APPEND 6 — 2026-09-26（HUMAN GATE 5：RESUME FROM ATTEMPT #7 — 已执行 1 次并停止）

```text
HUMAN DECISION = RESUME R8 FROM ATTEMPT #7（独立授权，仅允许 Attempt #7）
CLOSED（未改动）：HG-R8-CANONICAL-MEASUREMENT-001 · CHG-2026-09-061 · Contract §7 ACTIVE

Preflight（canonical read-only）
  now_utc 2026-09-26T09:38:16Z · window open · MAINNET · validate_declaration PASS（R8 · SOLUSDT · 55/49）
  venue SOLUSDT TRADING · reference 119.9400 · qty 0.41 · estimated_notional 49.175400 ≤ 50 ·
  只读持仓 SOLUSDT LONG 0.00 / SHORT 0.00 = FLAT（leverage 20 · cross）

Attempt #7 真实执行（canonical runner，单次）
  attempt_id = HG-MQ-MEASUREMENT-2026-09-26-R8#7 · status = COMPLETE_SAMPLE · failure = "" · flat = FLAT
  entry fill 3554513179 @119.9500 · arrival-BBO 3b0d5a07f89bd0e88d6dafefe034b75d
  exit  fill 3554513182 @119.9400 · arrival-BBO bb7230290bca8b4bfd885dcc81001dc5
  entry_notional 49.179500 · fee 0.04917745 · funding 0（NONE_OBSERVED）· slippage canonical 0.000000
  gross_pnl −0.004100 · net_pnl −0.053277450000 · net_bps −10.833264
  orders submitted = 2（1 entry + 1 exit）· rejected = 0 · raw evidence append-only（第 10 行）
  历史 evidence（前 9 行）逐字节未改

Canonical materialization（规则已生效）
  snapshot-8 = data/research_campaigns/R8/snapshot-8（校验重建根 snapshot-8-rebuild，四 id 一致）
    sequence         = 705b738036335a0af40560ad03fd85658b06140d21b178e3197c2e41d46eb436（8 samples）
    ResearchResult   = 82655a881b58706b0c030d6d84f7d6eee59f6bbf7b6697c22223f8a532d79e4a（membership 8）
    ResearchEvidence = 5d2ae23e812e5753f8dd7a48966059fd0d178d606331dcc1bed932fe294d8a10
    QualificationResult = 582eea6febbaea71f221ef81bc122b46ac7e08c68b23c5c9d2c6b497bc78f34f
        NOT_QUALIFIED · sample_count 8 · aggregate_entry_notional 394.5020 ·
        aggregate_net_pnl −0.41908627955368 · aggregate_net_bps −10.623172 ·
        sample_sufficiency FAIL（8/50）· economic_edge_threshold FAIL（< 0 bps）·
        provenance_binding PASS · measurement_completeness PASS · claim 四项 NOT_APPLICABLE
    new sample id = 6dabcfff0e59a943d11d781b4c704b77f3db9c2ab5ad4e4de0cf607507ffe6bc
    artifact = docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-8/
               measurement_qualification_result.json

Accounting（after）
  R8 consumed = 7 / 55 · remaining = 48 · unit-wide consumed = 12 / 60
  valid samples = 8 / 50 · remaining target = 42 · duplicate = 0 · historical mutation = 0
  ledger rows = 45 · evidence rows = 10

Terminal 判定：未达任何终态（valid 8 < 50；attempt 未耗尽；window 仍开）
STATE = R8 ATTEMPT #7 COMPLETE
  Attempt #8 = NOT EXECUTED（本轮明确不自动继续；等待独立授权 RESUME R8 FROM ATTEMPT #8）
```
