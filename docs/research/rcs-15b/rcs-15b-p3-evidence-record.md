# RCS-15B — D-JEV-09-P3 EVIDENCE RECORD (DecisionArtifact → ResearchEvidence Attachment Compatibility)

> **Type:** Implementation evidence record (TYPE D), executed under `D-JEV-09-P3 = GO`
> **Date (UTC):** 2026-09-25T12:15Z (local 20:15)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文

---

## 0. 两个结论不得混写（本记录的核心）

```text
COMPATIBILITY VERIFIED            = TRUE   （seam 存在、可用、在真实 DecisionArtifact 上验证通过）
REAL RESEARCH EVIDENCE MATERIALIZED = FALSE （仓内不存在真实 LOCKED ResearchResult/ResearchEvidence）
```

本次 P3 产出的所有 ResearchEvidence 均为 **TEST FIXTURE**（in-memory / `tmp_path`），
**明确标注 TEST FIXTURE ≠ REAL RESEARCH EVIDENCE**，且未写入 docs/、data/ 或任何受治理证据目录。
仓内**没有**新增任何 ResearchResult / ResearchEvidence / LOCK / QualificationResult / Candidate 工件。

## 1. Baseline

```text
FACT HEAD e458222b53bb6f26913bd720153457ba437afb7e · master · 0 behind / +3 ahead
FACT staged 0 · unstaged 49 (all pre-existing) · untracked 354 before P3 (355 after)
FACT Frozen Zone diff = 0（动作前后；governance check PASS）· REAL_TRADING_ELIGIBLE = FALSE
FACT D-JEV-07 = T2 · D-JEV-08 = QUARANTINE · D-JEV-09-P1/P2 = COMPLETE ·
     D-JEV-10/11 = APPROVE-PROPOSAL · D-JEV-12 = NOT AUTHORIZED · RCS-16 = NOT AUTHORIZED
FACT 治理文件已重读：constitution · roadmap · anti-drift · research-audit · KNOWN-AMBIGUITIES ·
     FORBIDDEN-SHORTCUTS · C06/C07/C07-R/C08 · HG-M2 closure + M2 readiness ·
     RCS-15B final/recovery/closure/human-gate/P1/P2 记录 · D-JEV-07~12 decision record
FACT quarantine 三文件未被 import/复制/恢复；immutable observation 未被修改、移动或重命名
```

## 2. ResearchEvidence contract（只读核验，未修改 schema）

```text
FACT src/sigforge/contracts/research_evidence.py
       required identity : research_result_id · research_result_fingerprint · research_run_id ·
                           research_unit_ref · hypothesis_ref · dataset_identity_fingerprint ·
                           validation_trace_ids · validation_contract_ref · measurement_status ·
                           producer_identity
       exact-one binding : model validator asserts research_result_id == research_result_fingerprint
                           (line 118) — 一份 evidence 只能锚定一个 canonical ResearchResult
       attachment maps   : evidence_fingerprints: dict[str,str] (未约束 key/value)
                           oos_artifact_refs:   dict[str,str] (未约束 key/value)
       identity          : research_evidence_id = fingerprint(canonical_payload())，其中
                           **包含** evidence_fingerprints 与 oos_artifact_refs
FACT 结论：现有 contract 已能承载 decision_fingerprint + DecisionArtifact reference
       → 按指令「优先复用现有机制」，**未修改 ResearchEvidence schema**，未新增 evidence registry，
         未新增 JevEvidence / DecisionEvidence / DecisionResearchEvidence 等 abstraction。
FACT 既有关联键先例：certified_candidate.py:52 / candidate_lifecycle.py:50 /
       evidence_package_producer.py:45 读取 evidence_fingerprints["validation_trace_id"]
       → 自由键名是该 contract 的既有用法；P3 使用键
         evidence_fingerprints["jev_decision_artifact"]       = decision_fingerprint
         oos_artifact_refs["jev_decision_artifact_ref"]        = response_ref
PROPOSAL（未实现，供 Human 考虑）：oos_artifact_refs 的语义是 OOS 工件引用；把它当作
       decision artifact 的引用位是"复用现有机制"的结果，语义略有外延。若未来要严格化，
       应新增专用字段（如 decision_artifact_refs），那属于 schema 变更，需单独授权。
```

## 3. Attachment seam（最小、离线、复用既有模块）

```text
FACT 位置：扩展既有 canonical seam src/sigforge/application/research_evidence_builder.py
       （不新建第二套 builder、不新建 registry）。
FACT 新函数：attach_decision_artifact(evidence, artifact, *,
               declared_decision_fingerprint, research_unit_lock_path,
               admission_path=None, dataset_root=None,
               decision_key="jev_decision_artifact") -> ResearchEvidence
FACT 语义：只建立 **reference / attachment**；返回一个 **新的** canonical ResearchEvidence
       （附件参与 identity，因此 identity 会变）；原对象（frozen）不被修改；不写盘。
FACT 代码中不存在 create_candidate / form_candidate / build_qualification_result /
       certification / authority 任何调用或 import（测试以源码断言固定这一点）。
```

## 4. Baseline fingerprint / identity 绑定

```text
FACT 附着身份 = DecisionArtifact.decision_fingerprint（definition C，canonicalizer
       sigforge.contracts.canonical_serialization.fingerprint，规则版本 jev-fingerprint-rule-v1）
FACT 本次实际使用的真实 DecisionArtifact（P2 从 A.json 离线构建）：
       decision_fingerprint  = ea81378545be12324244816efabe0b83192282f8bb9f4c258231c465bf55cfed
       response_ref          = docs/research/rcs-15b/recovery-immutable-evidence/
                               73b36f4e…893a3b/f267fdef…db38e0.json
       response_fingerprint  = f267fdef960fe34323d3e6112b125b3348d0af69b378aca060df79086cdb38e0
       request_fingerprint   = 73b36f4e950c9f93b80ba7ffbd124827917e1eb24aa6c206e0bbf0b54ef93a3b
FACT 身份不被猜测：无 filename→identity、无 timestamp→identity、无 response text→identity；
      声明值必须等于**从 artifact payload 重算**的 definition-C 值，否则 fail closed。
FACT 角色混淆被拒：declared 若等于 request/response fingerprint → FINGERPRINT_ROLE_CONFUSION。
FACT 旧 definition-A 值（如 03:58Z 的 baf573d7…）无法进入本 seam：它无法构成合法的
       DecisionArtifact-v1（P1 自校验拒绝），测试固定该事实。
```

## 5. Provenance 链（可追溯性）

```text
FACT 从 ResearchEvidence 出发可追溯：
       ResearchEvidence.evidence_fingerprints["jev_decision_artifact"]
         → DecisionArtifact.decision_fingerprint（identity，唯一）
       ResearchEvidence.oos_artifact_refs["jev_decision_artifact_ref"]
         → DecisionArtifact.response_ref（D-JEV-11 身份路径 = request_fp/response_fp.json）
         → 其中 request_fingerprint / response_fingerprint 又指向
               · 原始 request（definition A，可重算校验）
               · verbatim response bytes（definition B）
               · 而 DecisionArtifact 自身携带 model binding（provider/endpoint/requested/resolved）、
                 state / forecast / question-schema 指纹、as_of 与 availability
FACT 因此：ResearchEvidence → DecisionArtifact → immutable observation → request/response
       fingerprint → model binding → state/forecast/question schema 全链可追。
FACT 本阶段**不复制** DecisionArtifact payload 进 ResearchEvidence，也**不解释** Jev answer：
       artifact 内不含 score/noul/choice/answers 字段（P1 契约），attachment 只放指纹与引用。
```

## 6. LOCKED research unit 可用性（fail-closed 起点）

```text
FACT seam 要求 evidence 的 research unit 必须是 **canonical resolver 可解析的 LOCKED unit**
       （调用既有 sigforge.application.research_unit_resolver.resolve_research_unit）。
FACT 实测：**仓内现有 lock 工件全部无法被 resolver 解析**（本轮只读复现）：
       docs/research/rg-05/research_unit_lock.json                 -> RESEARCH_UNIT_NOT_ADMITTED
       docs/research/rcs-11/research_unit_lock.json                -> RESEARCH_UNIT_NOT_ADMITTED
       docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/lock.json         -> RESEARCH_UNIVERSE_MISSING
       原因（FACT）：rg-05 / rcs-11 的 lock 声明 lock_state=LOCKED 但缺 resolver 要求的
       identity_state="FROZEN" / classification_state="FINAL"；BM-EDGE-* 缺 research_universe。
       → 这是既有的 lock-schema ↔ resolver 契约漂移，**不是 P3 引入的**，本轮不修改 resolver。
FACT 后果：任何**真实** unit 的附着在当前仓库状态下都会 fail closed
       （RESEARCH_UNIT_NOT_LOCKED）；兼容性只能在 TEST FIXTURE lock 上验证。
FACT 真实 ResearchResult：M2 记录与 RCS-23 fact audit 均指出 canonical ResearchResult = MISSING；
       对 Jev/forecast 线不存在任何 LOCKED unit 的 ResearchResult。
       → 因此 **REAL RESEARCH EVIDENCE = NOT MATERIALIZED**，原因 = 无真实 LOCKED
         ResearchResult/研究单元（且现有 lock 工件不可被 canonical resolver 解析）。
```

## 7. Compatibility result & tests

```text
COMMAND  python -m pytest tests/test_decision_artifact_v1_contract.py
                  tests/test_decision_artifact_builder.py
                  tests/test_decision_artifact_evidence_attachment.py -q
RESULT   59 passed (17 P1 contract + 24 P2 builder + 18 P3 attachment)
P3 HAPPY valid DecisionArtifact reference: 只建立 reference（指纹 + response_ref），
         原 evidence 对象不被修改，返回新 canonical ResearchEvidence，identity 随附件改变且可复现
P3 NEGATIVE（全部 fail closed，代码即断言点）
         missing DecisionArtifact / 非 artifact 对象 / str / int      -> NOT_A_DECISION_ARTIFACT
         missing declared decision_fingerprint                        -> DECISION_ARTIFACT_FINGERPRINT_REQUIRED
         declared 与实际不符 / 被篡改的 artifact                       -> DECISION_ARTIFACT_FINGERPRINT_MISMATCH
         response_fingerprint / request_fingerprint 当身份             -> FINGERPRINT_ROLE_CONFUSION
         response_ref 非身份派生                                      -> DECISION_ARTIFACT_REF_MISMATCH
         真实但不可解析的 lock（rg-05）                                -> RESEARCH_UNIT_NOT_LOCKED
         synthetic（unit ref 不匹配 LOCKED unit）                     -> EVIDENCE_UNIT_BINDING_MISMATCH
         evidence 未锚定单一 ResearchResult                            -> EVIDENCE_RESULT_ANCHOR_MISMATCH
         同键已有不同值                                               -> EVIDENCE_FINGERPRINT_CONFLICT
P3 IDENTITY  reference == decision_fingerprint，且 != response/request/state fingerprint
P3 SHORTCUT  附着后对象类型仍是 ResearchEvidence；无 qualification_status / candidate_ref 属性；
         模块源码不含 qualification/candidate/certification/authority 调用；传入
         Qualification-like / Candidate-like 对象一律被拒
LEGACY   定义 A 型 response fingerprint 无法构成合法 DecisionArtifact（P1 拒绝）→ 不可能被"顺手升级"
STATIC   ruff --select F821,F401（新增/修改的两个文件）-> clean (exit 0)
GOVERNANCE  architecture_boundary = PASS（application → contracts / application → application，
         方向合法）· frozen_zone_integrity = PASS
NOT RUN  无 Jev API、无网络、无 Research Run、无 full suite
```

## 8. Gate A（adversarial，本阶段唯一 adversarial audit）

```text
Gate A:  DecisionArtifact → ResearchEvidence

  legacy identity guessing ...................... 0   （无 filename/timestamp/text 派生身份；
                                                        不可解析的真实 lock 直接 fail closed）
  synthetic research provenance ................. 0   （未创建 ResearchResult/LOCK/真实证据；
                                                        synthetic unit binding 被拒；fixture 仅存在于
                                                        in-memory / tmp_path 并明确标注 TEST FIXTURE）
  fingerprint reinterpretation .................. 0   （附着值 = 从 artifact payload 重算的
                                                        definition-C 值；角色混淆与篡改均被拒）
  qualification shortcut ........................ 0   （无 qualification 调用/字段；返回类型受限）
  candidate shortcut ............................ 0   （无 candidate 调用/字段；Candidate-like 被拒）

RESULT: Gate A = PASS（未发现任何 shortcut；若发现则按指令 FAIL CLOSED + STOP）
```

## 9. Files changed

```text
MODIFIED (untracked file, extended in place)  src/sigforge/application/research_evidence_builder.py
        sha256 C375D8E0AAC1027C6DC43701B895855F9D7D300EDDB642B44C40E7B7E7B9D51A · 8073 B
        （新增 EvidenceAttachmentError + attach_decision_artifact；既有
          build_research_evidence 行为未改动、签名未改动）
NEW     tests/test_decision_artifact_evidence_attachment.py
        sha256 645A6D4541C89646DC1993B6AC5D760023DD5F1D4240BF4B4E3CA9186D4839C5 · 12882 B
NEW     docs/research/rcs-15b/rcs-15b-p3-evidence-record.md（本文件）
FACT 未新增/修改任何 contract schema；未修改 immutable observation；未移动/重命名 A.json；
      未修改 historical evidence；未创建不必要的新模块。
```

## 10. Fixed status fields + remaining blocker

```text
COMPATIBILITY VERIFIED              = TRUE  (DecisionArtifact → ResearchEvidence attachment seam)
REAL RESEARCH EVIDENCE MATERIALIZED = FALSE (no real LOCKED ResearchResult / research unit)
RCS-16                              = NOT AUTHORIZED (D-JEV-12)
Qualification                       = UNCHANGED (no QualificationResult created)
Candidate                           = NONE
Certification                       = NOT RUN
Production Authority                = UNCHANGED
ResearchResult                      = UNCHANGED
ResearchEvidence                    = UNCHANGED (no real evidence artifact created/modified)
REAL_TRADING_ELIGIBLE               = FALSE
Frozen Zone                         = ZERO-DIFF
Jev API / network / Research Run     = NOT CALLED / NOT USED / NOT RUN
HEAD                                = e458222b53bb6f26913bd720153457ba437afb7e (unchanged)
Commit / Push                       = NO / NO
P4                                  = NOT STARTED (requires D-JEV-09-P4 = GO)

REMAINING BLOCKER（供 Human 决策，本轮不自行处理）
B1  无真实 LOCKED ResearchResult（Jev/forecast 线）→ 真实 evidence 无法材料化
B2  仓内 lock 工件与 canonical resolver 的 schema 漂移（rg-05/rcs-11 缺
    identity_state/classification_state；BM-EDGE-* 缺 research_universe）→ 真实 unit 亦无法解析
B3  oos_artifact_refs 用作 decision artifact 引用位的语义外延（见 §2 PROPOSAL）
B4  ResearchEvidence 的附件参与 identity：若在 evidence 被下游消费后再附着，会产生**新的**
    evidence identity → 规范应先附着再消费（本轮仅记录，不新增 enforcement）
```
