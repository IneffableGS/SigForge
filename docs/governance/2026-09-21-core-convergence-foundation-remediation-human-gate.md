# CORE-CONVERGENCE-01 Foundation Remediation — Final Human Gate

> **Type:** Governance decision record (TYPE C/E)
>
> **Date (UTC):** 2026-09-21
>
> **decision_id:**
> `CORE-CONVERGENCE-2026-09-21-FOUNDATION-REMEDIATION-HUMAN-GATE`
>
> **Change Ledger:** `CHG-2026-09-041`
>
> **Status:** APPROVED — FINAL HUMAN GATE
>
> **Purpose:** FOUNDATION REMEDIATION SEMANTIC CLOSURE
>
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e`
>
> **Result:** READY FOR FOUNDATION REMEDIATION IMPLEMENTATION
>
> **Implementation:** NOT INCLUDED — this record materializes remediation
> semantics and authorization only.

## 1. Scope and precedence

This record continues and clarifies:

```text
CORE-CONVERGENCE-2026-09-21
CHG-2026-09-039

CORE-CONVERGENCE-2026-09-21-R2
CHG-2026-09-040
```

It resolves the two semantic blockers identified by the F01-F07 remediation
design audit:

```text
F-06 legacy strategy identity boundary
F-02 / F-03 canonical Candidate provenance carrier
```

It does not close F01-F07. Those findings remain implementation and verification
work.

Precedence remains:

```text
Accepted ADR
> architecture constitution
> development constitution
> roadmap
> this decision record
```

## 2. HG-CC01-A — Strict Legacy Isolation

### 2.1 Final decision

```text
Strict Legacy Isolation = APPROVED
Formal legacy -> canonical mapping = NOT AUTHORIZED
```

The following remain historical/legacy identifiers:

```text
strategy_id
model_version
candidate.strategy_id
evidence.model_version
```

They must not be implicitly interpreted, renamed, normalized or aliased as:

```text
CanonicalStrategyDefinition.strategy_identity
CanonicalStrategyDefinition.strategy_version
```

The following mappings are forbidden in the Canonical Foundation:

```text
candidate.strategy_id -> strategy_identity
evidence.model_version -> strategy_version
legacy strategy_id -> strategy_identity
legacy model_version -> strategy_version
```

Equality of names, strings, hashes, values, database keys or registry entries
does not establish semantic equivalence.

### 2.2 Legacy path

The existing `StrategyIntentResolver`, `trade_service`, legacy
`StrategyCandidate` and `FirstOrderCandidate` paths may continue to exist as:

```text
LEGACY / NON-CANONICAL FOUNDATION PATH
```

Canonical Foundation implementation:

```text
MUST NOT call legacy StrategyIntentResolver
MUST NOT consume legacy strategy_id as canonical identity
MUST NOT consume evidence.model_version as canonical strategy_version
MUST NOT infer canonical identity from legacy fields
```

Any future formal compatibility mapping, migration or alias requires a new
Human Gate. It may not be introduced under the name of an adapter, resolver,
normalizer, fallback or compatibility layer.

### 2.3 Canonical Definition catalog

`StrategyDefinitionRegistry` is authorized as an immutable canonical Definition
catalog and is explicitly distinct from `ProductionStrategyRegistry`.

Required interface:

```text
register(definition)
resolve(strategy_version_ref)
```

Required semantics:

```text
strategy_version_ref =
SHA-256(canonical(strategy_identity + strategy_version))

0 match
    -> fail-closed

1 match
    -> resolve successfully

same ref + same canonical payload
    -> idempotent

same ref + different canonical payload
    -> collision / fail-closed
```

Every `StrategyVersion` must deterministically resolve to exactly one
`CanonicalStrategyDefinition`. `ProductionStrategyRegistry` must not be reused
as the Definition catalog.

## 3. HG-CC01-B — Independent Candidate Provenance Binding

### 3.1 Final decision

```text
Independent Immutable External Candidate Provenance Binding = APPROVED
```

The Candidate identity remains unchanged:

```text
candidate_id == candidate_fingerprint
```

Candidate canonical payload must not contain:

```text
qualification_result_ref
evidence_identity_ref
certification_decision_ref
authority_id
strategy_decision_id
trade_intent_id
runtime metadata
volatile timestamps
```

### 3.2 CandidateProvenanceBinding

The authorized external carrier is:

```text
CandidateProvenanceBinding
```

It is an independent, immutable, deterministic and collision-safe provenance
artifact connecting:

```text
Candidate
    -> Qualification
    -> Evidence
    -> Certification
```

Its canonical fields must include at least:

```text
candidate_id
qualification_result_ref
evidence_identity_ref
certification_decision_ref
certification_decision_fingerprint
strategy_identity
strategy_version
binding_fingerprint
```

The binding identity is distinct from Candidate identity:

```text
Candidate identity != CandidateProvenanceBinding identity
```

### 3.3 Binding verification

The verifier must fail closed for missing, unknown, ambiguous, mismatched or
tampered references and must prove:

```text
binding.candidate_id == candidate.candidate_id
CertificationDecision.candidate_id == binding.candidate_id
CertificationDecision.decision_fingerprint
    == binding.certification_decision_fingerprint
QualificationResult corresponds to Candidate formation provenance
EvidenceIdentityV1 remains candidate-free
```

The canonical Candidate replaces legacy `FirstOrderCandidate` as the
Certification Foundation input. The legacy verifier may remain for the legacy
path, but is not the Canonical Foundation verifier.

## 4. Certification and StrategyDecision semantics

Certification ordering remains:

```text
Qualification
    -> Candidate
    -> Certification Evaluation
    -> CertificationDecision
    -> Certified Candidate binding
    -> Production Strategy Authority
    -> StrategyDecision
```

This record does not redefine CertificationDecision identity, does not make
Certification depend on Authority or StrategyDecision, and does not make
Certification automatically grant Production Strategy Authority.

StrategyDecision continues to use the SG-03 independent deterministic identity
and canonical payload binding:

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

Timestamps remain metadata only:

```text
decision_timestamp
created_at
recorded_at
observed_at
```

No second provenance carrier is authorized. StrategyDecision reverse provenance
must use the single canonical CandidateProvenanceBinding:

```text
StrategyDecision
    -> Production Strategy Authority
    -> CertificationDecision
    -> Candidate
    -> CandidateProvenanceBinding
    -> QualificationResult
    -> EvidenceIdentityV1
    -> Research
```

Qualification/Evidence references must not be added to StrategyDecision
canonical identity under this record.

## 5. F01-F07 implementation authorization

The following remediation work is authorized, subject to the boundaries below:

```text
F-01  StrategyDefinitionRegistry with exact-one resolution
F-02  CandidateProvenanceBinding and canonical Candidate verifier
F-03  Foundation provenance resolver and fail-closed StrategyDecision store
F-04  deterministic offline foundation fixture
F-05  foundation-only application assembly ending at StrategyDecision
F-06  strict legacy isolation; no formal mapping
F-07  CertificationDecision persistence ID/fingerprint integrity checks
```

### F-07 persistence rule

`CertificationDecisionStore.write()` must reject:

```text
computed_decision_id != supplied decision_id
computed_decision_fingerprint != supplied decision_fingerprint
malformed identity
```

Registry behavior remains:

```text
same ID + same canonical payload
    -> idempotent

same ID + different canonical payload
    -> reject
```

Certification thresholds remain unchanged:

```text
Claim Plane: 200 / 3
Economic Edge: 22bps / n>=50 / net>0
```

## 6. Foundation-only application assembly

The authorized maximum closure point is:

```text
Qualification
    -> Candidate
    -> CandidateProvenanceBinding
    -> CertificationDecision
    -> Production Strategy Authority
    -> StrategyDecision
```

The Foundation assembly must not call or create:

```text
TradeIntent
ExecutionPipeline.propose
Policy
Risk
HITL
OMS
Binance
Mainnet execution
```

## 7. F04 offline proof

An offline deterministic fixture is authorized solely to prove the Foundation
chain. It must not be represented as a historical production instance and must
not write a production registry entry.

Allowed:

```text
temporary append-only store
in-memory construction
offline deterministic fixture
foundation-only integration test
```

Forbidden:

```text
production Candidate creation
production Certification creation
production Authority population
production StrategyDecision creation
REAL_TRADING_ELIGIBLE promotion
```

## 8. Dependency order

The recommended implementation order is:

```text
F06
  -> F01
  -> F02
  -> F07
  -> F03
  -> F05
  -> F04
```

`F01` and `F07` may be implemented in parallel after the F06 isolation seam is
respected.

## 9. Absolute non-authorization

This Human Gate does not authorize:

```text
C06 StrategyDecision -> TradeIntent
C07 bypass closure
C08 production mainline E2E proof
TradeIntent production wiring
execution/OMS/HITL/Policy/Risk changes
Binance or Mainnet execution
REAL_TRADING_ELIGIBLE
production certification
production Authority population
production strategy registry population
Frozen Zone modification
legacy -> canonical implicit mapping
```

## 10. Governance preservation

This record is append-only governance history and does not rewrite or delete
`CHG-2026-09-039` or `CHG-2026-09-040`.

```text
CORE-CONVERGENCE-01 is NOT YET CLOSED.
Status after this gate:
READY FOR FOUNDATION REMEDIATION IMPLEMENTATION
```

