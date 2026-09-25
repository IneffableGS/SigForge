# CORE-CONVERGENCE-R2 — FINAL 3 SEMANTIC HUMAN GATES

> **Type:** Governance decision record (TYPE C)
>
> **Decision ID:** `CORE-CONVERGENCE-2026-09-21-R2`
>
> **Date (UTC):** 2026-09-21
>
> **Status:** APPROVED — final semantic gates for CORE-CONVERGENCE C02-C05
>
> **Precedence:** Accepted ADR > architecture constitution > development
> constitution > roadmap > this decision record.

## 1. Scope

This record materializes the three semantic decisions required before
CORE-CONVERGENCE-01 implementation:

```text
SG-01 EvidenceIdentityV1
SG-02 Canonical Strategy Definition
SG-03 StrategyDecision Identity / Timestamp Semantics
```

This record is governance materialization only. It does not implement C02-C05,
create registries or runtime artifacts, or authorize C06-C08.

## 2. SG-01 — EvidenceIdentityV1

Evidence identity is upstream of Candidate and independent from Candidate:

```text
Research / Evidence substrate
    -> EvidenceIdentityV1
    -> QualificationResult
    -> Candidate
```

The following are forbidden as canonical EvidenceIdentityV1 dependencies:

```text
candidate_id
candidate_fingerprint
qualification_result_ref
certification_ref
authority_id
strategy_decision_id
trade_intent_id
runtime metadata
volatile timestamps
```

`EvidencePackage.evidence_fingerprint` remains the sealed package identity.
This decision does not redefine or merge it with `EvidenceIdentityV1`.

EvidenceIdentityV1 canonical semantics must be derived from existing HG-13 /
Evidence substrate identity inputs and must be deterministic and replay-stable.
The semantic payload must be able to represent:

```text
evidence provenance
research-run / research-unit provenance
evidence subject / scope
underlying data snapshot / dataset provenance
evidence generation / methodology identity
evidence content / semantic fingerprint
producer contract identity / version
```

These are semantic requirements, not permission to invent unsupported business
fields. The implementation must reuse repository evidence and stop if the
existing substrate cannot represent one of them without semantic invention.

## 3. SG-02 — Canonical Strategy Definition

The canonical direction is:

```text
Canonical Strategy Definition
    -> strategy_identity
    -> strategy_version
    -> Candidate
```

`StrategyHypothesis`, `ExperimentalStrategyDefinition`,
`ProductionStrategyRegistry`, `hypothesis_id`, `strategy_id`, `model_version`
and `feature_version` are not automatically canonical equivalents.

The canonical definitions are:

```text
strategy_identity
    = immutable strategy-definition lineage identity

strategy_version
    = explicit immutable version reference
      + strategy-definition identity
```

Every StrategyVersion must deterministically resolve to exactly one Strategy
Definition. The canonical Strategy Definition must represent, at minimum:

```text
strategy definition identity
strategy lineage identity
version
strategy logic / decision definition
strategy parameters
feature dependency identity
model dependency identity (when applicable)
definition contract version
```

The following are excluded from Strategy Definition identity:

```text
runtime process state
OMS state
HITL state
account balance
order state
current timestamp
```

Strategy identity is not `model_version`, `feature_version` or `hypothesis_id`
unless a later canonical mapping explicitly establishes that relationship.

## 4. SG-03 — StrategyDecision Identity

StrategyDecision has an independent deterministic identity:

```text
strategy_decision_id
    = SHA-256(canonical StrategyDecision payload)
```

The canonical payload must bind, at minimum:

```text
Production Strategy Authority
Candidate
CertificationDecision
strategy_identity
strategy_version
decision inputs
decision outcome
decision context
```

The payload must be deterministic, canonicalizable, replay-stable and
immutable. Candidate identity and StrategyDecision identity remain distinct;
one Candidate may produce multiple StrategyDecisions.

## 5. Timestamp semantics

StrategyDecision timestamps are historical metadata and are excluded from the
canonical identity payload:

```text
decision_timestamp
created_at
recorded_at
observed_at
```

Therefore:

```text
same canonical decision
+ different recording timestamp
= same strategy_decision_id
```

Different canonical decision content produces a different
`strategy_decision_id`.

## 6. Combined invariant

The governed mainline and reverse provenance are:

```text
Research
    -> EvidenceIdentityV1
    -> QualificationResult
    -> Candidate
    -> CertificationDecision
    -> Production Strategy Authority
    -> StrategyDecision
```

```text
StrategyDecision
    -> Production Strategy Authority
    -> CertificationDecision
    -> Candidate
    -> QualificationResult
    -> EvidenceIdentityV1
    -> Research
```

## 7. Boundaries and unchanged semantics

R2 does not revoke C02-C05 authorization from
`CORE-CONVERGENCE-2026-09-21`. It freezes the three previously unresolved
implementation semantics required by that authorization.

The following remain unchanged:

```text
22 bps
n >= 50
claim plane n >= 200
min_oos_cycles >= 3
Frozen Zone
fail-closed principle
Research != Execution
C06-C08 authorization boundary
REAL_TRADING_ELIGIBLE
```

No Certification expiry/revocation source is created by this record.

## 8. Implementation boundary

The following remain forbidden in this R2 task:

```text
Candidate Registry implementation
Certification implementation
Authority Registry implementation
StrategyDecision implementation
EvidenceIdentityV1 implementation
Strategy Definition implementation
registry artifacts
runtime artifacts
production data or governance-evidence writes
```

Those activities belong to the separately authorized
`CORE-CONVERGENCE-01 — C02→C05 FOUNDATION IMPLEMENTATION` task.

## 9. Governance preservation

This record is append-only. It clarifies and freezes the unresolved semantics
identified after `CORE-CONVERGENCE-2026-09-21`; it does not rewrite or delete
that historical decision or any higher-precedence governance record.
