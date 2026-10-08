"""M11 canonical adapter: QualificationResult -> ResearchQualified projection.

Read-only, non-persistent, no new Truth, no Truth Store.
M11-D1: QualificationResult.NOT_RUN -> ResearchQualified.UNKNOWN (NOT_RUN != FAIL).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

RQ_VERDICTS = ("PASS", "FAIL", "UNKNOWN", "INSUFFICIENT")

_STATUS_TO_VERDICT = {
    "QUALIFIED": "PASS",
    "NOT_QUALIFIED": "FAIL",
    "INSUFFICIENT": "INSUFFICIENT",
    "NOT_RUN": "UNKNOWN",
}

COMPAT_MARK = "M11-RQ-ADAPTER-READ"


@dataclass(frozen=True)
class ResearchQualified:
    """ResearchQualified semantic projection (NOT a new Truth).

    Reuses QualificationResult canonical identity and lineage verbatim.
    Never recomputes identity, never persists, never renames QR.
    """

    verdict: str
    result_id: str = ""
    qualification_result_fingerprint: str = ""
    research_unit_ref: str = ""
    hypothesis_ref: str = ""
    evaluation_contract_ref: str = ""
    claim_verdict_fingerprint: str = ""
    claim_status: str = ""
    reason_codes: tuple[str, ...] = ()


def adapt_qualification_result(result: Any) -> ResearchQualified:
    """Project QualificationResult status onto a ResearchQualified verdict."""
    if result is None:
        return ResearchQualified(verdict="UNKNOWN", reason_codes=("RQ_MISSING_RESULT",))
    status = str(getattr(result, "qualification_status", "") or "").strip()
    verdict = _STATUS_TO_VERDICT.get(status, "UNKNOWN")
    reasons: tuple[str, ...] = ()
    if status not in _STATUS_TO_VERDICT:
        reasons = ("RQ_UNKNOWN_STATUS",)
    try:
        result_id = str(getattr(result, "result_id", "") or "")
    except Exception:
        result_id = ""
    try:
        fingerprint = str(getattr(result, "qualification_result_fingerprint", "") or result_id)
    except Exception:
        fingerprint = result_id
    return ResearchQualified(
        verdict=verdict,
        result_id=result_id,
        qualification_result_fingerprint=fingerprint,
        research_unit_ref=str(getattr(result, "research_unit_ref", "") or ""),
        hypothesis_ref=str(getattr(result, "hypothesis_ref", "") or ""),
        evaluation_contract_ref=str(getattr(result, "evaluation_contract_ref", "") or ""),
        claim_verdict_fingerprint=str(getattr(result, "claim_verdict_fingerprint", "") or ""),
        claim_status=str(getattr(result, "claim_status", "") or ""),
        reason_codes=reasons,
    )


def adapter_compat_mark() -> str:
    return COMPAT_MARK
