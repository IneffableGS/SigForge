"""M03 compat adapter: ExecutionFeasible -> Candidate flags (COMPAT ONLY)."""
from __future__ import annotations
from typing import Any
COMPAT_MARK = "M03-COMPAT-READ"


def feasibility_to_candidate_flags(feasibility: Any) -> dict[str, bool]:
    """Project canonical feasibility states onto legacy booleans (fail-closed).

    UNKNOWN/FAIL/INSUFFICIENT all project to False at the boolean layer; the
    canonical verdict distinction is preserved on ExecutionFeasible itself and
    is never rewritten. risk/safety/HITL are NOT projected here (out of M03).
    """
    return {
        "liquidity_available": str(getattr(feasibility, "liquidity_state", "UNKNOWN")) == "PASS",
        "venue_feasible": str(getattr(feasibility, "venue_state", "UNKNOWN")) == "PASS",
    }


def feasibility_compat_mark() -> str:
    return COMPAT_MARK

