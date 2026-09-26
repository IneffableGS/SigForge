# SigForge — Real Measurement → Qualification Convergence Record

> **Type:** Measurement/qualification convergence evidence (append-only rounds)
> **Round:** 2026-09-26 · `REAL MEASUREMENT → QUALIFICATION → CANDIDATE CONVERGENCE`
> **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764` · branch `master` · ahead 28 / behind 0
> **Language:** 中文简体 · 标记 FACT / HUMAN DECISION / BLOCKER / NOT REACHED
> **Terminal state:** `STATE D — STOP — MEASUREMENT AUTHORIZATION EXHAUSTED`

## 1. Baseline（本轮实测）

```text
FACT HEAD 未变 · master · ahead 28 / behind 0 · Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE（33 blockers）· Production Strategy Authority = EMPTY
FACT Binance orders = 0 · fund movement = 0 · live_confirmation = OFF · NO COMMIT / NO PUSH
FACT now_utc = 2026-09-26T08:13:52Z（核验时刻）
```

## 2. Authorization 现状（FACT，逐 key 核验）

```text
FACT 声明档案 r1–r7 全部存在；窗口当前**都在开窗状态**（r3 2026-09-25T14:50:29Z→09-26T14:50:29Z、
     r4/r5 2026-09-26T02:00Z→09-27T02:00Z、r6 05:00Z→09-27T05:00Z、r7 05:50Z→09-27T05:50Z）
FACT 但每个 authorization 的 attempt_cap = 1 且**已耗尽**（attempt ledger 的 consumed_count 逐 key）：
     r3 / HG-1-SOLUSDT-1 : consumed 1 / cap 1 → replay denied
     r4 / HG-1-SOLUSDT-2 : consumed 1 / cap 1 → replay denied
     r5 / HG-1-SOLUSDT-3 : consumed 1 / cap 1 → replay denied
     r6 / HG-1-SOLUSDT-4 : consumed 1 / cap 1 → replay denied
     r7 / HG-1-SOLUSDT-5 : consumed 1 / cap 1 → replay denied
FACT ⇒ 当前**不存在任何可执行的 measurement authorization**（窗口有效但 attempt 额度为 0）
FACT 授权来源上限（unit admission budget）：valid_sample_target = 50 · measurement_attempt_cap = 60
     （后者是 unit 级战役上限；每次 declaration 的 attempt_cap = 1 已按 HG-BM-04B 消耗）
```

## 3. Attempt / sample 计数（FACT）

```text
FACT attempts.jsonl = 17 行（状态机行：RESERVED/SUBMITTING/SUBMITTED/ABORTED|COMPLETE）
FACT attempt 数（去重 attempt_id）= 5：
     Attempt #1 HG-1-SOLUSDT-1 → ABORTED（consumed）
     Attempt #2 HG-1-SOLUSDT-2 → ABORTED（consumed）
     Attempt #3 HG-1-SOLUSDT-3 → ABORTED（consumed）
     Attempt #4 HG-1-SOLUSDT-4 → ABORTED（consumed，evidence 记 FAILED）
     Attempt #5 HG-1-SOLUSDT-5 → COMPLETE（consumed，evidence 记 COMPLETE_SAMPLE）
FACT evidence.jsonl = 3 行：FAILED ×2（Attempt#3/#4，economic_sample = null）
     + COMPLETE_SAMPLE ×1（Attempt#5）
FACT valid EconomicSample = **1 / 50**（唯一 COMPLETE sample）
FACT invalid / rejected = 2（两次 FAILED，未产生 sample；未计入 valid）
FACT duplicate = 0
```

## 4. 真实测量数值（历史事实，未被本轮改动）

```text
sample_count = 1 · entry_notional 49.4706 · fee 0.04946855 · slippage 0 · funding 0
gross_pnl -0.0041 · net_pnl -0.05356855 · net_bps -10.828361
EconomicSample 3613f721…（measurement-time）· CanonicalSequence 15a5e87b… · runtime run b1936d16…
```

## 5. MeasurementQualification 现状

```text
ARTIFACT docs/audits/2026-09-26-measurement-qualification-threshold-gate/measurement_qualification_result.json
FACT measurement_qualification_result_id = 78a4b120b7b9c544a124ddb13cbfc35db15fadcc580ed47d284c8b6d55936be0
FACT threshold = docs/governance/2026-09-26-measurement-qualification-threshold.json
     （minimum_sample_count 50 · minimum_net_economic_edge 0 bps · threshold_fingerprint db4d3089…）
FACT criteria = provenance_binding PASS · measurement_completeness PASS ·
     sample_sufficiency FAIL（1 < 50）· economic_edge_threshold FAIL（-10.828361 < 0）·
     oos/robustness/replication/multiplicity NOT_APPLICABLE
FACT qualification_status = NOT_QUALIFIED（verify PASS）
```

## 6. 当前阻塞（BLOCKER，两项，均需人类决定）

```text
BLOCKER-1 MEASUREMENT AUTHORIZATION EXHAUSTED
     需要：新的 Human Measurement Authorization（新 declaration + 新 authorization_id + 新窗口 + caps）
     不得自行延长窗口 / 提高 attempt cap / 追加资金 / 提高 notional

BLOCKER-2 AGGREGATE ECONOMIC EDGE 语义未定义（治理缺口）
     FACT producer 现拒绝多 COMPLETE sample：
          src/sigforge/application/measurement_qualification_producer.py:220-223
          ECONOMIC_SUMMARY_AGGREGATION_UNDEFINED
     FACT 既有 Measurement Qualification contract 与 threshold 只定义“净经济边际 ≥ 0 bps”，
          未定义 50 个样本的 aggregate economic edge 语义（简单平均/加权/累计/中位数等均无授权）
     ⇒ 即使获得新授权并累积到 50 个样本，qualification 仍不可计算，直到人类明确 aggregate 定义
     不得由 agent 自行选择计算方式
```

## 7. Downstream（本轮全部 NOT REACHED）

```text
Candidate = NOT FORMED · EvidencePackage = NOT REACHED · CertificationDecision = NOT REACHED
Production Strategy Authority = EMPTY · StrategyDecision = NOT REACHED · TradeIntent = NOT REACHED
C07 / C08 / Policy / Risk / HITL / OMS / Binance = NOT REACHED
Execution Truth / Reconciliation / EconomicSample（mainnet） = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE
```

## 8. Human Gates（顺序不变）

```text
1) Measurement Authorization（当前，BLOCKER-1）
2) Aggregate economic-edge semantics（当前，BLOCKER-2，须在 50-sample 判定前解决）
3) Measurement → Candidate boundary
4) Certification Approval
5) Production Strategy Authority Grant
6) Real Mainnet Fund Authorization
```

## 9. Verification

```text
FACT 只读核验：attempt ledger（17 行 / 5 attempt / 5 key 的 consumed_count）、
     evidence.jsonl（3 行）、r1–r7 declaration 窗口与 caps、threshold 工件与 MQ 工件复核
FACT 未执行任何真实测量、未发起任何订单、未修改任何 artifact
FACT 本轮判定测试未变更（MQ 契约/producer 未改）；相关定向套件在上一轮为 41 + 187 passed
FULL pytest = NOT RUN
```

## 10. Workspace safety

```text
HEAD 未变 · Frozen Zone ZERO-DIFF · git diff --check clean
无 Binance 订单 · 无资金移动 · 无 live_confirmation · NO COMMIT / NO PUSH
本轮写入 = 本记录文件（新增）+ 收敛记录的 append 段
```

---

## APPEND 1 — 2026-09-26（Aggregate Definition 已物化；R8 authorization 无法按授权值物化）

```text
HUMAN DECISION A — Aggregate Economic Edge（已执行）
  decision_id          = HG-MQ-AGGREGATE-2026-09-26
  aggregate_definition = cumulative_net_pnl_over_cumulative_entry_notional_x10000
  aggregate_formula    = SUM(net_pnl) / SUM(entry_notional) * 10000
  economic_edge_unit   = bps · plane = MEASUREMENT_QUALIFICATION · applies_to = MEASUREMENT_ONLY
  authority            = Human Governance Decision — SigForge Measurement Qualification
  effective_at_utc     = 2026-09-26T00:00:00Z
  artifact             = docs/governance/2026-09-26-measurement-qualification-aggregate-decision.json
  aggregate_fingerprint= 84cdeb965b5f6410b7309e9ede752f1247f7b1ee27e6bb60edbb54cd7c845d23（verify PASS）
  record               = docs/governance/2026-09-26-measurement-qualification-aggregate-decision.md
  contract             = src/sigforge/contracts/measurement_qualification_aggregate.py（新增）
  producer             = 新增可选 aggregate 输入：校验 plane/definition/contract/指纹；按累计公式对
                         **全部** valid sample 计算；单 sample 必须与其自身 net_bps 数学一致
  threshold 未改动     = docs/governance/2026-09-26-measurement-qualification-threshold.json（逐字节不变）

MeasurementQualification 重算（aggregate 已消费）
  measurement_qualification_result_id = 3f943d81858d219022b2a6d9d43da6f4da0599c40ba75d74971ce8127a1a39a5
  path = docs/audits/2026-09-26-measurement-qualification-aggregate-gate/measurement_qualification_result.json
  sample_count = 1 · aggregate_net_pnl = -0.05356855 · aggregate_entry_notional = 49.4706
  aggregate_net_bps = -10.828361（与单 sample net_bps 数学一致，已断言）
  provenance_binding PASS · measurement_completeness PASS ·
  sample_sufficiency FAIL（1 < 50）· economic_edge_threshold FAIL（-10.828361 < 0 bps）
  qualification_status = NOT_QUALIFIED · verify = PASS
  历史工件仍可解析且逐字节不变：76bcf984…（BLOCKED）· 78a4b120…（threshold-only NOT_QUALIFIED）

HUMAN DECISION B — New Real Measurement Authorization（**无法按授权值物化，STOP**）
  authorization_id = HG-MQ-MEASUREMENT-2026-09-26-R8
  window = 2026-09-26T09:00:00Z → 2026-09-27T09:00:00Z · symbol SOLUSDT · caps 50 / 50 USDT
  canonical direction source（未猜测）= r2–r7 declarations 全部 LONG（r1 早于 DIRECTION OWNERSHIP
     决策、无 direction 字段）⇒ 唯一方向 = LONG
  BLOCKER-1 授权值无法由既有 canonical declaration 契约表达：
    FACT scripts/bm_edge_futures_declaration_write.py:120-122 →
         DeclarationWriterError ATTEMPT_CAP_OR_SAMPLE_TARGET_MUST_BE_ONE（实测）
    FACT src/sigforge/application/futures_declaration_measurement.py:214-218 →
         _int(attempt_cap, ATTEMPT_CAP_INVALID, 1) / _int(valid_sample_target, SAMPLE_TARGET_INVALID, 1)
    FACT canonical writer 默认产出 attempt_cap = 1 / valid_sample_target = 1（实测 dry-build）
    ⇒ 本轮授权的 attempt_cap = 55 / valid_sample_target = 49 **无合法 materialization 路径**
  BLOCKER-2 即使获得授权，上游仍拒绝多样本：
    FACT src/sigforge/application/research_result_adapter.py → 多于一个 COMPLETE sample 时
         ResearchResultAdapterError EDGE_METRICS_AGGREGATION_UNDEFINED（实测 2-sample run）
    ⇒ ResearchResult / ResearchEvidence 平面目前只承载 1 个 COMPLETE sample；
      50-sample qualification 需要该平面获得明确的多样本授权（独立 Human Governance Decision）

未执行（严格遵守边界）
  未创建 r8 / R9… 任何 declaration（§11 明令禁止自行创建额外授权）
  未 reserve/submit 任何 attempt · 未发起任何订单 · 未移动资金 · 未打开 live_confirmation
  未修改 threshold · 未修改任何历史 EconomicSample / ResearchResult / ResearchEvidence / ledger

VERIFICATION
  pytest tests/test_measurement_qualification.py -q = 36 passed
    （aggregate 工件 verify / 篡改 / 不支持定义拒绝 / 累计公式 vs 均值 / 单样本一致性 /
      多样本正负 aggregate 驱动判据且**不筛选样本** / 错误 plane 与错误 contract 拒绝 /
      aggregate-gate 工件 / 历史工件仍可解析 / 上游 2-sample EDGE_METRICS_AGGREGATION_UNDEFINED）
  FULL pytest = NOT RUN · Frozen Zone = ZERO-DIFF · git diff --check = clean

STATE C — MEASUREMENT BLOCKED
  blocker = R8 authorization 的授权值（attempt_cap 55 / valid_sample_target 49）与既有 canonical
            declaration 契约（cap=1）冲突；且上游 ResearchResult 平面未授权多 sample
  required human decision（二选一或组合，均须显式授权）：
    (i)  按既有契约形态授权：一套 cap=1 的连续 declarations（每次一个 attempt），
         由人类明确授权该序列（不得由 agent 自行创建 R9…）
    (ii) 授权修改 declaration/validator 的 cap 语义（允许单 declaration 多 attempt），
         并同时授权 ResearchResult/ResearchEvidence 平面的多 sample 承载语义
  remaining attempt budget（unit 战役）= 60 − 5 = 55（未被本轮消耗）
```

---

## APPEND 2 — 2026-09-26（方案 (ii) 契约扩展 + R8 物化；窗口未开，未产生任何真实 attempt）

```text
HUMAN DECISION（本轮）= 采用方案 (ii)
  decision_id = HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION
  ① declaration 允许 attempt_cap >= 1 / valid_sample_target >= 1（一个 authorization = 一个连续 campaign）
  ② ResearchResult / ResearchEvidence 允许承载一个 campaign 的多个 valid EconomicSample

Declaration contract change（CHG-2026-09-060）
  · scripts/bm_edge_futures_declaration_write.py
      新增 --attempt-cap / --valid-sample-target；< 1 → ATTEMPT_CAP_OR_SAMPLE_TARGET_BELOW_ONE
      remaining-budget fail-closed（读 canonical attempt ledger + append-only evidence）：
        attempt_cap > 剩余 attempt → ATTEMPT_CAP_EXCEEDS_REMAINING_UNIT_BUDGET
        valid_sample_target > 剩余 valid → SAMPLE_TARGET_EXCEEDS_REMAINING_VALID_BUDGET
  · src/sigforge/application/futures_declaration_measurement.py
      _at_least_one()（cap/target >= 1）+ unit admission 上限校验
        （ATTEMPT_CAP_INVALID:unit_budget / SAMPLE_TARGET_INVALID:unit_budget / UNIT_BUDGET_MISSING）
      concurrency 仍固定 = 1（不变）

ResearchResult / ResearchEvidence multi-sample semantics
  · contracts/research_result.py：新增 sample_membership（**条件化身份键**——仅多 sample 载体出现，
    历史工件保持逐字节 identity 不变）
  · application/research_result_adapter.py：接受多个 COMPLETE sample；aggregate 不在此定义，
    由唯一权威 HG-MQ-AGGREGATE-2026-09-26 计算（SUM(net_pnl)/SUM(entry_notional)*10000），
    并携带 valid_sample_count / non_valid_sample_count / sample_membership；
    单 sample 仍走原 legacy 投影（逐字节不变）
  · application/measurement_qualification_producer.py：valid sample = COMPLETE sample
    （EXCLUDE / FAIL / INVALID 依 HG-BM-06A 排除在 valid n 之外，不进入 aggregate、不转 PASS、不静默丢弃）
  · claim / certification / production plane 未被触碰

Identity semantics（§12 要求）
  不同 sample set ⇒ 不同 canonical identity：ResearchResult 由 sample_membership 区分；
  MeasurementQualificationResult 由 measurement_observation_identity（canonical sequence）+ aggregate
  + sample_count 区分（实测：50-sample 与 49-sample 的 MQ/序列 id 均不同；
  同一 sample set 的不同提交顺序 → aggregate 与 id 相同）
  历史工件 76bcf984… / 78a4b120… / 3f943d81… 仍 parseable / verifiable / byte-stable

R8 materialization（授权值逐项一致）
  path = docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-8.json
  t4_fingerprint = 9e310de3402245114493a2b7e1216426aca1b2b5a74f551b5c1f30c25310c9d3
  authorization_id = HG-MQ-MEASUREMENT-2026-09-26-R8 · attempt_cap = 55 · valid_sample_target = 49
  maximum_notional = 50 · maximum_capital = 50 · maximum_concurrent_open_measurement = 1
  symbol = SOLUSDT · direction = LONG（来自 r2–r7 canonical direction，未猜测）
  window = 2026-09-26T09:00:00Z → 2026-09-27T09:00:00Z（24h）
  approved_by = Human Governance Decision — SigForge Measurement Qualification
  approved_at_utc = 2026-09-26T00:00:00Z · supersedes = r7 (84e4e57e…)
  validate_declaration(now = 2026-09-26T09:00:01Z) = PASS（cap 55 / target 49 / SOLUSDT / 24h）

Attempt ledger status / EconomicSample count
  consumed(r8 key) = 0 / 55（replay allowed）· unit-wide consumed = 5 / 60 · ledger rows = 17（未改动）
  evidence.jsonl = 3 行（未改动）· valid EconomicSample = 1（历史唯一）
  本轮未 reserve / 未 submit / 未发起任何订单：R8 窗口在 now = 2026-09-26T08:3xZ 时**尚未开启**，
  canonical validator 正确拒绝（WINDOW_INVALID:not_open）⇒ 依授权窗口执行，不提前

MeasurementQualification status（未变）
  3f943d81858d219022b2a6d9d43da6f4da0599c40ba75d74971ce8127a1a39a5 = NOT_QUALIFIED
  sample_sufficiency FAIL（1/50）· economic_edge_threshold FAIL（aggregate -10.828361 < 0 bps）

VERIFICATION
  tests/test_measurement_qualification.py = 42 passed，含：
    · 合成 50-sample campaign fixture 经**完全 canonical 链**（run→adapter→evidence→MQ）达 QUALIFIED
      （50 samples / aggregate ≥ 0 bps）；49-sample 判定 sample_sufficiency FAIL
    · aggregate 顺序无关；同一 sample set 同一 identity；不同 sample set 不同 identity
    · aggregate 工件 verify / 篡改 / 不支持定义 / plane / contract 全部 fail-closed
    · claim-plane criteria 在 campaign 规模仍 NOT_APPLICABLE
    · 历史 MQ 工件（76bcf984…/78a4b120…/3f943d81…）仍可解析且可 verify
  相关定向套件：writer/runner + adapter + M2 evidence/provenance = 全绿（合计 105+）
  git diff --check = clean · Frozen Zone = ZERO-DIFF · FULL pytest = NOT RUN

REAL_TRADING_ELIGIBLE = FALSE（33 blockers）· Production Strategy Authority = EMPTY
Mainnet = NOT REACHED · Binance orders = 0 · fund movement = 0 · live_confirmation = OFF
NO COMMIT / NO PUSH

STATE A — R8 MATERIALIZED（MEASUREMENT CAMPAIGN PENDING WINDOW）
  下一自动动作：窗口开启（2026-09-26T09:00:00Z）后，按既有 canonical runner 逐次执行
  reserve → submit → observe → settle → evidence → EconomicSample（每个新 valid sample 立即重算
  aggregate + MeasurementQualification）；不得早于窗口开启调用任何 order 端点。
  remaining Human Gate：MEASUREMENT → CANDIDATE（即使达到 50 / ≥0 bps 也不得自动形成 Candidate）
```
