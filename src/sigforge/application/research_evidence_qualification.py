"""ResearchEvidence provenance handoff to the existing qualification producer."""

from __future__ import annotations

from typing import Any

from sigforge.application.qualification_result_producer import build_qualification_result
from sigforge.contracts.research_evidence import ResearchEvidence


class ResearchEvidenceQualificationError(RuntimeError):
    """ResearchEvidence cannot be used as a qualification input."""


def verify_research_evidence_for_qualification(
    research_evidence_id: str,
    *,
    evidence_store: Any,
    expected_research_run_id: str | None = None,
    expected_dataset_identity_fingerprint: str | None = None,
    expected_research_unit_ref: str | None = None,
    expected_hypothesis_ref: str | None = None,
    expected_validation_contract_ref: str | None = None,
    expected_validation_trace_ids: tuple[str, ...] | None = None,
    expected_window_returns_source: str | None = None,
    expected_measurement_source_fingerprint: str | None = None,
) -> ResearchEvidence:
    try:
        evidence = evidence_store.find_by_id(research_evidence_id)
    except Exception as exc:  # noqa: BLE001
        raise ResearchEvidenceQualificationError("RESEARCH_EVIDENCE_UNRESOLVED") from exc
    if evidence.research_evidence_id != research_evidence_id:
        raise ResearchEvidenceQualificationError("RESEARCH_EVIDENCE_ID_MISMATCH")
    if evidence.research_result_id != evidence.research_result_fingerprint:
        raise ResearchEvidenceQualificationError("RESEARCH_RESULT_ANCHOR_MISMATCH")
    if expected_research_run_id and evidence.research_run_id != expected_research_run_id:
        raise ResearchEvidenceQualificationError("RESEARCH_RUN_MISMATCH")
    if expected_research_unit_ref and evidence.research_unit_ref != expected_research_unit_ref:
        raise ResearchEvidenceQualificationError("RESEARCH_UNIT_MISMATCH")
    if expected_hypothesis_ref and evidence.hypothesis_ref != expected_hypothesis_ref:
        raise ResearchEvidenceQualificationError("HYPOTHESIS_MISMATCH")
    if (
        expected_validation_contract_ref
        and evidence.validation_contract_ref != expected_validation_contract_ref
    ):
        raise ResearchEvidenceQualificationError("VALIDATION_CONTRACT_MISMATCH")
    if (
        expected_validation_trace_ids is not None
        and tuple(sorted(dict.fromkeys(expected_validation_trace_ids)))
        != evidence.validation_trace_ids
    ):
        raise ResearchEvidenceQualificationError("VALIDATION_TRACE_MISMATCH")
    if (
        expected_dataset_identity_fingerprint
        and evidence.dataset_identity_fingerprint != expected_dataset_identity_fingerprint
    ):
        raise ResearchEvidenceQualificationError("DATASET_IDENTITY_MISMATCH")
    if (
        expected_window_returns_source is not None
        and evidence.window_returns_source != expected_window_returns_source
    ):
        raise ResearchEvidenceQualificationError("WINDOW_SOURCE_MISMATCH")
    if (
        expected_measurement_source_fingerprint is not None
        and evidence.measurement_source_fingerprint
        != expected_measurement_source_fingerprint
    ):
        raise ResearchEvidenceQualificationError("MEASUREMENT_SOURCE_MISMATCH")
    return evidence


def build_qualification_from_research_evidence(
    research_evidence: ResearchEvidence,
    *,
    qualification_kwargs: dict[str, Any],
) -> Any:
    """Delegate all qualification semantics to the existing producer."""
    kwargs = dict(qualification_kwargs)
    refs = dict(kwargs.get("evidence_refs") or {})
    existing = refs.get("research_evidence")
    if existing is not None and existing != research_evidence.research_evidence_id:
        raise ResearchEvidenceQualificationError("RESEARCH_EVIDENCE_REF_MISMATCH")
    refs["research_evidence"] = research_evidence.research_evidence_id
    refs.setdefault("research_result", research_evidence.research_result_id)
    refs.setdefault(
        "research_result_fingerprint", research_evidence.research_result_fingerprint
    )
    kwargs["evidence_refs"] = refs
    return build_qualification_result(**kwargs)
