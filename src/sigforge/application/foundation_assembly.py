"""Offline-only C02-C05 foundation assembly ending at StrategyDecision."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sigforge.application.candidate_formation import form_candidate
from sigforge.application.candidate_provenance import (
    CandidateProvenanceBinding,
    CandidateProvenanceBindingStore,
)
from sigforge.application.candidate_registry import CandidateRegistry
from sigforge.application.decision_store import DecisionStore
from sigforge.application.production_strategy_authority import (
    ProductionStrategyAuthority,
)
from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.application.strategy_engine.contract import StrategyAction, StrategyDecision
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition


class FoundationAssemblyError(RuntimeError):
    """Fail-closed foundation assembly error."""


@dataclass(frozen=True)
class FoundationAssemblyResult:
    candidate: Any
    certification_decision: CertificationDecision
    binding: CandidateProvenanceBinding
    authority: Any
    strategy_decision: StrategyDecision


def assemble_foundation(
    *,
    qualification_result: QualificationResult,
    evidence_identity: EvidenceIdentityV1,
    strategy_definition: CanonicalStrategyDefinition,
    qualification_store: Any,
    candidate_registry: CandidateRegistry,
    certification_decision: CertificationDecision,
    decision_store: DecisionStore,
    binding_store: CandidateProvenanceBindingStore,
    authority: ProductionStrategyAuthority,
    strategy_decision_store: StrategyDecisionStore,
    effective_from: datetime,
    expires_at: datetime,
    granted_by: str,
    strategy_decision: StrategyDecision | None = None,
) -> FoundationAssemblyResult:
    """Materialize one non-production foundation chain.

    The caller supplies explicit temporary/in-memory stores. This seam has no
    execution imports and deliberately stops after StrategyDecision.
    """

    try:
        candidate = form_candidate(
            qualification_result,
            evidence_identity=evidence_identity,
            strategy_definition=strategy_definition,
            qualification_store=qualification_store,
        )
        candidate = candidate_registry.register(candidate)
        if certification_decision.candidate_id != candidate.candidate_id:
            raise FoundationAssemblyError("CERTIFICATION_CANDIDATE_MISMATCH")
        decision_store.write(certification_decision, _decision_target(decision_store))
        certification_decision = decision_store.find_by_ref(
            certification_decision.decision_id
        )
        binding = CandidateProvenanceBinding.build(
            candidate=candidate,
            qualification_result=qualification_result,
            evidence_identity=evidence_identity,
            certification_decision=certification_decision,
            strategy_definition=strategy_definition,
        )
        binding = binding_store.write(binding)
        authority_record = authority.grant(
            candidate=candidate,
            decision=certification_decision,
            strategy_definition=strategy_definition,
            effective_from=effective_from,
            expires_at=expires_at,
            granted_by=granted_by,
        )
        if strategy_decision is None:
            strategy_decision = StrategyDecision(
                action=StrategyAction.HOLD,
                authority_id=authority_record.authority_id,
                candidate_id=candidate.candidate_id,
                certification_decision_ref=certification_decision.decision_id,
                certification_decision_fingerprint=certification_decision.decision_fingerprint,
                strategy_identity=strategy_definition.strategy_identity,
                strategy_version=strategy_definition.strategy_version,
                decision_reason="foundation offline proof",
                decision_timestamp=datetime.now(timezone.utc),
            )
        strategy_decision_store.write(strategy_decision)
    except FoundationAssemblyError:
        raise
    except Exception as exc:  # noqa: BLE001 - assembly is fail-closed
        raise FoundationAssemblyError("FOUNDATION_ASSEMBLY_FAILED") from exc
    return FoundationAssemblyResult(
        candidate=candidate,
        certification_decision=certification_decision,
        binding=binding,
        authority=authority_record,
        strategy_decision=strategy_decision,
    )


def _decision_target(store: DecisionStore):
    """Use a deterministic temporary target owned by the supplied store."""

    roots = getattr(store, "_roots", ())
    if not roots:
        raise FoundationAssemblyError("DECISION_STORE_TARGET_UNAVAILABLE")
    root = roots[0]
    from pathlib import Path

    return Path(root) / "certification_decision.json"
