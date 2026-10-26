"""Data-layer research eligibility evaluator + admission producer (C-L1-04 / C-L1-10).

Pure, fail-closed, side-effect free:

    DatasetTruth x ResearchRequirement -> EligibilityVerdict -> admission

Nothing here re-derives identity, provider or state: it consumes the references
the caller already established. Every unknown that a requirement actually asks
about is INELIGIBLE, never "probably fine".
"""

from __future__ import annotations

from collections.abc import Sequence

from sigforge.contracts.dataset_state import IntegrityStatus, LifecycleState
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.research_eligibility import (
    EligibilityStatus,
    EligibilityVerdict,
    ResearchDataAdmission,
)
from sigforge.contracts.research_data_requirement import (
    ANY_PROVIDER,
    ByteIdentityRequirement,
    OrderingRequirement,
    ResearchRequirement,
    SealRequirement,
)

REASON_STATE_MISSING = "DATASET_STATE_MISSING"
REASON_INTEGRITY_INVALID = "DATASET_INTEGRITY_INVALID"
REASON_SEAL_NOT_SATISFIED = "SEAL_NOT_SATISFIED"
REASON_PARTIAL_NOT_ACCEPTED = "PARTIAL_DATASET_NOT_ACCEPTED"
REASON_UNSEALED_NOT_ACCEPTED = "UNSEALED_DATASET_NOT_ACCEPTED"
REASON_GAP_NOT_ACCEPTED = "GAP_ABOVE_REQUIREMENT"
REASON_ORDERING_UNKNOWN = "ORDERING_STATUS_UNKNOWN"
REASON_ORDERING_NOT_MONOTONIC = "ORDERING_NOT_MONOTONIC"
REASON_ORDERING_DUPLICATES = "ORDERING_DUPLICATES_PRESENT"
REASON_PROVIDER_UNKNOWN = "PROVIDER_UNKNOWN"
REASON_PROVIDER_MISMATCH = "PROVIDER_MISMATCH"
REASON_PROVENANCE_MISSING = "PROVENANCE_MISSING"
REASON_FALLBACK_WITHOUT_PROVENANCE = "FALLBACK_WITHOUT_PROVENANCE"
REASON_BYTE_IDENTITY_MISSING = "BYTE_IDENTITY_MISSING"
REASON_CLOCK_UNKNOWN = "CLOCK_SEMANTICS_UNKNOWN"
REASON_CLOCK_MISMATCH = "CLOCK_SEMANTICS_MISMATCH"
REASON_SCHEMA_UNKNOWN = "SCHEMA_UNKNOWN"
REASON_SCHEMA_MISMATCH = "SCHEMA_MISMATCH"
REASON_NORMALIZATION_UNKNOWN = "NORMALIZATION_VERSION_UNKNOWN"
REASON_NORMALIZATION_MISMATCH = "NORMALIZATION_VERSION_MISMATCH"
REASON_COMPLETENESS_UNKNOWN = "COMPLETENESS_UNKNOWN"
REASON_COMPLETENESS_LOW = "COMPLETENESS_BELOW_REQUIREMENT"
REASON_REPLAY_BINDING_MISSING = "REPLAY_BINDING_MISSING"
REASON_CLOSED_CANDLES_UNPROVEN = "CLOSED_CANDLES_UNPROVEN"
REASON_REQUIREMENT_MISSING = "RESEARCH_REQUIREMENT_MISSING"

#: Q-03: an existing LOCK without a ResearchRequirement can never be admitted.
ABSENT_REQUIREMENT_ID = "RESEARCH_REQUIREMENT_ABSENT"

CONSTRAINT_PARTIAL_ACCEPTED = "PARTIAL_DATASET_ACCEPTED"
CONSTRAINT_UNSEALED_ACCEPTED = "UNSEALED_DATASET_ACCEPTED"
CONSTRAINT_GAPS_ACCEPTED = "GAPS_ACCEPTED"

_PRE_AUDIT = (LifecycleState.ACQUIRED, LifecycleState.NORMALIZED)


def evaluate_eligibility(
    *,
    truth: DatasetTruth,
    requirement: ResearchRequirement | None,
) -> EligibilityVerdict:
    """Combine Dataset Truth with the unit's requirement (HG-L1-1).

    ``requirement=None`` is the Q-03 case (a historical LOCK that never declared
    a requirement): INELIGIBLE, never a default conservative requirement.
    """
    if requirement is None:
        return EligibilityVerdict(
            dataset_ref=truth.dataset_ref,
            requirement_id=ABSENT_REQUIREMENT_ID,
            status=EligibilityStatus.INELIGIBLE,
            reasons=(REASON_REQUIREMENT_MISSING,),
        )

    reasons: list[str] = []
    constraints: list[str] = []

    state = truth.state_record
    if state is None:
        reasons.append(REASON_STATE_MISSING)
    else:
        if state.integrity is IntegrityStatus.INVALID:
            reasons.append(REASON_INTEGRITY_INVALID)

        if requirement.required_seal is SealRequirement.SEALED_REQUIRED:
            if not state.is_sealed:
                reasons.append(REASON_SEAL_NOT_SATISFIED)
            elif state.qualifiers.partial:
                reasons.append(REASON_PARTIAL_NOT_ACCEPTED)
        elif requirement.required_seal is SealRequirement.PARTIAL_ALLOWED:
            if state.qualifiers.unsealed:
                reasons.append(REASON_UNSEALED_NOT_ACCEPTED)
            elif state.qualifiers.partial:
                constraints.append(CONSTRAINT_PARTIAL_ACCEPTED)
        else:  # UNSEALED_ALLOWED
            if state.qualifiers.unsealed:
                constraints.append(CONSTRAINT_UNSEALED_ACCEPTED)
            if state.qualifiers.partial:
                constraints.append(CONSTRAINT_PARTIAL_ACCEPTED)

        if state.qualifiers.gapped:
            if requirement.gaps_tolerated:
                constraints.append(CONSTRAINT_GAPS_ACCEPTED)
            else:
                reasons.append(REASON_GAP_NOT_ACCEPTED)

        if requirement.required_ordering is OrderingRequirement.MONOTONIC_REQUIRED:
            if state.lifecycle in _PRE_AUDIT:
                reasons.append(REASON_ORDERING_UNKNOWN)
            elif any(r.startswith("MONOTONICITY_VIOLATIONS") for r in state.reasons):
                reasons.append(REASON_ORDERING_NOT_MONOTONIC)
            elif any(r.startswith("DUPLICATE_TS") for r in state.reasons):
                reasons.append(REASON_ORDERING_DUPLICATES)

    if requirement.required_provider != ANY_PROVIDER:
        if truth.provider_id is None:
            reasons.append(REASON_PROVIDER_UNKNOWN)
        elif truth.provider_id != requirement.required_provider:
            reasons.append(REASON_PROVIDER_MISMATCH)

    if requirement.required_provenance and truth.acquisition_manifest_ref is None:
        reasons.append(REASON_PROVENANCE_MISSING)
    if truth.fallback_from and truth.acquisition_manifest_ref is None:
        reasons.append(REASON_FALLBACK_WITHOUT_PROVENANCE)

    if (
        requirement.required_byte_identity
        is ByteIdentityRequirement.BYTE_IDENTITY_REQUIRED
        and not truth.has_byte_identity
    ):
        reasons.append(REASON_BYTE_IDENTITY_MISSING)

    if requirement.required_clock_semantics is not None:
        if truth.clock_semantics is None:
            reasons.append(REASON_CLOCK_UNKNOWN)
        elif truth.clock_semantics != requirement.required_clock_semantics:
            reasons.append(REASON_CLOCK_MISMATCH)

    if requirement.required_schema_ref is not None:
        if truth.schema_ref is None:
            reasons.append(REASON_SCHEMA_UNKNOWN)
        elif truth.schema_ref != requirement.required_schema_ref:
            reasons.append(REASON_SCHEMA_MISMATCH)

    if requirement.required_normalization_version is not None:
        if truth.normalization_version is None:
            reasons.append(REASON_NORMALIZATION_UNKNOWN)
        elif truth.normalization_version != requirement.required_normalization_version:
            reasons.append(REASON_NORMALIZATION_MISMATCH)

    if requirement.required_completeness is not None:
        if truth.observed_completeness is None:
            reasons.append(REASON_COMPLETENESS_UNKNOWN)
        elif truth.observed_completeness < requirement.required_completeness:
            reasons.append(REASON_COMPLETENESS_LOW)

    if requirement.required_replay_semantics and truth.replay_binding_ref is None:
        reasons.append(REASON_REPLAY_BINDING_MISSING)

    if requirement.required_closed_candles and truth.closed_candle_policy is None:
        # H6: the requirement declares it, the producer proves it, admission checks it.
        reasons.append(REASON_CLOSED_CANDLES_UNPROVEN)

    unique_reasons = tuple(dict.fromkeys(reasons))
    unique_constraints = tuple(dict.fromkeys(constraints))
    if unique_reasons:
        status = EligibilityStatus.INELIGIBLE
    elif unique_constraints:
        status = EligibilityStatus.CONDITIONALLY_ELIGIBLE
    else:
        status = EligibilityStatus.ELIGIBLE
    return EligibilityVerdict(
        dataset_ref=truth.dataset_ref,
        requirement_id=requirement.requirement_id,
        status=status,
        reasons=unique_reasons,
        constraints=unique_constraints,
    )


def produce_admission(
    *,
    truth: DatasetTruth,
    requirement: ResearchRequirement | None,
    produced_at_utc: str,
    producer_identity: str,
    replay_manifest_ref: str | None = None,
    evidence_refs: Sequence[str] = (),
) -> ResearchDataAdmission:
    """Produce the single data layer → research-unit layer object; an INELIGIBLE verdict is recorded, not hidden."""
    return ResearchDataAdmission(
        dataset_ref=truth.dataset_ref,
        requirement_id=(
            requirement.requirement_id
            if requirement is not None
            else ABSENT_REQUIREMENT_ID
        ),
        verdict=evaluate_eligibility(truth=truth, requirement=requirement),
        dataset_truth=truth,
        replay_manifest_ref=replay_manifest_ref,
        evidence_refs=tuple(evidence_refs),
        produced_at_utc=produced_at_utc,
        producer_identity=producer_identity,
    )


__all__ = [
    "ABSENT_REQUIREMENT_ID",
    "CONSTRAINT_GAPS_ACCEPTED",
    "CONSTRAINT_PARTIAL_ACCEPTED",
    "CONSTRAINT_UNSEALED_ACCEPTED",
    "REASON_REQUIREMENT_MISSING",
    "evaluate_eligibility",
    "produce_admission",
]
