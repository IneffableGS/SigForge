# VS-02O — VS-02M Phase 1A Implementation Readiness Check

> **Type:** read-only readiness check. **No file was modified** except this document; no source,
> test, contract, config, data or Frozen Zone change; no implementation; no commit; no push.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01 · VS-02N baseline: 241 passed / 0 failed.
> **Scope:** prepare M1/M2 by verifying the existing verification structures. **M3 was not executed
> and is not analysed for implementation here.**

---

## A. Verified facts

### A.1 Criterion verifier signatures (Part 1.1)

```text
qualification_result_verifier.py:240
def verify_directional_robustness_artifact(
    artifact: Any, *,
    bars: Any, point_timestamps: Any, signed_returns_bps: Any,
    direction: int, cost_bps: float,
    symbol: str = "", lookback: int = VERIFICATION_LOOKBACK_BARS,
    label_fn: Any | None = None,
    verifier_identity: str = CRITERION_VERIFIER_IDENTITY,
    created_at_utc: str = "",
) -> CriterionVerification

qualification_result_verifier.py:351
def verify_multiplicity_artifact(
    *, family: Any, measurements: Any, alpha: float = 0.05,
    verifier_identity: str = CRITERION_VERIFIER_IDENTITY,
    created_at_utc: str = "",
) -> CriterionVerification

note: the robustness verifier takes the artifact IN MEMORY (a mapping), not a path; the multiplicity
verifier takes the family record in memory as well.
```

### A.2 `CriterionVerification` and the record fields (Part 1.2)

```text
:139  @dataclass(frozen=True) class CriterionVerification:
          ok: bool
          reasons: tuple[str, ...]
          record: dict[str, Any]

robustness record keys (:326-345)
  kind · source_artifact_kind · source_content_fingerprint · recomputed_content_fingerprint ·
  source_measurement_ref · research_run_id · dataset_ref · evidence_id · direction ·
  declared {partitions, criterion_status} · recomputed {partitions, criterion_status} ·
  comparison {outcome, reasons} · verifier · created_at_utc · content_fingerprint

multiplicity record keys (:401-419)
  kind · source_artifact_kind · declared {directions, tests_conducted, enumerated_attempt_count,
  correction_method, p_values, holm_reject} · recomputed {same shape} · comparison {outcome, reasons} ·
  verifier · created_at_utc · content_fingerprint
```

### A.3 How each field is produced (Part 1.3)

| field | how it is produced |
|---|---|
| `kind` | a module constant: `ROBUSTNESS_VERIFICATION_KIND = "directional-robustness-verification-v1"` / `MULTIPLICITY_VERIFICATION_KIND = "multiplicity-family-verification-v1"` (`:130-131`) |
| `source_content_fingerprint` | `declared.get("content_fingerprint")` — copied from the verified artifact (robustness only) |
| `recomputed_content_fingerprint` | `contract_fingerprint(declared minus its own content_fingerprint)`; on a non-canonicalizable artifact it becomes `""` and `ARTIFACT_NOT_CANONICALIZABLE` is appended to reasons |
| `comparison` | `{"outcome": "VERIFIED" if not reasons else "REJECTED", "reasons": [...]}` built at the end of the verifier |
| `verifier` | the `verifier_identity` argument, defaulting to `CRITERION_VERIFIER_IDENTITY` = `"sigforge.application.qualification_result_verifier.criterion"` |
| `created_at_utc` | the argument if supplied, else `datetime.now(timezone.utc).isoformat()` — i.e. **non-deterministic unless the caller pins it** |
| `content_fingerprint` | `contract_fingerprint(record)` computed over the record **without** this key — so all metadata (including `verifier` and `created_at_utc`) is inside the fingerprint |

### A.4 `contract_fingerprint` mechanism (Part 2)

```text
statistical_contract.py:233  contract_fingerprint(content: Mapping[str, Any]) -> str
  1  payload = {k: v for k, v in content.items() if k != "content_fingerprint"}
  2  return canonical_serialization.fingerprint(payload)
       -> canonical_json(payload)
            -> canonicalize_payload(...)   # NFC-normalises every string and dict key;
                                           # requires a dict at the top level;
                                           # REJECTS float and Decimal (use canonical_decimal);
                                           # rejects any non-JSON node type
            -> json.dumps(sorted keys, tight separators, ensure_ascii=False)
       -> sha256_hex(text)
  3  a CanonicalizationError is re-raised as StatisticalContractError
```

| question | answer |
|---|---|
| input | a **mapping** (dict) of content; the `content_fingerprint` key is excluded |
| canonicalization | NFC + sorted keys + tight separators; numbers must already be fixed-point **strings**; floats raise |
| participating fields | **everything except `content_fingerprint`**, recursively (i.e. `verifier`, `created_at_utc`, nested `declared`/`recomputed` all participate) |
| can a verification record reuse it | **yes** — both criterion verifiers already call it for the record, and the R1 artifact uses it for its own `content_fingerprint` |
| metadata drift | because metadata participates, a re-run produces a different record id. Mitigations that keep R3 semantics intact: write records **append-only** (never rewrite), treat the record id as a **per-act** identity, and bind consumers by `source_content_fingerprint` rather than by the record id. **Excluding metadata from the fingerprint would change the already-implemented R3 record semantics and is out of scope.** |

### A.5 Artifact schema (Part 3)

| artifact | declared verdict field | fingerprint field | binding into the verification record |
|---|---|---|---|
| robustness — `directional-pit-regime-robustness-v1` (built and measured this session: `criterion_status = FAIL`, `content_fingerprint` 64 hex) | **`criterion_status`** — the canonical declared verdict (PASS / FAIL / NOT_RUN; produced by the R1 producer at `directional_claim.py:706-736`) | **`content_fingerprint`** over the artifact content minus that key | `source_artifact_kind` + **`source_content_fingerprint`** + `source_measurement_ref` + `research_run_id` + `dataset_ref` + `evidence_id` + `direction` |
| multiplicity — `directional_claim/multiplicity.json` (family record) | **none** — the record carries `multiplicity_status` (a label) but **no `criterion_status`**; the semantic verdict lives in the `MultiplicityGovernance` object | **none** — the family record is written as plain JSON with no content fingerprint | **`source_artifact_kind` and the declared/recomputed family values only — there is NO source-content-fingerprint binding for multiplicity** |

```text
=> two structural asymmetries to carry into M2:
   (i)  the multiplicity record cannot be tied to a specific family artifact by fingerprint;
   (ii) the multiplicity family artifact has no declared verdict field of its own.
```

### A.6 M1 registry landing point (Part 4)

```text
qualification_result_verifier.py already owns, in one module:
  both criterion verifiers (verify_directional_robustness_artifact :240 · verify_multiplicity_artifact :351)
  both record-kind constants (:130-131)
  CriterionVerification (:139)
=> adding a module-level criterion -> verifier mapping plus one lookup function introduces NO new
   module, NO new namespace, NO new identity and NO new contract.
```

---

## B. Implementation risks

| # | risk | why it matters | handling |
|---|---|---|---|
| R1 | **multiplicity record has no source-artifact binding** | a consumer cannot prove the record refers to the family artifact it is about; it can only compare the declared/recomputed values | **NEEDS AN EXPLICIT CHOICE in M2** (see section D): (a) bind by value comparison of declared vs recomputed (no change to the verifier's output), or (b) extend the multiplicity verifier to record the family artifact's content fingerprint (additive field ⇒ changes the record's fingerprint). Option (b) modifies an existing verifier's output, so it must be a conscious decision, not a silent edit |
| R2 | floats are forbidden in canonical payloads | any numeric field added to a record must be a fixed-point string | reuse the existing `_stat_text` convention (both verifiers already do); never add a raw float |
| R3 | the canonical declared-verdict key is `criterion_status` | fixtures using `verdict` satisfy nothing (VS-02N D.A) | M3 reads `criterion_status`; test fixtures must be updated to the canonical key |
| R4 | `created_at_utc` is non-deterministic by default | a re-verification yields a new record fingerprint | writers that need reproducibility pass `created_at_utc` explicitly (both verifiers accept it); consumers bind by source fingerprint, not by record id |
| R5 | the robustness verifier accepts `label_fn` | a synthetic labeler could make recomputation agree with a non-canonical artifact | the consumer must call it **without** `label_fn` (canonical PIT primitive only); M3's rule should state this |
| R6 | `build_qualification_result` behaviour change | 21 call sites gain the new rule automatically (their criteria may move PASS ⇒ NOT_RUN) | intended and fail-closed; Stage 4 must update the D.A expectations (VS-02N) and keep every other suite green |

---

## C. M1 implementation boundary

```text
file: application/qualification_result_verifier.py (only)
additions (no changes to the two existing verifier functions or their records):
  * a descriptor type for a criterion verifier (in-code only: verify function + record kind)
  * CRITERION_VERIFIER_OWNERS: mapping with exactly two entries — "robustness" and "multiplicity"
  * criterion_verifier_for(name: str) -> descriptor | None
  * "oos" and "replication" deliberately absent (oos is covered by the ownership clause; replication
    is not wireable while R2 is BLOCKED)

explicitly NOT produced: a new module · a new namespace · a new identity · a new contract ·
any change to CRITERION_STATUSES, CriterionArtifactRef or the QualificationResult payload
```

---

## D. M2 fingerprint handling decision

```text
DECISION (recommended, within the authorised M2 scope)
  1  the verification record keeps `contract_fingerprint(record without content_fingerprint)` exactly
     as both verifiers already compute it — metadata (verifier, created_at_utc, declared/recomputed)
     stays INSIDE the fingerprint
  2  the writer validates the fingerprint before persisting and refuses to overwrite an existing
     record (append-only in practice, matching the QualificationResult.save convention)
  3  the reader recomputes the fingerprint and fails closed on any mismatch, missing file, malformed
     payload or non-canonicalizable content
  4  consumers bind a record to an artifact by SOURCE fingerprint + kind (robustness) and by the
     declared/recomputed comparison (multiplicity), never by the record id alone
  5  no field-exclusion list is introduced, and no volatile field is stripped, because that would
     change the already-implemented R3 record semantics

OPEN SUB-DECISION (must be chosen explicitly during M2, not silently)
  how the multiplicity record is bound to its family artifact:
     (a) value binding  — compare declared vs recomputed family values only (no verifier change);
     (b) fingerprint binding — add the family artifact's content fingerprint to the multiplicity
         record (additive field; changes that record's fingerprint)
  both stay inside the authorised file set; (b) is a change to an existing verifier's OUTPUT, so it
  needs an explicit choice by the Human/architecture owner before implementation.
```

---

## E. Files allowed to modify (per DEC-VS02L and VS-02M)

```text
M1 + M2 (this phase's subject)
  src/sigforge/application/qualification_result_verifier.py        (registry + record writer/reader)

M3 (later stage, not executed here)
  src/sigforge/application/qualification_result_producer.py        (consumer rule)

TESTS (later stage)
  tests/test_vs02m_criterion_wiring_policy.py (new) and the expectation updates identified in VS-02N

this phase (VS-02O): NO source or test file was modified — read-only analysis only.
```

---

## F. STOP check

```text
contract change required .................. NO
identity / fingerprint change required .... NO (records reuse the existing fingerprint helper; the
                                                one open sub-decision in section D is an additive
                                                record field or a value-comparison rule, not a
                                                contract or identity change)
replay change required .................... NO
threshold change required ................. NO
Frozen Zone touched ....................... NO (ZERO-DIFF)
M3 executed ............................... NO (explicitly out of scope for this phase)

=> NO STOP condition triggered.
```

```text
Source diff: ZERO (this document is the only file created)
```

```text
STOP — ready for the M1 implementation step, subject to the section-D sub-decision.
```
