# VS-02D — Robustness / # SIGFORGE VS-02D — R1 ROBUSTNESS PRODUCER + R3 INDEPENDENT VERIFICATION

现在进入：

```text
VS-02D IMPLEMENTATION
```

当前授权状态已经明确：

```text
R1 = AUTHORIZED
R2 = BLOCKED
R3 = AUTHORIZED
```

本 Slice 唯一目标：

```text
R1 Robustness Producer
        ↓
R3 Independent Verification
        ↓
R1 artifact integrity proven
        ↓
only then allow criterion_artifacts wiring
```

---

# 0. HARD BOUNDARY

本 Slice：

```text
IMPLEMENT R1
IMPLEMENT R3
```

严格禁止：

```text
IMPLEMENT R2
获取新的 R2 数据
创建 ETH replication artifact
创建 temporal replication artifact
创建 cross-market artifact
修改 R2 decision
修改 H03 Statistical Contract v2
修改 H03 EVENT semantics
修改 Claim semantics
修改 Qualification semantics
修改 Certification semantics
修改 22bps
修改 17bps
修改 n>=50
修改 net>0
修改 C06/C07/C08
修改 D7
修改 OMS
修改 ExecutionTruth
修改 EconomicSample
新增 Human Gate
新增 identity namespace
新增 criterion namespace
```

禁止：

```text
真实订单
Demo order
Mainnet
Testnet
```

禁止：

```text
push
```

本 Slice 不改变：

```text
H03 Statistical Contract v2
```

---

# 1. BASELINE

首先只读执行：

```text
git status --short
git branch --show-current
git rev-parse HEAD
git log -5 --oneline
git diff --check
```

记录：

```text
HEAD
branch
tracked WIP
untracked WIP
Frozen Zone
H03 Statistical Contract v2
H03 run root
VS-02D governance artifact
```

现有 WIP：

```text
MUST NOT BE OVERWRITTEN
MUST NOT BE CLEANED
MUST NOT BE RESET
MUST NOT BE STASHED
```

---

# 2. CURRENT AUTHORIZATION

当前已经有人类授权：

```text
R1 = AUTHORIZED
R3 = AUTHORIZED
R2 = BLOCKED
```

已采用的 R1 语义：

```text
R1-1 = edge > 0 AND CI lower > 0
R1-2 = n >= 10
R1-3 = under-populated partition => NOT_RUN
```

R1 统计：

```text
_edge_stats(
    returns_bps,
    cost_bps,
    min_samples=10,
    min_edge_bps=0
)
```

cost：

```text
17 bps
```

但只能作为：

```text
research CONSERVATIVE_MODEL cost
```

不得重新定义为 execution truth。

CI：

```text
the CI returned by _edge_stats
```

不要使用：

```text
Claim bootstrap CI
H03 Statistical Contract v2 MBB CI
```

作为 R1 的 CI。

---

# 3. R1 CANONICAL INPUTS

必须使用现有 canonical artifacts：

```text
data/foundation_runs/vs02c-h03-foundation/
```

至少读取：

```text
dataset/bars.jsonl
directional_claim/LONG/submission.json
directional_claim/LONG/measurement.json
directional_claim/SHORT/submission.json
directional_claim/SHORT/measurement.json
```

具体路径必须以当前代码为准。

不要猜路径。

---

# 4. R1 REGIME RE-DERIVATION

关键事实：

```text
canonical measurement artifact 不携带 regime
```

因此 R1 必须重新进行 PIT regime labeling。

复用：

```text
label_regime_from_bars
annotate_regime_labels
RegimeLabelStore
filter_events_by_regime
```

尤其复用：

```text
filter_events_by_regime(
    lookback=60
)
```

禁止：

```text
创建新的 regime classifier
创建新的 lookback
创建新的 regime identity
修改 RegimeEngineV3
```

---

# 5. PIT REQUIREMENT

每个 observation 必须：

```text
point_timestamp
    ↓
对应 signal bar
    ↓
bars[signal-59 : signal+1]
    ↓
label_regime_from_bars(...)
```

必须保证：

```text
NO FUTURE DATA
```

禁止：

```text
先给整个 dataset 打标签
再回填历史 observation
```

如果现有 primitive 已经保证 PIT：

> 直接复用。

---

# 6. R1 PARTITIONING

分别处理：

```text
LONG
SHORT
```

然后按照：

```text
regime
```

形成 partition。

逻辑：

```text
direction
    +
PIT regime
    ↓
partition
```

每个 partition 至少记录：

```text
direction
regime
sample_count
edge_bps
confidence_interval
mean_return_bps
cost_bps
status
observation timestamps / provenance
```

实际字段以现有 artifact contract 为准。

不要创建新的 canonical identity。

---

# 7. UNDER-POPULATED RULE

严格：

```text
n < 10
    ↓
NOT_RUN
```

不能：

```text
FAIL
```

不能：

```text
drop partition
```

不能：

```text
merge partition
```

不能：

```text
borrow observations
```

不能：

```text
change threshold
```

必须保留：

```text
partition exists
sample_count < 10
status = NOT_RUN
```

以便后续审计能够看到：

> 为什么该 partition 没有产生 robustness verdict。

---

# 8. R1 VERDICT

对于：

```text
n >= 10
```

使用：

```text
edge_bps > 0
AND
confidence_interval.low > 0
```

只有两者同时成立：

```text
PASS
```

否则：

```text
FAIL
```

注意：

这是：

```text
R1 robustness partition verdict
```

不是：

```text
Certification
Claim
StrategyDecision
```

不要传播成其他 plane 的语义。

---

# 9. R1 ARTIFACT

构造一个 canonical R1 artifact。

优先复用现有：

```text
criterion artifact conventions
content_fingerprint
producer
created_at_utc
CriterionArtifactRef
```

不要修改：

```text
CriterionArtifactRef
```

Artifact 至少应该能够回答：

```text
哪个 ResearchRun？
哪个 Dataset？
哪个 measurement？
哪个 direction？
哪个 regime？
多少 observation？
edge 是多少？
CI 是多少？
cost 是多少？
为什么 PASS / FAIL / NOT_RUN？
```

必须包含完整 provenance。

不要新增：

```text
RobustnessIdentity
R1Identity
CriterionIdentity
```

---

# 10. IMPORTANT — DO NOT WIRE YET

即使 R1 artifact 已经生成：

```text
不要立即把 R1 写入 criterion_artifacts
```

原因：

当前：

```text
Qualification Producer
```

对已接入 artifact 主要执行：

```text
存在
+
sha256
→
PASS
```

因此必须先完成：

```text
R3 Independent Verification
```

目标：

```text
R1 Producer
      ↓
R1 Artifact
      ↓
R3 Verifier
      ↓
VERIFIED
      ↓
only then
criterion_artifacts wiring
```

---

# 11. R3 OWNER

使用：

```text
application/qualification_result_verifier.py
```

作为 R3 verifier owner。

不要创建：

```text
new verifier module
new governance owner
new authority
```

---

# 12. R3 INDEPENDENCE

Verifier 必须：

```text
independently recompute
```

而不是：

```text
read producer's PASS field
trust producer output
```

R1 verifier 应重新从：

```text
dataset/bars.jsonl
point_timestamps
signed_returns_bps
```

计算：

```text
PIT regime
partition
n
edge
CI
verdict
```

然后与 R1 artifact 比较。

---

# 13. PRODUCER ≠ VERIFIER

严格保持：

```text
R1 Producer
        ≠
R3 Verifier
```

Verifier 不得调用：

```text
R1 producer
```

来“验证”R1。

否则会形成：

```text
producer → itself → PASS
```

而不是独立验证。

允许复用：

```text
纯函数
canonical primitives
statistical primitives
```

但不得共享：

```text
producer state
producer artifact construction
producer verdict
```

---

# 14. FINGERPRINT VERIFICATION

复用现有：

```text
content_fingerprint
```

约定。

验证：

```text
declared artifact content
        ↓
canonicalized content
        ↓
sha256
```

必须与：

```text
content_fingerprint
```

一致。

任何 mismatch：

```text
VERIFICATION FAILURE
```

不能：

```text
repair automatically
```

---

# 15. VERIFICATION ARTIFACT

沿用现有 artifact metadata convention：

```text
content_fingerprint
producer
created_at_utc
```

并增加：

```text
verification outcome
```

但注意：

这只是：

```text
verification artifact field
```

不是：

```text
new governance status
new canonical identity
new criterion status
```

---

# 16. R3 FAILURE SEMANTICS

严格保持现有：

```text
MULTIPLICITY_STATUSES
```

不增加：

```text
FAILED
REJECTED
NOT_VERIFIED
```

等新状态。

如果 verifier 失败：

```text
verification artifact = failure outcome
```

但：

```text
VERIFIED object MUST NOT be produced
```

因此 downstream criterion：

```text
NOT_RUN / fail-closed
```

不要把：

```text
BLOCKED
```

重新解释成 verifier failure。

---

# 17. MULTIPLICITY VERIFIED CONSTRUCTOR

当前：

```text
evaluate_multiplicity
```

最多产生：

```text
NOT_REQUIRED
BLOCKED
DECLARED
COMPUTED
```

本 Slice 允许增加一个：

```text
VERIFIED constructor
```

但必须满足：

```text
existing vocabulary
existing definition
existing callers unchanged
```

不要修改：

```text
MULTIPLICITY_STATUSES
```

不要改变：

```text
evaluate_multiplicity
```

现有行为。

推荐：

```text
existing evaluate_multiplicity
        ↓
COMPUTED
        ↓
independent verifier
        ↓
VERIFIED constructor
```

---

# 18. MULTIPLICITY VERIFIER

R3 对 multiplicity 必须使用已有：

```text
one_sided_p_value
holm_step_down
directional family
m=2
```

重新计算。

不要：

```text
重新定义 multiplicity
修改 m=2
修改 Holm
修改 p-value
修改 H03 Statistical Contract v2
```

---

# 19. R3 RESULT

Verifier 至少必须能够证明：

```text
artifact schema valid
artifact fingerprint valid
input binding valid
provenance valid
recomputed values == declared values
```

如果全部成立：

```text
VERIFIED
```

否则：

```text
verification failure
```

并保持 downstream fail-closed。

---

# 20. R1 + R3 INTEGRATION BOUNDARY

只有：

```text
R1 Producer
+
R3 Verifier
+
verification PASS
```

全部成立后：

```text
CriterionArtifactRef
```

才允许进入：

```text
criterion_artifacts
```

不要在 verifier 之前接入。

---

# 21. R2 MUST REMAIN BLOCKED

本 Slice 不得：

```text
download
fetch
acquire
measure
replicate
```

任何 R2 数据。

不得创建：

```text
ETH artifact
BTC temporal replication artifact
SOL artifact
cross-market artifact
```

R2 状态保持：

```text
BLOCKED
```

---

# 22. CURRENT H03 EXPECTED RESULT

不要为了 PASS 修改 H03 数据。

当前事实：

```text
LONG n = 14
SHORT n = 14
all events = ranging
partition count = 1
```

因此：

```text
R1 does NOT prove cross-regime robustness
```

实现正确即可。

预期可以是：

```text
ranging partition:
    LONG  → FAIL
    SHORT → FAIL
```

如果实际代码结果不同：

> 以真实计算为准。

绝对不要为了得到预期结果修改算法。

---

# 23. TESTS

新增 focused tests：

```text
tests/test_vs02d_r1_r3.py
```

至少覆盖：

### R1

```text
T1  canonical H03 bars loaded
T2  PIT regime labels reproduced
T3  LONG partitioning
T4  SHORT partitioning
T5  n>=10 path
T6  n<10 => NOT_RUN
T7  edge > 0 + CI low > 0 => PASS
T8  edge <= 0 => FAIL
T9  CI low <= 0 => FAIL
T10 no partition dropped silently
T11 no future-bar leakage
T12 artifact provenance
T13 artifact fingerprint
```

### R3

```text
T14 independent R1 recomputation
T15 tampered edge rejected
T16 tampered CI rejected
T17 tampered n rejected
T18 tampered regime rejected
T19 tampered provenance rejected
T20 tampered fingerprint rejected
T21 independent verifier does not call producer
T22 successful verification => VERIFIED
T23 failed verification => no VERIFIED
T24 multiplicity recomputation
T25 multiplicity VERIFIED constructor
T26 existing MULTIPLICITY_STATUSES unchanged
```

### Boundary

```text
T27 R1 artifact not wired before verification
T28 verified R1 artifact can be referenced
T29 R2 remains blocked
T30 no new identity namespace
```

---

# 24. REGRESSION

至少运行：

```text
tests/test_vs02d_r1_r3.py
tests/test_qualification_result.py
tests/test_rg05_attempt_governance.py
tests/governance
```

必要时：

```text
H03 Statistical Contract v2 focused tests
H03 measurement tests
H03 reproducibility tests
```

不要因为本 Slice 很小就声称：

```text
full pytest PASS
```

如果没有运行：

```text
Full pytest = NOT RUN
```

---

# 25. FROZEN ZONE

最终必须确认：

```text
Frozen Zone = ZERO-DIFF
```

至少检查：

```text
layer5_execution
core/config/binance_env.py
core/secrets
application/live_preflight.py
config/small_live
config/soak_demo
```

如果任何 Frozen Zone diff：

```text
STOP
```

---

# 26. GIT

当前 Slice：

```text
commit = allowed only after verification
push = FORBIDDEN
```

不要：

```text
reset
clean
rebase
stash
```

不要删除已有 WIP。

commit 前：

```text
git diff --check
focused tests
relevant regression
git status
Frozen Zone verification
```

只 add 当前 Slice 明确文件。

禁止：

```text
git add .
git add -A
```

---

# 27. DELIVERY

更新唯一主报告：

```text
docs/system-reconstruction/12-vs02d/VS-02D-robustness-replication-multiplicity.md
```

不要新增大量碎片 markdown。

主报告记录：

```text
Baseline
R1 implementation
R3 verification
R2 blocked
H03 result
Tests
Provenance
Frozen Zone
Git commit
Remaining blocker
Final verdict
```

---

# 28. FINAL VERDICT

如果：

```text
R1 producer works
R3 verifier works
R1 artifact verified
criterion wiring remains correctly gated
R2 remains BLOCKED
Frozen Zone ZERO-DIFF
tests PASS
```

则：

```text
VS-02D = PASS
```

注意：

```text
VS-02D = PASS
```

不等于：

```text
H03 robustness = PASS
```

也不等于：

```text
Qualification = QUALIFIED
```

它只表示：

> **Robustness / Replication / Multiplicity criteria infrastructure has been implemented and independently verifiable under the adopted governance; R2 remains blocked where human data-scope is missing.**

如果 R2 是唯一未完成项，则最终明确：

```text
R1 = COMPLETE
R3 = COMPLETE
R2 = BLOCKED / HUMAN DECISION REQUIRED
```

如果实现过程中发现：

```text
需要修改 governance
需要修改 contract
需要新 identity
需要新 Human Gate
需要修改 H03 Statistical Contract v2
```

立即：

```text
STOP
```

---

# FINAL COMMAND

严格执行：

```text
READ
→ VERIFY BASELINE
→ IMPLEMENT R1 PRODUCER
→ IMPLEMENT R3 INDEPENDENT VERIFIER
→ VERIFY R1 ARTIFACT
→ VERIFY MULTIPLICITY
→ ONLY THEN WIRE CRITERION ARTIFACT
→ RUN FOCUSED TESTS
→ RUN REQUIRED REGRESSION
→ VERIFY R2 REMAINS BLOCKED
→ VERIFY FROZEN ZONE
→ COMMIT
→ STOP
```

不要进入 R2。

不要获取新的 replication 数据。

不要修改 H03 Statistical Contract v2。

不要进入 Certification。

不要执行交易。

不要 push。
Replication / Multiplicity Implementation

> **Type:** implementation slice under the adopted governance decision
> `DEC-VS02D-QUAL-CRITERIA-2026-10-01` (CHG-2026-09-071).
> **Authorization:** R1 = AUTHORIZED · R3 = AUTHORIZED · R2 = BLOCKED.
> **Baseline:** `master` @ `093ae44`, 2026-10-01. Frozen Zone ZERO-DIFF.

---

## 1. Baseline

```text
HEAD                     093ae44  branch master
tracked WIP              20 files modified (pre-existing; untouched)
untracked WIP            114 entries (pre-existing; untouched)
Frozen Zone              ZERO-DIFF
H03 run root             data/foundation_runs/vs02c-h03-foundation (read-only input)
H03 Statistical Contract v2   ZERO-DIFF (read-only input)
governance artifact      docs/governance/2026-10-01-vs02d-qualification-criteria-decision.md
```

---

## 2. R1 implementation — canonical robustness producer

```text
owner      application/directional_claim.py (added section; existing behaviour untouched)
artifact   kind = "directional-pit-regime-robustness-v1", criterion_ref = "r1-pit-regime-robustness-v1"
```

```text
adopted semantics implemented
  pass condition  net edge > 0 AND CI lower bound > 0, per sufficiently populated partition
  minimum sample  n >= 10 per partition (ROBUSTNESS_MIN_PARTITION_SAMPLES)
  under-populated n < 10 -> partition status NOT_RUN (never FAIL, never dropped, never merged)

reused primitives (no new statistical method)
  alpha.regime_label.label_regime_from_bars        pure PIT labeler (60-bar window ending at the
                                                   signal bar: bars[signal-59 : signal+1])
  canonical_research_measurement.filter_events_by_regime   PIT cross-check of every partition
  alpha.evidence_pipeline._edge_stats              the existing canonical edge statistic + its CI
  statistical_contract.contract_fingerprint        the existing canonical content fingerprint

inputs   dataset/bars.jsonl · submission.json:point_timestamps · measurement.json:signed_returns_bps
         (the canonical measurement artifact does NOT carry the regime, so R1 re-derives it PIT-safely)
cost     17 bps, source_class = CONSERVATIVE_MODEL  (research model only; never execution truth)
CI       the interval returned by `_edge_stats` (not the claim bootstrap CI, not the contract-v2 MBB CI)
```

```text
artifact content (per direction)
  kind · criterion_ref · research_run_id · dataset_ref · evidence_id · measurement_ref ·
  direction · direction_tag · symbol · cost_bps · cost_source_class · lookback_bars ·
  label_version · min_partition_samples · observation_count · partition_count ·
  partitions[ {regime, sample_count, status, reason, edge_bps, mean_return_bps,
               confidence_interval{low,high}, observation_timestamps} ] ·
  criterion_status · criterion_reason · producer · created_at_utc · content_fingerprint

numbers are canonical fixed-point strings (the canonical serializer forbids floats).
NO identity is minted: there is no RobustnessIdentity / R1Identity / CriterionIdentity, and
`CriterionArtifactRef` was not modified.
```

---

## 3. R3 implementation — independent verification

```text
owner  application/qualification_result_verifier.py (added functions; existing verifiers untouched)
```

```text
verify_directional_robustness_artifact(artifact, *, bars, point_timestamps, signed_returns_bps,
                                       direction, cost_bps, symbol, lookback, label_fn=None, ...)
  -> CriterionVerification(ok, reasons, record)

verify_multiplicity_artifact(*, family, measurements, alpha=0.05, ...)
  -> CriterionVerification(ok, reasons, record)

multiplicity_governance.record_independent_verification(governance, verification_fingerprint,
                                                        verifier_identity)
  -> MultiplicityGovernance(status="VERIFIED")   # only from DECLARED / COMPUTED
```

```text
independence properties enforced
  * the verifier RECOMPUTES the PIT labels, the partitions, the statistics and the verdict on its
    own code path; it never calls the producer and never reads the producer's verdict
    (test T21 monkeypatches the producer to raise and the verification still succeeds)
  * the declared artifact is re-canonicalized and its content_fingerprint recomputed; any mismatch
    is a verification failure (no automatic repair)
  * compared fields: partition set · sample_count · status · edge_bps · mean_return_bps ·
    confidence_interval · criterion_status (+ direction, kind, fingerprint)
  * multiplicity: p-values recomputed with the existing `one_sided_p_value` and the rejection vector
    with the existing `holm_step_down`; family membership, tests_conducted,
    enumerated_attempt_count and correction_method are all compared

failure semantics (adopted R3-3 = Candidate B)
  the outcome lives inside the verification artifact's `comparison.outcome`
  ("VERIFIED" / "REJECTED"); MULTIPLICITY_STATUSES is unchanged and no VERIFIED governance object is
  produced on failure, so the downstream criterion stays NOT_RUN (fail-closed). `BLOCKED` keeps its
  existing meaning and is never reused as a verification failure.
```

---

## 4. Wiring boundary — still gated

```text
`directional_claim_to_qualification` still supplies ONLY `oos`, so `robustness` remains NOT_RUN in
the current qualification results even though a robustness artifact now exists for the same run.

the wiring step (`entries["robustness"] = (artifact, sha256)`) was NOT performed: with the R3
verifier now implemented and passing, wiring is a separate, explicitly authorized step and must
carry the verification record as its integrity evidence.
```

### 4.1 Why wiring cannot be enabled by this slice (verification finding)

```text
FACT  `build_qualification_result` maps a SUPPLIED criterion artifact to PASS on existence + sha256
      alone (`qualification_result_producer.py:58-73`); it never reads the artifact's content.

FACT  the current H03 robustness artifacts declare `criterion_status = FAIL`
      (LONG edge 88.741 / CI low -13.436; SHORT edge -7.251 / CI low -44.262).

CONSEQUENCE  wiring the artifact as it stands would turn a genuine FAIL into a criterion PASS —
      exactly the failure mode this slice's ordering exists to prevent. The R3 verifier proves the
      artifact is HONEST; it does not make the consumer able to read it.

=> enabling the wiring requires a separately authorized change to how the criterion artifact is
   interpreted at the Qualification boundary (for example the producer consuming the artifact's
   declared status, or an equivalent integrity-aware path). That would touch Qualification
   semantics and is therefore outside this slice's authorization.

CONSEQUENCE for the slice verdict: "criterion wiring remains correctly gated" holds — and it must,
   because the alternative would manufacture a PASS.
```

---

## 5. R2 remains BLOCKED

```text
R2 = BLOCKED
R2-1 temporal acquisition scope cannot be materialized without a new human data-scope decision

no replication producer was written, no replication/ETH/SOL/cross-market artifact was created,
no data was downloaded or fetched, and Cross-Market stays out of the criterion (R2-8 = Temporal only).
```

---

## 6. H03 result (real canonical run, computed by the new producer + verifier)

```text
run   data/foundation_runs/vs02c-h03-foundation  (ResearchRun b50a4cbc…, EvidenceIdentity bc69f60d…)

LONG   partitions: ranging n=14  edge 88.741 bps  CI low -13.436  -> FAIL
       criterion_status = FAIL  (reason ROBUSTNESS_PARTITION_FAILED)
       artifact content_fingerprint = 465e6231497e3b66…
SHORT  partitions: ranging n=14  edge -7.251 bps  CI low -44.262  -> FAIL
       criterion_status = FAIL  (reason ROBUSTNESS_PARTITION_FAILED)
       artifact content_fingerprint = 45d26b2378b76afa…

independent verification of both artifacts: ok (VERIFIED) — recomputation matches exactly.

interpretation (unchanged from the governance decision)
  the run has ONE regime partition, so this does NOT demonstrate cross-regime robustness;
  H03 Robustness = NOT_RUN / NOT_PROVEN in the project's reporting sense, and the criterion's
  own status on this run is FAIL under the adopted CI-lower rule.
  No H03 data, contract or evidence was modified to change this outcome.
```

---

## 7. Tests

```text
new       tests/test_vs02d_r1_r3.py                                29 passed
regression tests/test_vs02d_r1_r3.py + tests/test_qualification_result.py +
           tests/test_rg05_attempt_governance.py + tests/governance   217 passed

coverage highlights
  R1  canonical bars loaded · PIT labels reproduced · LONG/SHORT partitioning · n>=10 path ·
      n<10 -> NOT_RUN · edge>0 & CI-low>0 -> PASS · edge<=0 -> FAIL · CI-low<=0 -> FAIL ·
      no partition dropped silently · no future-bar leakage (fingerprint identical after mutating
      only post-signal bars) · provenance · fingerprint
  R3  independent recomputation matches · edge/CI/n/regime/provenance/fingerprint tampering all
      rejected · verifier does not call the producer · multiplicity recomputation ·
      VERIFIED only via the independent-verification constructor · BLOCKED cannot be promoted ·
      MULTIPLICITY_STATUSES unchanged (no FAILED/REJECTED/NOT_VERIFIED)
  boundary  R1 artifact not wired · verified artifact referenceable · R2 absent/blocked ·
      no new identity namespace

Full pytest = NOT RUN
```

---

## 8. Provenance

```text
producer outputs are bound to the canonical inputs by reference
  research_run_id · dataset_ref · evidence_id · measurement_ref · direction ·
  lookback_bars · label_version · min_partition_samples · cost_bps/cost_source_class ·
  per-partition observation timestamps
verification records carry
  source_artifact_kind · source_content_fingerprint · recomputed_content_fingerprint ·
  source_measurement_ref · declared vs recomputed tables · comparison outcome + reasons ·
  verifier identity · created_at_utc · content_fingerprint
no new identity / binding / namespace was created anywhere.
```

---

## 9. Frozen Zone and boundary

```text
Frozen Zone (layer5_execution · core/config · core/secrets · live_preflight ·
             config/small_live · config/soak_demo) ................ ZERO-DIFF
H03 Statistical Contract v2 ..................................... ZERO-DIFF
H03 run artifacts .............................................. ZERO-DIFF
governance artifact / CHANGE-LEDGER ............................ unchanged by this slice
orders ......................................................... ZERO
push ........................................................... NOT DONE
```

---

## 10. Git

```text
files committed by this slice (explicit paths only)
  src/sigforge/application/directional_claim.py             (R1 producer)
  src/sigforge/application/qualification_result_verifier.py (R3 verifier)
  src/sigforge/application/multiplicity_governance.py       (VERIFIED constructor)
  tests/test_vs02d_r1_r3.py                                 (focused tests)
  docs/system-reconstruction/12-vs02d/VS-02D-robustness-replication-multiplicity.md

not committed here: the pre-existing working-tree WIP (20 tracked files) and the earlier
uncommitted VS-02D audit/packaging documents.
```

---

## 11. Remaining blocker

```text
R2-1 temporal acquisition scope cannot be materialized without a new human data-scope decision
```

```text
secondary (not blocking R1/R3, noted for the next slice)
  * wiring the R1 artifact into `criterion_artifacts` is a separate, explicitly authorized step,
    and it additionally requires a Qualification-boundary decision because the current consumer
    would mislabel this run's FAIL artifact as PASS (see 4.1)
  * the R1 CI/cost readings recorded during the authorization audit remain the implementation's
    interpretation of the adopted decision and can be re-scoped by the Human if intended otherwise
```

```text
re-issue verification (this document re-verified after the slice command was re-issued)
  HEAD e9946f7 · R1 producer / R3 verifier / VERIFIED constructor present · wiring still gated
  focused + required regression re-run: 217 passed · Frozen Zone ZERO-DIFF · H03 run untouched
  git diff --check clean
```

---

## 12. Final verdict

```text
VS-02D = PASS

R1 = COMPLETE   (canonical producer, adopted semantics, real H03 run computed)
R3 = COMPLETE   (independent recomputation verifier + VERIFIED constructor, fail-closed)
R2 = BLOCKED / HUMAN DECISION REQUIRED

VS-02D = PASS does NOT mean H03 robustness = PASS: on the current run both directions FAIL under
the adopted CI-lower rule, and the run still has a single regime partition.
It also does NOT mean Qualification = QUALIFIED.
```
