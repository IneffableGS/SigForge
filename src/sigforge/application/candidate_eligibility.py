"""M11 canonical CandidateEligible projection.

CandidateEligible = RQ PASS AND EQ PASS AND EF PASS.
PROJECTION only: no new Truth, no Store, no Registry.
Legacy booleans can never author canonical eligibility.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

COMPAT_MARK = "M11-ELIGIBILITY-PROJECTION"


def _verdict(value: Any) -> str:
    text = str(getattr(value, "verdict", "") or "").strip().upper()
    if text in ("PASS", "FAIL", "UNKNOWN", "INSUFFICIENT"):
        return text
    return "UNKNOWN"


def _text(value: Any, name: str) -> str:
    try:
        return str(getattr(value, name, "") or "")
    except Exception:
        return ""


@dataclass(frozen=True)
class CandidateEligible:
    """Triple-AND eligibility projection preserving underlying Truth verdicts."""

    eligible: bool
    research_verdict: str = "UNKNOWN"
    economic_verdict: str = "UNKNOWN"
    execution_verdict: str = "UNKNOWN"
    result_id: str = ""
    qualification_result_fingerprint: str = ""
    economic_qualified_fingerprint: str = ""
    execution_feasibility_fingerprint: str = ""
    reason_codes: tuple[str, ...] = ()


def evaluate_candidate_eligibility(
    *,
    research_qualified: Any,
    economic_qualified: Any,
    execution_feasible: Any,
) -> CandidateEligible:
    """Canonical triple-AND gate; only PASS+PASS+PASS yields eligible=True."""
    rq = _verdict(research_qualified)
    eq = _verdict(economic_qualified)
    ef = _verdict(execution_feasible)
    eligible = rq == "PASS" and eq == "PASS" and ef == "PASS"
    reasons: list[str] = []
    if not eligible:
        if rq != "PASS":
            reasons.append(f"RESEARCH_NOT_PASS:{rq}")
        if eq != "PASS":
            reasons.append(f"ECONOMIC_NOT_PASS:{eq}")
        if ef != "PASS":
            reasons.append(f"EXECUTION_NOT_PASS:{ef}")
    rq_fp = _text(research_qualified, "qualification_result_fingerprint") or _text(research_qualified, "result_id")
    return CandidateEligible(
        eligible=eligible,
        research_verdict=rq,
        economic_verdict=eq,
        execution_verdict=ef,
        result_id=_text(research_qualified, "result_id"),
        qualification_result_fingerprint=rq_fp,
        economic_qualified_fingerprint=(
            _text(economic_qualified, "economic_model_fingerprint")
            or _text(economic_qualified, "economic_qualified_fingerprint")
        ),
        execution_feasibility_fingerprint=_text(execution_feasible, "execution_feasibility_fingerprint"),
        reason_codes=tuple(reasons),
    )


def allows_first_order_candidate(projection: CandidateEligible | None) -> bool:
    """Eligibility authority before FirstOrderCandidate formation."""
    return bool(projection is not None and projection.eligible)


def eligibility_compat_mark() -> str:
    return COMPAT_MARK
