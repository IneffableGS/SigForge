"""AC-02 canonical Research Truth: ResearchEvidence -> ResearchQualified.

qualify_research_evidence is the sole canonical producer (gross-only,
fail-closed). adapt_qualification_result is READ-ONLY COMPATIBILITY for
legacy QualificationResult artifacts: it may read historical results but
must never author new canonical ResearchQualified truth.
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

RESEARCH_MIN_SAMPLES = 10


def _evidence_number(evidence: object, *names: str):
    for name in names:
        value = None
        if isinstance(evidence, dict):
            value = evidence.get(name)
        else:
            value = getattr(evidence, name, None)
        if value is None or isinstance(value, bool):
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        import math as _math
        if not _math.isfinite(number):
            continue
        return number
    return None


def qualify_research_evidence(evidence: object, *, identity: object = None) -> ResearchQualified:
    """M26 canonical wiring: ResearchEvidence -> ResearchQualified (gross-only, fail-closed).

    Read-only projection over AlphaEvidence gross statistics. Never consumes fee /
    spread / slippage / funding / impact / net edge / 17bps / 22bps. Missing gross
    evidence maps to UNKNOWN/INSUFFICIENT, never PASS/FAIL.
    """
    if evidence is None:
        return ResearchQualified(verdict="UNKNOWN", reason_codes=("RQ_MISSING_EVIDENCE",))
    gross_edge = _evidence_number(evidence, "gross_edge_bps")
    gross_low = _evidence_number(evidence, "gross_ci_low_bps")
    gross_high = _evidence_number(evidence, "gross_ci_high_bps")
    sample_n = _evidence_number(evidence, "sample_count", "sample_n")
    if gross_edge is None or gross_low is None or gross_high is None:
        return ResearchQualified(verdict="UNKNOWN", reason_codes=("RQ_MISSING_GROSS_EVIDENCE",))
    if sample_n is None or int(sample_n) < RESEARCH_MIN_SAMPLES:
        return ResearchQualified(verdict="INSUFFICIENT", reason_codes=("RQ_INSUFFICIENT_SAMPLE",))
    if gross_low > gross_high:
        return ResearchQualified(verdict="UNKNOWN", reason_codes=("RQ_INVALID_GROSS_CI",))
    trace = ""
    if isinstance(evidence, dict):
        trace = str((evidence.get("evidence_fingerprints") or {}).get("validation_trace_id") or "")
    else:
        trace = str(((getattr(evidence, "evidence_fingerprints", None) or {}).get("validation_trace_id")) or "")
    identity_fp = ""
    try:
        identity_fp = str(getattr(identity, "evidence_identity_fingerprint", "") or "")
    except Exception:
        identity_fp = ""
    if gross_low > 0:
        return ResearchQualified(verdict="PASS", result_id=trace, qualification_result_fingerprint=identity_fp or trace, reason_codes=())
    return ResearchQualified(verdict="FAIL", result_id=trace, qualification_result_fingerprint=identity_fp or trace, reason_codes=("RQ_GROSS_CI_INCLUDES_ZERO",))
