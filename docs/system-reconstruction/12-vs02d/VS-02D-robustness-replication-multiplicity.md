# VS-02D — Robustness / Replication / Multiplicity Implementation

> **Type:** implementation slice under the adopted governance decision
> `DEC-VS02D-QUAL-CRITERIA-2026-10-01` (CHG-2026-09-071).
> **Authorization:** R1 = AUTHORIZED · R3 = AUTHORIZED · R2 = BLOCKED.
> **Baseline:** `master` @ `093ae44` at slice start; re-verified at `e9946f7`. Frozen Zone ZERO-DIFF.
> **Repair note:** the first version of this file was corrupted by a bad patch (the slice
> command text was prepended to it) and is rewritten here in full; the substance is unchanged.

---

## 1. Baseline

```text
HEAD                     093ae44 (slice start) -> e9946f7 (this slice's commit)   branch master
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
artifact   kind = "directional-pit-regime-robustness-v1"
           criterion_ref = "r1-pit-regime-robustness-v1"
```

```text
adopted semantics implemented
  pass condition   net edge > 0 AND CI lower bound > 0, per sufficiently populated partition
  minimum sample   n >= 10 per partition (ROBUSTNESS_MIN_PARTITION_SAMPLES)
  under-populated  n < 10 -> partition status NOT_RUN
                   (never FAIL, never dropped, never merged, never borrowed)

reused primitives (no new statistical method, no new classifier, no new lookback)
  alpha.regime_label.label_regime_from_bars   pure PIT labeler; 60-bar window ending at the
                                              signal bar (bars[signal-59 : signal+1])
  canonical_research_measurement.filter_events_by_regime   PIT cross-check of every partition
  alpha.evidence_pipeline._edge_stats         the existing canonical edge statistic and its CI
  statistical_contract.contract_fingerprint   the existing canonical content fingerprint

inputs   dataset/bars.jsonl · submission.json:point_timestamps · measurement.json:signed_returns_bps
         (the canonical measurement artifact does NOT carry the regime, so R1 re-derives it PIT-safely)
cost     17 bps, source_class = CONSERVATIVE_MODEL (research model only, never execution truth)
CI       the interval returned by `_edge_stats` — NOT the claim-plane bootstrap CI and NOT the
         H03 contract-v2 percentile/MBB interval
```

```text
artifact content (per direction)
  kind · criterion_ref · research_run_id · dataset_ref · evidence_id · measurement_ref ·
  direction · direction_tag · symbol · cost_bps · cost_source_class · lookback_bars ·
  label_version · min_partition_samples · observation_count · partition_count ·
  partitions[ {regime, sample_count, status, reason, edge_bps, mean_return_bps,
               confidence_interval{low,high}, observation_timestamps} ] ·
  criterion_status · criterion_reason · producer · created_at_utc · content_fingerprint

statistics are canonical fixed-point strings (the canonical serializer forbids floats).
NO identity is minted: no RobustnessIdentity / R1Identity / CriterionIdentity, and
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
  * the verifier RECOMPUTES PIT labels, partitions, statistics and the verdict on its own code
    path; it never calls the producer and never treats the producer's verdict as evidence
    (test T21 monkeypatches the producer to raise, and verification still succeeds)
  * the declared artifact is re-canonicalized and its content_fingerprint recomputed; any
    mismatch is a verification failure — no automatic repair
  * compared fields: partition set · sample_count · status · edge_bps · mean_return_bps ·
    confidence_interval · criterion_status (+ kind, direction, fingerprint)
  * multiplicity: p-values recomputed with the existing `one_sided_p_value`, the rejection vector
    with the existing `holm_step_down`; family membership, tests_conducted,
    enumerated_attempt_count and correction_method are all compared

failure semantics (adopted R3-3 = Candidate B)
  the outcome lives inside the verification artifact's `comparison.outcome`
  ("VERIFIED" / "REJECTED"); MULTIPLICITY_STATUSES is unchanged, no VERIFIED governance object is
  produced on failure, and the downstream criterion therefore stays NOT_RUN (fail-closed).
  `BLOCKED` keeps its existing meaning and is never reused as a verification failure.
```

---

## 4. Wiring boundary — still gated

```text
`directional_claim_to_qualification` still supplies ONLY `oos`, so `robustness` remains NOT_RUN in
the current qualification results even though a robustness artifact now exists for the same run.

the wiring step (`entries["robustness"] = (artifact, sha256)`) was NOT performed: with the R3
verifier implemented and passing, wiring is a separate, explicitly authorized step.
```

### 4.1 Why this slice cannot enable the wiring (verification finding)

```text
FACT  `build_qualification_result` maps a SUPPLIED criterion artifact to PASS on existence +
      sha256 alone (`qualification_result_producer.py:58-73`); it never reads the artifact content.

FACT  the current H03 robustness artifacts declare `criterion_status = FAIL`
      (LONG edge 88.741 / CI low -13.436; SHORT edge -7.251 / CI low -44.262).

CONSEQUENCE  wiring the artifact as it stands would turn a genuine FAIL into a criterion PASS —
      exactly the failure mode the producer -> verifier -> wiring ordering exists to prevent.
      The R3 verifier proves the artifact is HONEST; it does not make the consumer able to read it.

=> enabling wiring requires a separately authorized change to how a criterion artifact is
   interpreted at the Qualification boundary (for example the producer consuming the artifact's
   declared status, or an equivalent integrity-aware path). That touches Qualification semantics
   and is outside this slice's authorization.

CONSEQUENCE for the verdict: "criterion wiring remains correctly gated" holds, and it must,
   because the alternative would manufacture a PASS.
```

---

## 5. R2 remains BLOCKED

```text
R2 = BLOCKED
R2-1 temporal acquisition scope cannot be materialized without a new human data-scope decision

no replication producer was written; no replication / ETH / SOL / cross-market artifact was created;
no data was downloaded or fetched; Cross-Market stays out of the criterion (R2-8 = Temporal only).
```

---

## 6. H03 result (real canonical run, computed by the new producer + verifier)

```text
run   data/foundation_runs/vs02c-h03-foundation
      ResearchRun b50a4cbc…  EvidenceIdentity bc69f60d…  contract v2 c3dbf40d…

LONG   partitions: ranging n=14  edge 88.741 bps  CI low -13.436  -> FAIL
       criterion_status = FAIL (ROBUSTNESS_PARTITION_FAILED)
       artifact content_fingerprint = 465e6231497e3b66…
SHORT  partitions: ranging n=14  edge -7.251 bps  CI low -44.262  -> FAIL
       criterion_status = FAIL (ROBUSTNESS_PARTITION_FAILED)
       artifact content_fingerprint = 45d26b2378b76afa…

independent verification of both artifacts: ok (VERIFIED) — recomputation matches exactly.

interpretation (unchanged from the governance decision)
  the run has ONE regime partition, so this does NOT demonstrate cross-regime robustness;
  H03 Robustness = NOT_RUN / NOT_PROVEN in the project's reporting sense, while the criterion's
  own status on this run is FAIL under the adopted CI-lower rule.
  No H03 data, contract or evidence was modified to change this outcome.
```

---

## 7. Tests

```text
new        tests/test_vs02d_r1_r3.py                                       29 passed
regression tests/test_vs02d_r1_r3.py + tests/test_qualification_result.py +
           tests/test_rg05_attempt_governance.py + tests/governance        217 passed

coverage highlights
  R1  canonical bars loaded · PIT labels reproduced · LONG/SHORT partitioning · n>=10 path ·
      n<10 -> NOT_RUN · edge>0 & CI-low>0 -> PASS · edge<=0 -> FAIL · CI-low<=0 -> FAIL ·
      no partition dropped silently · no future-bar leakage (fingerprint identical after mutating
      only post-signal bars) · provenance · fingerprint
  R3  independent recomputation matches · edge/CI/n/regime/provenance/fingerprint tampering all
      rejected · verifier does not call the producer · multiplicity recomputation ·
      VERIFIED only through the independent-verification constructor · BLOCKED cannot be promoted ·
      MULTIPLICITY_STATUSES unchanged (no FAILED / REJECTED / NOT_VERIFIED)
  boundary  R1 artifact not wired · verified artifact referenceable · R2 absent and blocked ·
      no new identity namespace

Full pytest = NOT RUN
```

---

## 8. Provenance

```text
producer outputs are bound to the canonical inputs by reference
  research_run_id · dataset_ref · evidence_id · measurement_ref · direction · lookback_bars ·
  label_version · min_partition_samples · cost_bps / cost_source_class ·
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
             config/small_live · config/soak_demo) ............... ZERO-DIFF
H03 Statistical Contract v2 ...................................... ZERO-DIFF
H03 run artifacts ............................................... ZERO-DIFF
governance artifact / CHANGE-LEDGER ............................. unchanged by this slice
orders .......................................................... ZERO
push ............................................................ NOT DONE
```

---

## 10. Git

```text
committed by this slice (explicit paths only)
  e9946f7  src/sigforge/application/directional_claim.py             (R1 producer)
           src/sigforge/application/qualification_result_verifier.py (R3 verifier)
           src/sigforge/application/multiplicity_governance.py       (VERIFIED constructor)
           tests/test_vs02d_r1_r3.py                                 (focused tests)
           docs/system-reconstruction/12-vs02d/VS-02D-robustness-replication-multiplicity.md
           docs/system-reconstruction/12-vs02d/VS-02D-PHASE-B5-IMPLEMENTATION-AUTHORIZATION-AUDIT.md

not committed here: the pre-existing working-tree WIP (20 tracked files) and the earlier
uncommitted VS-02D packaging documents.
```

---

## 11. Remaining blocker

```text
R2-1 temporal acquisition scope cannot be materialized without a new human data-scope decision
```

```text
secondary (not blocking R1 / R3, recorded for the next slice)
  * wiring the R1 artifact into `criterion_artifacts` is a separate, explicitly authorized step and
    additionally requires a Qualification-boundary decision, because the current consumer would
    mislabel this run's FAIL artifact as PASS (see 4.1)
  * the R1 CI / cost readings recorded during the authorization audit remain this implementation's
    reading of the adopted decision and can be re-scoped by the Human if intended otherwise
```

```text
re-issue verification (the slice command was re-issued verbatim; re-verified without re-implementing)
  HEAD e9946f7 · R1 producer / R3 verifier / VERIFIED constructor present · wiring still gated
  focused + required regression re-run 217 passed · Frozen Zone ZERO-DIFF · H03 run untouched
  git diff --check clean
```

---

## 12. Final verdict

```text
VS-02D = PASS

R1 = COMPLETE   (canonical producer with the adopted semantics; real H03 run computed)
R3 = COMPLETE   (independent recomputation verifier + VERIFIED constructor; fail-closed)
R2 = BLOCKED / HUMAN DECISION REQUIRED

VS-02D = PASS does NOT mean H03 robustness = PASS: on the current run both directions FAIL under
the adopted CI-lower rule, and the run still has a single regime partition.
It also does NOT mean Qualification = QUALIFIED.
```
