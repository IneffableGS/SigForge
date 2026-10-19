# VS-02U Phase 0 — Replication Capability Implementation Preflight Audit

> **Type:** read-only implementation preflight audit. **No file was modified** except this document;
> no source, test, contract, schema, fingerprint, identity, replay, threshold, config or data change;
> no dataset; no replication artifact; no requirement; no commit; no push.
> **Baseline:** `master` @ `f0c116e`, 2026-10-01. Frozen Zone ZERO-DIFF · `git diff --check` clean.
> **Authorization under audit:** `DEC-VS02T2-REPLICATION-IMPLEMENTATION-AUTHORIZATION-2026-10-01`
> (A1 artifact · A2 producer · A3 verifier · A4 verification record · A5 qualification consumer
> wiring).
> **Governing semantics read:** `DEC-VS02D-QUAL-CRITERIA-2026-10-01` §R2 ·
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` (Option B + `oos` clause) ·
> `DEC-VS02S` / `DEC-VS02T1` / `DEC-VS02T2` · `VS-02Q` · `VS-02R` · VS-02M M1-M3 implementation.
> **Purpose:** map the real code so the VS-02U implementation slice can be the smallest correct
> diff. This document proposes no contract change and authorizes nothing.

---

## 0. Baseline and invariant check

```text
HEAD                      f0c116e · branch master · git diff --check clean
Frozen Zone (verified)    src/sigforge/layer5_execution · src/sigforge/core/config/binance_env.py ·
                          src/sigforge/core/secrets · src/sigforge/application/live_preflight.py ·
                          config/small_live · config/soak_demo      -> tracked diff EMPTY
data/                     unchanged · no dataset, no artifact, no requirement created
staged                    empty
```

```text
current replication state (unchanged by this audit)
  consumer        `replication` -> NOT_RUN, hard-coded
                  src/sigforge/application/qualification_result_producer.py:134-137
  registry        `criterion_verifier_for("replication") is None`
                  src/sigforge/application/qualification_result_verifier.py:455-473
  artifact        no canonical replication artifact anywhere
  record          no verification record; no production caller of the writer
  QUALIFIED       NOT REACHABLE (VS-02P)
```

```text
invariant this slice must preserve (VS-02T2 §2/U4, VS-02U preamble)
  Implementation capability  !=  Criterion PASS.
  a PASS may only be produced by:  canonical dataset + canonical replication artifact
                                   + positive verification record
  with any of the three absent, the criterion reads NOT_RUN (fail-closed), never PASS.
```

---

## A. Criterion Artifact Pattern Mapping

### A.1 Canonical R1 robustness artifact — the template for A1

| item | value |
|---|---|
| module | `src/sigforge/application/directional_claim.py` |
| constants | `ROBUSTNESS_ARTIFACT_KIND = "directional-pit-regime-robustness-v1"` (:510) · `ROBUSTNESS_CRITERION_REF = "r1-pit-regime-robustness-v1"` · `ROBUSTNESS_MIN_PARTITION_SAMPLES = 10` · `ROBUSTNESS_LOOKBACK_BARS = 60` · `ROBUSTNESS_PRODUCER_IDENTITY = "sigforge.application.directional_claim.robustness"` · `ROBUSTNESS_COST_SOURCE_CLASS = "CONSERVATIVE_MODEL"` |
| builder (A1 pattern) | `build_directional_robustness_artifact(...)` (:591) |
| supporting | `pit_regime_labels(...)` (:549) · `_partition_verdict(...)` (:578) · `_signal_bar_index(...)` (:530) · `DirectionalRobustnessError` (:518) |
| input | `bars` · `point_timestamps` · `signed_returns_bps` · `direction` · `research_run_id` · `dataset_ref` · `evidence_id` · `measurement_ref` · `symbol` · `cost_bps` · `lookback` · `min_partition_samples` · `label_fn` (optional) · `producer_identity` · `created_at_utc` |
| output | a plain `dict` (the artifact document); no class, no identity object |
| declared verdict | `criterion_status` ∈ {`PASS`, `FAIL`, `NOT_RUN`} + `criterion_reason` |
| identity binding | `artifact["content_fingerprint"] = contract_fingerprint(content)` where `content` excludes `content_fingerprint`; recomputable and tamper-evident; mints no identity |
| failure mode | raises `DirectionalRobustnessError` (fail-closed, no partial artifact) |
| persistence | none in the builder itself — the caller writes it. Legacy convention `<run_root>/criterion/<criterion>.json`; the canonical H03 run has no `criterion/` directory at all |

```text
artifact schema (content fields, in order)
  kind · criterion_ref · research_run_id · dataset_ref · evidence_id · measurement_ref ·
  direction · direction_tag · symbol · cost_bps (canonical decimal string) · cost_source_class ·
  lookback_bars · label_version · min_partition_samples · observation_count · partition_count ·
  partitions[] { regime · sample_count · status · reason · edge_bps · mean_return_bps ·
                 confidence_interval{low,high} · observation_timestamps[] } ·
  criterion_status · criterion_reason · producer · created_at_utc
  + content_fingerprint
```

```text
two properties worth reusing verbatim for A1/A2
  * the declared verdict is DERIVED from the partition table at build time and stated in the
    artifact (never implied by the caller);
  * every statistic is written as canonical fixed-point TEXT (`canonical_decimal`, 6 dp) — the
    canonical serializer rejects floats, so an artifact carrying raw floats is not
    fingerprintable and cannot be verified.
```

### A.2 Legacy run-defined criterion artifacts — the anti-pattern

| item | value |
|---|---|
| module | `src/sigforge/application/research_foundation_run.py` |
| helper | `_artifact_doc(...)` (:107) → `kind = "vs02b-criterion-artifact-v1"`, fields `criterion · method · method_note · protocol · hypothesis_id · research_run_id · dataset_ref · dataset_identity_fingerprint · produced_at_utc · stats` |
| producer | `build_criterion_artifacts(...)` (:129) writes `<run_root>/criterion/{oos,robustness,replication,multiplicity}.json` |
| replication artifact | method `cycle-agreement-v1` · `stats = {cycle_edges_bps, all_positive, cycles: 3}` (chronological thirds) |
| **no declared verdict** | `_artifact_doc` writes **no `criterion_status`** → these artifacts fail G2 by construction and can never satisfy the consumer |
| status | **NOT canonical** — VS-02Q Stage 1; the A2 contract itself records `cycle-agreement-v1` as "NOT independent replication"; VS-02I B6/L2 keeps it historical-evidence-only and VS-02T2 forbids promoting it |
| on disk | `data/foundation_runs/vs02b-h03/criterion/replication.json` (all_positive = false) · `data/foundation_runs/e2e-real-1/criterion/replication.json` |

### A.3 Other criterion-artifact producers / wiring

| producer | location | role | canonical? |
|---|---|---|---|
| claim-plane adapter | `src/sigforge/application/claim_plane_adapter.py:240-257` | wires all four legacy files by path+sha into `build_qualification_result` | legacy (no `criterion_status` → all read NOT_RUN) |
| non-canonical EVQ | `src/sigforge/application/event_qualification_verdict.py:126` | `replication ← short directional gate` | NOT canonical, not adopted (A1 decision) |
| multiplicity family record | `src/sigforge/application/directional_claim.py:311` `directional_family_multiplicity(...)` | descriptive family record; the consumed semantic status is the `MultiplicityGovernance` object, not an artifact file | canonical (different channel — B4/M1) |

```text
A. conclusion
  A1/A2 should mirror A.1 (declared `criterion_status`, canonical text statistics, content
  fingerprint, fail-closed builder) and must NOT mirror A.2 (no declared verdict, run-defined
  method, chronological-thirds "replication").
```

---

## B. Verifier Architecture Mapping

### B.1 Current registration mechanism

| item | location | value |
|---|---|---|
| descriptor | `qualification_result_verifier.py:447` | `@dataclass(frozen=True) CriterionVerifierDescriptor(criterion, verify, record_kind)` — in-code only, never serialized, no fingerprint |
| registry | `:455` | `CRITERION_VERIFIER_OWNERS: Mapping[str, CriterionVerifierDescriptor] = MappingProxyType({...})` — exactly 2 entries: `robustness`, `multiplicity` |
| lookup | `:471` | `criterion_verifier_for(criterion) -> CriterionVerifierDescriptor \| None` |
| kind constants | `:132-137` | `ROBUSTNESS_VERIFICATION_KIND = "directional-robustness-verification-v1"` · `MULTIPLICITY_VERIFICATION_KIND = "multiplicity-family-verification-v1"` · `CRITERION_VERIFIER_IDENTITY = "sigforge.application.qualification_result_verifier.criterion"` · `VERIFICATION_LOOKBACK_BARS = 60` |
| verifier return | `:141` | `@dataclass(frozen=True) CriterionVerification(ok, reasons, record)` |
| verifiers | `:242` `verify_directional_robustness_artifact(...)` · `:353` `verify_multiplicity_artifact(...)` | independent recomputation; never call the producer; share only pure primitives (`_edge_stats`, `label_regime_from_bars`, `one_sided_p_value`, `holm_step_down`) |
| error type | `:488` | `CriterionVerificationError(RuntimeError)` |
| writer | `:496` | `write_criterion_verification(record, path)` — recomputes the fingerprint, refuses an existing target (`VERIFICATION_RECORD_EXISTS`), never mutates the record |
| reader | `:523` | `load_criterion_verification(path)` — fail-closed on missing / malformed / non-canonicalizable / fingerprint mismatch |

```text
record schema produced by a verifier (robustness example — the shape A4 reuses unchanged)
  kind · source_artifact_kind · source_content_fingerprint · recomputed_content_fingerprint ·
  source_measurement_ref · research_run_id · dataset_ref · evidence_id · direction ·
  declared{...} · recomputed{...} · comparison{ outcome: VERIFIED|REJECTED, reasons: [...] } ·
  verifier · created_at_utc · content_fingerprint

fingerprint helper (shared, unchanged):  statistical_contract.contract_fingerprint(content)
  -> SHA-256 over the canonical serialization of every field except `content_fingerprint`
  -> floats are rejected by the canonical serializer (CanonicalizationError)
```

### B.2 Minimum-intrusion point for A3

```text
additions, all inside the SAME module (`qualification_result_verifier.py`):
  1  one constant        REPLICATION_VERIFICATION_KIND = "directional-replication-verification-v1"
  2  one function        verify_replication_artifact(...) -> CriterionVerification
  3  one registry entry  "replication": CriterionVerifierDescriptor(
                             criterion="replication",
                             verify=verify_replication_artifact,
                             record_kind=REPLICATION_VERIFICATION_KIND)

NOT required / NOT allowed:
  * no new module          (the M1 constraint: the registry lives here)
  * no new namespace, identity, status token or serialized structure
  * no change to the writer, the reader, the error type or the two existing verifiers
  * no new fingerprint type (reuse `contract_fingerprint`)

this is a ~3-line registry delta plus one verifier function — the same shape as M1.
```

```text
the verifier must independently recompute from the replication run's own inputs
  (bars · point_timestamps · signed_returns_bps · direction · cost_bps · the primary reference
  edge), exactly as `verify_directional_robustness_artifact` recomputes R1. It must NOT call the
  replication producer, and it must NOT derive its verdict from the artifact's own claim.

canonical callers pass no `label_fn` (the VS-02M M3 consumer already calls the robustness verifier
without it); an optional declared-label parameter exists on the R1 verifier only for synthetic
callers and is not a canonical lever.
```

---

## C. Qualification Consumer Mapping

| item | location | value |
|---|---|---|
| producer | `src/sigforge/application/qualification_result_producer.py` | `build_qualification_result(...)` (:55) |
| signature | `:55-69` | already accepts `criterion_artifacts: dict[str, tuple[str, str]] \| None` and `criterion_verifications: dict[str, str] \| None` — **no signature change needed for A5** |
| per-criterion loop | `:131` | `for name in QUALIFICATION_CRITERIA:` |
| helpers (criterion-agnostic, reusable as-is) | `:88` `_integrity(name)` · `:102` `_declared_verdict(ref)` → `(criterion_status, content_fingerprint)` · `:114` `_verification_positive(ref, kind, source_fingerprint=...)` | |
| **`replication` NOT_RUN site** | **`:134-137`** | `if name == "replication": criterion_results[name] = "NOT_RUN"; continue` — comment: "Not wireable while R2 is BLOCKED: no canonical artifact, no verifier and no allowance." |
| `oos` branch (ownership clause) | `:139-147` | claim-verdict owned |
| `robustness` branch (the template for A5) | `:149-167` | integrity PASS → declared verdict → `_verification_positive(..., source_fingerprint=artifact content_fingerprint)` → PASS/FAIL/NOT_RUN |
| `multiplicity` branch | `:171` | governance status + positive record |
| overall mapping | `:192-197` | `all_pass` → `QUALIFIED` only when claim CLAIMED **and** all four PASS **and** unit locked |

### C.1 A5 minimal modification range

```text
replace lines 134-137 (a 4-line hard-coded NOT_RUN) with a branch that mirrors the robustness
branch at :149-169:

  status, ref, declared_sha = _integrity("replication")        # already computed at :132
  if status != "PASS":                    criterion = status          (NOT_RUN / FAIL)
  declared, fingerprint = _declared_verdict(ref)
  declared is None                        -> NOT_RUN   (legacy artifact: no criterion_status)
  declared == "FAIL"                      -> FAIL
  declared == "PASS" and
    _verification_positive(verifications.get("replication"),
                           REPLICATION_VERIFICATION_KIND,
                           source_fingerprint=fingerprint)
                                          -> PASS  + CriterionArtifactRef(ref, declared_sha)
  otherwise                               -> NOT_RUN

net change: ~12 lines in one function, reusing three existing helpers and the existing
`criterion_verifications` kwarg. No new parameter, no new field, no new token.
```

```text
why this cannot manufacture a PASS
  * a missing artifact            -> `_integrity` returns NOT_RUN before anything else
  * a legacy artifact             -> carries no `criterion_status` -> NOT_RUN
  * a declared PASS without a record, or with a record bound to another artifact
                                  -> `_verification_positive` false -> NOT_RUN
  * a tampered artifact           -> `_integrity` FAIL (sha mismatch) -> FAIL
  * `all_pass` at :192 and the QUALIFIED precondition are untouched -> boundary unchanged
```

```text
NOT proposed by A5 (would be a contract change and is out of scope)
  * adding a field to QualificationResult or CriterionArtifactRef
  * touching CRITERION_STATUSES / QUALIFICATION_CRITERIA / QUALIFICATION_STATUSES
  * persisting the verification record inside the QualificationResult payload
  if any of these becomes necessary, implementation MUST STOP (VS-02T2 §2/U4 STOP condition;
  DEC-VS02D R3-2; DEC-VS02I C).
```

---

## D. Existing Test Coverage Mapping

### D.1 Coverage that exists today

| suite | covers | relevance to A1-A5 |
|---|---|---|
| `tests/test_vs02m_criterion_wiring_policy.py` | registry (:88-107), record persistence/roundtrip/tamper/overwrite (:110-165), per-criterion consumer rules (:253-375) | **primary** — the direct template for the new tests |
| `tests/test_vs02d_r1_r3.py` | R1 artifact builder, R3 verifier, R2-blocked guard (:471-475) | template + one assertion that blocks the new name |
| `tests/test_qualification_result.py` | QualificationResult contract behavior, fingerprint determinism, missing-criterion behavior | regression surface |
| `tests/test_qualification_runtime_chain.py` | end-to-end honest stop at NOT_QUALIFIED (:187-215) | regression surface |
| `tests/test_certification_runtime_chain.py` · `tests/test_a2_closure.py` · `tests/test_me_certification_path.py` | qualification → certification integration | regression surface |
| `tests/governance` | governance docs consistency | regression surface |

```text
no test exists for a replication artifact, producer, verifier or record -> nothing to migrate
there; the new capability is covered entirely by new tests plus the regression suites.
```

### D.2 Assertions that encode the OLD replication ban (the expected delta)

```text
HARD BLOCKER — must be updated by VS-02U:
  tests/test_vs02d_r1_r3.py::test_t29_r2_remains_blocked (:469-475)
     source = Path(dc.__file__).read_text(...)
     assert "replication_to_qualification" not in source
     assert not hasattr(dc, "build_directional_replication_artifact")

  this test asserts that the *source text* of `directional_claim.py` does not contain the string
  "replication_to_qualification" and that the module has no attribute
  `build_directional_replication_artifact`. A2 therefore cannot add a builder with that natural
  name (the direct mirror of `build_directional_robustness_artifact`) without updating this test.
  test_t29's stated intent — "R2 remains blocked" — is exactly what VS-02T2 lifts, so the honest
  update is to restate the invariant: the wiring exists but stays fail-closed without a canonical
  artifact, and `"replication" in qrp.QUALIFICATION_CRITERIA` still holds.

  tests/test_vs02m_criterion_wiring_policy.py::test_registry_has_no_owner_for_oos_or_replication (:98-101)
     assert qrv.criterion_verifier_for("replication") is None
  tests/test_vs02m_criterion_wiring_policy.py::test_registry_is_immutable_and_has_exactly_two_entries (:104-107)
     assert sorted(qrv.CRITERION_VERIFIER_OWNERS) == ["multiplicity", "robustness"]
  tests/test_vs02m_criterion_wiring_policy.py::test_replication_is_never_wired (:361-365)
     with an artifact present -> NOT_RUN, NOT_QUALIFIED

  these three encode the pre-authorization state and must be restated, not deleted: keep the
  "no artifact / no record -> NOT_RUN" halves (they remain true) and drop only the
  "the capability must not exist" halves.
```

```text
assertions that STAY GREEN untouched (verified by reading them)
  * test_qualification_result.py:125-128  `replication` NOT_RUN — fixtures carry no artifact
  * test_qualification_result.py:190      parametrized "missing criterion" — NOT_RUN still correct
  * test_qualification_runtime_chain.py:195,208  replication NOT_RUN — fixture has no artifact
  * test_vs02d_r1_r3.py:475               `"replication" in qrp.QUALIFICATION_CRITERIA` — unchanged
  * inside test_t29 itself, only the two capability-absence assertions (:471, :472) change; the
    criterion-set assertion (:475) stays green
```

### D.3 Test strategy for VS-02U

```text
new focused suite (mirrors test_vs02m_criterion_wiring_policy.py) — ~12-16 tests
  A1/A2  artifact built for a replication fixture carries kind / criterion_status /
         content_fingerprint; fingerprint is recomputable; a tampered artifact changes it
  A1/A2  same-sign acceptance: both edges > 0 -> declared PASS; either edge <= 0 -> declared FAIL
  A1/A2  under-populated (n < 10) -> declared NOT_RUN, never FAIL and never vacuous PASS
  A2     builder fails closed on missing/invalid input (no partial artifact)
  A3     verifier recomputes independently: honest artifact -> ok=True, outcome VERIFIED
  A3     tampered declared value -> ok=False, outcome REJECTED, reason names the field
  A3     a record bound to a different artifact must not satisfy the criterion
  A4     writer/reader roundtrip for the replication kind (reuses the existing helpers)
  A5     artifact + positive record -> replication PASS; artifact alone -> NOT_RUN;
         declared FAIL -> FAIL; legacy `cycle-agreement-v1` payload -> NOT_RUN;
         tampered artifact -> FAIL/NOT_RUN; missing everything -> NOT_RUN
  A5     registry now owns `replication`; `oos` still has no verifier owner
  guard  QUALIFIED still requires all four PASS (unchanged)

regression (the VS-02N baseline suites)
  tests/test_vs02m_criterion_wiring_policy.py · tests/test_qualification_result.py ·
  tests/test_qualification_runtime_chain.py · tests/test_vs02d_r1_r3.py ·
  tests/test_rg05_attempt_governance.py · tests/governance ·
  tests/test_certification_runtime_chain.py · tests/test_a2_closure.py ·
  tests/test_me_certification_path.py
  baseline to beat: 256 passed / 0 failed (VS-02M implementation close-out)

no canonical dataset is needed to test any of the above: fixtures construct bars and returns
in-process, exactly as test_vs02m_criterion_wiring_policy.py already does. This keeps U7
(verifiability before 2026-11-12T16:00:00Z) satisfiable without creating a canonical artifact.
```

---

## E. Implementation Boundary Proposal (A1-A5, minimum diff)

```text
NEW FILES
  tests/test_vs02u_replication_capability.py        focused suite (D.3)

  (alternative: the new tests could be appended to
   tests/test_vs02m_criterion_wiring_policy.py — but a separate file keeps the slice's evidence
   separable and avoids growing a file that is itself an authorization artifact's test record.
   Recommendation only; either is inside the authorization.)
```

```text
MODIFIED FILES  (4)
  1  src/sigforge/application/directional_claim.py
       A1/A2: replication artifact constants + `build_directional_replication_artifact(...)`
              + a `_replication_verdict(...)` helper, mirroring the robustness block (:510-737).
              Reuses `_edge_stats`, `canonical_decimal`, `contract_fingerprint`.
              No new class, no new identity, no new namespace.

  2  src/sigforge/application/qualification_result_verifier.py
       A3: `REPLICATION_VERIFICATION_KIND` + `verify_replication_artifact(...)`
           + one `CRITERION_VERIFIER_OWNERS["replication"]` descriptor.
       A4: none — `write_criterion_verification` / `load_criterion_verification` are already
           criterion-agnostic and are used unchanged.

  3  src/sigforge/application/qualification_result_producer.py
       A5: replace the 4-line hard-coded `replication` NOT_RUN (:134-137) with the
           verdict + verification branch (C.1). ~12 lines, one function.

  4  tests/test_vs02d_r1_r3.py
       update `test_t29_r2_remains_blocked` (:469-475) as described in D.2 — restate the
       invariant instead of asserting the capability's absence.
  (+ tests/test_vs02m_criterion_wiring_policy.py — the three ban assertions in D.2)
```

```text
FORBIDDEN TO TOUCH
  contracts/                      * any module (QualificationResult · CriterionArtifactRef ·
                                    CRITERION_STATUSES · QUALIFICATION_CRITERIA · QUALIFICATION_STATUSES)
  statistical_contract.py         * the fingerprint helper and both locked contract versions
  identity/replay modules         * DatasetIdentity · ReplayManifest · ResearchRun ·
                                    EvidenceIdentityV1 and every fingerprint target
  thresholds                      * 22 bps · 17 bps · n >= 50 · net > 0
  config/ · data/                 * no requirement, no dataset, no artifact
  Frozen Zone                     * src/sigforge/layer5_execution ·
                                    src/sigforge/core/config/binance_env.py ·
                                    src/sigforge/core/secrets ·
                                    src/sigforge/application/live_preflight.py ·
                                    config/small_live · config/soak_demo
  legacy call sites               * application/research_foundation_run.py ·
                                    application/claim_plane_adapter.py
                                    (stay legacy; historical evidence only, VS-02I B6/L2)
  non-canonical EVQ               * application/event_qualification_verdict.py
  certification / candidate /
  production / execution paths    * out of scope for A1-A5
```

```text
OPEN DESIGN POINTS the implementation slice must settle WITHOUT inventing semantics
  P1  artifact shape: single-verdict (primary edge · replication edge · sign agreement ->
      criterion_status) vs. a per-direction table. DEC-VS02D R2-3 defines acceptance as
      "primary edge > 0 AND replication edge > 0"; R2-2 forbids absolute delta, relative
      deviation and CI-overlap rules. R2-8 records Cross-Market as NOT APPLICABLE, so an
      artifact modelled as "temporal vs cross-market" would misrepresent the adopted policy.
  P2  where the PRIMARY reference edge comes from: it is an input the artifact must carry as
      provenance for the comparison, bound to the primary run's own artifact/measurement
      reference (no re-derivation of Q1 semantics).
  P3  artifact/producer constants (kind string · criterion_ref · min sample · cost source class)
      — must follow DEC-VS02D R2-4 (Temporal >= 10) rather than the R1 partition minimum.
  P4  the verifier's input signature: which replication-run inputs it needs (bars, timestamps,
      signed returns, direction, the primary reference edge) to recompute independently.
  P5  persistence path for the artifact and the record (existing conventions:
      `<run_root>/criterion/<criterion>.json` and `<run_root>/criterion/verification/<criterion>.json`).
```

```text
smallest-diff judgement
  A3 + A4 are near-zero-diff (one registry entry, one constant, one function; the record layer is
  already criterion-agnostic). A5 is a ~12-line branch reusing three existing helpers. The
  non-trivial work is A1/A2 (the artifact + producer), because that is where the replication
  criterion's statistical meaning is constructed for the first time.
```

---

## Result

```text
VS-02U PHASE 0 PREFLIGHT = COMPLETE

A  artifact pattern   template = `build_directional_robustness_artifact`
                      (`directional_claim.py:591`, declared `criterion_status`, canonical text
                      statistics, `contract_fingerprint`); anti-pattern = the legacy
                      `vs02b-criterion-artifact-v1` run artifacts, which carry NO declared verdict
                      and therefore fail G2 by construction
B  verifier           registry = `CRITERION_VERIFIER_OWNERS` (`MappingProxyType`, 2 entries) +
                      `criterion_verifier_for`; minimum intrusion = 1 constant + 1 verifier
                      function + 1 registry entry in the same module; writer/reader unchanged
C  consumer           `replication` NOT_RUN site = `qualification_result_producer.py:134-137`;
                      A5 = ~12 lines mirroring the robustness branch (`:149-167`) using the
                      existing `_integrity` / `_declared_verdict` / `_verification_positive`
                      helpers and the existing `criterion_verifications` kwarg.
                      NO contract change required; STOP if one becomes necessary.
D  tests              primary template = `test_vs02m_criterion_wiring_policy.py`;
                      HARD BLOCKER = `test_vs02d_r1_r3.py::test_t29_r2_remains_blocked`
                      (source-text + hasattr assertions on the replication builder name) plus the
                      three ban assertions in the wiring-policy suite — restate, do not delete;
                      the "no artifact -> NOT_RUN" assertions stay green untouched.
E  boundary           1 new test file · 4 modified files (2 source, 2 test) · no new module,
                      no new namespace, no new status, no contract/fingerprint/identity/threshold
                      change; 5 open design points (P1-P5) recorded for the implementation slice.

no implementation · no code written · no dataset · no artifact · no requirement
Source diff: ZERO (this document is the only file created)
Frozen Zone: ZERO-DIFF
Commit:      NOT DONE
Push:        NOT DONE
Next Authorized Action: VS-02U IMPLEMENTATION SLICE (A1-A5) per DEC-VS02T2, bounded by section E
```

```text
STOP.
```
