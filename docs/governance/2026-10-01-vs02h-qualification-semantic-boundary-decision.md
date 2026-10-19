# VS-02H — Qualification Semantic Boundary Decision (Materialization)

> **Type:** additive governance materialization. It records a Human decision that has already been
> made; it deletes, relaxes or rewrites no existing rule.
> **Decision ID:** `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01`
> **Status:** `ADOPTED — Human decision recorded`
> **Date (UTC):** 2026-10-01
> **Approved by:** `HUMAN_GOVERNANCE_DECISION` (the decision text names no person; none inferred)
> **Human Decision reference:** the VS-02H decision (D1–D6) recorded in
> `docs/system-reconstruction/12-vs02h/VS-02H-qualification-semantic-boundary-decision.md`,
> prepared by `12-vs02e` (audit) / `12-vs02f` (options + decision package) / `12-vs02g`
> (architecture reality audit) and approved by the Human Owner on 2026-10-01.
> **Baseline:** `master` @ `416dfe5`. Frozen Zone ZERO-DIFF.
> **Change Ledger:** `CHG-2026-10-001` (append-only).
> **Precedence:** Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` > this document >
> working/reconstruction documents.
> **Not a new Human Gate:** this document records an already-taken Human decision; it creates no
> Gate, authority, identity, binding or namespace.

---

## 1. Decision (D1–D6, verbatim)

```text
D1  criterion PASS meaning
      criterion PASS = SEMANTIC SATISFACTION
      a criterion status of PASS must assert that the criterion's statistical condition (as defined
      by the adopted governance decision for that criterion) is satisfied.
      "an artifact exists and is intact" is a PRECONDITION, never the meaning of PASS.

D2  meaning ownership
      the PRODUCER CONSTRUCTS meaning, and the QUALIFICATION BOUNDARY VERIFIES meaning.
      the producer remains the only place where the statistical conclusion is computed; the
      boundary becomes the place where it is checked before it may count.

D3  verification requirement
      the criterion verifier BELONGS TO THE CONSUMPTION PATH
      (a consumption requirement, not merely a production-time audit artefact).

D4  legacy artifacts
      legacy run-defined artifacts REMAIN COMPATIBILITY EVIDENCE and are NOT canonical
      qualification evidence. They may stay readable and remain historical evidence; they may not
      silently become a canonical criterion PASS.

D5  contract impact
      the rule lives at the CONSUMER LAYER FIRST; there is NO immediate contract change.

D6  wiring policy ownership
      the criterion wiring policy IS A GOVERNANCE SEMANTIC (which criteria are wired, and under
      which rule, is not an engineering detail).
```

---

## 2. Frozen Vocabulary

```text
the ambiguous bare word "PASS" is retired from qualification discussion. Contract tokens
(PASS / FAIL / NOT_RUN) are UNCHANGED; the following are the meanings now attached to them.
```

| Term | Definition |
|---|---|
| `ARTIFACT_VALID` | the referenced artifact exists, is readable, hashes as declared, is schema-legal for its declared kind, and — where a verifier exists for that criterion — carries a passing independent verification. **Necessary, never sufficient.** |
| `CRITERION_SATISFIED` | the artifact's declared verdict states that the criterion's statistical condition is met, and (where a verifier exists) that verdict survived independent recomputation. **This is what a criterion PASS asserts.** |
| `QUALIFICATION_ELIGIBLE` | the unit-level conjunction: claim CLAIMED AND every one of the four criteria CRITERION_SATISFIED AND the research unit is locked. **This is the meaning of `qualification_status == QUALIFIED`.** |

```text
these are DISCUSSION/SEMANTIC terms, not new fields, statuses, artifacts or namespaces.
```

## 3. PASS / FAIL / NOT_RUN mapping

```text
PASS     = CRITERION_SATISFIED  (implies ARTIFACT_VALID)
FAIL     = artifact valid but the criterion is NOT satisfied (declared verdict FAIL), or an
           integrity / verification failure on an artifact that was supplied
NOT_RUN  = no verdict is possible: no artifact supplied, unreadable artifact, no declared verdict,
           or a required verification is absent (fail-closed)

forbidden phrasings from the effective date of this decision
  * "the criterion passed because the artifact exists"
  * "integrity is enough for PASS"
  * treating a missing declared verdict as PASS
```

---

## 4. Target Architecture (recorded for the same freeze)

```text
Criterion Producer            constructs the statistical meaning (D2)
      v
Criterion Artifact            carries the declared criterion verdict + provenance + fingerprint
      v
Criterion Verification        recomputes independently and records the outcome (D3: consumption path)
      v
Qualification Boundary        maps ARTIFACT_VALID + declared verdict + verification outcome -> status
      v
QualificationResult           records the criterion statuses and the unit-level eligibility
      v
Candidate                     unchanged (requires QUALIFICATION_ELIGIBLE)
```

## 5. Legacy Migration Principles

```text
1  legacy run-defined artifacts MAY REMAIN READABLE — no file is deleted, moved or rewritten
2  they MAY REMAIN HISTORICAL EVIDENCE
3  they CANNOT SILENTLY BECOME A CANONICAL CRITERION PASS — an artifact with no declared verdict
   yields, at most, NOT_RUN under this decision
4  any compatibility allowance for legacy artifacts must be an EXPLICIT governance decision
   (D6: the wiring policy is a governance semantic); no implementation may introduce one by default
5  the call sites that today wire criteria by hash are subject to that policy
6  no historical artefact, fingerprint or result identity is rewritten
```

---

## 6. Explicit Non-Changes

```text
contracts · QualificationResult schema · CriterionArtifactRef · CRITERION_STATUSES .... UNCHANGED
fingerprint semantics · identity (DatasetIdentity / ResearchRun / EvidenceIdentityV1) ... UNCHANGED
ReplayManifest authority · replay semantics .......................................... UNCHANGED
H03 statistical contract v1 (immutable) / v2 (locked) · H03 EVENT semantics · horizon 9 ·
MBB L=3 / R=5000 ...................................................................... UNCHANGED
thresholds 22 bps · 17 bps · n >= 50 · net > 0 ........................................ UNCHANGED
Claim semantics · Certification semantics · Candidate semantics · Authority semantics ... UNCHANGED
D7 · C06 / C07 / C08 · OMS · ExecutionTruth · EconomicSample · REAL_TRADING_ELIGIBLE ... UNCHANGED
Frozen Zone .......................................................................... ZERO-DIFF
new Human Gate · new identity namespace · new binding namespace · new status vocabulary ... NONE
implementation · wiring · commit of any code ....................................... NONE
```

---

## 7. Scope

```text
applies to
  the qualification boundary: how a criterion artifact's meaning becomes a criterion status
  the verification requirement for criteria that are wired (D3)
  the disposition of legacy run-defined criterion artifacts (D4)
  the governance ownership of the wiring policy (D6)

does not apply to
  claim-plane statistics · certification thresholds and criteria · candidate formation rules ·
  execution / economic planes · the H03 statistical contract · any research measurement

applies to phases
  PHASE C (Research Qualification) and, through the QUALIFIED precondition, PHASE D
  (Candidate Formation). PHASE G is untouched.
```

---

## 8. Implementation Boundary

```text
allowed for a FUTURE, separately authorized implementation slice
  * verifier registry (per-criterion verifier lookup; no new identity or namespace)
  * criterion verification record (the artifact produced by a criterion verifier)
  * qualification consumption update (the consumer-layer rule that maps ARTIFACT_VALID + declared
    verdict + verification outcome into a criterion status)

not allowed
  * contract mutation · identity change · replay change · threshold change
  * Claim / Certification / Candidate / Authority semantic change
  * new Human Gate · new identity / binding namespace · new status vocabulary · Frozen Zone change
  * wiring before the ADR is Accepted and an implementation authorization is granted

IMPLEMENTATION AUTHORIZATION: NONE. This decision freezes semantics only.
```

---

## 9. Rollback

```text
withdraw = delete this document, `docs/adr/0517-qualification-consumption-semantic-boundary.md`
and the `CHG-2026-10-001` ledger row (or append a superseding row if the ledger must remain
append-only in practice).
No code, contract, identity, threshold, artifact, Frozen Zone path or runtime behaviour is
affected by this decision, so withdrawal restores the prior state exactly.
```

---

## 10. Change Ledger

```text
recorded as CHG-2026-10-001 in docs/governance/CHANGE-LEDGER.md (append-only; additive row)
```
