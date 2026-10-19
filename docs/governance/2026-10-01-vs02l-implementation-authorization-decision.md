# VS-02L — Implementation Authorization Decision (M1–M3)

> **Type:** additive governance materialization. It records a Human decision that has already been
> made; it deletes, relaxes or rewrites no existing rule.
> **Decision ID:** `DEC-VS02L-IMPLEMENTATION-AUTHORIZATION-2026-10-01`
> **Status:** `ADOPTED — Human decision recorded`
> **Date (UTC):** 2026-10-01
> **Approved by:** `HUMAN_GOVERNANCE_DECISION` (the decision text names no person; none inferred)
> **Decision source:** the authorization package
> `docs/system-reconstruction/12-vs02i/VS-02K-implementation-authorization-package.md`, built on
> VS-02J (impact audit), `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` and ADR-0517 (Accepted).
> **Baseline:** `master` @ `416dfe5`. Frozen Zone ZERO-DIFF.
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` >
> `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01` >
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` > this document > working/reconstruction documents.
> **Not a new Human Gate:** this document records an already-taken Human decision; it creates no
> Gate, authority, identity, binding or namespace.

---

## 1. Decision

```text
DECISION: Authorize M1–M3 implementation.

Scope:
  M1  verifier ownership registry      — a criterion -> verifier lookup (no new identity, no new
                                         namespace, no new contract)
  M2  verification record persistence  — the criterion verifier's record stored and read back in the
                                         existing provenance shape
                                         (`content_fingerprint` via `contract_fingerprint`, outcome
                                          inside the record)
  M3  qualification consumer update    — the consumer-layer eligibility rule (G1–G4 + the explicit
                                         `oos` ownership clause + fail-closed mapping) inside the
                                         existing criterion loop of `build_qualification_result`

Allowed
  * application-layer implementation of M1–M3 and their focused tests
  * reading existing artifacts and existing criterion verifiers

Not authorized by this decision (still separately gated)
  * WIRING: supplying any criterion artifact to the boundary for a given run remains outside this
    authorization. The robustness integration (F3) and any legacy allowance (F5) are separate acts.
  * replacing or rewriting any producer
```

## 2. Explicit non-changes

```text
No contract change ....... QualificationResult schema · CriterionArtifactRef · CRITERION_STATUSES
No identity change ....... DatasetIdentity · ResearchRun · EvidenceIdentityV1
No replay change ......... ReplayManifest authority · replay semantics
No fingerprint change .... no fingerprint target, payload or derivation changes; historical result
                           ids remain valid
No threshold change ...... 22 bps · 17 bps · n >= 50 · net > 0
No producer rewrite ...... the R1 robustness producer and the claim-measurement producer are not
                           restructured to satisfy the rule
No Frozen Zone change .... ZERO-DIFF is a standing precondition
```

```text
also unchanged: Claim / Certification / Candidate / Authority semantics, D7, C06/C07/C08, OMS,
ExecutionTruth, EconomicSample, `REAL_TRADING_ELIGIBLE`; no new status vocabulary; no new Human Gate.
```

## 3. F4 decision — multiplicity reconciliation ADOPTED

```text
ADOPTED: keep `MultiplicityGovernance` as the semantic owner of the multiplicity criterion, and
require consumption-path verification before the criterion may PASS.

PASS requires BOTH:
  a) the governance status is valid (VERIFIED or NOT_REQUIRED), as today
  b) a POSITIVE verification record exists for the family
     (`verify_multiplicity_artifact` — recomputing p-values with `one_sided_p_value` and the
      rejection vector with `holm_step_down`)

constraints
  * no vocabulary change: NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED stay exactly as
    they are; `BLOCKED` keeps its existing meaning and is not reinterpreted
  * no identity rewrite: existing family records, verification inputs, QualificationResult
    artifacts, fingerprints and result ids are preserved untouched
  * the change is PROSPECTIVE ONLY and does not retroactively re-judge any existing qualification
    result
  * a failed or absent verification yields NOT_RUN (fail-closed)

this supersedes nothing: it is the minimal form of the F4 item already recorded as open in
DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01 §E, now decided.
```

## 4. F5 decision — no legacy allowance

```text
DECIDED: NO LEGACY ALLOWANCE.

legacy run-defined criterion artifacts (oos-window-edge-v1 · regime-sliced-edge-v1 ·
cycle-agreement-v1 · holm-single-test-vacuous-v1) remain HISTORICAL EVIDENCE ONLY.

as criterion artifacts they are NOT wireable, and the criteria they used to feed read
NOT_RUN — for both legacy call sites
  application/claim_plane_adapter.py:242-257
  application/research_foundation_run.py:196-210

any future exception requires a SEPARATE GOVERNANCE DECISION, naming each criterion and stating how
its verdict is obtained from the legacy payload. Silence is not an allowance and no implementation
may introduce one by default.

no historical artifact, fingerprint or result identity is rewritten.
```

## 5. Implementation sequence (authorized)

```text
Stage 0  Regression baseline — record the pre-change test baseline (the existing qualification /
         multiplicity / governance suites) so that Stage 4 can prove no behavioural drift.
Stage 1  Verifier registry (M1).
Stage 2  Verification record (M2) — writer + reader in the existing provenance shape.
Stage 3  Qualification consumer (M3) — the eligibility rule, the `oos` ownership clause, fail-closed
         mapping, and the F4 multiplicity condition.
Stage 4  Focused tests + regression — new focused tests plus the Stage 0 suites re-run.

constraints
  * Stage 3 must not land ahead of Stages 1-2: without the lookup and the persisted record, G3 cannot
    be evaluated and any mapping would be a guess
  * no new Wave, no roadmap change, no contract change
  * wiring remains outside this authorization
```

---

## Rollback

```text
withdraw = delete this document (and, if a ledger row is added for it, append a superseding row).
No code, contract, identity, threshold, artifact, Frozen Zone path or runtime behaviour is affected
by this decision; withdrawal restores the prior state exactly.
```
