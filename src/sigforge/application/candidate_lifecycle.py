from __future__ import annotations

from typing import Any, Callable, Literal, Sequence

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
    execution_feasible: Any | None = None,
    economic_qualified_fingerprint: str = "",
) -> FirstOrderCandidate:
    """Compose discovery opportunity + evidence into a FirstOrderCandidate.

    This function only binds fields; it never certifies or authorizes.

    M04 (Human Gate APPROVED): an optional ExecutionFeasible supplies the
    canonical liquidity/venue projection and its fingerprint. Absent EF
    preserves legacy boolean behavior.
    """
    if execution_feasible is not None:
        from sigforge.application.execution_feasibility_adapter import (
            feasibility_to_candidate_flags,
        )
        projected = feasibility_to_candidate_flags(execution_feasible)
        liquidity_available = projected["liquidity_available"]
        venue_feasible = projected["venue_feasible"]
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
            economic_qualified_fingerprint=economic_qualified_fingerprint,
            execution_feasibility_fingerprint=str(getattr(execution_feasible, "execution_feasibility_fingerprint", "") or ""),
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
        # DEC-CERTAUTH-2026-09-16 (Phase 7): certification authority no longer
        # propagates from AlphaEvidence. `certified` can only be granted by
        # CertifiedCandidateFactory from a verified CertificationDecision.
        certified=False,
        evidence_gate_passed=bool(evidence.evidence_gate_passed),
        evidence_fingerprint=fingerprint,
        economic_qualified_fingerprint=economic_qualified_fingerprint,
        execution_feasibility_fingerprint=str(getattr(execution_feasible, "execution_feasibility_fingerprint", "") or ""),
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
    execution_feasible: Any | None = None,
    economic_qualified_fingerprint: str = "",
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
            execution_feasible=execution_feasible,
            economic_qualified_fingerprint=economic_qualified_fingerprint,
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
    execution_feasible: Any | None = None,
    economic_qualified_fingerprint: str = "",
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
        execution_feasible=execution_feasible,
        economic_qualified_fingerprint=economic_qualified_fingerprint,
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
    authorization_verdict: str,
) -> bool:
    """Unconditional candidate authority gate.

    Execution is blocked whenever first-order authorization is not READY, in
    EVERY mode (live/testnet/demo/soak/paper), with no force_open or
    operational exemption. NO-CANDIDATE -> NO-INTENT -> NO-ORDER -> NO-POSITION.
    """
    return authorization_verdict != "READY"
