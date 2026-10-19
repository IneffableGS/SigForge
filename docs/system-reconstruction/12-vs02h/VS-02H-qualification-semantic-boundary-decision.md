# VS-02H — Qualification Semantic Boundary Decision (Freeze)

> **Type:** architecture decision record for the Qualification semantic boundary.
> **No implementation.** No source, test, contract, governance, ADR, CHANGE-LEDGER, config,
> H03 contract/run or Frozen Zone change; no wiring; no commit; no push.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Inputs (read-only):** VS-02D implementation report · VS-02E consumption-boundary audit ·
> VS-02F options analysis · VS-02G architecture reality audit.

---

## 1. Executive Summary

```text
the Human Decision on D1-D6 is COMPLETE and is recorded in section 2.

VS-02H implements NO code. Its only product is this decision record, which freezes the
QUALIFICATION SEMANTIC BOUNDARY:

  from this point on, a criterion's status at the qualification boundary asserts that the
  criterion's STATISTICAL CONDITION IS SATISFIED — not that a file exists.

the freeze resolves the VS-02E / VS-02F / VS-02G finding that
  artifact statistical meaning  !=  qualification criterion PASS meaning
by assigning meaning construction to the producer and meaning verification to the consumption
path, and by giving the boundary a rule for reading the artifact's declared verdict.
```

```text
what changes semantically (no schema change):  the WORD "PASS" may no longer be used loosely
what does not change:                          contracts · QualificationResult schema ·
                                               fingerprint / identity / replay semantics ·
                                               thresholds · Claim / Certification semantics ·
                                               H03 contract v2 · Frozen Zone
what is still missing before any code:         governance-plane materialization of this decision,
                                               and a separate implementation authorization
```

---

## 2. Decision Record

```text
D1  criterion PASS meaning
      DECIDED: criterion PASS = SEMANTIC SATISFACTION
      a criterion status of PASS must assert that the criterion's statistical condition
      (as defined by the adopted governance decision for that criterion) is satisfied.
      "an artifact exists and is intact" is a PRECONDITION, never the meaning of PASS.

D2  meaning ownership
      DECIDED: the PRODUCER CONSTRUCTS meaning, and the QUALIFICATION BOUNDARY VERIFIES meaning.
      the producer remains the only place where the statistical conclusion is computed;
      the boundary becomes the place where it is checked before it may count.

D3  verification requirement
      DECIDED: the criterion verifier BELONGS TO THE CONSUMPTION PATH
      (it is a consumption requirement, not merely a production-time audit artefact).
      this changes the current architectural position of R3 verification, which today is
      producer output with no consumer (VS-02G §6, Q7).

D4  legacy artifacts
      DECIDED: legacy run-defined artifacts REMAIN COMPATIBILITY EVIDENCE and are NOT canonical
      qualification evidence. They may stay readable and may remain historical evidence;
      they may not silently become a canonical criterion PASS.

D5  contract impact
      DECIDED: the rule lives at the CONSUMER LAYER FIRST; there is NO immediate contract change.
      if the rule later proves inexpressible without a schema change, that is a new decision.

D6  wiring policy ownership
      DECIDED: the criterion wiring policy IS A GOVERNANCE SEMANTIC
      (which criteria are wired, and under which rule, is not an engineering detail).

decided by: HUMAN (the decision text names no person; none inferred)
date (UTC): 2026-10-01
```

---

## 3. New Semantic Vocabulary (frozen)

```text
the ambiguous bare word "PASS" is retired from qualification discussion.
three distinct terms replace it; the CONTRACT tokens (PASS / FAIL / NOT_RUN) are unchanged.
```

| Term | Definition | Sufficient for a criterion PASS? |
|---|---|---|
| **ARTIFACT_VALID** | the referenced artifact exists, is readable, hashes as declared, is schema-legal for its declared kind, and — where a verifier exists for that criterion — carries a passing independent verification | **NO** — necessary, not sufficient |
| **CRITERION_SATISFIED** | the artifact's declared verdict states that the criterion's statistical condition is met, and (where a verifier exists) that verdict survived independent recomputation | **YES** — this is what a criterion PASS asserts (D1) |
| **QUALIFICATION_ELIGIBLE** | the unit-level conjunction: claim CLAIMED AND every one of the four criteria CRITERION_SATISFIED AND the research unit is locked | this is the meaning of `qualification_status == QUALIFIED` |

```text
derived status semantics at the criterion slot (contract vocabulary unchanged)
  PASS     = CRITERION_SATISFIED (implies ARTIFACT_VALID)
  FAIL     = artifact valid but the criterion is NOT satisfied (declared verdict FAIL), or an
             integrity / verification failure on an artifact that was supplied
  NOT_RUN  = no verdict is possible: no artifact supplied, unreadable artifact, no declared
             verdict, or a required verification is absent (fail-closed)

forbidden phrasings from now on
  * "the criterion passed because the artifact exists"
  * "integrity is enough for PASS"
  * treating a missing declared verdict as PASS
```

---

## 4. Target Architecture

```text
Criterion Producer
      |  constructs the statistical meaning (unchanged role, D2)
      v
Criterion Artifact
      |  carries the declared criterion verdict + provenance + content_fingerprint
      v
Criterion Verification
      |  recomputes independently and records the verification outcome
      |  NOW on the consumption path (D3)
      v
Qualification Boundary
      |  maps: ARTIFACT_VALID + declared verdict + verification outcome -> criterion status
      |  (D1/D2: this is where meaning is verified)
      v
QualificationResult
      |  records the criterion statuses and the unit-level eligibility
      v
Candidate
```

```text
per-stage conditions under the freeze
  producer ....... must write a declared criterion verdict (a conclusion, not only numbers)
  artifact ....... must be self-describing: kind, declared verdict, provenance, fingerprint
  verification ... must exist for every criterion that can be wired; its outcome is an input to
                   the boundary, not an optional audit note
  boundary ....... must not map PASS from integrity alone; must fail closed when the declared
                   verdict or the verification outcome is absent where required
  result ......... unchanged schema; the statuses now carry the frozen meaning of section 3
  candidate ...... unchanged rule (requires QUALIFICATION_ELIGIBLE)
```

---

## 5. Legacy Migration Principles

```text
the legacy run-defined artifacts (oos-window-edge-v1, regime-sliced-edge-v1, cycle-agreement-v1,
holm-single-test-vacuous-v1) carry `stats` but NO declared verdict field (VS-02G §8).

under this freeze:
  1  legacy artifacts MAY REMAIN READABLE — no file is deleted, moved or rewritten
  2  legacy artifacts MAY REMAIN HISTORICAL EVIDENCE — they document what was measured
  3  legacy artifacts CANNOT SILENTLY BECOME A CANONICAL CRITERION PASS — an artifact with no
     declared verdict yields, at most, NOT_RUN under the frozen rule
  4  any compatibility allowance for legacy artifacts must be an EXPLICIT governance decision
     (this follows from D6: the wiring policy is a governance semantic); no default allowance
     may be introduced by an implementation
  5  the two legacy call sites that today wire all four criteria by hash
     (claim_plane_adapter, research_foundation_run) are subject to D6's wiring policy and must be
     brought into line by that policy, not by an implicit code change
  6  no historical artefact, fingerprint or result identity is rewritten
```

---

## 6. Implementation Boundary

```text
ALLOWED for a FUTURE, separately authorized implementation slice
  * verifier registry            a per-criterion lookup that answers "which verifier owns this
                                 criterion" (no new identity, no new namespace)
  * criterion verification record  the artifact produced by a criterion verifier
                                 (existing provenance shape; outcome recorded in the artefact)
  * qualification consumption update  the consumer-layer rule that maps
                                 ARTIFACT_VALID + declared verdict + verification outcome
                                 into a criterion status (D5: consumer layer first)

NOT ALLOWED (by this decision, and by the standing governance constraints)
  * contract mutation — QualificationResult schema, CriterionArtifactRef, CRITERION_STATUSES
  * identity change — DatasetIdentity, ResearchRun, EvidenceIdentityV1, ReplayManifest authority
  * replay change — replay semantics, replay authority, H03 statistical contract v2
  * threshold change — 22 bps · 17 bps · n >= 50 · net > 0
  * Claim / Certification / Candidate / Authority semantic change
  * new Human Gate, new identity namespace, new binding namespace, new status vocabulary
  * Frozen Zone change
  * any wiring performed before the governance materialization and the implementation
    authorization of this decision
```

```text
this decision FREEZES SEMANTICS ONLY. It authorizes no code.
governance-plane materialization of this decision (a governance artifact + Change Ledger row) and
an explicit implementation authorization remain separate, Human-owned acts — the same pattern that
governed the earlier R1/R2/R3A adoption.
```

---

## 7. STOP Conditions

```text
stop immediately if any of the following is required:
  STOP-1  a change to QualificationResult schema, CriterionArtifactRef or CRITERION_STATUSES
  STOP-2  a change to fingerprint, identity, binding or replay semantics
  STOP-3  a change to the H03 statistical contract v2 or any H03 artefact
  STOP-4  a new identity namespace, binding namespace or status vocabulary
  STOP-5  a new Human Gate
  STOP-6  a threshold change (22 bps / 17 bps / n >= 50 / net > 0)
  STOP-7  a Claim, Certification, Candidate or Authority semantic change
  STOP-8  a Frozen Zone change
  STOP-9  the consumer-layer rule cannot express D1 without a contract change
          (that would be a NEW decision, not a continuation of this one)
  STOP-10 a criterion that must be wired has no verifier, and its disposition has not been decided
          (the per-criterion disposition is a D6 wiring-policy item)
  STOP-11 legacy handling cannot be expressed without granting a silent canonical status to a
          legacy artifact
```

```text
document complete — STOP. No implementation follows from this document.
```

---

## Result

```text
VS-02H = COMPLETE

Created file ......... docs/system-reconstruction/12-vs02h/VS-02H-qualification-semantic-boundary-decision.md
Source diff .......... ZERO (no source, test, contract, governance, config or data change)
Wiring ............... NONE
Implementation ....... NONE
Frozen Zone .......... ZERO-DIFF
Commit ............... NOT DONE
Push ................. NOT DONE
Next Authorized Action: HUMAN REVIEW
```
