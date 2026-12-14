"""Reverse provenance closure for the C02-C05 foundation."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from sigforge.application.candidate_provenance import (
    CandidateProvenanceBinding,
    CandidateProvenanceBindingStore,
    verify_candidate_provenance_binding,
)
from sigforge.application.candidate_registry import CandidateRegistry
from sigforge.application.candidate_registry import CandidateLifecycleStore
from sigforge.application.decision_store import DecisionStore
from sigforge.application.evidence_identity_store import (
    EvidenceIdentityStore,
    EvidenceIdentityStoreError,
)
from sigforge.application.production_strategy_registry import (
    ProductionStrategyRegistry,
    ProductionStrategyRegistryError,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.research_run_store import verify_run_binding
from sigforge.application.strategy_definition_registry import StrategyDefinitionRegistry
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.contracts.canonical_serialization import fingerprint


class FoundationProvenanceError(RuntimeError):
    """Reverse provenance cannot be proven; callers must fail closed."""


@dataclass(frozen=True)
class FoundationProvenance:
    strategy_decision: Any
    authority: Any
    certification_decision: CertificationDecision
    candidate: Candidate
    binding: CandidateProvenanceBinding
    qualification_result: QualificationResult
    evidence_identity: EvidenceIdentityV1
    research_run: Any
    sequence: Any
    candidate_lifecycle: Any | None = None
    ok: bool = True


class FoundationProvenanceResolver:
    """Resolve every canonical foundation hop without legacy aliases."""

    def __init__(
        self,
        *,
        authority_registry: ProductionStrategyRegistry,
        decision_store: DecisionStore,
        candidate_registry: CandidateRegistry,
        binding_store: CandidateProvenanceBindingStore,
        qualification_store: QualificationResultStore,
        evidence_identities: Mapping[str, EvidenceIdentityV1] | EvidenceIdentityStore,
        research_run_store: Any,
        strategy_definition_registry: StrategyDefinitionRegistry | None = None,
        candidate_lifecycle_store: CandidateLifecycleStore | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.authority_registry = authority_registry
        self.decision_store = decision_store
        self.candidate_registry = candidate_registry
        self.binding_store = binding_store
        self.qualification_store = qualification_store
        self.evidence_identities = evidence_identities
        self.research_run_store = research_run_store
        self.strategy_definition_registry = strategy_definition_registry
        self.candidate_lifecycle_store = candidate_lifecycle_store
        self._clock = clock

    def resolve(self, strategy_decision: Any) -> FoundationProvenance:
        computed_decision_id = fingerprint(strategy_decision.canonical_payload())
        if computed_decision_id != strategy_decision.strategy_decision_id:
            raise FoundationProvenanceError("STRATEGY_DECISION_ID_TAMPERED")
        if strategy_decision.strategy_decision_fingerprint != computed_decision_id:
            raise FoundationProvenanceError("STRATEGY_DECISION_FINGERPRINT_TAMPERED")
        authority_id = str(getattr(strategy_decision, "authority_id", "") or "")
        if not authority_id:
            raise FoundationProvenanceError("AUTHORITY_REF_MISSING")
        now = self._clock() if self._clock is not None else None
        try:
            authority = self.authority_registry.find_by_authority_id(authority_id, now=now)
        except ProductionStrategyRegistryError as exc:
            raise FoundationProvenanceError(str(exc)) from exc
        if authority.candidate_id != strategy_decision.candidate_id:
            raise FoundationProvenanceError("AUTHORITY_CANDIDATE_MISMATCH")
        if authority.strategy_identity != strategy_decision.strategy_identity:
            raise FoundationProvenanceError("AUTHORITY_STRATEGY_IDENTITY_MISMATCH")
        if authority.strategy_version != strategy_decision.strategy_version:
            raise FoundationProvenanceError("AUTHORITY_STRATEGY_VERSION_MISMATCH")
        if (
            authority.certification_decision_ref
            != strategy_decision.certification_decision_ref
            or authority.certification_decision_fingerprint
            != strategy_decision.certification_decision_fingerprint
        ):
            raise FoundationProvenanceError("AUTHORITY_CERTIFICATION_MISMATCH")

        try:
            certification = self.decision_store.find_by_ref(
                authority.certification_decision_ref
            )
            candidate = self.candidate_registry.find_by_id(authority.candidate_id)
            binding = self.binding_store.find_by_candidate_id(candidate.candidate_id)
            qualification = self.qualification_store.find_by_id(
                binding.qualification_result_ref
            )
        except Exception as exc:  # noqa: BLE001 - all missing refs fail closed
            raise FoundationProvenanceError("FOUNDATION_REF_UNRESOLVABLE") from exc
        candidate_lifecycle = None
        if self.candidate_lifecycle_store is not None:
            try:
                candidate_lifecycle = self.candidate_lifecycle_store.current(
                    candidate.candidate_id
                )
            except Exception as exc:  # noqa: BLE001
                raise FoundationProvenanceError(
                    "CANDIDATE_LIFECYCLE_UNRESOLVABLE"
                ) from exc
            if candidate_lifecycle.status != "FORMED":
                raise FoundationProvenanceError(
                    f"CANDIDATE_LIFECYCLE:{candidate_lifecycle.status}"
                )

        try:
            if isinstance(self.evidence_identities, EvidenceIdentityStore):
                evidence = self.evidence_identities.find_by_id(
                    binding.evidence_identity_ref
                )
            else:
                evidence = self.evidence_identities.get(binding.evidence_identity_ref)
        except EvidenceIdentityStoreError as exc:
            raise FoundationProvenanceError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - canonical loader fails closed
            raise FoundationProvenanceError("EVIDENCE_IDENTITY_NOT_FOUND") from exc
        if evidence is None:
            raise FoundationProvenanceError("EVIDENCE_IDENTITY_NOT_FOUND")
        if self.strategy_definition_registry is None:
            raise FoundationProvenanceError("STRATEGY_DEFINITION_REGISTRY_MISSING")
        try:
            definition = self.strategy_definition_registry.resolve_identity_version(
                candidate.strategy_identity, candidate.strategy_version
            )
        except Exception as exc:  # noqa: BLE001
            raise FoundationProvenanceError(
                "STRATEGY_DEFINITION_UNRESOLVABLE"
            ) from exc
        verdict = verify_candidate_provenance_binding(
            candidate=candidate,
            binding=binding,
            qualification_result=qualification,
            evidence_identity=evidence,
            certification_decision=certification,
            strategy_definition=definition,
        )
        if not verdict.ok:
            raise FoundationProvenanceError(
                "CANDIDATE_PROVENANCE_INVALID:" + ",".join(verdict.reasons)
            )
        try:
            research_run = self.research_run_store.find_run(evidence.research_run_id)
            sequence = self.research_run_store.load_sequence(evidence.sequence_id)
            ok, reasons = verify_run_binding(research_run, sequence)
        except Exception as exc:  # noqa: BLE001
            raise FoundationProvenanceError("RESEARCH_PROVENANCE_UNRESOLVABLE") from exc
        if not ok:
            raise FoundationProvenanceError(
                "RESEARCH_PROVENANCE_INVALID:" + ",".join(reasons)
            )
        if (
            research_run.research_run_id != evidence.research_run_id
            or research_run.run_fingerprint != evidence.run_fingerprint
            or sequence.sequence_id != evidence.sequence_id
            or sequence.sequence_fingerprint != evidence.sequence_fingerprint
        ):
            raise FoundationProvenanceError("EVIDENCE_RESEARCH_MISMATCH")
        return FoundationProvenance(
            strategy_decision=strategy_decision,
            authority=authority,
            certification_decision=certification,
            candidate=candidate,
            binding=binding,
            qualification_result=qualification,
            evidence_identity=evidence,
            research_run=research_run,
            sequence=sequence,
            candidate_lifecycle=candidate_lifecycle,
        )
