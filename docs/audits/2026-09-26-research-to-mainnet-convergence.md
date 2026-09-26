# SigForge — Research → Mainnet Convergence Record

> **Type:** Live convergence record (append-only evidence; updated each round)
> **Round:** 2026-09-26 · `FINAL CONVERGENCE → PRODUCTION → REAL MAINNET`（总控指令）
> **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764` · branch `master` · ahead 28 / behind 0
> **Language:** 简体中文 · 标记 FACT / HUMAN DECISION / BLOCKER / NOT REACHED
> **Terminal state of this round:** `STATE B — STOP — HUMAN GATE`
> （`MEASUREMENT QUALIFICATION THRESHOLD HUMAN GATE`）

## 1. Baseline（本轮重新实测）

```text
FACT HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764（未变）· branch master · ahead 28 / behind 0
FACT staged 0 · unstaged = 前几轮遗留的既有修改（audit append / CHANGE-LEDGER row /
     research_unit_resolver α / 两个测试判定式）· untracked 集合与上一轮一致（含本轮新增文件）
FACT git diff --check = clean · Frozen Zone（layer5_execution · core/secrets ·
     core/config/binance_env.py · application/live_preflight.py · config/small_live · config/soak_demo）
     = ZERO-DIFF
FACT REAL_TRADING_ELIGIBLE = FALSE（small-live readiness 33 blockers 全为 False）
FACT Production Strategy Authority = EMPTY（config/production/strategy_registry.json = {"records": []}）
FACT NO Binance order · NO fund movement · NO live_confirmation · NO commit · NO push
FACT 本轮零代码写入、零工件写入、零治理写入（仅新增本记录文件）
```

## 2. Canonical chain（逐段状态，均可反向定位到 artifact / test / governance decision）

```text
DatasetIdentity            = MATERIALIZED  74fa5d3b8b50db325b96f91882ef868b5bf8445c005579e54ef252a66619ba4a
Dataset binding (P2 = α)   = VERIFIED      c39887fc69be41ce60ee9b2daf4a27d73adb1f85e3c5f0d0a081acd6a36ff5ec
ResearchRun                = PERSISTED     eeae916793fb1166b894621cefc8e0fd611fb821a016fdb5d60f267ced3a2e3f
CanonicalSequence          = 9d5fb908ae75ae1ca122ac8c2617c89f328d637468f74c337277dc339b4db314
ResearchResult             = PERSISTED     a76eda07143521e0769061a1fb4fac8bde6a9a36466c77725bdca391c040d706
ResearchEvidence           = PERSISTED     219c2a8e2b958c487ce27550b5b5cfd814e639d4582cb25db859ef6ecff6fc6e
MeasurementQualification   = BLOCKED       76bcf9842c36541200600ba6837693297b29d9cd357970a7a0604a210fc190a5
Candidate                  = NOT FORMED
EvidencePackage            = NOT REACHED
CertificationDecision      = NOT REACHED（不得自动批准）
Production Strategy Authority = EMPTY（不得自动授予）
StrategyDecision / TradeIntent / C07 / C08 / ExecutionPipeline / OMS / Binance = NOT REACHED
Execution Truth / Reconciliation / EconomicSample（mainnet） = NOT REACHED
```

## 3. Human Decisions already made（本轮不复问）

```text
HUMAN DECISION 2026-09-26 Decision A：Dataset Window 2026-09-26T07:15:00Z → 2026-09-27T07:15:00Z
HUMAN DECISION 2026-09-26 Decision B：T4 Remediation = APPROVE（original_t4_status 永久 = NOT_EXECUTED）
HUMAN DECISION 2026-09-26 P2 = α（resolver 消费显式 dataset-identity binding → 字节级身份）
HUMAN DECISION 2026-09-26 Qualification applicability = OPTION A — Measurement-only
    （记录 docs/governance/2026-09-26-measurement-only-qualification-decision.md · 台账 CHG-2026-09-057）
HUMAN DECISION 2026-09-26 总控指令：沿主线推进至 Mainnet Human Gate；复用既有 canonical 契约 /
    producer / store / verifier；不做无关重构；不扩大审计范围
```

## 4. Measurement Qualification — 当前唯一阻塞点（FACT）

```text
ARTIFACT docs/audits/2026-09-26-bm-edge-futures-t4-remediation-convergence/measurement_qualification_result.json
FACT criteria / status：
     provenance_binding       = PASS
     measurement_completeness = PASS
     sample_sufficiency       = NOT_RUN
     economic_edge_threshold  = NOT_RUN
     oos / robustness / replication / multiplicity = NOT_APPLICABLE
     qualification_status     = BLOCKED
     block_reasons            = (MEASUREMENT_QUALIFICATION_THRESHOLD_NOT_AUTHORIZED,)
     threshold_authority      = ""（空 = 无授权阈值）
FACT 历史真实测量（未改动、不得重测）：
     sample_count 1 · entry_notional 49.4706 · fee 0.04946855 · slippage 0 · funding 0
     gross_pnl -0.0041 · net_pnl -0.05356855 · net_bps -10.828361
     authorized_sample_target = 50（admission budget 事实，**不是**阈值）
```

## 5. Threshold authority determination（总控指令 §3 要求的判断）

```text
FACT 检索范围 = docs/ · config/ · src/ · tests/（关键词：measurement qualification threshold /
     measurement_qualification_threshold / minimum_sample / min_net_economic_edge / qualification_min）
FACT 结论 = **不存在** 针对 measurement-only qualification 的已授权阈值
     现存全部数值各自属于别的权威平面 / 别的语义，均不可搬用：
     · certification_min_samples = 50 · production_min_edge_bps = 22.0
       → config/governance.yaml:54-55，属 **Certification 平面**（B2/B3 禁止跨平面重述）
     · "Certification threshold 22bps / n>=50 / net>0 不变"
       → docs/research/RESEARCH-REENTRY-CONTRACT.md:34，明文自述为 **Certification 阈值**
     · sample_n_min = 200 · min_oos_cycles = 3
       → src/sigforge/layer7_evolution/alpha/claim_policy.py:18,24，属 **Claim 平面**（IC 语义）
     · minimum_sample "预注册（资格线 n>=50 仅下限，不放宽）"
       → RESEARCH-REENTRY-CONTRACT.md:136，是**新 hypothesis 的预注册字段**，且其引用的
         正是 certification 资格线；不含 economic-edge 分量，也不是本 unit 的授权阈值
     · per_symbol_oos_events 50 / pooled_oos_events 100 / replication 3/3
       → docs/research/rcs-11/admission.json，是**另一个 claim-bearing unit** 的预注册绑定值
     · valid_sample_target = 50 · measurement_attempt_cap = 60
       → BM-EDGE-FUTURES-ROUNDTRIP-1 admission.json:10,13，是**测量战役预算/目标**
         （总控指令 §3/§27 明令不得解释为 qualification threshold）
FACT 因此 MeasurementQualification 保持 BLOCKED；任何 agent 自行设定阈值都会构成
     "跨平面重述 / 发明阈值"，属被禁止行为
```

## 6. 下一 Human Gate 需要的最小决策（精确）

```text
STOP — HUMAN GATE

Measurement Qualification Threshold

    minimum_sample_count      = ?        （本 unit 当前 sample_count = 1）
    minimum_net_economic_edge = ?        （本 unit 当前 net_bps = -10.828361）
    economic edge unit        = ?        （bps / 其他，须与 measurement contract 口径一致）
    threshold_authority       = ?        （人类身份 / 授权来源文档）
    effective_at_utc          = ?

授权后立即执行（不再复问）：MeasurementQualification → producer → store → verifier →
     canonical artifact；随后按总控指令 §5 检查 Measurement → Candidate 边界（第二个 Human Gate）。
```

## 7. 下游状态（本轮均未进入，不得自动跨过）

```text
Candidate = NOT FORMED（form_candidate 仅接受 claim-plane QUALIFIED；Measurement → Candidate 未授权）
EvidencePackage = NOT REACHED · CertificationDecision = NOT REACHED（Certification 不得自动批准）
Production Strategy Authority = EMPTY（不得自动写 ACTIVE；granted_by / valid_from / valid_until 属人类）
StrategyDecision / TradeIntent / C07 / C08 / ExecutionPipeline / Policy / Risk / HITL / OMS / Binance
     = NOT REACHED
Execution Truth / Reconciliation / EconomicSample（mainnet） = NOT REACHED
REAL_TRADING_ELIGIBLE = FALSE
```

## 8. B-3 / B-4 / B-5 / B-6（本轮不阻断 MQ，仅记录，不修复）

```text
B-3 mapping 分叉 186f2cde…（lock 派生）vs 1399e22d…（ACTIVE registry + 实测）
B-4 design universe BTCUSDT/ETHUSDT vs measurement universe SOLUSDT
B-5 measurement-plane 声明指纹 6387afe9… 不能自复现
B-6 valid_sample_target / attempt_cap 跨平面同名不同义
FACT 四者均未阻断本轮的 MeasurementQualification 判定：provenance_binding / measurement_completeness
     已 PASS，阻塞原因是**阈值未授权**而非这四个冲突；若未来某阶段被它们阻断，必须建立独立
     Human Governance Decision，不得静默解决
```

## 9. Adversarial gates

```text
Gate A（ResearchResult → ResearchEvidence · no legacy identity guessing）：PASS（既有证据：字节级身份
     由文件字节重算；无 binding 时旧链指纹不变；篡改一律 fail-closed）
Gate B（MeasurementQualification → Candidate）：仍为 **NOT AUTHORIZED**（未形成 Candidate；
     qualification plane 隔离已由契约与测试证明）
Gate C / D / E：NOT REACHED（本轮未触及，不得自动跨过）
```

## 10. Verification（本轮定向）

```text
FACT 只读核验：HEAD / branch / divergence / staged / unstaged / untracked / Frozen Zone /
     REAL_TRADING_ELIGIBLE / Production Strategy Authority / registry / MQ artifact 逐项复核
FACT 阈值存在性检索：docs · config · src · tests（4 组关键词）→ 0 个 measurement qualification 阈值
FACT 本周无代码改动 ⇒ 未新跑测试；最近一次实现验证仍为 ADDENDUM 6
     （measurement qualification + qualification + candidate + adapter + governance = 89 + 133 passed）
FULL pytest = NOT RUN
```

## 11. Workspace safety

```text
HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764（未变）
Frozen Zone = ZERO-DIFF · git diff --check = clean
REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY
无 Binance 订单 · 无资金移动 · 无 live_confirmation · NO COMMIT · NO PUSH
本轮唯一写入 = 本记录文件（新增，未覆盖任何既有文件）
```

---

## APPEND 1 — 2026-09-26（第二轮总控指令：`FINAL RESEARCH → … → MAINNET CONVERGENCE`）

```text
FACT 本轮输入**未包含**任何新的 Human Threshold Decision；工作区亦无新增 threshold authority
FACT 复核（只读）：HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764（未变）· master · ahead 28
     · Frozen Zone = ZERO-DIFF · git diff --check = clean
     · REAL_TRADING_ELIGIBLE = FALSE（33 blockers）· Production Strategy Authority = EMPTY {"records": []}
FACT threshold authority 检索（docs · config · src · tests）再次确认：0 个 measurement qualification 阈值；
     唯一命中均为本轮的 OPTION A 实现与治理文本自身（threshold_authority 字段恒为空）
FACT MeasurementQualificationResult 复核（未改动）：
     id = 76bcf9842c36541200600ba6837693297b29d9cd357970a7a0604a210fc190a5
     status = BLOCKED · block_reasons = (MEASUREMENT_QUALIFICATION_THRESHOLD_NOT_AUTHORIZED,)
     threshold_authority = "" · criteria = provenance_binding PASS · measurement_completeness PASS ·
     sample_sufficiency NOT_RUN · economic_edge_threshold NOT_RUN · claim 四项 NOT_APPLICABLE
FACT 本轮未做泛化审计、未重跑历史矩阵、未新增代码/工件/治理写入（仅本 append 段）
STATE B — STOP — HUMAN GATE（Measurement Qualification Threshold）
```

---

## APPEND 2 — 2026-09-26（Human Threshold Decision 已下达并执行）

```text
HUMAN DECISION（本轮，唯一治理输入）
    minimum_sample_count      = 50
    minimum_net_economic_edge = 0
    economic_edge_unit        = bps
    threshold_authority       = Human Governance Decision — SigForge Measurement Qualification
    effective_at_utc          = 2026-09-26T00:00:00Z
    决策 ID = HG-MQ-THRESHOLD-2026-09-26

GOVERNANCE / CONTRACT
    · docs/governance/2026-09-26-measurement-qualification-threshold-decision.md（决策记录）
    · docs/governance/2026-09-26-measurement-qualification-threshold.json（机器可读阈值工件）
      threshold_fingerprint = db4d30899ef5c55b020688245be8cd55dd9dc8de6b198c243baae88d7eb149f1
      plane = MEASUREMENT_QUALIFICATION · applies_to = MEASUREMENT_ONLY ·
      measurement_contract_ref = bm-economic-edge-roundtrip-v1 · verify_threshold = PASS
    · docs/governance/CHANGE-LEDGER.md 追加 CHG-2026-09-058（跨越已定义 Human Gate）
    · src/sigforge/contracts/measurement_qualification_threshold.py（新增：payload/seal/load/verify）
    · measurement_qualification_producer.py 新增可选 threshold 输入：校验工件 + plane/contract 绑定，
      按授权值严格计算两个阈值判据并记录 threshold_authority + threshold_fingerprint
      （fingerprint 为 provenance-only，不进入 identity payload，故先前的 BLOCKED 工件保持可验证）

MEASUREMENT QUALIFICATION（真实结果，未做任何事实修改）
    measurement_qualification_result_id =
        78a4b120b7b9c544a124ddb13cbfc35db15fadcc580ed47d284c8b6d55936be0
    path = docs/audits/2026-09-26-measurement-qualification-threshold-gate/measurement_qualification_result.json
    provenance_binding        = PASS
    measurement_completeness  = PASS
    sample_sufficiency        = FAIL   （sample_count = 1 < authorized 50）
    economic_edge_threshold   = FAIL   （net_bps = -10.828361 < authorized 0 bps）
    oos / robustness / replication / multiplicity = NOT_APPLICABLE
    qualification_status      = NOT_QUALIFIED
    verify（intrinsic + store）= PASS

CANDIDATE / DOWNSTREAM
    Candidate = NOT FORMED（NOT_QUALIFIED ⇒ 不进入 Measurement → Candidate 边界）
    EvidencePackage / CertificationDecision / Production Strategy Authority / StrategyDecision /
    TradeIntent / C07 / C08 / ExecutionPipeline / OMS / Binance / Execution Truth / EconomicSample
    = NOT REACHED

HISTORICAL FACTS（未改动）
    EconomicSample 3613f721… · CanonicalSequence 15a5e87b… · runtime research_run_id b1936d16…
    original_t4_status = NOT_EXECUTED
    先前 MQ 工件 76bcf984…（BLOCKED）保持逐字节不变、可验证

VERIFICATION
    pytest tests/test_measurement_qualification.py + tests/test_futures_t4_remediation_binding.py
        = 41 passed（含阈值工件自指纹/篡改/跨平面/跨 contract 拒绝、真实值 NOT_QUALIFIED、
          fixture 授权阈值下 QUALIFIED 仅可经工件达成、identity 不含 threshold_fingerprint）
    tests/governance 等定向套件见本轮报告；FULL pytest = NOT RUN
    Frozen Zone = ZERO-DIFF · git diff --check = clean

STATE
    STOP — MEASUREMENT NOT QUALIFIED（真实原因：授权阈值 50 samples / 0 bps 未被当前真实测量满足）
    不得修改阈值、不得修改样本或经济测量数据以强行推进；
    后续任何推进都必须来自新的真实测量数据或新的 Human Governance Decision。
```

---

## APPEND 3 — 2026-09-26（REAL MEASUREMENT → QUALIFICATION 轮：核验结果为授权耗尽）

```text
FACT 定向核验（只读，无真实测量、无订单、无 artifact 修改；now_utc = 2026-09-26T08:13:52Z）
  · attempts.jsonl = 17 行 / 去重 attempt = 5（#1–#4 ABORTED、#5 COMPLETE）
  · evidence.jsonl = 3 行（FAILED ×2 + COMPLETE_SAMPLE ×1）
  · valid EconomicSample = 1 / 50 · invalid/rejected = 2 · duplicate = 0
  · 声明 r1–r7 窗口当前都在开窗，但每个 authorization 的 attempt_cap = 1 均**已耗尽**：
      r3 HG-1-SOLUSDT-1 · r4 HG-1-SOLUSDT-2 · r5 HG-1-SOLUSDT-3 ·
      r6 HG-1-SOLUSDT-4 · r7 HG-1-SOLUSDT-5 → 全部 consumed 1 / cap 1 ⇒ replay denied

BLOCKER-1 = MEASUREMENT AUTHORIZATION EXHAUSTED
    需要新的 Human Measurement Authorization（新 declaration / authorization_id / 窗口 / caps）
BLOCKER-2 = AGGREGATE ECONOMIC EDGE 语义未定义
    producer:220-223 ECONOMIC_SUMMARY_AGGREGATION_UNDEFINED；contract 与 threshold 均未定义
    50 个样本的 aggregate 语义 ⇒ 即使有授权也无法完成 50-sample qualification

MeasurementQualification 保持 = NOT_QUALIFIED（78a4b120…，未改动）
Downstream 全部 NOT REACHED · REAL_TRADING_ELIGIBLE = FALSE · registry EMPTY
Frozen Zone = ZERO-DIFF · git diff --check = clean · NO COMMIT / NO PUSH
本轮记录：docs/audits/2026-09-26-real-measurement-qualification-convergence.md（新增）
STATE D — STOP — MEASUREMENT AUTHORIZATION EXHAUSTED
```

---

## APPEND 4 — 2026-09-26（Aggregate 定义已物化；新测量授权因契约冲突无法物化）

```text
HUMAN DECISION A（已执行）= HG-MQ-AGGREGATE-2026-09-26
  aggregate_definition = cumulative_net_pnl_over_cumulative_entry_notional_x10000
  artifact / fingerprint = docs/governance/2026-09-26-measurement-qualification-aggregate-decision.json
                           · 84cdeb965b5f6410b7309e9ede752f1247f7b1ee27e6bb60edbb54cd7c845d23
  threshold 工件未改动（50 samples / 0 bps 保持）· CHANGE-LEDGER 追加 CHG-2026-09-059

MeasurementQualification 重算（aggregate 已消费）
  3f943d81858d219022b2a6d9d43da6f4da0599c40ba75d74971ce8127a1a39a5 = NOT_QUALIFIED
  sample_sufficiency FAIL（1/50）· economic_edge_threshold FAIL（aggregate -10.828361 < 0 bps）
  path = docs/audits/2026-09-26-measurement-qualification-aggregate-gate/measurement_qualification_result.json
  历史 MQ 工件 76bcf984…（BLOCKED）与 78a4b120…（threshold-only）仍逐字节可验证、可解析

HUMAN DECISION B（未物化）= R8 授权 attempt_cap 55 / valid_sample_target 49
  BLOCKER-1 canonical declaration writer/validator 固定 cap=1（实测 ATTEMPT_CAP_OR_SAMPLE_TARGET_MUST_BE_ONE）
  BLOCKER-2 canonical ResearchResult adapter 拒绝 >1 COMPLETE sample（实测 EDGE_METRICS_AGGREGATION_UNDEFINED）
  canonical direction = LONG（来自 r2–r7，未猜测）
  未创建 r8/R9… · 未 reserve/submit 任何 attempt · 未下单 · 未移动资金 · NO COMMIT / NO PUSH

VERIFICATION: tests/test_measurement_qualification.py = 36 passed · Frozen Zone ZERO-DIFF · diff --check clean
STATE C — MEASUREMENT BLOCKED（等待人类就 declaration cap 契约与多样本承载语义作出决定）
```

---

## APPEND 5 — 2026-09-26（方案 (ii) 契约扩展已实现；R8 已物化，等待授权窗口开启）

```text
HUMAN DECISION = 方案 (ii)（decision_id = HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION）
Declaration contract extension（CHG-2026-09-060）
  writer：--attempt-cap / --valid-sample-target（≥1）+ 剩余 unit budget fail-closed
  validator：cap/target ≥ 1 + unit admission 上限（unit_budget）
  concurrency 仍 = 1
ResearchResult / ResearchEvidence multi-sample semantics
  sample_membership = **条件化身份键**（仅多 sample 出现；历史工件 byte-stable）
  aggregate 仍只由 HG-MQ-AGGREGATE-2026-09-26 定义（adapter 不自定聚合）
  valid sample = COMPLETE；EXCLUDE/FAIL/INVALID 依 HG-BM-06A 排除，不进入 aggregate
R8 materialized
  9e310de3402245114493a2b7e1216426aca1b2b5a74f551b5c1f30c25310c9d3
  HG-MQ-MEASUREMENT-2026-09-26-R8 · cap 55 · target 49 · SOLUSDT · LONG · 50/50 USDT
  window 2026-09-26T09:00:00Z → 2026-09-27T09:00:00Z · supersedes r7
  validate@window-start = PASS；now（08:3xZ）< 09:00Z ⇒ 未 reserve / 未下单（WINDOW_INVALID:not_open）
ledger：consumed(r8) = 0/55 · unit-wide 5/60 · rows 17（未改动）· evidence 3 行（未改动）
MeasurementQualification 仍 = NOT_QUALIFIED（3f943d81…，1/50，aggregate -10.828361）
VERIFICATION：tests/test_measurement_qualification.py = 42 passed（含合成 50-sample campaign 经
  完全 canonical 链达 QUALIFIED）· 相关定向套件全绿 · Frozen Zone ZERO-DIFF · diff --check clean
REAL_TRADING_ELIGIBLE = FALSE · Authority EMPTY · Mainnet NOT REACHED · NO COMMIT / NO PUSH
STATE A — R8 MATERIALIZED（等待 2026-09-26T09:00:00Z 窗口开启后按 canonical runner 执行 campaign）
下一个 Human Gate：MEASUREMENT → CANDIDATE（即使达标也不得自动形成 Candidate）
```
