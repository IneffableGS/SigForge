# CORE-CONVERGENCE Final Human Gate — Governance Decision

> **Type:** Governance decision record (TYPE C/E/F authorization)
>
> **Date (UTC):** 2026-09-21
>
> **decision_id:** CORE-CONVERGENCE-2026-09-21
>
> **Change Ledger:** CHG-2026-09-039
>
> **Status:** APPROVED — Final Human Gate, task-issued authorization
>
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e`
>
> **Implementation:** NOT INCLUDED — this record materializes semantics and
> authorization only; C02-C05 implementation is a separate follow-up task.
>
> **Precedence:** Accepted ADR > architecture constitution > development
> constitution > roadmap > this decision record.

## 1. Scope

This record materializes the final semantic and authorization decisions for the
CORE-CONVERGENCE chain:

```text
Research
  -> Evidence
  -> Qualification
  -> Candidate
  -> Certification Evaluation
  -> CertificationDecision
  -> Certified Candidate binding
  -> Production Strategy Authority
  -> StrategyDecision
```

It authorizes governance semantics and the following future implementation
scope:

```text
C02 Candidate Registry
C03 Certification canonicalization / lifecycle
C04 Production Strategy Authority registry and runtime assembly
C05 StrategyDecision canonicalization
```

It does not implement any of those capabilities and does not authorize C06,
C07, or C08.

## 2. Decision A — Candidate-free Evidence Identity

Evidence must have an identity independent of Candidate:

```text
Evidence Identity
    -> Qualification
    -> Candidate
```

The Evidence identity must not depend on:

```text
candidate_id
qualification_result_ref
certification_ref
authority_id
strategy_decision_id
trade_intent_id
runtime metadata
volatile timestamps
```

The current `EvidencePackage.evidence_fingerprint` remains the sealed package
identity and is not redefined by this record. A future `EvidenceIdentityV1`
contract must be derived from the existing HG-13 / Evidence substrate, must be
deterministic and replay-stable, and must not recreate the Candidate ↔ Evidence
circular dependency.

This decision authorizes the architecture invariant, not a premature freezing
of every EvidenceIdentityV1 field.

## 3. Decision B — Candidate ID and Fingerprint

Candidate identity is content-addressed:

```text
candidate_id == candidate_fingerprint
candidate_id = SHA-256(canonical Candidate identity/content payload)
```

The Candidate payload must exclude Qualification references, Certification,
Authority, StrategyDecision, TradeIntent, Order, runtime metadata and volatile
timestamps.

Registry collision rules are:

```text
same candidate_id + same canonical payload
    -> idempotent

same candidate_id + different canonical payload
    -> FAIL-CLOSED

missing / malformed identity
    -> REJECT

ambiguous canonical provenance
    -> FAIL-CLOSED
```

## 4. Decision C — Strategy Identity and Version

```text
strategy_identity
    = immutable strategy-definition identity

strategy_version
    = explicit version reference
      + strategy-definition identity
```

Candidate must bind both values. `strategy_id`, `model_version`,
`feature_version` and `strategy_version` are not interchangeable by naming
alone; the implementation design must provide a canonical mapping.

Strategy-definition changes ordinarily create a new StrategyVersion and,
therefore, a new Candidate. Risk, execution and runtime configuration remain
outside Candidate identity unless a later approved contract proves that a
configuration is part of the immutable strategy definition.

## 5. Decision D — Governance Authorization

The following prior non-decisions are superseded within the
CORE-CONVERGENCE scope:

```text
OD-1 Candidate Registry persistence
    -> AUTHORIZED

OD-3 Production Strategy Authority registry population
    -> AUTHORIZED

OD-3 Production Strategy Authority runtime assembly
    -> AUTHORIZED
```

Authorization is limited to the C02-C05 scope described in this record.
Certification does not automatically grant Production Strategy Authority.

## 6. Decision D5 — Certification Ordering

The canonical ordering is:

```text
Qualification
    -> Candidate formation
    -> Certification Evaluation
    -> CertificationDecision
    -> Certified Candidate binding
    -> Production Strategy Authority
    -> StrategyDecision
```

This resolves the distinction between:

```text
Candidate formation
```

and:

```text
CertificationDecision -> Certified Candidate binding
```

The existing Constitution wording is amended minimally in the development
constitution so that `Candidate -> Certification` is expressed as
`Candidate -> Certification Evaluation -> CertificationDecision -> Certified
Candidate binding`.

## 7. Decision E — Qualification Relationship

```text
QualificationResult
    = formation prerequisite
      + provenance
      + historical qualification judgment
```

Qualification is not Candidate identity and is not Certification.

QualificationResult regeneration does not mechanically create a new Candidate:

- metadata-only changes do not change Candidate identity;
- a changed qualification judgment creates new Qualification provenance;
- Candidate identity changes only when the Candidate canonical identity/content
  changes.

## 8. Decision F — Candidate Lifecycle

Candidate has an independent lifecycle:

```text
FORMED
INVALID
RETIRED
```

`FORMED` requires a valid QualificationResult, valid Candidate identity and
valid canonical provenance.

`INVALID` preserves Candidate identity while recording that the Candidate no
longer satisfies Candidate-plane validity prerequisites. It is not
Certification revocation or Authority revocation.

`RETIRED` means the Candidate is no longer a new-process input while all
historical artifacts remain retained.

Certification and Authority states such as `CERTIFIED`, `REVOKED`,
`EXPIRED` and `ACTIVE` do not belong to Candidate lifecycle.

## 9. Decision G — Production Strategy Authority

```text
CertificationDecision
        -> Production Strategy Authority
        -> StrategyDecision
```

Authority is an independent, human-authorized production binding that permits
an eligible Candidate / Strategy Version to be consumed by StrategyDecision.
It is not a CertificationDecision alias.

The binding must be able to prove:

```text
authority identity
candidate identity
certification decision reference
certification decision fingerprint
strategy identity
strategy version
effective_from
expires_at
status
integrity fingerprint
```

The lifecycle remains:

```text
ACTIVE
SUPERSEDED
REVOKED
```

`EXPIRED` is derived from the validity window. `SUSPENDED` and `RETIRED` are
not added by this decision.

Certification invalidity, revocation, expiry, Candidate mismatch or Strategy
Version mismatch makes the Authority unusable as an ACTIVE production binding.
The Authority path is fail-closed.

## 10. Decision H — StrategyDecision

StrategyDecision has an independent deterministic identity:

```text
strategy_decision_id
    = canonical StrategyDecision payload fingerprint
```

The canonical payload must bind, at minimum:

```text
authority
candidate
certification
strategy_identity
strategy_version
decision inputs
decision outcome
decision context
```

Timestamp inclusion must follow the future canonical decision contract and must
not introduce non-replayable runtime noise.

StrategyDecision is immutable historical fact. Same-content replay is
idempotent; a different decision is a new StrategyDecision.

One Candidate may produce multiple StrategyDecisions for different market
contexts, decision times, signals, directions or outcomes. Therefore:

```text
Candidate identity != StrategyDecision identity
```

The required reverse provenance is:

```text
StrategyDecision
    -> Production Strategy Authority
    -> CertificationDecision
    -> Candidate
    -> Qualification
    -> Evidence
    -> Research
```

## 11. Implementation Boundary

Authorized future implementation scope:

```text
C02 Candidate Registry
C03 Certification canonicalization / lifecycle
C04 Production Strategy Authority registry and runtime assembly
C05 StrategyDecision canonicalization
```

Not authorized by this record:

```text
C06 StrategyDecision -> Production TradeIntent
C07 bypass closure
C08 production mainline E2E proof
```

No C06 shortcut may be introduced for C02-C05 tests or runtime assembly.

## 12. Rejected Shortcuts

This decision does not authorize:

```text
Candidate = Certification
Certification = Authority
Authority = StrategyDecision
StrategyDecision = TradeIntent
Candidate = random UUID
Evidence identity depending on Candidate
Qualification bypass
silent registry overwrite
legacy model as canonical Candidate authority
```

## 13. Evidence References

- [`src/sigforge/contracts/evidence_package.py`](../../src/sigforge/contracts/evidence_package.py)
- [`src/sigforge/application/evidence_binding.py`](../../src/sigforge/application/evidence_binding.py)
- [`src/sigforge/contracts/qualification_result.py`](../../src/sigforge/contracts/qualification_result.py)
- [`src/sigforge/application/production_strategy_registry.py`](../../src/sigforge/application/production_strategy_registry.py)
- [`src/sigforge/application/strategy_engine/contract.py`](../../src/sigforge/application/strategy_engine/contract.py)
- [`docs/governance/2026-09-16-certification-authority-consolidation.md`](2026-09-16-certification-authority-consolidation.md)
- [`docs/governance/2026-09-19-dec-certauth-section-10-evidence-package-canonical-binding-spec.md`](2026-09-19-dec-certauth-section-10-evidence-package-canonical-binding-spec.md)
- [`docs/governance/2026-09-20-notification-human-gate-decision.md`](2026-09-20-notification-human-gate-decision.md)

## 14. Rollback and Supersession

This record is append-only governance history. It must not be deleted or
rewritten to change meaning. A future Human Gate may supersede it with a new
decision record and Change Ledger row.

The Constitution amendment and this record must be reverted or superseded
together if a higher-precedence ADR changes the architecture.

## 15. Human Gate Statement

```text
This decision authorizes governance semantics and C02-C05 implementation scope.
It does not implement C02-C05.
It does not authorize C06-C08.
It does not modify the Frozen Zone.
```

