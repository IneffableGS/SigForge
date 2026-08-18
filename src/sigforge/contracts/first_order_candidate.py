from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class FirstOrderCandidate(BaseModel):
    """Candidate-level First-Order contract (dependency-free)."""

    symbol: str
    horizon: int
    direction: Literal["long", "short"]
    strategy_id: str = ""
    model_id: str = ""
    gross_edge_bps: float
    tca_bps: float
    net_edge_bps: float
    ci_low_bps: float
    ci_high_bps: float | None = None
    certified: bool
    evidence_fingerprint: str = ""
    liquidity_available: bool = False
    venue_feasible: bool = False
    risk_approved: bool = False
    safety_approved: bool = False
    hitl_ready: bool = False


def is_first_order_eligible(
    candidate: FirstOrderCandidate,
    *,
    min_edge_bps: float,
) -> bool:
    """Pure candidate-level prefilter; not an execution authority."""
    return (
        candidate.certified
        and candidate.ci_low_bps >= float(min_edge_bps)
        and candidate.liquidity_available
        and candidate.venue_feasible
        and candidate.risk_approved
        and candidate.safety_approved
        and candidate.hitl_ready
        and bool(candidate.evidence_fingerprint)
    )
