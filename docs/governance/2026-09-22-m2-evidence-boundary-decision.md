# HG-M2 Evidence Boundary Decision

**Decision ID:** `HG-M2-EVIDENCE-BOUNDARY-2026-09-22`  
**Status:** APPROVED DESIGN / IMPLEMENTATION NOT AUTHORIZED  
**Human Gate:** HG-M2-E01 through HG-M2-E04  
**Scope:** Research Evidence design and migration boundary only.

## Decisions

1. Research-only Evidence is allowed as an independent contract.
2. `research_result_id` and ResearchResult fingerprint are mandatory provenance anchors.
3. QualificationResult may be persisted before Candidate formation and remains governed by the existing qualification producer.
4. Existing Candidate-bound EvidencePackage remains unchanged; research-only evidence must not enter Certification.

## Canonical separation

```text
ResearchResult
  → ResearchEvidence
  → QualificationResult
  → Candidate
  → Candidate-bound EvidencePackage
  → Certification
```

`ResearchEvidence` is not an EvidencePackage alias and carries no Candidate,
Certification, Production Authority, TradeIntent, or Execution identity.

## Closed findings

- `CONFLICT-02` is resolved by separating ResearchEvidence from the existing
  Candidate-bound EvidencePackage.
- `UNKNOWN-04` is resolved by requiring explicit `research_result_id`; run +
  trace lookup is not an identity rule.

## Non-authorizations

- No EvidencePackage schema/fingerprint change.
- No Candidate, Certification, Production Authority, StrategyDecision,
  TradeIntent, Execution, Binance, Mainnet, Collector, Scheduler, or
  `run_validation()` change.

## Evidence

- `src/sigforge/contracts/evidence_package.py`
- `src/sigforge/contracts/research_result.py`
- `src/sigforge/application/research_result_store.py`
- `src/sigforge/application/research_result_evidence.py`
- `src/sigforge/application/qualification_result_producer.py`
- `src/sigforge/application/candidate_formation.py`
- `docs/superpowers/specs/2026-09-22-m2-evidence-boundary-design.md`

No implementation commit or runtime artifact is authorized by this record.
