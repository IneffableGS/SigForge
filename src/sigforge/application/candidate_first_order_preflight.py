from __future__ import annotations

from dataclasses import dataclass

from sigforge.contracts.first_order_candidate import (
    FirstOrderCandidate,
    is_first_order_eligible,
)


@dataclass(frozen=True)
class CandidateFirstOrderPreflight:
    candidate: FirstOrderCandidate | None
    passed: bool
    reason: str


def first_order_preflight_from_candidate(
    candidate: FirstOrderCandidate | None,
    *,
    min_edge_bps: float,
) -> CandidateFirstOrderPreflight:
    """Candidate-level preflight boundary.

    This is a prefilter only. Final authorization remains
    `first_order_authorization.evaluate_first_order_authorization`.
    """
    if candidate is None:
        return CandidateFirstOrderPreflight(
            candidate=None,
            passed=False,
            reason="no certified executable candidate",
        )
    if not is_first_order_eligible(candidate, min_edge_bps=min_edge_bps):
        return CandidateFirstOrderPreflight(
            candidate=candidate,
            passed=False,
            reason="candidate is not first-order eligible",
        )
    return CandidateFirstOrderPreflight(
        candidate=candidate,
        passed=True,
        reason="candidate passed candidate-level preflight",
    )
