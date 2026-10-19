# VS-02P — Post-Implementation Semantic Audit

> **Type:** read-only audit after the VS-02M implementation (commits `0689f6a`, `1db8fcb`,
> `f0c116e`). No source, test, contract, config, data or Frozen Zone change; no fix; no
> implementation; no commit; no push. This document is the only file created.
> **Baseline:** `master` @ `f0c116e`, 2026-10-01. Frozen Zone ZERO-DIFF · `git diff --check` clean.

---

## 1. Qualification reachability analysis

### 1.1 Current mapping (as implemented)

```text
criterion level (application/qualification_result_producer.py)
  oos           PASS   claim CLAIMED + artifact exists + sha256 matches
                FAIL   claim CLAIMED + sha256 mismatch on a supplied artifact
                NOT_RUN claim is not CLAIMED, or artifact missing/unreadable
  robustness    PASS   artifact valid + declared `criterion_status` = PASS
                        + a VERIFIED record whose source_content_fingerprint binds that artifact
                FAIL   supplied artifact with sha256 mismatch, or declared verdict = FAIL
                NOT_RUN no artifact, no declared verdict, declared verdict not PASS,
                        or no/mismatched/rejected verification record
  multiplicity  PASS   MultiplicityGovernance status VERIFIED|NOT_REQUIRED
                        + a VERIFIED multiplicity-family verification record
                FAIL   governance status BLOCKED
                NOT_RUN no governance object, status DECLARED|COMPUTED, or no positive record
  replication   NOT_RUN always (not wireable while R2 is BLOCKED)

unit level
  QUALIFIED      claim_status == "CLAIMED" AND all four criteria PASS AND lock hash non-empty
  INSUFFICIENT   claim_status == "INSUFFICIENT"
  NOT_QUALIFIED  everything else (NOT_CLAIMED / FALSIFIED / any FAIL / any NOT_RUN / unlocked)
```

### 1.2 Effect of `replication = NOT_RUN`

```text
since QUALIFIED requires ALL FOUR criteria to be PASS, and `replication` is unconditionally
NOT_RUN, no combination of the other three can ever satisfy the precondition.

=> QUALIFIED = NOT REACHABLE in the current repository state.
```

### 1.3 Empirical confirmation (best-effort conforming probe)

```text
probe: oos (CLAIMED + intact artifact) + robustness (declared PASS + bound VERIFIED record)
     + multiplicity (VERIFIED governance + positive record) + a supplied replication artifact

result: criterion_results = {oos: PASS, robustness: PASS, replication: NOT_RUN, multiplicity: PASS}
        qualification_status = NOT_QUALIFIED
```

### 1.4 Classification of the block

| candidate cause | verdict | evidence |
|---|---|---|
| **VS-02M intentional fail-closed** | **YES — this is the cause** | `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` §B5 ("canonical wiring is NOT ALLOWED while R2 is BLOCKED") and §B6/L2/F5 ("no legacy allowance; legacy artifacts are historical evidence only"); the consumer rule implements exactly that; the test expectations updated in M3 assert the same honest outcome |
| implementation defect | **NO** | the rule is implemented as specified; every other criterion behaves per the design; hash mismatch still yields FAIL and missing artifacts still yield NOT_RUN; no branch produces PASS from integrity alone |

```text
secondary observation (a consequence, not a defect)
  no production caller invokes the verification-record writer yet: `write_criterion_verification`
  is called only from tests, and no producer persists a record. Therefore, in production today,
  robustness and multiplicity can never reach PASS either — the record they require is never
  created. Producing and persisting records is the F3 wiring step, which is explicitly NOT
  authorized by DEC-VS02L. The criterion-level PASS for those two criteria is reachable only when
  a caller supplies both a conforming artifact and a persisted, bound record (demonstrated by the
  focused tests).
```

---

## 2. Criterion authority audit

```text
question: does "artifact presence / hash validity => PASS" still exist anywhere?
classification: KEEP · UPDATED BY VS-02M · POTENTIAL ISSUE
```

| # | location | what it does | classification |
|---|---|---|---|
| 1 | `application/qualification_result_producer.py:130-175` | the canonical consumer: previously presence+hash ⇒ PASS, now the full wiring policy (ownership clause, declared verdict, verification, fail-closed) | **UPDATED BY VS-02M** |
| 2 | `application/claim_plane_adapter.py:242-257` | builds `entries` for all four criteria from `criterion/*.json` and hashes them; passes no governance object and no verifications | **KEEP (code unchanged, effect changed)** — the consumer now reads those criteria as NOT_RUN (no declared verdict, no verifier, no allowance), matching F5 |
| 3 | `application/research_foundation_run.py:196-210` | builds `entries` from the run-defined artifacts; its claim status is `INSUFFICIENT` | **KEEP (code unchanged)** — the unit maps to INSUFFICIENT regardless of criteria; the artifacts remain historical evidence |
| 4 | `application/directional_claim.py:278-290` | supplies only `oos` | **KEEP** — `oos` is governed by the ownership clause |
| 5 | `application/event_qualification_verdict.py:112-129` + `application/event_qualification_producer.py:209,273-274` | a **separate, non-canonical** construction of `criterion_results` / `qualification_status` (replication ← Short directional gate, robustness ← a stability flag) outside the canonical producer | **POTENTIAL ISSUE (pre-existing)** — it contradicts the adopted policy; the A1 decision already classified it as non-canonical and required a Human ruling before any promotion; this audit records that it is still present and still callable through the EVQ producer |
| 6 | `contracts/measurement_qualification_result.py` + `application/measurement_qualification_producer.py` / `..._verifier.py` | a **separate plane** with its own criteria (`provenance_binding`, `measurement_completeness`, `sample_sufficiency`, `economic_edge_threshold`) and its own contract | **KEEP** — out of the claim-plane criterion scope; its BLOCKED state is governed by its own threshold-authorization decision |
| 7 | `contracts/qualification_result.py` | criterion vocabulary + validator (`QUALIFICATION_CRITERIA`, `CRITERION_STATUSES`, `CriterionArtifactRef`) | **KEEP (unchanged)** — no field, token or reference type was modified |
| 8 | tests formerly asserting presence+hash ⇒ PASS (`test_qr_01_schema_constructible`, `test_verifier_reference_checks`, the two runtime-chain tests, `test_T13_T14`, `test_qualified_fixture_forms_candidate`) | previously asserted QUALIFIED/CERTIFIED from hash-only fixtures | **UPDATED BY VS-02M** (VS-02N identified 4; this audit confirms 6 in total, all the same class) |
| 9 | remaining `qualification_criteria_claims={...PASS}` occurrences in tests | EvidencePackage *claims* consumed by the Certification plane, not the qualification producer | **KEEP** — different plane; the package's claims are gated by the qualification reference verification, which now cannot resolve to QUALIFIED (section 1) |

```text
result: the presence+hash ⇒ PASS semantics survives nowhere in the canonical consumer. It remains
only in (i) the EVQ non-canonical producer (POTENTIAL ISSUE, pre-existing) and (ii) the separate
measurement-qualification plane (KEEP, different contract and criteria).
```

---

## 3. Verification lifecycle audit

```text
principle under audit: "verifier owns verification; the consumer only reads"
```

| stage | finding | evaluation |
|---|---|---|
| **creation** | records are produced only by the R3 criterion verifiers (`verify_directional_robustness_artifact`, `verify_multiplicity_artifact`), which return an in-memory `CriterionVerification` | conforms |
| **storage** | `write_criterion_verification(record, path)` — recomputes `content_fingerprint` before writing, refuses to overwrite an existing target, never mutates the record; conventionally `<run_root>/criterion/verification/<criterion>.json` | conforms |
| **loading** | `load_criterion_verification(path)` — fail-closed on missing file, malformed JSON, non-canonicalizable payload and fingerprint mismatch | conforms |
| **consumption** | `build_qualification_result` accepts `criterion_verifications: {criterion: path}` and only **loads** records; a repository-wide grep shows the consumer imports **no verifier function** and calls none | conforms: the consumer never verifies, re-runs or fabricates |
| **who writes records** | no producer calls the writer (only tests do) — the record-creation path exists but has no production caller | recorded as FACT; the production creation step is the F3 wiring work, not authorized |
| **can the consumer bypass verification?** | no: `robustness` PASS requires a loadable record with `kind = ROBUSTNESS_VERIFICATION_KIND`, `comparison.outcome = VERIFIED`, and `source_content_fingerprint` equal to the artifact's `content_fingerprint`; `multiplicity` PASS requires `kind = MULTIPLICITY_VERIFICATION_KIND` and `outcome = VERIFIED` | conforms |
| **binding — robustness** | `source_content_fingerprint` equality against the verified artifact's own `content_fingerprint` | conforms (M2 decision: fingerprint binding) |
| **binding — multiplicity** | declared/recomputed **value binding** (the record's own comparison), with no added fingerprint field, per the M2 decision (a) | conforms |
| trust-boundary observation | the consumer trusts a record's `comparison.outcome`, which is protected by the record's own fingerprint and (for robustness) by the source binding; anyone able to write inside the run root could place a self-consistent record — the same file-level trust boundary that already applies to every other artifact in this project | recorded as an observation, not a defect |

---

## 4. Runtime chain impact

| stage | current state | basis |
|---|---|---|
| Research | **ACTIVE** | the canonical H03 run and its measurement artifacts are real and unchanged |
| Evidence | **ACTIVE** | `AlphaEvidence` / `EvidenceIdentityV1` produced by the claim path remain real and verified |
| Qualification | **ACTIVE (mechanism) · QUALIFIED NOT_REACHABLE** | the producer runs and produces results; QUALIFIED requires four PASS criteria and `replication` is unconditionally NOT_RUN (section 1) |
| Certification | **ACTIVE (mechanism) · CERTIFIED NOT_REACHABLE** | `evaluate_evidence_package` downgrades the qualification-backed criteria to NOT_RUN without a verifiable QUALIFIED reference, and the reference verifier requires QUALIFIED |
| Candidate | **NOT_REACHABLE** | `form_candidate` (and `qualify_to_candidate`, which returns `NO_CANDIDATE`) require `qualification_status == "QUALIFIED"` |
| Production Strategy Authority | **NOT_REACHABLE** | it consumes a certified candidate, which cannot exist while Candidate is unreachable |

```text
side note (unchanged, out of this chain): the measurement-only qualification plane is a separate
path and remains BLOCKED on its own threshold authorization; it does not participate in the
claim-plane chain above.
```

---

## Result

```text
VS-02P = COMPLETE

1  QUALIFIED reachability : NOT REACHABLE — caused by `replication = NOT_RUN` as adopted; classified as
                            INTENTIONAL FAIL-CLOSED (DEC-VS02I §B5 / §B6 L2 / F5), not a defect
2  criterion authority    : the canonical consumer no longer contains presence+hash ⇒ PASS; the only
                            surviving instance is the pre-existing non-canonical EVQ producer
                            (POTENTIAL ISSUE) plus the separate measurement-qualification plane (KEEP)
3  verification lifecycle : creation/storage/loading/consumption conform to "verifier owns the
                            verification, consumer only reads"; no producer writes records yet (FACT,
                            F3 wiring step not authorized)
4  runtime chain          : Research ACTIVE · Evidence ACTIVE · Qualification ACTIVE but QUALIFIED
                            NOT_REACHABLE · Certification ACTIVE but CERTIFIED NOT_REACHABLE ·
                            Candidate NOT_REACHABLE · Production Strategy Authority NOT_REACHABLE

no fix was applied, no replication implemented, no qualification semantics changed, no roadmap or
Wave created

Source diff: ZERO (this document is the only file created)
Frozen Zone: ZERO-DIFF
Commit:      NOT DONE
Push:        NOT DONE
```

```text
STOP.
```
