"""Fail-closed boundary between M2 ResearchResult and candidate-bound evidence."""

from __future__ import annotations

from typing import Any, NoReturn

from sigforge.contracts.research_result import ResearchResult


class ResearchEvidenceHandoffError(RuntimeError):
    """M2 evidence handoff cannot cross an unresolved authority boundary."""


def build_evidence_package_from_research_result(
    result: ResearchResult,
    *,
    result_store: Any,
    candidate_id: str | None = None,
    **_: Any,
) -> NoReturn:
    """Reject the handoff until EvidencePackage has a research-only binding.

    The current EvidencePackage contract requires a non-empty candidate_id.
    M2 is explicitly forbidden from creating one, so this function must never
    synthesize an identifier or call certification code.
    """
    try:
        persisted = result_store.find_by_run_and_trace(
            result.research_run_id, result.validation_trace_ids
        )
    except Exception as exc:  # noqa: BLE001 - binding failure is BLOCK
        raise ResearchEvidenceHandoffError("RESULT_BINDING_UNRESOLVED") from exc
    if persisted.research_result_id != result.research_result_id:
        raise ResearchEvidenceHandoffError("RESULT_BINDING_UNRESOLVED")
    if not candidate_id:
        raise ResearchEvidenceHandoffError("CANDIDATE_BOUNDARY_REQUIRED")
    raise ResearchEvidenceHandoffError("RESEARCH_RESULT_EVIDENCE_SCHEMA_CONFLICT")
