# Measurement Qualification → Candidate Boundary — Governance Decision Package

> **Type:** DECISION PACKAGE（只整理事实、影响与决策问题；**不是 DECISION**，不含任何批准）
> **Date (UTC):** 2026-09-26 · **HEAD:** `bc1297c` · branch `master`
> **Language:** 中文简体 · 标记 FACT / VERIFIED / NOT AUTHORIZED / UNKNOWN
> **Status:** `PENDING_HUMAN_DECISION`（本文件不改变任何治理语义、不创建任何 Candidate）

## 1. 当前事实

```text
FACT HEAD bc1297c · master · ahead 29 / behind 0 · Frozen Zone = ZERO-DIFF · git diff --check clean
FACT REAL_TRADING_ELIGIBLE = FALSE（33 blockers）· Production Strategy Authority = {"records":[]}
FACT R8：Attempt #7 = COMPLETE · Attempt #8 = NOT EXECUTED · consumed 7/55 · valid EconomicSample 8/50
FACT R8 aggregate_net_bps = −10.623172（< 0 bps）
FACT snapshot-8：ResearchResult 82655a88… · ResearchEvidence 5d2ae23e… ·
     MeasurementQualificationResult 582eea6f… = NOT_QUALIFIED
     （sample_sufficiency FAIL 8/50 · economic_edge_threshold FAIL · provenance_binding PASS ·
       measurement_completeness PASS）
FACT Candidate = NOT FORMED · EvidencePackage / Certification / Authority / StrategyDecision /
     TradeIntent / C07 / C08 production route = 全部 NOT REACHED
```

## 2. Measurement Plane 定义（FACT）

```text
owns        : 真实交易所成交（REAL_EXCHANGE_FILL）→ 一次 round trip → measured net economic
              return / bps → DIRECTIONAL_TRADE_EDGE evidence
artifact    : EconomicSample / CanonicalSequence / ResearchRun / ResearchResult / ResearchEvidence /
              MeasurementQualificationResult
authority   : HG-MQ-OPTION-A-2026-09-26（measurement-only applicability，CHG-2026-09-057）
              HG-MQ-THRESHOLD-2026-09-26（50 samples / ≥0 bps，CHG-058）
              HG-MQ-AGGREGATE-2026-09-26（SUM(net_pnl)/SUM(entry_notional)×10000，CHG-059）
              HG-R8-CANONICAL-MEASUREMENT-001（canonical slippage 1e-6 bps ROUND_HALF_EVEN，CHG-061）
does NOT own: alpha claim statistics、IC/OOS claim verdict、Certification、Authority、
              StrategyDecision、TradeIntent、execution
```

## 3. Claim Plane 定义（FACT）

```text
owns        : alpha claim statistics — OOS cycle identity、sample_n（min 200 / cycle）、
              min_oos_cycles = 3、ClaimVerdict（CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED）
sources     : src/sigforge/layer7_evolution/alpha/claim_policy.py · claim_verdict.py ·
              docs/governance/2026-09-research-qualification-and-planes.md（B2/B3，ADOPTED）
rule        : Research Qualification must reference the authoritative Claim Plane result；
              a ClaimVerdict alone can never produce a Candidate or a Certification
```

## 4. 当前 QualificationResult contract（claim-bearing，FACT）

```text
artifact    : src/sigforge/contracts/qualification_result.py
required    : claim_verdict_fingerprint · claim_status ∈ {CLAIMED, NOT_CLAIMED, INSUFFICIENT, FALSIFIED}
criteria    : oos · robustness · replication · multiplicity（PASS / FAIL / NOT_RUN）
QUALIFIED ⇔ claim_status == CLAIMED AND 四 criterion 全 PASS AND unit locked
             （src/sigforge/application/qualification_result_producer.py:88-98）
FACT 该 contract 没有 qualification-plane / applicability 字段，也没有 measurement 语义分支
```

## 5. 当前 Candidate contract（FACT）

```text
artifact    : src/sigforge/contracts/candidate.py
identity    : candidate_id = fingerprint(canonical_payload)；payload 含 research_unit_ref /
              identity_sha256 / lock_sha256 / hypothesis_ref / strategy_identity / strategy_version /
              economic_unit_version / symbol / horizon / direction / regime_scope
FACT 没有 qualification-plane 字段，也不携带 qualification / evidence / certification 引用
formation   : src/sigforge/application/candidate_formation.py::form_candidate 只接受
              claim-plane QualificationResult
registry    : src/sigforge/application/candidate_registry.py（persist / lookup / reverse lookup /
              duplicate detection）
```

## 6. 两者之间当前 boundary（FACT / VERIFIED）

```text
FACT form_candidate 要求 qualification_result.qualification_status == "QUALIFIED"
     （candidate_formation.py:41-42；否则 CandidateFormationError）
FACT MeasurementQualificationResult 是**另一种 contract**（src/sigforge/contracts/
     measurement_qualification_result.py），不是 QualificationResult 的实例
VERIFIED 实测（tests/test_measurement_qualification.py）：
     · MeasurementQualificationResult 不是 QualificationResult（isinstance = False）
     · form_candidate 对其直接拒绝（类型/属性边界），Candidate 不会形成
     · claim-plane 的 QualificationResultStore 无法解析 measurement qualification id
VERIFIED 实测（tests/test_candidate_lifecycle.py / test_mainline_seam_failclosed.py）：
     NOT_QUALIFIED 的 QualificationResult ⇒ CandidateFormationError（fail-closed）
⇒ Measurement Qualification 的结论目前**不可能**进入 Candidate（既非类型兼容，也无授权）
```

## 7. 现有治理依据（FACT）

```text
FACT docs/governance/2026-09-26-measurement-only-qualification-decision.md（CHG-2026-09-057）
     §5「Candidate boundary — NOT authorized by this decision」并明文：
     "UNTIL THEN: Candidate = NOT FORMED for measurement-only units."
     §7「Non-goals」：no automatic Candidate / Certification / Authority / Mainnet step
FACT docs/governance/2026-09-22-m2-evidence-boundary-decision.md：
     research-only evidence 不得进入 Certification；No Candidate / Certification /
     Production Authority / StrategyDecision change
FACT docs/governance/2026-09-research-qualification-and-planes.md（B2/B3，ADOPTED）：
     Research Qualification 必须引用 Claim Plane 结果；ClaimVerdict 不能直接产生 Candidate
FACT docs/governance/2026-09-research-audit-protocol.md（ADOPTED）：
     每个 Research Unit 必须通过包含 Claim Audit 的审计链
FACT docs/governance/FORBIDDEN-SHORTCUTS.md #5：
     "Mainnet round trip replaces alpha qualification — a fill is not a validated edge;
      qualification comes from the claim plane only"
FACT docs/governance/2026-09-research-unit-admission-contract-v1.md：
     qualification / candidate / certification 只能引用已 LOCK 的最终身份；claim_boundary 为
     REQUIRED / immutable
```

## 8. 为什么当前不能自动形成 Candidate（FACT）

```text
FACT ① 类型/契约不兼容：measurement qualification 的产物不是 claim-plane QualificationResult，
        form_candidate 的入口条件无法满足（不是配置问题，而是 contract 差异）
FACT ② 治理未授权：CHG-057 §5/§6 明确把 Candidate boundary 留给独立 Human Gate；
        任何 bridge / adapter / fallback 都会绕过该 Gate（FORBIDDEN-SHORTCUTS #4/#5、
        B2「qualification 必须引用 claim plane」）
FACT ③ 事实层面也未达标：R8 当前 sample_count 8/50、aggregate_net_bps −10.623172
        ⇒ 即使存在 measurement-only Candidate 语义，本 unit 现在也只能是 NOT_QUALIFIED
⇒ 当前运行态 Candidate = NONE 是**正确的 fail-closed 行为**，不是缺陷
```

## 9. 如果需要进入 Candidate，需要什么 Human Decision

人类需要明确回答（不限于以下措辞）：

```text
Q1 是否允许 measurement-only qualification（当前 measurement plane）拥有自己的
   Candidate 语义？（YES / NO / 其他裁定）
Q2 若允许：候选来源必须是哪一种？
   (a) 独立 MeasurementCandidate（新 contract + 新 formation seam）；
   (b) 扩展现有 Candidate contract（additive：增加 qualification_plane /
       measurement_qualification_ref 等字段，claim-plane candidate 语义保持不变）；
   (c) 其他由人类指定的最小方案
Q3 candidate 必须携带哪些 provenance 字段（research_result_id / research_evidence_id /
   measurement_qualification_result_id / dataset_identity_fingerprint /
   research_dataset_identity_binding_fingerprint / hypothesis identity …）
Q4 measurement candidate 是否有资格进入 Certification？若否，Certification 必须显式 BLOCKED；
   若是，Certification 需要哪些**额外**证据（certification plane 的既有阈值 50 / 22 bps 是否适用）
Q5 qualification_plane = MEASUREMENT_ONLY 的 candidate 如何与 alpha-certified candidate
   在 identity / registry / authority 上永久区分（防止被误识别为 alpha candidate）
Q6 effective_at_utc / approved_by / decision_id（治理元数据）
```

## 10. 可选治理路径（仅陈述，不推荐、不代选）

```text
PATH α — 独立 MeasurementCandidate
   新增独立 contract + formation seam + registry 命名空间；现有 Candidate 与其 registry 不变。
   事实影响：新增 identity 命名空间；certification 侧需要显式判定是否接受（见 §13）；
             不会改变任何既有 candidate 的 fingerprint。

PATH β — 扩展现有 Candidate（additive）
   在 Candidate.canonical_payload 中 additively 增加 qualification_plane（以及 measurement
   qualification 引用），claim-plane candidate 路径保持逐字节不变（条件化身份键先例：
   ResearchResult.sample_membership / T4 measurement_direction）。
   事实影响：measurement candidate 会出现在同一个 CandidateRegistry 中，因此必须在 registry /
             certification / authority 层显式区分 plane；需评估 reverse lookup 语义。

PATH γ — 维持现状（NOT_QUALIFIED / 无 measurement candidate）
   不新增任何 Candidate 语义；measurement plane 的产物永久停留在 qualification 层。
   事实影响：无需改动任何 contract；Certification / Authority 路径继续只对 claim-plane 开放。
```

## 11. 每个路径的语义影响（FACT 级差异）

```text
                       α 独立 contract        β additive 扩展          γ 现状
既有 Candidate 身份     不变                   不变（条件化键）          不变
registry 语义           新命名空间              同 registry（需 plane 区分） 不变
identity 冲突风险        低（不同类型）          中（同 registry 需 plane 字段） 无
provenance 可追溯性      显式（新字段）          显式（新字段）            n/a
对 claim plane 的影响    无                      无（前提：不改变既有语义）  无
对 form_candidate 的影响 无（并行入口）          需明确 claim 路径优先级    无
实现成本                最高（新 contract+seam） 中（additive 字段+校验）   零
```

## 12. 对现有 M2 / C06 / C07 / C08 的影响

```text
M2（Evidence Boundary，CLOSED）：ResearchEvidence 保持 candidate-free；任何路径都不得让
     research-only evidence 直接进入 Candidate-bound EvidencePackage（HG-M2-EVIDENCE-BOUNDARY-2026-09-22）
C06 / C07 / C07-R / C08（CLOSED）：TradeIntent 仍必须源于 canonical StrategyDecision 并通过
     C07/C08；measurement candidate 若被允许，也只能进入同一条既有执行主线，不得新增第二执行链
FACT 上述四者在本 decision package 中均**未被修改**
```

## 13. 对 Certification 的影响

```text
FACT 现行 certification 只接受：Candidate + Candidate-bound EvidencePackage；
     qualification 引用只经 claim-plane QualificationResultStore/verifier 解析
     （research_certification.evaluate_evidence_package）
FACT 因此 measurement qualification 目前对 certification **不可见**（实测：无法解析）
影响：PATH α / β 若允许 measurement candidate，必须由人类另行说明 certification 是否接受、
     以及需要哪些额外证据；否则 Certification 必须对该类 candidate 显式 BLOCKED
```

## 14. 对 Authority 的影响

```text
FACT Production Strategy Authority 的既有语义要求「CERTIFIED candidate + strategy definition」；
     registry 当前为空，且本 package 未做任何 ACTIVE 授予
影响：measurement candidate 若未获 certification 认可，则无法进入 authority；
     authority grant 永远需要独立 Human Gate（不受本 package 影响）
```

## 15. 对 REAL_TRADING_ELIGIBLE 的影响

```text
FACT REAL_TRADING_ELIGIBLE = FALSE（small-live readiness 33 项全 False）；
     本 package 不修改任何 readiness 语义，也不提供任何开启路径
FACT measurement campaign（R8）本身由 HG-MQ-MEASUREMENT-2026-09-26-R8 授权，属 measurement
     plane 的真实资金授权；它**不**构成 production trading 授权，也不改变 REAL_TRADING_ELIGIBLE
```

## 16. 当前推荐的工程状态 = FAIL-CLOSED

```text
FAIL-CLOSED（当前事实）：Measurement Qualification = NOT_QUALIFIED → Candidate = NONE
     → EvidencePackage / Certification / Authority / StrategyDecision / TradeIntent = NOT REACHED
本 package 不新增 bridge、adapter、fallback、synthetic Candidate 或任何第二执行链；
在人类就 §9 的 Q1–Q6 作出决定之前，运行态必须保持上述 fail-closed 状态。
```

## 17. Required Human Decision

```text
HUMAN GATE REQUIRED — MEASUREMENT → CANDIDATE BOUNDARY

Decision required:
  Q1 measurement-only qualification 是否可拥有 Candidate 语义（YES / NO / 其他）
  Q2 若 YES：PATH α / PATH β / 其他（须指定最小实现范围）
  Q3 candidate 必带的 provenance 字段清单
  Q4 measurement candidate 是否可进入 Certification（若可，需哪些额外证据）
  Q5 qualification_plane 如何永久区分（identity / registry / authority）
  Q6 decision_id · approved_by · approved_at_utc · effective_at_utc

在收到上述决定之前：
  · 不修改 candidate_formation / Candidate contract / CandidateRegistry
  · 不创建任何 Candidate / EvidencePackage / Certification / Authority / StrategyDecision / TradeIntent
  · 不执行 R8 Attempt #8（另有独立 Human Gate）
```
