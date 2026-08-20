from __future__ import annotations

from typing import Callable, Literal, Sequence

from sigforge.contracts.first_order_candidate import (
    FirstOrderCandidate,
    rank_first_order_candidates,
)
from sigforge.layer2_factor.opportunity import CandidateOpportunity, CandidateSelection
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence


def candidate_from_opportunity_and_evidence(
    opportunity: CandidateOpportunity,
    evidence: AlphaEvidence | None,
    *,
    horizon: int,
    direction: Literal["long", "short"] | None,
    liquidity_available: bool = False,
    venue_feasible: bool = False,
    risk_approved: bool = False,
    safety_approved: bool = False,
    hitl_ready: bool = False,
) -> FirstOrderCandidate:
    """Compose discovery opportunity + evidence into a FirstOrderCandidate.

    This function only binds fields; it never certifies or authorizes.
    """
    if evidence is None:
        return FirstOrderCandidate(
            symbol=opportunity.symbol,
            horizon=int(horizon),
            direction=direction,
            strategy_id="",
            model_id="",
            gross_edge_bps=0.0,
            tca_bps=0.0,
            net_edge_bps=0.0,
            ci_low_bps=float("-inf"),
            ci_high_bps=None,
            certified=False,
            evidence_fingerprint="",
            liquidity_available=liquidity_available,
            venue_feasible=venue_feasible,
            risk_approved=risk_approved,
            safety_approved=safety_approved,
            hitl_ready=hitl_ready,
        )

    fingerprint = evidence.evidence_fingerprints.get("validation_trace_id", "")
    return FirstOrderCandidate(
        symbol=opportunity.symbol,
        horizon=int(horizon),
        direction=direction,
        strategy_id=evidence.hypothesis_id,
        model_id="",
        gross_edge_bps=float(evidence.gross_edge_bps),
        tca_bps=float(evidence.tca_bps),
        net_edge_bps=float(evidence.net_edge_bps),
        ci_low_bps=float(evidence.ci_low),
        ci_high_bps=float(evidence.ci_high),
        certified=bool(evidence.certified),
        evidence_fingerprint=fingerprint,
        liquidity_available=liquidity_available,
        venue_feasible=venue_feasible,
        risk_approved=risk_approved,
        safety_approved=safety_approved,
        hitl_ready=hitl_ready,
    )


def assemble_first_order_candidates(
    opportunities: Sequence[CandidateOpportunity],
    *,
    evidence_lookup: Callable[[str], AlphaEvidence | None],
    horizon: int,
    direction: Literal["long", "short"] | None,
    liquidity_available: bool = False,
    venue_feasible: bool = False,
    risk_approved: bool = False,
    safety_approved: bool = False,
    hitl_ready: bool = False,
) -> list[FirstOrderCandidate]:
    """Map discovery opportunities into first-order candidates."""
    return [
        candidate_from_opportunity_and_evidence(
            opportunity,
            evidence_lookup(opportunity.symbol),
            horizon=horizon,
            direction=direction,
            liquidity_available=liquidity_available,
            venue_feasible=venue_feasible,
            risk_approved=risk_approved,
            safety_approved=safety_approved,
            hitl_ready=hitl_ready,
        )
        for opportunity in opportunities
    ]


def recommend_first_order_candidate(
    candidates: Sequence[FirstOrderCandidate],
    *,
    min_edge_bps: float,
) -> FirstOrderCandidate | None:
    """Return the top certified executable candidate, or None."""
    ranked = rank_first_order_candidates(
        list(candidates),
        min_edge_bps=min_edge_bps,
    )
    return ranked[0] if ranked else None


def bind_trade_candidates(
    selection: CandidateSelection,
    *,
    evidence_lookup: Callable[[str], AlphaEvidence | None],
    horizon: int,
    direction: Literal["long", "short"] | None,
    liquidity_available: bool = False,
    venue_feasible: bool = False,
    risk_approved: bool = False,
    safety_approved: bool = False,
    hitl_ready: bool = False,
) -> list[FirstOrderCandidate]:
    """Bind discovery CandidateSelection into FirstOrderCandidate objects."""
    return assemble_first_order_candidates(
        selection.candidates,
        evidence_lookup=evidence_lookup,
        horizon=horizon,
        direction=direction,
        liquidity_available=liquidity_available,
        venue_feasible=venue_feasible,
        risk_approved=risk_approved,
        safety_approved=safety_approved,
        hitl_ready=hitl_ready,
    )


def bind_trade_candidate_for_symbol(
    selection: CandidateSelection,
    symbol: str,
    *,
    evidence_lookup: Callable[[str], AlphaEvidence | None],
    horizon: int,
    direction: Literal["long", "short"] | None,
) -> FirstOrderCandidate | None:
    """Bind one discovery opportunity for the traded symbol."""
    for opportunity in selection.candidates:
        if opportunity.symbol == symbol:
            return candidate_from_opportunity_and_evidence(
                opportunity,
                evidence_lookup(symbol),
                horizon=horizon,
                direction=direction,
            )
    return None


def candidate_mainline_blocks_execution(
    *,
    mode: str,
    force_open: bool,
    has_candidate_selection: bool,
    authorization_verdict: str,
) -> bool:
    """Candidate opportunity control is the single normal strategy authority.

    Any normal (non-force_open) execution path is blocked when first-order
    authorization is not READY. Only the explicitly scoped operational
    force_open path is exempt; it is never a strategy authority.
    """
    return (
        not bool(force_open)
        and authorization_verdict != "READY"
    )


def normal_live_requires_candidate_selection(
    *,
    mode: str,
    force_open: bool,
    has_candidate_selection: bool,
) -> bool:
    """Normal live opportunity path requires candidate selection."""
    return (
        str(mode).strip().lower() == "live"
        and not bool(force_open)
        and not bool(has_candidate_selection)
    )
