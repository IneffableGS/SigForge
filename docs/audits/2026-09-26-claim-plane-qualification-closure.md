# Claim-Plane Qualification Closure（READ / VERIFY / PREPARE）

> **Type:** Qualification Human Gate readiness evidence（只读核验；零代码变更）
> **Date (UTC):** 2026-09-26（实际 UTC 16:05Z） · **HEAD:** `d3e027cfe94fe70a01bde69099b23a52e33d3a0e`
> **Human decision in force:** CLAIM-PLANE QUALIFICATION CLOSURE = APPROVED（仅授权检查/准备/验证）
> **Predecessors:** `docs/audits/2026-09-26-human-gate-production-convergence.md` ·
> `docs/audits/2026-09-26-r8-attempt8-execution-report.md` ·
> `docs/audits/2026-09-26-development-stage-1-closure.md`
> **Labels:** FACT / VERIFIED / UNKNOWN / NOT PRESENT（anti-drift protocol）
> **本轮禁止动作（已遵守）:** 未执行 R8 #9 · 未做任何真实 measurement · 未调用 order endpoint ·
> 未创建 Candidate / EvidencePackage / Certification / Authority / StrategyDecision /
> ProductionExecutionAuthorization / production TradeIntent · 未修改 REAL_TRADING_ELIGIBLE ·
> 未修改 Frozen Zone / D1 / D14 / 任何阈值 / 任何历史 artifact · 未 push

---

## 1. Baseline（本轮重新核验）

```text
FACT HEAD = d3e027cfe94fe70a01bde69099b23a52e33d3a0e · master · origin/master ahead 37 / behind 0
FACT staged 空 · tracked 修改 = 0 · untracked = 13 项（.codex/ 与历次 audit 文档；本轮新增 1 项 = 本文件）
FACT Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE（production，derived）= FALSE
FACT Production Strategy Authority registry = {"kind":"production_strategy_registry","version":1,"records":[]}
FACT D1 = B · D14 = FAIL_CLOSED · D15(#8) = APPROVE（上轮已执行）
FACT R8：Attempt #1–#8 · valid COMPLETE samples = 9 / 50 · aggregate_net_bps = −10.645309 ·
     MeasurementQualification = NOT_QUALIFIED · Attempt #9 = NOT EXECUTED（本轮未执行）
FACT Candidate = NONE · EvidencePackage = NONE · Certification = NONE · Authority = EMPTY ·
     StrategyDecision = NONE · ProductionExecutionAuthorization = NONE · production TradeIntent = NONE
FACT docs/audits/2026-09-26-r8-measurement-campaign-convergence/snapshot-8/ 仅含
     measurement_qualification_result.json（无 claim-plane qualification 工件）
```

---

## 2. ResearchResult inventory（真实资产，非文件名推断）

```text
FACT canonical store 目录：data/research_results/ —— 仅 1 个工件
  research_result_id = a76eda07143521e0769061a1fb4fac8bde6a9a36466c77725bdca391c040d706
    research_run_id                 = eeae916793fb1166b894621cefc8e0fd611fb821a016fdb5d60f267ced3a2e3f
    research_unit_ref               = BM-EDGE-FUTURES-ROUNDTRIP-1
    hypothesis_ref                  = EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP
    dataset_identity_fingerprint    = 74fa5d3b8b50db325b96f91882ef868b5bf8445c005579e54ef252a66619ba4a
    validation_contract_ref         = bm-economic-edge-roundtrip-v1
    validation_trace_ids            = [d9ee9c787d46bba23b4d71f224b7247f, e8e14e70fb10a10699b2a019498ccd55]
    sample_count                    = 1
    measurement_status              = MEASURED
    edge_metrics                    = entry_notional 49.4706 · fee 0.04946855 · funding 0 ·
                                      gross_pnl −0.0041 · slippage 0 · net_pnl −0.05356855 ·
                                      net_bps −10.828361（单样本）
    producer_identity               = sigforge-t4-remediation-v1（produced_at_utc 2026-09-26T07:20:00Z）
    oos_artifact_refs               = {}  （EMPTY）
    window_returns_source           = ""  （EMPTY）
    returns_fingerprint / returns_ref = ""（EMPTY）
    measurement_source_fingerprint  = ""  （EMPTY）
    ic_mean / ir / sharpe / calmar / max_drawdown = null（无 IC 系列指标）

FACT R8 campaign（另一存储域）：data/research_campaigns/R8/snapshot-2 … snapshot-8（+ 各自 rebuild）
  snapshot-8 result  = 82655a881b58706b0c030d6d84f7d6eee59f6bbf7b6697c22223f8a532d79e4a
     sample_count 8 · measurement_status MEASURED · 同一 unit/hypothesis/dataset(74fa5d3b…)
     oos_artifact_refs = {} · window_returns_source = "" · returns_fingerprint = "" ·
     measurement_source_fingerprint = ""（与 canonical result 同样为空）
FACT data/research（该名字的目录）不存在 —— 研究资产只存在于上述两个存储域
```

---

## 3. ResearchEvidence inventory

```text
FACT canonical store 目录：data/research_evidence/ —— 仅 1 个工件
  research_evidence_id = 219c2a8e2b958c487ce27550b5b5cfd814e639d4582cb25db859ef6ecff6fc6e
    research_result_id / research_result_fingerprint = a76eda07…（锚定一致）
    research_run_id / research_unit_ref / hypothesis_ref / validation_contract_ref /
    dataset_identity_fingerprint / validation_trace_ids / edge_metrics / sample_count(1) 与 §2 相同
    evidence_fingerprints = {}（EMPTY）· oos_artifact_refs = {} · window_returns_source = ""（EMPTY）
FACT R8 campaign：snapshot-8 evidence = 5d2ae23e812e5753f8dd7a48966059fd0d178d606331dcc1bed932fe294d8a10
     （sample_count 8 · 与 result 82655a88… 对应；其余字段同样为空）
FACT 结论：ResearchEvidence 的 provenance 锚定（result id/fingerprint、run、unit、hypothesis、
     dataset、validation trace）是**完整且一致的**；而 **claim-level 证据（oos_artifact_refs /
     window_returns_source / returns_fingerprint / measurement_source_fingerprint）为空**。
```

---

## 4. Dataset / hypothesis / validation provenance（VERIFIED）

```text
FACT unit identity（docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/identity.json）
  research_unit_ref 7385dcc3c3d6e3df02d7d845232396151f038ed2d49f9b4b08cbe5a48a9308df（identity_sha256）
  lock             186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035（LOCKED · R2 · FINAL）
  research_line = ECONOMIC_EDGE · evidence_domain = REAL_EXCHANGE_FILL ·
  evidence_type = DIRECTIONAL_TRADE_EDGE · measurement_semantics = ROUND_TRIP ·
  measurement_procedure_identity = bm-economic-edge-roundtrip-v1 ·
  research_timeframe = EVENT_DRIVEN · strategy_logic_fingerprint = NOT_APPLICABLE ·
  factor_family_ids = []（EMPTY）· hypothesis_family_id = EXECUTION_ECONOMIC_EDGE
FACT dataset identity
  T4 侧：74fa5d3b8b50db325b96f91882ef868b5bf8445c005579e54ef252a66619ba4a（qualification/result 使用）
  R8 测量侧：6387afe9f8535c543edfe33531a39732e0b5d453e9e1e297db8f8db0a3346a3d（measurement declaration 使用）
  research_dataset_identity_binding_fingerprint = c39887fc69be41ce60ee9b2daf4a27d73adb1f85e3c5f0d0a081acd6a36ff5ec
  （两个 dataset identity 均为已记录事实；本报告只记录，不解释、不合并）
FACT hypothesis mapping fingerprint = 1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234
FACT validation：validation_contract_ref = bm-economic-edge-roundtrip-v1 ·
     validation_trace_ids = 2 条（d9ee9c78… / e8e14e70…）· 该 trace 属 measurement 程序
FACT 未使用 filename / timestamp / run-name 猜测任何身份
```

---

## 5. Qualification contract（现行生产者与校验器，未修改）

```text
FACT schema：src/sigforge/contracts/qualification_result.py
     QUALIFICATION_CRITERIA = ("oos", "robustness", "replication", "multiplicity")
     CRITERION_STATUSES = ("PASS", "FAIL", "NOT_RUN")
     QUALIFICATION_STATUSES = ("NOT_RUN", "QUALIFIED", "NOT_QUALIFIED", "INSUFFICIENT")
     result_id = qualification_result_fingerprint = SHA256(canonical sealed payload)
     claim_status ∈ {CLAIMED, NOT_CLAIMED, INSUFFICIENT, FALSIFIED}
     每个 criterion 需要 CriterionArtifactRef(ref, sha256)（引用 + 完整性）
FACT producer：src/sigforge/application/qualification_result_producer.py::build_qualification_result
     · 缺失 criterion artifact            → NOT_RUN
     · artifact 存在但 sha256 不匹配       → FAIL
     · artifact 存在且 sha256 匹配         → PASS
     · multiplicity 可由 multiplicity_governance 覆盖（VERIFIED/NOT_REQUIRED→PASS；
       BLOCKED→FAIL；其他→NOT_RUN）
     · QUALIFIED = claim_status == CLAIMED AND 四个 criterion 全 PASS AND unit locked(lock_sha256 非空)
     · claim INSUFFICIENT → INSUFFICIENT；其余 → NOT_QUALIFIED
FACT verifier：src/sigforge/application/qualification_result_verifier.py
     intrinsic：schema / fingerprint 重算 / status 与 criteria·claim·lock 一致
     extrinsic：unit·hypothesis·evaluation contract 绑定 + criterion artifact sha256 必须匹配；
     `verify_qualification_result_reference` 在 status != QUALIFIED 时直接给出
     QUALIFICATION_STATUS:<status> ⇒ 非 QUALIFIED 的引用无法通过
FACT claim plane 阈值（既有治理，未修改）：sample_n_min = 200（每日 IC 点/cycle）·
     min_oos_cycles = 3 · claim 必须由 evaluate_claim → resolve_cycle_boundaries →
     partition_by_boundaries → ClaimVerdict 产生（src/sigforge/layer7_evolution/alpha/）
FACT claim-plane 与 measurement-plane 是两个不同平面（B2/B3，既有治理）
```

---

## 6–9. OOS / Robustness / Replication / Multiplicity（逐项判定）

| Requirement | Current State | Evidence | Status |
|---|---|---|---|
| ResearchResult | EXISTS（canonical a76eda07…；campaign 82655a88…） | data/research_results · data/research_campaigns/R8/snapshot-8 | PASS（provenance 完整） |
| ResearchEvidence | EXISTS（canonical 219c2a8e…；campaign 5d2ae23e…） | data/research_evidence · snapshot-8/evidence | PASS（provenance 完整） |
| Dataset identity | EXISTS（74fa5d3b… / 6387afe9…；binding c39887fc…） | 见 §4 | PASS |
| Hypothesis identity | EXISTS（mapping 1399e22d…；hypothesis_ref EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP） | 见 §4 | PASS |
| Validation trace | EXISTS（2 条 trace id；contract bm-economic-edge-roundtrip-v1） | 见 §4 | PASS |
| OOS | **NOT PRESENT**（本 unit 无任何 OOS artifact；`oos_artifact_refs = {}`） | 全仓库检索：OOS 工件仅存在于其他 unit（H-XSEC 2026-08-28、production_alpha/sol_usdt） | NOT_RUN（producer 语义） |
| Robustness | **NOT PRESENT**（本 unit 无 artifact） | 全仓库检索：robustness_result.json 仅见 `docs/audits/2026-08-27-h-xsec-official-evidence/`（另一 unit） | NOT_RUN |
| Replication | **NOT PRESENT**（本 unit 无 artifact） | 同上目录 replication_result.json（另一 unit） | NOT_RUN |
| Multiplicity | **NOT PRESENT**（本 unit 无 artifact；亦无 multiplicity_governance 对象） | 同上目录 multiplicity_review.json（另一 unit）· rcs-12 / rcs-14c 各有 claim-evidence.json（其他 unit） | NOT_RUN |
| Economic qualification（measurement plane） | EXISTS but NOT_QUALIFIED | R8：9 / 50 · aggregate −10.645309 bps · MQ 工件 snapshot-8 | FAIL（阈值未达） |
| Claim status | **NOT_CLAIMED**（且 claim_verdict_fingerprint 为空） | docs/audits/2026-09-26-bm-edge-futures-t4-remediation-convergence/qualification_result.json | NOT_CLAIMED（无 ClaimVerdict artifact） |

```text
FACT 结论（按现行 producer 规则，无需修改任何 contract）：
     criterion_results = { oos: NOT_RUN, robustness: NOT_RUN, replication: NOT_RUN,
                           multiplicity: NOT_RUN }
     claim_status      = NOT_CLAIMED · research_unit_lock_sha256 非空（unit 已 LOCK）
  ⇒ qualification_status = NOT_QUALIFIED

FACT 结构性观察（只记录，不作结论）：
     本 unit 的 identity 声明 factor_family_ids = []、strategy_logic_fingerprint = NOT_APPLICABLE、
     evidence_domain = REAL_EXCHANGE_FILL、measurement_semantics = ROUND_TRIP；
     而 claim plane 的合同要求 IC 系列 / 200 日 IC 点每 cycle / ≥3 OOS cycle。
     即：**claim-plane 所需的证据类型与本 unit 既有资产类型不同**，
     四个 criterion 属「从未产生」而非「产生后被拒绝」。
UNKNOWN：是否存在其他研究 unit 的真实 claim-plane 资产可用于同一 hypothesis —— 本轮未检索其他 unit
     （不扩大范围）；如需，应由人类指定研究对象
```

---

## 10. Measurement evidence 的定位（FACT）

```text
FACT R8 measurement 证据 = 真实 Binance round trip 的 economic / execution 证据：
     Attempt #1–#8 · valid COMPLETE samples 9 · aggregate_net_bps −10.645309 ·
     MeasurementQualification = NOT_QUALIFIED（阈值 50 samples / ≥0 bps，未修改）
FACT 其 plane 标记：applicability = MEASUREMENT_ONLY（measurement-only qualification decision）
FACT 在 claim plane 中的定位（按现行 contract）：
     它是 economic validation / execution evidence 的真实来源，**不是** claim-plane qualification
     的 admission evidence；亦不得因「真实 Binance 证据」自动提升为 Candidate admission evidence
FACT D1 = B 仍然有效：MeasurementResult 不构成 Candidate admission shortcut
FACT 本轮未执行 R8 #9；未新增任何 measurement sample
```

---

## 11. Candidate boundary（VERIFIED：fail-closed 未被绕过）

```text
FACT src/sigforge/application/candidate_formation.py::form_candidate
     · qualification_result 缺失 → CandidateFormationError("QUALIFICATION_RESULT_MISSING")
     · qualification_store 缺失 → "QUALIFICATION_STORE_MISSING"
     · 存储态与传入态不一致 → "QUALIFICATION_RESULT_NOT_CANONICAL"
     · verifier 不通过         → "QUALIFICATION_RESULT_INVALID:<reasons>"
     · 第 41-42 行：qualification_status != "QUALIFIED" → "QUALIFICATION_RESULT_NOT_QUALIFIED"
FACT 当前 claim-plane QualificationResult 的 qualification_status = NOT_QUALIFIED
  ⇒ form_candidate 必然拒绝 ⇒ **Candidate = NONE 是正确状态**（fail-closed；未绕过、未修改）
FACT qualification artifact 可被默认 store 解析：
     QualificationResultStore.default() glob = docs/audits/**/qualification_result.json
     （data/canonical/qualification 不存在，但默认 glob 覆盖 docs/audits 下的既有工件）
FACT 未创建的产物：Candidate / EvidencePackage / Certification / Authority / StrategyDecision /
     ProductionExecutionAuthorization / production TradeIntent（data/canonical 不存在）
```

---

## 12. D14（P5 continuity）

```text
FACT docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json
     status = P5_FAIL_CLOSED · missing_days = [2026-08-31, 2026-09-01, 2026-09-02, 2026-09-03]
FACT 本轮未 reopen / 未 WAIVE / 未修改任何 P5 语义或历史
FACT P5 在代码层仍仅被 governance_state check 读取（certification / authority /
     REAL_TRADING_ELIGIBLE 无 P5 引用）
```

---

## 13. D16（最终 live 谓词相关事实）

```text
FACT REAL_TRADING_ELIGIBLE（derived，本轮实跑）= FALSE（8 项条件全 false）
FACT readiness（small_live）= eligible False（33 项 blockers）
FACT measurement authorization ≠ production execution authorization（结构隔离，前轮已验证；
     本轮再次确认：无 production authorization artifact、无 ACTIVE Authority）
FACT 本轮未修改 REAL_TRADING_ELIGIBLE，未新增任何 setter / env / CLI override
UNKNOWN（如需另行处理，属 Human Governance item，本轮不修改）：D16 的最终条件集合尚未被人类裁定
```

---

## 14. Verification（本轮执行）

```text
PASS  tests/test_qualification_result.py · tests/test_qualification_runtime_chain.py ·
      tests/test_candidate_lifecycle.py · tests/test_mainline_seam_failclosed.py ·
      tests/test_m2_research_result.py · tests/test_m2_research_result_store.py ·
      tests/test_m2_research_evidence_qualification.py ·
      tests/test_measurement_qualification.py · tests/test_threshold_invariants.py = 95 passed
PASS  git diff --check = clean（本轮 src/tests/config 变更 = 0）
PASS  Frozen Zone = ZERO-DIFF
FACT  只读核验手段：文件系统 inventory（data/research_results · data/research_evidence ·
      data/research_runs · data/research_campaigns/R8）· 工件 schema 读取 · producer/verifier 源码 ·
      跨仓库 artifact 名称检索；未使用 filename/timestamp 猜测身份
FACT  未运行 full pytest（本轮不要求）；未运行任何会写 canonical artifact 的 producer
FACT  未执行 R8 #9 · 未做任何真实 measurement · 未调用 Binance order endpoint
```

---

## 15. Human Gate decision（本轮终止点）

```text
STOP — QUALIFICATION HUMAN GATE

Current state:
  Claim-plane Qualification（按现行 contract）= NOT_QUALIFIED
    claim_status = NOT_CLAIMED（无 ClaimVerdict artifact；claim_verdict_fingerprint 为空）
    oos = NOT_RUN · robustness = NOT_RUN · replication = NOT_RUN · multiplicity = NOT_RUN
    （四项均为 NOT PRESENT：本 unit 从未产生该类 artifact）
    unit LOCKED（186baa8b…）· ResearchResult / ResearchEvidence provenance 完整
  Measurement plane = NOT_QUALIFIED（9 / 50 · aggregate −10.645309 bps）
  Candidate = NONE（正确的 fail-closed 结果）

Blocking artifact（缺口，非错误）:
  oos / robustness / replication / multiplicity 四类 criterion artifact：本 unit NOT PRESENT
  ClaimVerdict artifact（claim plane）：本 unit NOT PRESENT

Required decision（人类）——以下为可选方向，未替人类选择:
  (a) 是否继续 R8 measurement（D15 延续；当前 9/50、aggregate −10.645309 bps）——
      但 measurement 不构成 claim-plane qualification（D1 = B）
  (b) 是否为该 hypothesis 启动 claim-plane 研究（需要 IC 系列 / ≥3 OOS cycle / ≥200 日 IC 点
      每 cycle 等真实证据），由现有 claim plane 产生 ClaimVerdict
  (c) 是否指定/建立另一个研究 unit 来承载 claim-plane 证据
  (d) 若认为现有 contract 无法表达本 unit 的 evidence domain，则需 Human Governance Decision
      （本轮不修改任何 contract）

Why automation cannot proceed:
  现行 producer 规则要求 claim CLAIMED + 四项 criterion 全 PASS + unit LOCKED；
  本 unit 的 claim verdict 与四项 criterion artifact 均不存在，
  自动化的唯一合法结果是 NOT_QUALIFIED —— 不存在「自动补齐即可通过」的路径，
  也不得修改 contract / 阈值 / 历史 evidence 来制造 QUALIFIED。

No code change required: YES（本轮未发现 P0 correctness blocker；
     producer / verifier / form_candidate 行为与治理语义一致，均 fail-closed）
```

---

## 16. Remaining blockers（类型化）

```text
类型 C（缺真实证据）
  C-1  claim-plane ClaimVerdict 不存在（claim_status NOT_CLAIMED，fingerprint 为空）
  C-2  oos / robustness / replication / multiplicity 四类 criterion artifact 全部 NOT PRESENT
  C-3  measurement 侧仅 9 / 50 有效样本，aggregate −10.645309 bps（NOT_QUALIFIED）
类型 D（缺 Human Decision）
  D-1  D1 = B 已定；但「本 unit 的 claim-plane 证据如何产生」未定（§15 的 a–d 方向）
  D-2  D14（P5 continuity）与 D16（最终 live 谓词）仍待决
类型 E（缺 Human Authorization）
  E-1  R8 #9 及后续真实 measurement 未授权（本轮未执行）
  E-2  Certification / Authority / Production Execution Authorization 均未到达
类型 A（缺代码）
  NONE —— 未发现 P0；qualification producer/verifier 与 candidate gate 均按现行 contract 正确 fail-closed
类型 F（已进入真实执行阶段）
  NO —— 仅 measurement plane 有真实成交；production execution = 未进入
```

---

## 附：本轮终态摘要

```text
CLAIM-PLANE QUALIFICATION = READY FOR HUMAN GATE

ResearchResult = VERIFIED（canonical a76eda07… / campaign 82655a88…）
ResearchEvidence = VERIFIED（canonical 219c2a8e… / campaign 5d2ae23e…）
Dataset identity = VERIFIED（74fa5d3b… / 6387afe9… / binding c39887fc…）
Hypothesis identity = VERIFIED（mapping 1399e22d…）
Validation trace = VERIFIED（2 trace ids · bm-economic-edge-roundtrip-v1）

OOS = NOT PRESENT（NOT_RUN）
Robustness = NOT PRESENT（NOT_RUN）
Replication = NOT PRESENT（NOT_RUN）
Multiplicity = NOT PRESENT（NOT_RUN）
Claim status = NOT_CLAIMED

Measurement evidence = 9 / 50 · aggregate −10.645309 bps（MEASUREMENT_ONLY）

Qualification = NOT_QUALIFIED
Candidate = NONE

REAL_TRADING_ELIGIBLE = FALSE · Frozen Zone = ZERO-DIFF · No push
NEXT HUMAN GATE = Qualification evidence path（§15 a–d）
```
