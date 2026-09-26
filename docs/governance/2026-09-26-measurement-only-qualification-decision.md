# Measurement-only Qualification (OPTION A) — Governance Decision

> **Type:** Additive governance decision (no existing rule is deleted or rewritten)
> **Date (UTC):** 2026-09-26
> **Decision ID:** `HG-MQ-OPTION-A-2026-09-26`
> **Status:** ADOPTED (Human Decision: `Qualification applicability = OPTION A — Measurement-only`)
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-unit-admission-contract-v1.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` > this document.
> This document adds a scope for units whose immutable admission `claim_boundary`
> is measurement-only; it does not modify the claim-bearing qualification semantics.

## 1. Scope

```text
Applies to: BM-EDGE-FUTURES-ROUNDTRIP-1
        and: any future Research Unit whose admission.claim_boundary begins with
             "measurement-only"
Does not apply to: claim-bearing Research Units (their qualification remains
        governed by docs/governance/2026-09-research-qualification-and-planes.md
        and the existing QualificationResult contract)
```

## 2. What measurement-only qualification proves / does not prove

```text
PROVES (and nothing more)
  · real exchange fills were observed (REAL_EXCHANGE_FILL) and formed a round trip
  · the measured economic return / directional trade edge evidence is canonically
    bound: ResearchEvidence -> ResearchResult -> ResearchRun/Sequence ->
    dataset identity + explicit dataset-identity binding -> locked Research Unit
  · the measurement was produced under the unit's frozen procedure contract
    (bm-economic-edge-roundtrip-v1) with observed cost components (fee / slippage /
    funding never UNKNOWN-filled)

DOES NOT PROVE
  · alpha, IC edge, OOS robustness or replication
  · future profitability or expected production performance
  · certification eligibility, production readiness or trading authorization

WHY IT IS NOT AN IC CLAIM
  The Claim Plane owns OOS cycle identity, sample_n (min 200 / cycle),
  min_oos_cycles = 3 and the ClaimVerdict. A measurement-only unit produces no IC
  panel, and its immutable claim_boundary states it "never restates or inherits IC
  Claim Plane semantics". Measurement evidence is measurement evidence, not alpha
  evidence (FORBIDDEN-SHORTCUTS #4 and #5 remain in force and are NOT reinterpreted).
```

## 3. Applicability and NOT_APPLICABLE semantics

```text
applicability = MEASUREMENT_ONLY
  · derived ONLY from the unit's immutable admission.claim_boundary (a verified
    artifact fact); a producer that does not find it must fail closed
    (CLAIM_BEARING_UNIT_NOT_MEASUREMENT_ONLY) and may not guess.

criterion applicability (per criterion, values APPLICABLE | NOT_APPLICABLE)
  Claim-plane criteria  oos · robustness · replication · multiplicity -> NOT_APPLICABLE
  Measurement criteria  provenance_binding · measurement_completeness ·
                        sample_sufficiency · economic_edge_threshold  -> APPLICABLE

states (fail-closed)
  criterion status : PASS | FAIL | NOT_RUN | NOT_APPLICABLE
  overall status   : QUALIFIED | NOT_QUALIFIED | NOT_RUN | BLOCKED

NOT_APPLICABLE is a CRITERION APPLICABILITY state — not a criterion result, not an
execution status, and never a PASS. NOT_RUN means "not evaluated"; it is never
promoted. BLOCKED means "governance authorization missing"; it is never a pass.
QUALIFIED requires an authorized threshold AND all applicable criteria PASS.
```

## 4. Authorized threshold — DOES NOT EXIST YET (fail-closed gate)

```text
FACT the only ADOPTED thresholds in this repository belong to other planes:
  · certification plane : config/governance.yaml certification_min_samples = 50,
                          production_min_edge_bps = 22.0
  · claim plane         : sample_n_min = 200 per cycle, min_oos_cycles = 3
FACT B2/B3 separation rule forbids a plane restating or deriving another plane's
     requirement as its own threshold.
FACT the unit's budget.valid_sample_target = 50 is the Human-approved MEASUREMENT
     CAMPAIGN target/budget (Gate 1), NOT a qualification threshold; the producer
     records it as a fact (authorized_sample_target) and never as a pass criterion.
CONSEQUENCE (this decision): sample_sufficiency and economic_edge_threshold stay
     NOT_RUN and the overall status is BLOCKED with
     MEASUREMENT_QUALIFICATION_THRESHOLD_NOT_AUTHORIZED.
NO agent may invent a threshold. The next Human Gate is:
     Measurement Qualification Threshold
```

## 5. Candidate boundary — NOT authorized by this decision

```text
FACT the canonical Candidate identity carries no qualification-plane field, and
     form_candidate() accepts ONLY a claim-plane QualificationResult whose
     qualification_status == QUALIFIED.
FACT a MeasurementQualificationResult therefore cannot form a Candidate today
     (fail-closed; verified by an explicit boundary test).
DECISION this document does NOT authorize MeasurementQualification -> Candidate.
     Enabling it requires (a) a Human Gate, and (b) an explicit candidate
     provenance field identifying the qualification plane, so downstream can never
     mistake a measurement candidate for an alpha-certified candidate.
UNTIL THEN: Candidate = NOT FORMED for measurement-only units.
```

## 6. Certification boundary — unchanged

```text
FACT Certification consumes qualification references ONLY through the claim-plane
     QualificationResultStore / verifier; a MeasurementQualificationResult is not
     resolvable there (verified by test), so it can never raise a certification
     criterion to PASS.
DECISION Certification, Production Strategy Authority, StrategyDefinition,
     StrategyDecision, TradeIntent, C07, C08, OMS/Policy/Risk/HITL, Binance and
     Mainnet semantics are UNCHANGED and remain behind their own Human Gates.
```

## 7. Non-goals and prohibitions

```text
no Claim Plane change; no synthetic ClaimVerdict / ClaimSubmission / EvaluationLedger
no claim_status or claim_verdict_fingerprint field on the measurement contract
no NOT_RUN -> PASS, no NOT_APPLICABLE -> PASS
no invented threshold, no restructured alpha statistics, no threshold reinterpretation
no automatic Candidate / Certification / Production Authority / Mainnet step
no execution measurement presented as alpha evidence
no Frozen Zone change; no REAL_TRADING_ELIGIBLE change; no funds movement
```

## 8. Implementation surface (this decision authorizes)

```text
contract : src/sigforge/contracts/measurement_qualification_result.py
producer : src/sigforge/application/measurement_qualification_producer.py
store    : src/sigforge/application/measurement_qualification_store.py
verifier : src/sigforge/application/measurement_qualification_verifier.py
tests    : tests/test_measurement_qualification.py
record   : docs/governance/CHANGE-LEDGER.md (one append-only row)
```

## 9. Unchanged open items

```text
B-3 hypothesis mapping fingerprint divergence (186f2cde… vs 1399e22d…)
B-4 design universe (BTCUSDT/ETHUSDT) vs measurement universe (SOLUSDT)
B-5 measurement-plane declaration fingerprint 6387afe9… not self-reproducible
B-6 valid_sample_target / attempt_cap cross-plane same-name different semantics
Each remains an independent governance decision; none is resolved by this document.
```

## 10. Rollback

```text
Withdrawing this decision = delete this document + its Change Ledger row + the five
implementation files listed in §8 + the persisted measurement qualification artifact.
Upstream canonical artifacts (ResearchEvidence / ResearchResult / ResearchRun /
DatasetIdentity / binding) are unaffected either way.
```
