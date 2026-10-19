# VS-02E — Qualification Consumption Boundary Audit

> **Type:** read-only audit. No source, test, contract, governance, config, data or Frozen Zone
> change; no wiring; no commit; no push. One probe was executed against the EXISTING producer
> with a temporary file outside the repository (behaviour demonstration only).
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.

---

## 1. Baseline

```text
HEAD              416dfe5   branch master
tracked WIP       20 files modified (pre-existing; untouched)
untracked WIP     114 entries (pre-existing; untouched)
Frozen Zone       ZERO-DIFF
git diff --check  clean
VS-02D commits    e9946f7 (R1 producer + R3 verifier) · 416dfe5 (report repair)
governance        docs/governance/2026-10-01-vs02d-qualification-criteria-decision.md
                  (DEC-VS02D-QUAL-CRITERIA-2026-10-01 / CHG-2026-09-071)
```

```text
context read (read-only): constitution · roadmap · anti-drift protocol · research-audit protocol ·
KNOWN-AMBIGUITIES · FORBIDDEN-SHORTCUTS · the whole docs/system-reconstruction/12-vs02d chain
(authorization, R1 semantics, R3 semantics, R2 blocked state).
```

---

## 2. Qualification Producer Map

| role | owner | evidence |
|---|---|---|
| **creates** `QualificationResult` | `application/qualification_result_producer.py :: build_qualification_result(...)` | `:39` signature; returns the contract object at `:109` |
| **persists** | `contracts/qualification_result.py :: QualificationResult.save()` and `application/qualification_result_store.py :: QualificationResultStore.write()` (`:89`), read back with `find_by_id()` (`:75`) | the H03 claim path persists into `<run>/qualification_store/<direction>/qualification_result.json` (`application/h03_event_claim.py`) |
| **verifies** | `application/qualification_result_verifier.py :: verify_qualification_result()` (intrinsic: schema / fingerprint / status consistency + store tamper check) and `verify_qualification_result_reference()` (existence / schema / fingerprint / unit-hypothesis-contract binding / criterion-ref resolution) | `:40`, `:72` |
| **consumes** | (a) `application/candidate_formation.py :: form_candidate` — hard requirement `qualification_status == "QUALIFIED"` (`:41-42`); (b) `application/research_certification.py :: evaluate_evidence_package` — resolves the referenced result through the store and downgrades the qualification-backed criteria to `NOT_RUN` on any verification failure (`:287`, `:330-341`) | code |

```text
==> exactly ONE canonical Qualification producer exists. No competing producer was found
    (the measurement-only plane has its own separate contract, deliberately disjoint).
```

---

## 3. Criterion Artifact Consumer Map

```text
entry point   build_qualification_result(criterion_artifacts: dict[str, tuple[str, str]])
              qualification_result_producer.py:48  — a map criterion name -> (artifact path, declared sha256)

call sites that build these maps
  application/directional_claim.py:278-290      directional_claim_to_qualification -> entries = {"oos": (...)}  ONLY
  application/claim_plane_adapter.py:257        IC claim path
  application/research_foundation_run.py:208    legacy VS-02B foundation path

criterion names   contracts/qualification_result.py:34  QUALIFICATION_CRITERIA = (oos, robustness, replication, multiplicity)
reference type    contracts/qualification_result.py:47  CriterionArtifactRef(ref, sha256)  — ref + hash ONLY
validator         contracts/qualification_result.py:86  unknown criterion name or invalid status is rejected
```

```text
so a criterion artifact enters Qualification as a PATH + an expected sha256 — never as content.
```

---

## 4. Current Behavior

### Q3 — what the consumer actually reads

```text
qualification_result_producer.py:58-73
  for name in QUALIFICATION_CRITERIA:
      entry = artifacts.get(name)
      if entry is None:                      -> criterion_results[name] = "NOT_RUN"
      try: actual = sha256(Path(entry[0]).read_bytes())
      except OSError:                        -> "NOT_RUN"      (unreadable)
      if actual != declared_sha:             -> "FAIL"         (hash mismatch)
      else:                                  -> "PASS" + resolved CriterionArtifactRef

NOT read anywhere in this path: criterion_status · partition status · verification status ·
artifact outcome · any other artifact field.

exception: `multiplicity` may be governed by a separate object instead
  (`:75-86`: MultiplicityGovernance.status  VERIFIED|NOT_REQUIRED -> PASS · BLOCKED -> FAIL ·
   DECLARED|COMPUTED -> NOT_RUN), which is the only semantic (non-hash) input in the producer.
```

### Q4 — status mapping

```text
criterion level
  artifact not supplied / unreadable ...................... NOT_RUN
  declared sha256 != actual bytes .......................... FAIL
  artifact present and hash matches ........................ PASS
  (multiplicity with a governance object: mapped from its status, see above)

qualification level (qualification_result_producer.py:88-99)
  QUALIFIED      claim_status == "CLAIMED" AND all four criteria PASS AND lock hash non-empty
  INSUFFICIENT   claim_status == "INSUFFICIENT"
  NOT_QUALIFIED  everything else (NOT_CLAIMED / FALSIFIED / any FAIL / any NOT_RUN / unlocked)
```

### Q5 / Q6 — behaviour probe (executed against the EXISTING producer, temporary files only)

```text
probe: build_qualification_result(...) called with artifacts written to a temp dir; the artifact
       CONTENT declares a verdict and the declared sha256 is the real hash of those bytes.

artifact content says FAIL, hash matches
   -> criterion_results = {oos PASS, robustness PASS, replication PASS, multiplicity PASS}
   -> qualification_status = QUALIFIED                (with claim CLAIMED + non-empty lock)

declared sha256 tampered
   -> criterion_results = {oos: NOT_RUN, robustness: FAIL, replication: NOT_RUN, multiplicity: NOT_RUN}

artifact not supplied
   -> all four criteria NOT_RUN
```

```text
=> the artifact's own verdict is NOT part of the consumption contract. A genuine
   `criterion_status = FAIL` artifact that is correctly hashed is consumed as PASS.
   This is the same behaviour the A2 contract recorded ("existence + sha256 only").
```

### Q7 — verification dependency

```text
FACT  there is NO relationship between the R3 verification record and the Qualification consumer.
      `ROBUSTNESS_VERIFICATION_KIND` / `MULTIPLICITY_VERIFICATION_KIND` and the two verifier
      functions are referenced only inside `qualification_result_verifier.py` and its tests;
      nothing in the producer, the store, the reference verifier or the certification consumer
      reads a verification record.
```

---

## 5. Contract Expectation

```text
contract text (contracts/qualification_result.py, module docstring)
  "producer assembles and verifies existing research artifacts; it never invents alpha evidence
   or redefines statistical semantics"
  "QUALIFIED requires: locked research unit (lock sha256 present), claim status CLAIMED, and all
   four qualification-backed criteria PASS"
  CriterionArtifactRef carries `ref` + `sha256` only, and the result fingerprint hashes exactly
  those two fields.

governance text (DEC-VS02D-QUAL-CRITERIA-2026-10-01 / CHG-2026-09-071)
  defines what the four criteria MEAN (R1 pass condition/minimum sample/under-populated handling ·
  R2 dimensions and acceptance · R3 independent verification) and states explicitly that
  implementation is NOT authorized and that wiring is a separate step.

=> the contract defines criterion PASS as "an artifact was supplied and integrity-checked", and
   delegates the STATISTICAL meaning of that artifact to its producer. Nothing in the contract
   requires the consumer to read the artifact's own verdict.
```

---

## 6. Gap Classification

```text
Q8 answer (single choice, with the required follow-up):

  A. CONTRACT INTENTIONALLY ALLOWS CURRENT BEHAVIOR   <-- the mechanism
     the artifact reference type deliberately holds ref + sha256 only; the producer docstring says
     it "never invents alpha evidence or redefines statistical semantics"; the A2 contract records
     "existence + sha256 only" as the current verification basis; and the same pattern is used by
     every existing criterion path (IC claim, legacy foundation run).

  C. HUMAN DECISION REQUIRED                          <-- the missing rule
     the adopted 2026-10-01 criterion semantics make the artifact's CONTENT the criterion's
     verdict, so consuming an artifact without reading its verdict is no longer aligned with the
     adopted meaning. Defining a content-aware consumption rule changes Qualification semantics
     (forbidden in this slice) and therefore requires an explicit Human decision.

  B (implementation gap) and D (unknown) are NOT selected: the behaviour is exactly what the
  contract and the existing implementations do, and it is fully explained by them.
```

```text
risk-hypothesis verification (§6 of the order)
  "artifact existence + sha256 -> PASS" is CONFIRMED as contract design (A), not an implementation
  defect, by (i) the artifact reference type, (ii) the producer docstring, (iii) the identical
  behaviour in every pre-existing criterion path, and (iv) the probe in section 4.
  No STOP condition was triggered by this determination.
```

---

## 7. Impact Analysis

```text
1  CRITERION-LEVEL (immediate, on any wiring)
   a genuine FAIL-content robustness artifact consumed as PASS. On the current H03 run the R1
   artifacts declare FAIL (LONG edge 88.741 / CI low -13.436; SHORT edge -7.251 / CI low -44.262),
   so wiring alone would mislabel robustness as PASS.

2  RESULT-LEVEL (conditional)
   mislabeling robustness does NOT by itself produce QUALIFIED on the current run, because
   `replication` has no artifact and stays NOT_RUN, and the QUALIFIED rule requires all four
   criteria PASS. The probe shows that QUALIFIED IS reachable once every criterion slot carries a
   correctly hashed artifact, regardless of what those artifacts assert.

3  DOWNSTREAM
   a QualificationResult that reached QUALIFIED would satisfy `form_candidate` (`:41-42`), and a
   `qualification_result_ref` resolving to it would be accepted by `evaluate_evidence_package`
   unless another Certification criterion fails (economic type / thresholds / mechanical checks).
   The qualification consumer itself has no defence against a content-blind PASS.

4  CURRENT EXPOSURE
   zero: `robustness` and `replication` are not wired, so the live H03 qualification still reads
   {oos PASS, robustness NOT_RUN, replication NOT_RUN, multiplicity NOT_RUN} -> NOT_QUALIFIED.
   The exposure begins at the moment a criterion artifact is wired.

5  NOT affected: thresholds (22 / 17 / n>=50 / net>0), Claim semantics, Certification semantics,
   identity namespaces, H03 contract v2, Frozen Zone — none of them is involved in this boundary.
```

---

## 8. Recommendation (audit-level only — nothing implemented)

```text
this slice deliberately proposes no implementation. What the evidence establishes is that the
next step is a Human decision on the consumption rule, with at least these options on the table:

  O1  keep the contract as it is, and accept that a criterion PASS means "artifact supplied and
      integrity-checked" (content-blind), with the statistical verdict carried by the artifact
      only for audit;
  O2  require the consumer to read the artifact's declared criterion status (and/or the R3
      verification outcome) before mapping PASS, i.e. a Qualification-semantics change;
  O3  keep the producer content-blind but make the WIRING step conditional on a verified artifact
      whose declared status is PASS — i.e. a wiring-policy decision rather than a semantics change.

each option has a different blast radius (O2 touches Qualification semantics directly; O3 keeps
the producer intact but requires an explicit wiring contract). No option is selected here, and no
code was written.

until that decision exists, the correct posture is the current one: DO NOT WIRE.
```

---

## 9. Boundary

```text
source ............................ ZERO-DIFF (no source file modified by this audit)
tests ............................. ZERO-DIFF (no test added or changed)
contracts / governance / config ... ZERO-DIFF
H03 Statistical Contract v2 ....... ZERO-DIFF
H03 run artifacts ................. ZERO-DIFF
Frozen Zone ....................... ZERO-DIFF
data / orders ..................... ZERO NEW / ZERO
commit / push ..................... NOT DONE / NOT DONE (both forbidden by this slice)
modified by this slice ............ this document only

tests run (existing only)
  tests/test_qualification_result.py + tests/test_vs02d_r1_r3.py + tests/governance = 186 passed
  Full pytest = NOT RUN
```

---

## 10. Final Verdict

```text
VS-02E = COMPLETE

Qualification Producer .......... single canonical producer: build_qualification_result
                                  (persisted by QualificationResultStore, verified by
                                   verify_qualification_result / verify_qualification_result_reference,
                                   consumed by form_candidate
                                   and evaluate_evidence_package)
Criterion Artifact Consumer ..... criterion_artifacts: name -> (path, sha256); only `oos` is wired
                                  in the directional path
Current Behavior ................ existence + sha256 -> PASS; hash mismatch -> FAIL; missing or
                                  unreadable -> NOT_RUN; artifact CONTENT is never read
Contract Alignment .............. the mechanism is contract design (option A); the adopted
                                  criterion semantics are NOT yet aligned with it
Gap Classification .............. A (contract-intended mechanism) + C (a content-aware consumption
                                  rule requires a Human decision)
Impact .......................... criterion-level mislabeling on any wiring; QUALIFIED reachable
                                  once every slot carries a correctly hashed artifact; current
                                  live exposure = zero because robustness/replication are unwired
Tests ........................... 186 passed (existing suites) · Full pytest = NOT RUN
Frozen Zone ..................... ZERO-DIFF
Next Authorized Action .......... Human decision on the criterion consumption rule (O1/O2/O3);
                                  no implementation authorized by this audit
```

---

## 11. STOP Conditions

```text
STOP-1  modifying Qualification semantics ................ NOT triggered (no implementation attempted)
STOP-2  modifying the Criterion contract ................. NOT triggered
STOP-3  modifying H03 Statistical Contract v2 ............ NOT triggered
STOP-4  new identity namespace ........................... NOT triggered
STOP-5  new Human Gate ................................... NOT triggered
STOP-6  unable to determine a legal FAIL / NOT_RUN expression ... NOT triggered: the legal
        expressions are unambiguous — FAIL arises from an integrity mismatch and NOT_RUN from a
        missing or unreadable artifact; what is missing is a CONTENT-aware expression, which is a
        decision item (C), not an unanswerable one
STOP-7  multiple competing Qualification producers ....... NOT triggered (exactly one)
STOP-8  modifying Certification .......................... NOT triggered
STOP-9  modifying Authority .............................. NOT triggered

=> no STOP condition is active; the audit completed read-only.
```

```text
STOP.
```
