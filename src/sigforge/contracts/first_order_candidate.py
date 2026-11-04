from __future__ import annotations

from typing import Literal, Sequence

from pydantic import BaseModel, Field

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS


class FirstOrderCandidate(BaseModel):
    """Candidate-level First-Order contract (dependency-free)."""

    symbol: str
    horizon: int
    direction: Literal["long", "short"] | None = None
    # Production Governance Hardening (GAP-B): the certification candidate
    # identity carried by the candidate binding itself. It MUST equal
    # CertificationDecision.candidate_id; the verifier fails closed otherwise.
    candidate_id: str = ""
    strategy_id: str = ""
    model_id: str = ""
    gross_edge_bps: float
    tca_bps: float
    net_edge_bps: float
    ci_low_bps: float
    ci_high_bps: float | None = None
    certified: bool
    # DEC-CERTAUTH-2026-09-16: evidence-level gate result propagated from
    # AlphaEvidence for evidence-plane checks only. It must NEVER be used as
    # a certification authority signal (that requires verified decision refs).
    evidence_gate_passed: bool = False
    evidence_fingerprint: str = ""
    certification_decision_ref: str = ""
    certification_decision_fingerprint: str = ""
    # Rules version of the certification decision behind this candidate (CHG-2026-11-012).
    # "" = legacy (cert-v1 numbers rule); "cert-v2" = layered standard (per-trade edge buffer).
    certification_rules_version: str = ""
    # M04 lineage (Human Gate APPROVED): read-only refs to canonical upstreams.
    # Not truth producers; absent (= "") preserves legacy behavior.
    economic_qualified_fingerprint: str = ""
    execution_feasibility_fingerprint: str = ""
    liquidity_available: bool = False
    venue_feasible: bool = False
    risk_approved: bool = False
    safety_approved: bool = False
    hitl_ready: bool = False


def candidate_edge_ok(candidate: FirstOrderCandidate, *, min_edge_bps: float) -> bool:
    """Per-trade edge rule of the candidate's certification standard (CHG-2026-11-012).

    cert-v2: the decision carries the statistical verdict; the expected net edge must clear
    ``min_edge_bps - PRODUCTION_CONSERVATIVE_TCA_BPS`` (22 - 17 = 5 bps). Legacy: CI low >= min.
    """
    if candidate.certification_rules_version == "cert-v2":
        return candidate.net_edge_bps >= float(min_edge_bps) - PRODUCTION_CONSERVATIVE_TCA_BPS
    return candidate.ci_low_bps >= float(min_edge_bps)


def is_first_order_eligible(
    candidate: FirstOrderCandidate,
    *,
    min_edge_bps: float,
) -> bool:
    """Pure candidate-level prefilter; not an execution authority."""
    return (
        candidate.certified
        and candidate_edge_ok(candidate, min_edge_bps=min_edge_bps)
        and candidate.liquidity_available
        and candidate.venue_feasible
        and candidate.risk_approved
        and candidate.safety_approved
        and candidate.hitl_ready
        and bool(candidate.evidence_fingerprint)
    )


def rank_first_order_candidates(
    candidates: Sequence[FirstOrderCandidate],
    *,
    min_edge_bps: float,
) -> list[FirstOrderCandidate]:
    """Rank certified candidates by net edge, symbol tie-break.

    Uncertified or otherwise ineligible candidates are excluded. This is a
    ranking boundary only; it does not authorize execution.
    """
    eligible = [
        candidate
        for candidate in candidates
        if is_first_order_eligible(candidate, min_edge_bps=min_edge_bps)
    ]
    return sorted(
        eligible,
        key=lambda candidate: (
            -float(candidate.net_edge_bps),
            candidate.symbol,
        ),
    )
