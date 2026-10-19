# VS-02I — Criterion Wiring Policy Decision (D6 Materialization)

> **Type:** additive governance materialization. It records a Human decision that has already been
> made; it deletes, relaxes or rewrites no existing rule.
> **Decision ID:** `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01`
> **Status:** `ADOPTED — Human decision recorded`
> **Date (UTC):** 2026-10-01
> **Approved by:** `HUMAN_GOVERNANCE_DECISION` (the decision text names no person; none inferred)
> **Decision source:** the D6 decision package
> `docs/system-reconstruction/12-vs02h/VS-02I-criterion-wiring-policy-decision.md`, on the facts of
> `12-vs02e` / `12-vs02f` / `12-vs02g` / `12-vs02h` and the semantic freeze
> `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01`.
> **Companion (Proposed, not yet Accepted):** `docs/adr/0517-qualification-consumption-semantic-boundary.md`.
> **Baseline:** `master` @ `416dfe5`. Frozen Zone ZERO-DIFF.
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` >
> `docs/governance/2026-10-01-vs02h-qualification-semantic-boundary-decision.md` > this document >
> working/reconstruction documents.
> **Not a new Human Gate:** this document records an already-taken Human decision; it creates no
> Gate, authority, identity, binding or namespace.
> **Change Ledger:** not touched by this task (the ledger row for the VS-02H family is
> `CHG-2026-10-001`; a D6 row is left to a separate, explicitly authorized act).

---

## A. Decision Scope

```text
the criterion wiring policy is a GOVERNANCE SEMANTIC.
it determines which criterion artifacts may be supplied to the qualification boundary and under
which conditions; because the boundary's PASS asserts CRITERION_SATISFIED
(DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01), the policy determines what a QualificationResult
claims about the world.
```

```text
therefore
  * implementation may APPLY this policy and may NOT decide, extend or reinterpret it
  * a criterion not covered by this policy is NOT wireable — absence of a rule is not permission
  * a change to this policy requires a further governance record, not a code change
  * no call site, phase, producer author or verifier implementation may vary the policy
```

---

## B. Adopted Policy

```text
adopted: OPTION B (verdict-first with explicit, enumerated allowances)
       + THE EXPLICIT `oos` SEMANTIC-OWNERSHIP CLAUSE
```

### B1. General rule

```text
a criterion may be supplied to the qualification boundary only when ALL of the following hold:

G1  the criterion has a CANONICAL SEMANTIC OWNER — a declared owner that constructs the criterion's
    statistical meaning (artifact plane) or is declared by this policy to own it (see B2 for `oos`)
G2  the criterion has a DECLARED VERDICT — the supplied artifact carries a field that states whether
    the criterion's statistical condition is met; an artifact that carries only statistics satisfies
    G2 only if this policy states how the verdict is obtained from them
G3  where a verifier exists for the criterion, the artifact has passed CONSUMPTION-PATH VERIFICATION
    (i.e. an independent verification record exists and its outcome is positive)
G4  the criterion is COVERED BY THIS POLICY. A criterion that is not covered may not be wired, and
    reads NOT_RUN

if any condition fails, the criterion is NOT_RUN (fail-closed): never PASS, never a FAIL by
assumption, and never silently absent from the criterion set.

status mapping (unchanged contract tokens, per the VS-02H freeze)
  declared PASS + verification PASS where required + artifact valid  -> criterion PASS
  declared FAIL, or an integrity/verification failure on a supplied artifact -> criterion FAIL
  otherwise                                                          -> criterion NOT_RUN
```

### B2. `oos` — explicit semantic-ownership clause

```text
O1  the CLAIM VERDICT is the semantic owner of the `oos` criterion. Its meaning is fixed in the
    claim plane (ClaimSubmission -> evaluate_claim -> ClaimVerdict); the qualification boundary does
    not re-derive it.
O2  the `oos` measurement artifact (e.g. directional_claim/<dir>/measurement.json) is EVIDENCE of
    the claim's own measured result; it is not itself a criterion verdict and carries no declared
    verdict field.
O3  deriving a criterion PASS from measurement.json ALONE is NOT ALLOWED. A PASS may only follow from
    the claim verdict plus the artifact's integrity; when the claim plane supplies no PASS-asserting
    verdict for the direction under qualification, the criterion reads NOT_RUN.
O4  this clause is the only allowance granted by this policy for a criterion without a declared
    verdict in its artifact. It is criterion-specific and may not be generalized by implementation.
```

### B3. `robustness`

```text
R1  the artifact verdict is REQUIRED: the artifact must carry its criterion verdict
    (the VS-02D artifact `directional-pit-regime-robustness-v1` does: `criterion_status` plus
    per-partition verdicts).
R2  consumption-path verification is REQUIRED: the R3 verifier for this criterion must produce a
    positive verification record before the artifact may be supplied.
R3  note: on the current H03 run the artifact's declared verdict is FAIL, so this criterion must read
    FAIL (not PASS) once wired — the policy does not permit overriding a declared verdict.
```

### B4. `multiplicity`

```text
M1  the existing MultiplicityGovernance CHANNEL is recorded as the semantic channel for this
    criterion: the family artifact (directional_claim/multiplicity.json) is descriptive, and the
    consumed semantic status is the `MultiplicityGovernance` object's status.
M2  a RECONCILIATION WITH D3 is REQUIRED: D3 places criterion verification on the consumption path,
    while today the multiplicity criterion can reach PASS through the governance object without any
    verification record being consumed. Until that reconciliation is decided, this criterion's
    treatment must not be treated as conforming, and no PASS may be asserted on the object channel
    alone where a verifier exists.
M3  VERIFIED remains reachable only through an independent verification act; the status vocabulary
    is unchanged.
```

### B5. `replication`

```text
C1  canonical wiring is NOT ALLOWED while R2 is BLOCKED (no authorized acquisition scope, therefore
    no canonical replication artifact exists).
C2  no legacy or local artifact (same-dataset thirds, local CSVs, historical runs) may be supplied
    as a canonical replication criterion artifact.
C3  when a canonical replication artifact exists, it enters under the General rule (B1) — verdict,
    and verification where a verifier exists.
```

### B6. Legacy artifacts

```text
L1  SILENT COMPATIBILITY IS PROHIBITED. "the legacy schema still works because nothing changed" is
    precisely the silent promotion this policy forbids.
L2  by default, legacy run-defined criterion artifacts are HISTORICAL EVIDENCE ONLY and are NOT
    wireable; the criteria they used to feed read NOT_RUN.
L3  any continuation must be an EXPLICIT, NAMED ALLOWANCE recorded per criterion, stating for that
    criterion how the verdict is obtained from the legacy payload. An allowance is a governance act,
    not an implementation default.
L4  this applies to both legacy call sites that currently wire all four criteria by hash
    (`application/claim_plane_adapter.py`, `application/research_foundation_run.py`).
L5  no historical artifact, fingerprint or result identity is rewritten.
```

---

## C. Explicit Non-Changes

```text
QualificationResult schema .................................................. UNCHANGED
CriterionArtifactRef ........................................................ UNCHANGED
CRITERION_STATUSES (PASS / FAIL / NOT_RUN) .................................. UNCHANGED
fingerprint semantics ....................................................... UNCHANGED
identity (DatasetIdentity · ResearchRun · EvidenceIdentityV1) ............... UNCHANGED
replay (ReplayManifest authority · replay semantics) ........................ UNCHANGED
H03 statistical contract v1 / v2 · H03 EVENT semantics · horizon · MBB ....... UNCHANGED
thresholds (22 bps · 17 bps · n >= 50 · net > 0) ............................ UNCHANGED
Candidate · Certification · Production authority semantics .................. UNCHANGED
Frozen Zone ................................................................. ZERO-DIFF
new status vocabulary · new Human Gate · new identity/binding namespace ...... NONE
```

```text
the policy is expressible entirely at the consumer layer: no field is added to
QualificationResult, no reference type changes, and no new status token is introduced. If, at
implementation time, satisfying this policy would require persisting the declared verdict or the
verification reference INSIDE QualificationResult (changing the fingerprint payload), that is a NEW
decision and implementation MUST STOP rather than proceed.
```

---

## D. Implementation Boundary

```text
allowed for a FUTURE, separately authorized implementation slice
  * verifier registry — a per-criterion lookup answering "which verifier owns this criterion"
    (no new identity, no new namespace)
  * verification record — the artifact produced by a criterion verifier, carrying its outcome in the
    existing provenance shape
  * qualification consumer update — the consumer-layer rule implementing B1-B6 (general rule, the
    `oos` ownership clause, the robustness requirement, the multiplicity channel, the replication
    prohibition and the legacy default)

forbidden
  * contract mutation (QualificationResult schema · CriterionArtifactRef · CRITERION_STATUSES)
  * identity change (DatasetIdentity · ResearchRun · EvidenceIdentityV1 · any fingerprint target)
  * replay change (ReplayManifest authority · replay semantics)
  * threshold change (22 bps · 17 bps · n >= 50 · net > 0)
  * new status vocabulary
  * new Human Gate
  * Claim / Certification / Candidate / Authority semantic change
  * Frozen Zone change
  * wiring performed before the ADR is Accepted and an implementation authorization is granted
```

```text
IMPLEMENTATION AUTHORIZATION: NONE. This decision adopts a policy; it authorizes no code and no
wiring.
```

---

## E. Open Follow-up Items

```text
F1  ADR-0517 `Proposed -> Accepted`: the architecture acceptance is outstanding (the VS-02H-A
    review recommended ACCEPT; the status change itself is an architecture-owner act)
F2  IMPLEMENTATION AUTHORIZATION REQUIRED: a separate, explicit Human authorization for the
    implementation slice named in D (no authorization exists today)
F3  ROBUSTNESS INTEGRATION PLAN: how the robustness artifact is wired under B1/B3 — including the
    fact that the current H03 artifact declares FAIL and must therefore render the criterion FAIL
F4  MULTIPLICITY RECONCILIATION: reconcile the existing MultiplicityGovernance channel with D3
    (consumption-path verification), as required by B4/M2
F5  LEGACY HANDLING: decide whether any explicit, named allowance is granted for the two legacy call
    sites; absent a decision the legacy artifacts remain historical evidence only (B6/L2)
```

---

## Rollback

```text
withdraw = delete this document (and, if a ledger row was added for it, append a superseding row).
No code, contract, identity, threshold, artifact, Frozen Zone path or runtime behaviour is affected
by this decision, so withdrawal restores the prior state exactly.
```
