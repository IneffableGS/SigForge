# VS-02U — Directional Temporal Replication Capability Closure

> **Type:** additive governance/evidence sync. Records a completed and audited slice; it deletes,
> relaxes or rewrites no rule and authorizes no implementation.
> **Decision ID:** `DEC-VS02U-REPLICATION-CAPABILITY-CLOSURE-2026-10-01`
> **Status:** `CLOSED`
> **Date (UTC):** 2026-10-01
> **Baseline:** `master` @ `20385ef4b1260854b472528d6332ff401a865ed3`. Frozen Zone ZERO-DIFF.
> **Authorization recorded upstream:** `DEC-VS02T2-REPLICATION-IMPLEMENTATION-AUTHORIZATION-2026-10-01`
> (U1-U4), narrowed by VS-02U A1/A2 · A3/A4 · A5 · Phase B.
> **Not a new Human Gate / authority / identity:** this document records an outcome; it creates no
> Gate, no authority, no identity, no binding, no namespace, no status token and no vocabulary.
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` >
> `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01` >
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` >
> `DEC-VS02D-QUAL-CRITERIA-2026-10-01` > this document.

---

## 1. Status

```text
VS-02U STATUS: CLOSED

Implementation:        PASS
Verification:          PASS
Qualification wiring:  PASS
Governance boundary:   PASS
```

```text
what CLOSED means here, precisely
  the replication CAPABILITY is built, wired and tested;
  the replication CRITERION is not claimed to be satisfied.
  See section 5 — capability existence != qualification PASS.
```

---

## 2. Scope Delivered

### A1/A2 — directional temporal replication artifact capability

```text
file    src/sigforge/application/directional_claim.py
symbols REPLICATION_ARTIFACT_KIND  = "directional-temporal-replication-v1"   (:778)
        REPLICATION_CRITERION_REF  = "r2-temporal-replication-v1"            (:779)
        REPLICATION_MIN_SAMPLES    = 10                                      (:780)
        build_directional_replication_artifact(...)                          (:814)
        DirectionalReplicationError · _replication_verdict(...)              (:785, :789)
```

```text
per-direction         one artifact per direction (direction 1/-1 + direction_tag), never a
                      cross-direction aggregate
no regime partition   no partitions / regime fields; the R1 regime labeler is not used
no label_fn           the producer signature carries no label_fn
no new contract       verified against the full delta (section 6)
metrics               DEC-VS02D R2-2 canonical directional edge statistic + sign agreement
acceptance            R2-3 same sign (primary edge > 0 AND replication edge > 0); no delta,
                      no relative deviation, no CI-overlap rule
minimum sample        R2-4 Temporal >= 10; R2-5 under-populated -> NOT_RUN (never FAIL,
                      never a vacuous PASS)
provenance            R2-1 primary run/dataset/measurement refs are REQUIRED and non-empty
```

### A3/A4 — independent replication verifier + verification record support

```text
file    src/sigforge/application/qualification_result_verifier.py
symbols REPLICATION_VERIFICATION_KIND = "directional-replication-verification-v1"   (:134)
        REPLICATION_VERIFICATION_MIN_SAMPLES = 10                                   (:142)
        _recompute_replication(...)                                                 (:450)
        verify_replication_artifact(...)                                            (:489)
        CRITERION_VERIFIER_OWNERS["replication"] descriptor                          (:648)
```

```text
independent recomputation  recomputes both edges via the existing `_edge_stats` and re-derives
                           the same-sign verdict; never calls the producer; the module does not
                           import `directional_claim` (grep: comment references only)
fingerprint validation     artifact content fingerprint recomputed from the artifact itself;
                           the verification record carries source_content_fingerprint (the
                           artifact's content fingerprint) and recomputed_content_fingerprint
tamper rejection           declared status / edge / sign_agreement / min_samples / fingerprint
                           mismatches -> comparison.outcome = REJECTED; a forged VERIFIED outcome
                           cannot be written (record fingerprint re-checked)
record persistence reuse   write_criterion_verification / load_criterion_verification are
                           byte-unchanged across the whole slice (section 6) — zero new
                           fingerprint type, zero new namespace, zero new status token
min-samples binding        the artifact's declared min_samples must equal the caller's
                           authoritative threshold, so a tampered artifact cannot lower the bar
registry                   criterion_verifier_for("replication") returns the descriptor;
                           criterion_verifier_for("oos") is still None (DEC-VS02I ownership clause);
                           CRITERION_VERIFIER_OWNERS remains an immutable MappingProxyType
```

### A5 — qualification consumer wiring

```text
file    src/sigforge/application/qualification_result_producer.py
change  the hard-coded `replication -> NOT_RUN` branch (:134-137 before) replaced by a branch
        mirroring the `robustness` branch and reusing the existing helpers
        (_integrity / _declared_verdict / _verification_positive) and the existing
        `criterion_verifications` kwarg. No new parameter, field, token or contract.
```

```text
observed consumer behaviour at HEAD (re-executed for this closure record)
  artifact missing                -> replication = NOT_RUN
  legacy artifact (no criterion_status) -> replication = NOT_RUN
  valid artifact + verification   -> replication = PASS
  tampered artifact               -> replication = FAIL
```

```text
unchanged by A5: the `all_pass` conjunction, the QUALIFIED precondition (claim CLAIMED AND all
four criteria PASS AND unit locked), the criterion count (4), the status vocabulary
(PASS / FAIL / NOT_RUN), and the `oos` / `robustness` / `multiplicity` branches.
```

### Phase B — capability-absence invariants migrated

```text
migrated (tests only; no test deleted, no test added)
  tests/test_vs02d_r1_r3.py                    test_t29_r2_remains_blocked
    -> test_t29_r2_capability_present_and_fail_closed
       removed: source-text scan of `directional_claim.py` (vacuous) and
                `not hasattr(dc, "build_directional_replication_artifact")`
       added:   criterion slot retained · builder present · verifier owner present ·
                legacy kind not promoted · a legacy-shaped artifact cannot verify
  tests/test_vs02m_criterion_wiring_policy.py
    test_registry_owns_robustness_and_multiplicity -> ..._and_replication (replication owner
                                                     binding: record_kind + verify function)
    test_registry_has_no_owner_for_oos_or_replication -> test_registry_has_no_owner_for_oos
                                                     (the `oos` ownership clause is retained)
    test_registry_is_immutable_and_has_exactly_two_entries -> ..._three_entries
                                                     (MappingProxyType immutability retained)
```

---

## 3. Evidence

### Commits

```text
4fe5244  feat(vs02u): add directional temporal replication artifact capability   A1/A2
63a9d3c  feat(vs02u): add replication criterion verifier                         A3/A4
a0a2576  feat(vs02u): wire replication qualification consumer                    A5
20385ef  test(vs02u): migrate replication capability-absence invariants           Phase B
```

```text
linear chain on f0c116e (VS-02M baseline); every commit staged explicit paths only
(no `git add .`, no `git add -A`, no `git commit -am`).
per-commit footprint: 1 file · 1 file · 1 file · 2 files.
artifact -> verifier -> consumer -> tests (dependency order preserved).
```

### Tests

```text
tests/test_vs02d_r1_r3.py + tests/test_vs02m_criterion_wiring_policy.py ...... 44 passed
VS-02N baseline suite (9 targets: the two above + test_qualification_result ·
  test_qualification_runtime_chain · test_certification_runtime_chain ·
  test_a2_closure · test_me_certification_path · test_rg05_attempt_governance ·
  tests/governance) ......................................................... 256 passed
```

```text
pre-slice baseline (VS-02N, before VS-02U) ................................. 241 passed
after the A1-A5 implementation and before the test migration ................ 253 passed / 3 failed
  (the 3 failures were the capability-absence assertions migrated in Phase B)
after Phase B .............................................................. 256 passed / 0 failed
```

### Governance boundary

```text
full VS-02U delta f0c116e..20385ef = 5 files
  src/sigforge/application/directional_claim.py              +183 / -0
  src/sigforge/application/qualification_result_verifier.py  +187 / -1   (the single deletion is a
                                                                         superseded status comment)
  src/sigforge/application/qualification_result_producer.py  +27  / -3
  tests/test_vs02d_r1_r3.py                                  +21  / -4
  tests/test_vs02m_criterion_wiring_policy.py                +19  / -5

ZERO TOUCH across the slice: contracts/ · identity/ · ReplayManifest · DatasetIdentity ·
  ResearchRun · statistical_contract.py · config/ · data/ · certification/ · candidate/ ·
  production/ · execution/ · legacy producers (research_foundation_run.py, claim_plane_adapter.py) ·
  non-canonical event_qualification_verdict.py
thresholds: no 22 bps / 17 bps / n >= 50 / net > 0 / certification-bar literal changed
Frozen Zone: ZERO-DIFF (layer5_execution · core/config/binance_env.py · core/secrets ·
  application/live_preflight.py · config/small_live · config/soak_demo)
```

---

## 4. Explicit Non-Goals

```text
no replication PASS claim ....... VS-02U delivers the capability, not a satisfied criterion.
                                  No claim, qualification, candidate or certification was produced.
no production caller ............ nothing in the production path calls the replication producer or
                                  write_criterion_verification; wiring a caller is a separate act.
no dataset generation ........... no acquisition, no DatasetIdentity, no ReplayManifest, no
                                  ResearchRun, no EvidenceIdentityV1 was created; data/ untouched.
no certification/candidate
impact .......................... Certification, Candidate and Production Strategy Authority
                                  semantics and reachability are unchanged by this slice.
also not done ................... no new identity / binding namespace · no new status token ·
                                  no new contract or schema field · no threshold change ·
                                  no legacy artifact promotion · no Frozen Zone change ·
                                  no new Wave / roadmap / Human Gate.
```

---

## 5. Governance Statement

```text
CAPABILITY EXISTENCE != QUALIFICATION PASS.

Replication remains fail-closed:
  NOT_RUN without a valid canonical replication artifact AND a positive, source-bound
  verification record.
```

```text
operative consequence at this HEAD
  the replication criterion is reachable in principle (proved by tests) but is NOT reached by any
  real run: no canonical replication dataset/artifact exists, and no production caller supplies the
  verification record. `replication` therefore still reads NOT_RUN in production, and
  QUALIFIED / CERTIFIED / Candidate / Production Strategy Authority remain NOT REACHABLE.

  VS-02U changed the failure MODE, not the current outcome: before, replication was unwireable by
  construction; now it is wireable and fails closed for a declared, auditable reason.
```

---

## 6. Residual Issues (recorded, not fixed by this document)

```text
R1  src/sigforge/application/directional_claim.py:19-20   module docstring still states
    "R1/R2 stay DEFERRED (robustness/replication remain NOT_RUN, so QUALIFIED is unreachable)"
R2  src/sigforge/application/directional_claim.py:274-275 function docstring still describes the
    R1/R2 criteria as "deferred" (behaviourally accurate for that function's own path)
R3  tests/test_vs02m_criterion_wiring_policy.py:271       comment "# replication unreachable"
R4  tests/test_qualification_result.py:297 ·
    tests/test_qualification_runtime_chain.py:190 ·
    tests/test_certification_runtime_chain.py:75 ·
    tests/test_me_certification_path.py:159               comments still say replication is
                                                          "not wireable (R2 BLOCKED)"

classification: documentation/comment accuracy only. Zero behavioural impact, zero test failures,
zero contract impact. The assertions these comments describe still hold; only the stated REASON is
stale (the accurate reason is now "no canonical replication artifact exists yet", not "unwireable").
Fixing them is outside the VS-02U authorization and requires its own act.
```

---

## 7. Remaining Open Items (outside VS-02U scope)

```text
N1  no production caller of write_criterion_verification (criterion verification records are not
    yet persisted by any run) — a separate wiring authorization is required.
N2  no canonical replication dataset: the frozen window is
    [2026-10-01T00:00:00Z, 2026-11-12T16:00:00Z) and cannot be fully realized before
    observed_at >= 2026-11-12T16:00:00Z (DEC-VS02T1 / DEC-VS02T2 U5). Acquisition execution was
    authorized as a scope but explicitly NOT performed.
N3  therefore QUALIFIED remains unreachable in real runs (VS-02P finding still stands).
N4  two legacy run-defined replication artifacts remain on disk
    (data/foundation_runs/{vs02b-h03,e2e-real-1}/criterion/replication.json); per DEC-VS02I B6/L2
    they stay historical evidence only and are NOT promoted.
N5  DEC-VS02I / ADR-0517 follow-ups F1-F5 (ADR-0517 status is Accepted; F5 legacy handling decided
    as "no allowance"; F4 multiplicity reconciliation adopted by DEC-VS02L).
```

---

## 8. Change Ledger

```text
recorded as  CHG-2026-10-002  in docs/governance/CHANGE-LEDGER.md (append-only; additive row;
the row is added by the same act as this document and is not committed by it).
```

---

## 9. Rollback

```text
withdraw = delete this document and append a superseding Change Ledger row that retires
CHG-2026-10-002.

this document changes no code, contract, identity, threshold, artifact, Frozen Zone path or runtime
behaviour, so withdrawal restores the prior documentation state exactly. The four VS-02U commits
are code/test history and are NOT affected by withdrawing this record; retiring the capability
itself would require its own revert decision.
```

---

## Result

```text
VS-02U STATUS:  CLOSED

Implementation:        PASS   (A1/A2 artifact · A3/A4 verifier + record reuse · A5 consumer wiring)
Verification:          PASS   (independent recomputation · fingerprint binding · tamper rejection ·
                               no producer dependency)
Qualification wiring:  PASS   (missing -> NOT_RUN · legacy -> NOT_RUN · valid+verified -> PASS ·
                               tampered -> FAIL)
Governance boundary:   PASS   (5-file delta; contracts/identity/replay/threshold/Frozen Zone
                               zero-touch; 256 passed / 0 failed)

Residual issues:       documentation/comment accuracy only (R1-R4); no behaviour, test, contract or
                       governance defect.

Source diff: ZERO for this record beyond the document itself (no code, test, contract, config or
             data file is modified by the sync).
Frozen Zone: ZERO-DIFF
Commit:      NOT DONE
Push:        NOT DONE
```

```text
STOP.
```
