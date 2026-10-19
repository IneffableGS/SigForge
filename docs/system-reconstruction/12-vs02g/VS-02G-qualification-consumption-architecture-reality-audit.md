# VS-02G — Qualification Consumption Architecture Reality Audit

> **Type:** read-only architecture audit before the D1-D6 Human decision. No source, test,
> contract, governance, ADR, CHANGE-LEDGER, config, H03 or Frozen Zone change; no wiring; no
> implementation; no commit; no push. O1/O2/O3 are NOT selected and D1-D6 are NOT answered.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Inputs:** VS-02D implementation report · VS-02E consumption-boundary audit · VS-02F options
> analysis and Human Decision Package.

---

## 1. Executive Summary

```text
core architecture question (§4): at which boundary is criterion MEANING expressed?

answer (fact, not a decision):
  meaning is CONSTRUCTED in the ARTIFACT PLANE — every criterion producer (legacy run-defined
  producers, the IC claim adapter's criterion builder, and the VS-02D R1 producer) writes the
  statistical conclusion into the artifact.
  meaning is NOT READ in the QUALIFICATION PLANE — the consumer maps (path, sha256) to a criterion
  status, with exactly one exception (`multiplicity`, via a MultiplicityGovernance object).
  meaning is NOT RE-DERIVED in the CERTIFICATION PLANE — certification consumes the
  QualificationResult (and verifies that result's provenance), not the criterion artifacts.

  => the architecture has a single construction point and no enforcement point. Whether an
     enforcement point is required at the qualification boundary is precisely the undecided rule.
```

```text
key findings

1  the four criteria are architecturally asymmetric: `multiplicity` is the only criterion with a
   semantic channel at the boundary (a MultiplicityGovernance object whose status the producer
   reads), while `oos`, `robustness` and `replication` are consumed by integrity only.

2  the Producer -> Verifier -> Consumer pattern already exists in this system at the RESULT level
   (the certification consumer refuses to honour a QualificationResult reference unless the
   referenced artifact verifies) but not at the CRITERION level (the R3 verification capability is
   unwired and has no consumer).

3  the contract defines WHAT a criterion PASS requires structurally (all four criteria PASS, claim
   CLAIMED, unit locked) but never defines what a criterion PASS MEANS — so
   `criterion_results["PASS"]` currently means "artifact valid" while the adopted governance
   decision means "statistical condition satisfied".
```

---

## 2. Baseline

```text
HEAD              416dfe5   branch master
tracked WIP       20 files modified (pre-existing; untouched)
untracked WIP     116 entries (pre-existing + the VS-02E / VS-02F documents)
git diff --check  clean
Frozen Zone       ZERO-DIFF
VS-02D            COMPLETE (R1 producer + R3 verifier implemented; R2 BLOCKED)
VS-02E            COMPLETE (consumption boundary audited)
VS-02F            COMPLETE (options analysed; Human Decision Package prepared)
consumption rule  UNDECIDED · D1-D6 NOT filled
```

---

## 3. Criterion Artifact Lifecycle

```text
producer            -> artifact construction -> persistence -> verification -> qualification
                        consumption -> candidate formation -> certification consumption
```

| stage | owner (code) | what actually happens |
|---|---|---|
| producer | `h03_event_claim` (directional), `claim_plane_adapter`, `research_foundation_run` (legacy), `directional_claim.build_directional_robustness_artifact` (R1, VS-02D) | computes the statistic and writes the artifact file |
| construction | producer modules | legacy artifacts carry `stats` (numbers, no verdict field); the R1 artifact carries `criterion_status`, `criterion_reason`, `partitions` (a verdict) |
| persistence | run root (`criterion/…`, `directional_claim/…`), written by the producer paths | plain JSON files on disk, referenced by path |
| verification | `qualification_result_verifier` (result level); `verify_directional_robustness_artifact` / `verify_multiplicity_artifact` (criterion level, VS-02D) | criterion-level verification exists but has **no consumer** |
| qualification consumption | `qualification_result_producer.build_qualification_result` | `(path, sha256)` -> PASS/FAIL/NOT_RUN; content unread |
| candidate formation | `candidate_formation.form_candidate` | requires `qualification_status == "QUALIFIED"` |
| certification consumption | `research_certification.evaluate_evidence_package` | resolves and verifies the `qualification_result_ref`; verifies package mechanical checks; never reads criterion artifacts |

### Q1 — what is a criterion artifact today?

```text
E. MULTIPLE ROLES COMBINED — established by the files themselves:

  legacy run-defined artifacts (data/foundation_runs/vs02b-h03/criterion/*.json) expose exactly:
      criterion · kind · method · method_note · protocol · research_run_id · dataset_ref ·
      dataset_identity_fingerprint · hypothesis_id · stats · produced_at_utc
    => A data container (holds `stats`, carries no verdict field)

  the VS-02D R1 artifact exposes (measured, not assumed):
      kind · criterion_ref · research_run_id · dataset_ref · evidence_id · measurement_ref ·
      direction · direction_tag · symbol · cost_bps · cost_source_class · lookback_bars ·
      label_version · min_partition_samples · observation_count · partition_count · partitions ·
      criterion_status · criterion_reason · producer · created_at_utc · content_fingerprint
    => B statistical conclusion (carries the criterion verdict) AND C verification evidence
       (content_fingerprint + the R3 record) AND D qualification input (supplied as (path, sha256))

  so the same architectural slot holds different roles in different generations.
```

### Q2 — does the producer already own statistical meaning?

```text
YES, by construction (evidence):
  producer code   R1 builder computes partition verdicts (`edge > 0 AND CI low > 0`, `n >= 10`,
                  under-populated -> NOT_RUN) and writes them as `criterion_status`
  artifact schema legacy artifacts carry the statistic (`stats`); the R1 artifact carries the verdict
  docstring       qualification_result_producer: "producer assembles and verifies existing research
                  artifacts; it never invents alpha evidence or redefines statistical semantics"
  tests           tests/test_vs02d_r1_r3.py asserts the verdict logic at the producer level
                  (PASS / FAIL / NOT_RUN paths, tamper rejection by the independent verifier)
```

### Q3 — what does the qualification consumer currently perform?

```text
INTEGRITY VERIFICATION ONLY (code evidence, qualification_result_producer.py:58-73)
  entry is None                -> NOT_RUN          (not supplied)
  read_bytes() raises OSError  -> NOT_RUN          (unreadable)
  actual != declared sha256    -> FAIL             (hash mismatch)
  otherwise                    -> PASS + CriterionArtifactRef(ref, sha256)

no branch reads criterion_status, partitions, verification records, or any other artifact field.
the single semantic path is `multiplicity` through a MultiplicityGovernance object (:75-86).
```

---

## 4. Four Criterion Architecture Matrix

| Criterion | Producer | Artifact | Meaning owner | Verifier | Qualification input |
|---|---|---|---|---|---|
| `oos` | the claim path (`h03_event_claim` / `directional_claim`) | the claim's own measurement artifact (`measurement.json`) | **claim plane** (the claim criterion fixes the meaning; qualification only receives it) | none at the criterion level | `(path, sha256)` — integrity only |
| `robustness` | VS-02D `build_directional_robustness_artifact` | `directional-pit-regime-robustness-v1` with `criterion_status` | **artifact plane** (producer) | R3 `verify_directional_robustness_artifact` (exists, unwired) | `(path, sha256)` — integrity only; **not wired** |
| `replication` | none canonical (R2 = BLOCKED) | none canonical; legacy `cycle-agreement-v1` carries `stats.all_positive` | undecided (no canonical artifact exists) | none (the R3 verifier covers robustness and multiplicity only) | **not wired** |
| `multiplicity` | `directional_family_multiplicity` (family record) | `multiplicity.json` (family record) **plus** a `MultiplicityGovernance` object | **split**: family record = descriptive; the governance object carries the semantic status | R3 `verify_multiplicity_artifact` (exists, unwired) | **semantic channel exists** — the producer reads `MultiplicityGovernance.status` |

```text
why `multiplicity` is the only criterion with a semantic channel (fact)
  * the RG-05 lineage (CHG-2026-09-018) introduced MultiplicityGovernance as a first-class object
    with its own status vocabulary and an explicit qualification binding rule
    (VERIFIED|NOT_REQUIRED -> PASS · BLOCKED -> FAIL · DECLARED|COMPUTED -> NOT_RUN)
  * `build_qualification_result` therefore accepts a governance object alongside the artifact map,
    and when one is provided it overrides the artifact-hash result for that criterion
  * no equivalent object exists for oos / robustness / replication: their only channel is the file
    reference, so their verdicts cannot cross the boundary at all

=> the asymmetry is an artefact of history (one criterion was given an object, three were not),
   not a deliberate architectural distinction between "semantic" and "integrity" criteria.
```

---

## 5. QualificationResult Semantic Audit

### Q4 — what is QualificationResult, really?

```text
D. COMBINATION OF A + B + C, with the strength of B limited by A:

  contract evidence   contracts/qualification_result.py: research unit ref/identity/lock ·
                      hypothesis_ref · evaluation_contract_ref · claim_verdict_fingerprint ·
                      claim_status · criterion_artifacts{ref,sha256} · criterion_results{name->status} ·
                      qualification_status · evidence_refs · producer_identity · fingerprint
                      -> the payload expresses (A) an integrity record over referenced artifacts,
                         (B) a criterion status vector, and (C) a gate status.
  producer evidence   qualification_result_producer.py: A is computed (hash), B is derived from A
                      (or from the governance object for multiplicity), C is derived from
                      B + claim_status + lock presence (QUALIFIED / INSUFFICIENT / NOT_QUALIFIED).
  consumer evidence   candidate_formation.form_candidate requires C == QUALIFIED;
                      research_certification.evaluate_evidence_package requires the referenced
                      result to verify before any qualification-backed criterion may PASS.
```

### Q5 — what does `criterion_results["PASS"]` mean?

```text
CURRENT IMPLEMENTATION MEANING     : the referenced artifact exists and its bytes hash as declared
ADOPTED GOVERNANCE MEANING (VS-02D): the criterion's statistical condition is satisfied

the two coincide only when the artifact's declared verdict is itself PASS AND the consumer reads it.
Today the consumer does not read it, so the implementation meaning is strictly weaker.
(The same divergence was measured in VS-02E: a FAIL-content artifact, correctly hashed, yields PASS.)
```

---

## 6. Verifier Architecture Audit

### Q6 — does a unified Producer -> Verifier -> Consumer pattern exist?

```text
YES — but at the RESULT level, not at the CRITERION level. Two concrete instances:

  instance 1 (result level, QUALIFICATION)
    qualification_result_producer -> QualificationResultStore -> verify_qualification_result_reference
    -> research_certification.evaluate_evidence_package
    the certification consumer refuses to honour a `qualification_result_ref` unless the referenced
    artifact verifies (existence / schema / fingerprint / unit-hypothesis-contract binding /
    criterion-ref resolution); any failure downgrades the qualification-backed criteria to NOT_RUN.
    REUSABLE: yes — this is exactly the "verifier in the consumer path" shape.

  instance 2 (result level, CERTIFICATION / CANDIDATE)
    evidence_package_producer -> EvidencePackage mechanical checks -> evaluate_certification
    certification_provenance.verify_certification_provenance and
    candidate_provenance.verify_candidate_provenance_binding sit in the consumer paths.
    REUSABLE: yes, for result-level trust.

  and the criterion level (VS-02D)
    build_directional_robustness_artifact -> verify_directional_robustness_artifact
    (and the multiplicity pair) — the verifier exists, recomputes independently, and records an
    outcome, but NOTHING consumes its record.

=> the pattern is established and reusable; it is simply not applied at the
   criterion-artifact -> qualification boundary.
```

### Q7 — the architectural position of R3 verification today

```text
FACT: R3 verification is currently PRODUCER OUTPUT ONLY ("audit evidence").
  * it is not a qualification prerequisite: no code path requires a verification record before a
    criterion artifact may be supplied
  * it is not consumed: ROBUSTNESS_VERIFICATION_KIND / MULTIPLICITY_VERIFICATION_KIND and the two
    verifier functions are referenced only inside the verifier module and its tests
  * it does produce a usable artifact (`comparison.outcome` + content_fingerprint), so it is
    available for a future consumer — but availability is not consumption.
```

---

## 7. Research → Qualification Boundary Analysis

### Q8 — what is Qualification's architectural role today?

```text
A. EVIDENCE INTEGRITY CHECKPOINT — with a gate role (C-like) on top, and NOT B.

evidence
  integrity   criterion artifacts are hash-verified; missing -> NOT_RUN; tampered -> FAIL
  gate        QUALIFIED requires claim CLAIMED + all four criteria PASS + non-empty unit lock
  meaning     no branch enforces statistical meaning; the only semantic input is the
              MultiplicityGovernance object for one criterion
  downstream  Candidate requires QUALIFIED; Certification requires the result to verify and the
              package's mechanical checks to pass

B (meaning enforcement point) is not implemented. Whether Qualification SHOULD be a meaning
enforcement point is the undecided rule (D1/D2), not an architecture fact.
```

### Q9 — can QualificationResult alone answer "is criterion X truly satisfied?"

```text
NO.

what is missing (facts):
  consumer rule  a rule that maps the artifact's declared verdict (and optionally its verification
                 outcome) into the criterion status — does not exist
  field          QualificationResult has no field carrying the artifact's declared verdict; the
                 result only records ref + sha256 + the mapped status
  verification   for criteria other than robustness/multiplicity there is no verifier at all, so
                 even a content-aware consumer would have nothing to cross-check against
  binding        a result could be linked to a verification record only if such a reference were
                 declared (today it is not)
```

---

## 8. Legacy Artifact Analysis

```text
the four legacy run-defined artifacts (measured shape, data/foundation_runs/vs02b-h03/criterion/):
  oos-window-edge-v1 · regime-sliced-edge-v1 · cycle-agreement-v1 · holm-single-test-vacuous-v1
  fields: criterion · kind · method · method_note · protocol · research_run_id · dataset_ref ·
          dataset_identity_fingerprint · hypothesis_id · stats · produced_at_utc
  => each carries a statistic (`stats`) and NO verdict field.
```

### Q10 — what are they today?

```text
A (historical evidence) WITH a C (compatibility artifact) role in practice:
  * the A2 contract records them as NON-canonical (regime-sliced-edge-v1 LONG-only / same dataset /
    22 bps-internal; cycle-agreement-v1 same-dataset thirds "NOT independent replication")
  * they are nevertheless still mechanically consumed by two call sites
    (claim_plane_adapter.py:242-257 and research_foundation_run.py:196-210), which wire all four
    criteria by hash — i.e. they still function as compatibility inputs on the legacy paths
  * no adopted governance text assigns them canonical meaning
```

### Q11 — legacy impact if the consumption rule changes

```text
"small compatibility handling" today → "migration required" if the rule becomes content-aware

facts
  * for the DIRECTIONAL path nothing changes: only `oos` is wired, and its artifact is the claim's
    own measurement (legacy artifacts are not used there)
  * for the two LEGACY call sites, a content-aware rule would find no verdict field in their
    artifacts, so those criteria could no longer reach PASS. They would need an explicit
    disposition: reject (criteria go NOT_RUN), allow (grandfather the legacy schema), or re-derive
    the verdict from `stats` (which requires a per-method reading rule)
  * no migration is needed for artifacts that are simply not wired
```

---

## 9. Contract Boundary Analysis

### Q12 — does the current contract define the meaning of a criterion PASS?

```text
NO.

contracts/qualification_result.py defines:
  * the criterion SLOT set (`QUALIFICATION_CRITERIA = ("oos","robustness","replication","multiplicity")`)
  * the reference type (`CriterionArtifactRef(ref, sha256)`)
  * the status vocabulary (`CRITERION_STATUSES = ("PASS","FAIL","NOT_RUN")`)
  * the QUALIFIED precondition (claim CLAIMED + all criteria PASS + non-empty lock)
it does NOT define what a criterion PASS asserts.

missing semantic definition: the mapping from an artifact's declared verdict to a criterion status.
```

### Q13 — does the contract allow future content-aware consumption?

```text
partly — the answer depends on whether the declared verdict must be RECORDED or only READ.

  readable   `criterion_artifacts` is an open dict of (path, sha256); a consumer may open the file.
             A rule that READS the artifact and maps status accordingly needs no contract change.
  recordable recording the declared verdict (or a verification reference) inside QualificationResult
             would require a new field, which changes the fingerprint payload
             (and therefore every newly produced result id).

so: content-aware consumption is mechanically possible without a contract change if the rule lives
at the consumption layer; persisting the evidence of that rule requires a contract change.
```

---

## 10. Decision Impact Mapping

| Finding | Affected decisions |
|---|---|
| qualification consumer performs integrity only; no branch reads artifact content | **D1**, **D2**, **D3** |
| `multiplicity` already has a semantic channel (MultiplicityGovernance) while the other three do not | **D1**, **D2** (the asymmetry must be resolved explicitly, or preserved deliberately) |
| `criterion_results["PASS"]` currently means "artifact valid"; adopted governance means "criterion satisfied" | **D1**, **D2** |
| the contract defines structure but not criterion PASS meaning | **D1**, **D5** (a definition change is a contract/ADR-level act) |
| result-level verification is already enforced for the QualificationResult reference in the certification consumer | **D3** (a precedent exists for "verifier in the consumer path") |
| R3 verification exists but has no consumer (audit evidence only) | **D3**, **D6** |
| legacy artifacts carry `stats` but no verdict field, and two call sites still wire them | **D4**, **D5** (migration/compatibility is required if the rule becomes content-aware) |
| content-aware consumption may need no contract change if the rule stays at the consumption layer | **D5** |
| wiring is where a criterion becomes eligible; the two legacy call sites differ from the directional one | **D6** |
| `QUALIFICATION_CRITERIA` has one slot per criterion, so composition rules (e.g. one-vs-both replication) act at the wiring layer | **D6** |

---

## 11. Human Decision Still Required

```text
D1  what a criterion PASS represents at the qualification boundary
D2  who owns criterion statistical meaning (producer / boundary / both)
D3  whether verification is a production or a consumption requirement
D4  how legacy artifacts are treated under the chosen rule
D5  whether a contract update, an ADR and/or a migration is required
D6  whether the wiring policy is an engineering detail or a governance semantic

this audit answers none of them and selects none of O1 / O2 / O3.
```

---

## 12. Final Verdict

```text
VS-02G = COMPLETE

Purpose ............ architecture reality audit before the D1-D6 decision
Source Change ...... ZERO
Implementation ..... NONE
Wiring ............. NONE
Decision ........... NOT MADE (D1-D6 still blank)
Tests .............. existing only / NOT RUN (no test added or executed for this audit)
Frozen Zone ........ ZERO-DIFF
Commit ............. NOT DONE
Push ............... NOT DONE
Next Authorized Action: HUMAN DECISION D1-D6
```

```text
STOP.
```
