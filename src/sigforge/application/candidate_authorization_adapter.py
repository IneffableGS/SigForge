from __future__ import annotations

from typing import Any

from sigforge.application.first_order_authorization import (
    FirstOrderAuthorizationResult,
    evaluate_first_order_authorization,
)
from sigforge.contracts.first_order_candidate import FirstOrderCandidate


def candidate_authorization_checks(
    candidate: FirstOrderCandidate | None,
    *,
    min_edge_bps: float,
) -> dict[str, Any]:
    """Map candidate-owned Alpha fields into authorization checks.

    Alpha Authority and operational/safety checks are intentionally not
    derived from the candidate. They remain caller-supplied.
    """
    if candidate is None:
        return {
            "measured_edge_valid": False,
            "measured_edge_ge_min": False,
            "direction_consistent": False,
        }
    return {
        "measured_edge_valid": bool(candidate.certified),
        "measured_edge_ge_min": bool(
            candidate.certified and candidate.ci_low_bps >= float(min_edge_bps)
        ),
        "direction_consistent": candidate.direction in {"long", "short"},
    }


def evaluate_authorization_with_candidate(
    candidate: FirstOrderCandidate | None,
    *,
    min_edge_bps: float,
    operational_checks: dict[str, Any],
) -> FirstOrderAuthorizationResult:
    """Merge candidate-level Alpha checks into the existing authorization gate."""
    checks = dict(operational_checks or {})
    checks.update(
        candidate_authorization_checks(
            candidate,
            min_edge_bps=min_edge_bps,
        )
    )
    return evaluate_first_order_authorization(checks)
