# VS-02J — Implementation Impact Audit

> **Type:** read-only impact audit. No source, test, contract, config, data or Frozen Zone change;
> no implementation; no wiring; no commit; no push.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Question answered:** where is the MINIMAL implementation boundary for realizing the VS-02I
> criterion wiring policy (`DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01`, Option B + explicit
> `oos` ownership clause) under the frozen boundary `PASS = CRITERION_SATISFIED` (ADR-0517, Accepted)?
> **Inputs:** ADR-0517 · `DEC-VS02H-…` · `DEC-VS02I-…` · VS-02D/E/F/G/H/I documents.

---

## 1. Qualification Consumer

### 1.1 Where each piece lives

| element | location |
|---|---|
| `QualificationResult` contract | `src/sigforge/contracts/qualification_result.py` (statuses `CRITERION_STATUSES = (PASS, FAIL, NOT_RUN)` at `:33`; `CriterionArtifactRef(ref, sha256)` at `:49`; fingerprint payload at `:115`) |
| producer | `src/sigforge/application/qualification_result_producer.py :: build_qualification_result` (`:39`) |
| criterion consumption path | the producer's criterion loop (`:58-73`) plus the multiplicity governance branch (`:75-86`) |
| artifact loading | `Path(ref).read_bytes()` inside that loop — bytes only, hashed; content is never parsed |
| criterion status generation | the same loop: missing/unreadable -> `NOT_RUN`; hash mismatch -> `FAIL`; otherwise `PASS`; then the unit-level mapping (`:88-99`) |
| store / consumers | `QualificationResultStore`; `candidate_formation.form_candidate`; `research_certification.evaluate_evidence_package` |

### 1.2 How PASS is produced today

```text
criterion_artifacts[name] = (path, declared_sha256)
  -> sha256(Path(path).read_bytes())
  -> equal?   PASS  (+ CriterionArtifactRef recorded)
     unequal? FAIL
     unreadable / absent? NOT_RUN
```

### 1.3 What the consumer reads today

| input | read? | evidence |
|---|---|---|
| artifact bytes (for hashing) | **YES** | `_sha256_file(Path(ref))` in the loop |
| artifact content (parsed) | **NO** | no JSON/parse call anywhere in the producer |
| declared verdict (e.g. `criterion_status`) | **NO** | no such key is referenced |
| verification record | **NO** | the verification kinds/functions are referenced only inside `qualification_result_verifier.py`; no producer or store reads one |
| `MultiplicityGovernance` status | **YES — the single semantic input** | `:75-86` (VERIFIED/NOT_REQUIRED -> PASS · BLOCKED -> FAIL · else NOT_RUN) |

### 1.4 Current semantic flow diagram

```text
criterion producer (artifact plane)
      | writes statistics and, for robustness only, a declared verdict
      v
criterion artifact on disk  ──────────────────────────────────────────┐
      | (path, sha256)                                                 │ content never read
      v                                                                │
build_qualification_result                                              │
      ├─ sha256(path) == declared ? PASS : FAIL / NOT_RUN  <────────────┘
      └─ multiplicity only: MultiplicityGovernance.status -> PASS/FAIL/NOT_RUN
      |
      v
QualificationResult  (criterion_results, qualification_status)
      |
      +--> form_candidate            (requires QUALIFIED)
      +--> evaluate_evidence_package (verifies the result reference; own thresholds)

R3 criterion verifiers (verify_directional_robustness_artifact / verify_multiplicity_artifact)
      | recompute independently, return an in-memory CriterionVerification
      v
   (nothing consumes them — no persisted record, no consumer)
```

---

## 2. Criterion Wiring Reality

| | **`oos`** | **`robustness`** | **`multiplicity`** | **`replication`** |
|---|---|---|---|---|
| current semantic owner | **claim plane** (ClaimVerdict) | **artifact plane** (VS-02D producer) | **split**: family record descriptive; `MultiplicityGovernance` carries the semantic status | **undecided** (no canonical artifact) |
| current producer | `h03_event_claim` / `directional_claim` measurement builder | `build_directional_robustness_artifact` (`directional_claim.py`) | `directional_family_multiplicity` + `evaluate_multiplicity` | none canonical |
| artifact location | `directional_claim/<dir>/measurement.json` | `directional_claim/<dir>/robustness.json` (when produced; not produced in the current run root) | `directional_claim/multiplicity.json` | legacy `criterion/replication.json` only (run-defined) |
| verdict source | **none in the artifact** (aggregate statistics only: edge / CI / n / std) | **artifact field** `criterion_status` + per-partition verdicts | **the governance object's status** (the artifact's `multiplicity_status` label is not read) | **none** (legacy `stats.all_positive` is non-canonical) |
| verifier existence | none | **yes** — `verify_directional_robustness_artifact` | **yes** — `verify_multiplicity_artifact` | none |
| consumer path | wired in the directional path (hash-only) | not wired; the legacy call sites wire their own run-defined artifact | wired **through the object**; the artifact is hash-only | legacy call sites only |
| gap against VS-02I | **G2** not satisfied by the artifact (no declared verdict) — covered by the explicit `oos` ownership clause B2 (claim verdict is the owner; measurement is evidence; no PASS from measurement alone). **G3 not applicable** (no verifier). **G1 satisfied** by the clause. | **G1/G2 satisfied**; **G3 satisfied** by the existing verifier but not wired into the consumption path; the declared verdict is FAIL on the current H03 artifact, so conformance yields **FAIL**, not PASS | **G1/G2 partially** (the semantic status lives in an object, not the artifact); **G3 not satisfied at the boundary** — D3 reconciliation outstanding (VS-02I B4/M2) | **not wireable** while R2 is BLOCKED (VS-02I B5) |

```text
net effect of the policy on the directional path, if implemented unchanged:
  oos          stays wireable under the explicit ownership clause
  robustness   becomes wireable only with verdict + consumption-path verification; on H03 it then
               reads FAIL (its honest declared verdict)
  multiplicity needs the D3 reconciliation before it may assert PASS from the object channel
  replication  remains NOT_RUN
```

---

## 3. Verifier Infrastructure Audit

| question | finding | evidence |
|---|---|---|
| existing verifier **registry** | **NONE** | no `verifier_registry` / registry symbol exists; verifiers are standalone functions |
| verification **record schema** | **NONE canonical** | the R3 functions return an in-memory `CriterionVerification(ok, reasons, record)`; `record` is a plain dict with `kind`, declared/recomputed tables, `comparison.outcome`, `verifier`, `created_at_utc`, `content_fingerprint`. Nothing persists it and no contract names it |
| is the verification record persisted anywhere | **NO** | `qualification_result_verifier.py` performs no file write; the verification-kind strings appear only inside that module |
| provenance structure to reuse | **YES** | the project's artifact convention `{content…, content_fingerprint: sha256(canonical content), producer, created_at_utc}` via `statistical_contract.contract_fingerprint` (used by the R1 artifact and the H03 contract/inference artifacts) |
| existing robustness verifier | **YES** | `verify_directional_robustness_artifact` (VS-02D) — independent recomputation of PIT labels, partitions, statistics, verdict, plus fingerprint check |
| existing multiplicity verifier | **YES** | `verify_multiplicity_artifact` (VS-02D) — recomputes p-values (`one_sided_p_value`) and rejections (`holm_step_down`) and compares the family record |
| result-level verifiers (reusable pattern) | **YES** | `verify_qualification_result` / `verify_qualification_result_reference`, `verify_measurement_qualification_result`, `verify_certification_provenance`, `verify_candidate_provenance_binding`, `verify_production_execution_authorization` |

```text
answer: infrastructure EXISTS for the verification ACT (two criterion verifiers + several result-level
verifiers + a reusable provenance/fingerprint convention), but NOT yet for (a) deciding which verifier
owns a criterion (no registry) and (b) persisting a verification record as a first-class artifact
(no schema, no writer, no reader). Both are inside the VS-02I §D "allowed future" list.
```

---

## 4. Legacy Impact Audit

| call site | current behaviour (verified) | directional path? | historical compatibility? |
|---|---|---|---|
| `application/claim_plane_adapter.py:242-257` | enumerates `criterion/{oos,robustness,replication,multiplicity}.json` for the run and hashes all four into `criterion_artifacts`; no governance object | **NO** — it is the IC-claim path (the directional path is `directional_claim.py:278-290`) | the legacy run-defined artifacts stay readable; under VS-02I B6/L2 they are historical evidence only, so these criteria would read **NOT_RUN** unless an explicit, named allowance is granted |
| `application/research_foundation_run.py:196-210` | builds `entries` from `artifacts.items()` (the four run-defined artifacts); claim status `INSUFFICIENT` | **NO** | same as above; the run's qualification status is already `INSUFFICIENT` from the claim side, so the criteria wording is the only material change |

```text
impact scope: both call sites are outside the directional path and do not feed it. Neither is part of
the H03 directional qualification. Their conformance is a policy question (F5 in VS-02I §E), not a
prerequisite for implementing the directional-path rule — but leaving them untouched means they would
be non-conforming once the consumer rule lands, which is why the policy requires an explicit
allowance decision rather than a silent default.
no historical artifact, fingerprint or result identity is affected by any option.
```

---

## 5. Contract Safety Audit

| question | answer | basis |
|---|---|---|
| QualificationResult schema change needed? | **NO** | the consumer already receives artifact paths and may read them; no field is added, no payload key changes |
| CriterionArtifactRef change needed? | **NO** | it keeps `ref` + `sha256`; the rule changes interpretation, not the reference |
| CRITERION_STATUSES change needed? | **NO** | the frozen mapping fits the existing three tokens |
| fingerprint change needed? | **NO** | `canonical_payload()` is untouched, so every newly produced result id keeps its current derivation |
| identity change needed? | **NO** | DatasetIdentity / ResearchRun / EvidenceIdentityV1 untouched |
| replay change needed? | **NO** | ReplayManifest authority and replay semantics untouched |

```text
=> no STOP condition triggered by this audit.

the one condition that WOULD trigger STOP-9: if the chosen implementation demanded that the declared
verdict or the verification reference be PERSISTED inside QualificationResult (adding a field and
changing the fingerprint payload). That is a new decision, and the policy's D5 (consumer-layer-first)
does not require it.
```

---

## Result

```text
VS-02J = COMPLETE

minimal implementation boundary (for a FUTURE, separately authorized slice)
  M1  a criterion -> verifier lookup (verifier registry). Reason: G3 needs "does a verifier exist for
      this criterion" and there is no such mapping today.
  M2  a persisted verification record written in the existing provenance shape
      (content_fingerprint via contract_fingerprint; outcome inside the record). Reason: the R3
      verifiers currently return an in-memory record that nothing stores or reads.
  M3  the consumer-layer eligibility rule inside the existing criterion loop of
      `build_qualification_result`: apply G1-G4 (owner, declared verdict, verification where a
      verifier exists, coverage), with the explicit `oos` ownership clause (B2) and fail-closed
      behaviour. Reason: this is the only place where a criterion status is produced.
  M4  no other file needs to change for the directional path: the artifacts already exist for
      `robustness` (verdict + verifier) and `multiplicity` (verifier + governance object); `oos`
      enters under the ownership clause; `replication` stays NOT_RUN.

explicitly outside the minimal boundary
  * any contract / schema / identity / replay / threshold change - none is required
  * any producer rework (the R1 producer and the claim measurement already produce what the rule
    needs)
  * the legacy call-site conformance (a policy item, F5) and the multiplicity D3 reconciliation (F4),
    which must be decided before those criteria may assert PASS through their current channels

Source diff:    ZERO (this document is the only file created)
Frozen Zone:    ZERO-DIFF
Implementation: NONE
Wiring:         NONE
Commit:         NOT DONE
Push:           NOT DONE
Next authorized action: HUMAN DECISION — grant (or withhold) an implementation authorization for the
                        M1-M3 boundary, and decide F4 (multiplicity reconciliation) / F5 (legacy
                        allowance) from the VS-02I open items
```

```text
STOP.
```
