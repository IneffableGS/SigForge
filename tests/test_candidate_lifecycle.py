from __future__ import annotations

from sigforge.application.candidate_lifecycle import (
    assemble_first_order_candidates,
    candidate_from_opportunity_and_evidence,
    recommend_first_order_candidate,
)
from sigforge.layer2_factor.opportunity import CandidateOpportunity


def _opportunity(symbol: str, rank: int) -> CandidateOpportunity:
    return CandidateOpportunity(
        symbol=symbol,
        candidate_rank=rank,
        composite_score=1.0,
        factors={"momentum_20": 0.1},
        factor_coverage=1.0,
        volume_24h_usdt=1_000_000.0,
        selection_reason="rank_top_k",
    )


def test_local_candidate_failure_does_not_block_other_candidates():
    sol = _opportunity("SOL/USDT", 1)
    btc = _opportunity("BTC/USDT", 2)
    candidates = assemble_first_order_candidates(
        [sol, btc],
        evidence_lookup=lambda _symbol: None,
        horizon=6,
        direction="long",
    )
    assert len(candidates) == 2
    assert all(candidate.certified is False for candidate in candidates)
    assert recommend_first_order_candidate(candidates, min_edge_bps=22.0) is None


def test_uncertified_candidate_cannot_rank_or_recommend():
    candidate = candidate_from_opportunity_and_evidence(
        _opportunity("SOL/USDT", 1),
        evidence=None,
        horizon=6,
        direction="long",
    )
    assert candidate.certified is False
    assert recommend_first_order_candidate([candidate], min_edge_bps=22.0) is None
