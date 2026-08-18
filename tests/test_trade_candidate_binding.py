from __future__ import annotations

from sigforge.application.candidate_lifecycle import (
    bind_trade_candidate_for_symbol,
    bind_trade_candidates,
)
from sigforge.layer2_factor.opportunity import (
    CandidateOpportunity,
    CandidateSelection,
    UniverseProvenance,
)


def _selection() -> CandidateSelection:
    return CandidateSelection(
        profile="test",
        ts="2026-08-19T00:00:00Z",
        timeframe="4h",
        universe_provenance=UniverseProvenance(
            exchange="binance",
            market_type="spot",
        ),
        candidates=[
            CandidateOpportunity(
                symbol="SOL/USDT",
                candidate_rank=1,
                composite_score=0.5,
                factors={},
                factor_coverage=1.0,
                volume_24h_usdt=1_000_000.0,
                selection_reason="rank_top_k",
            ),
            CandidateOpportunity(
                symbol="BTC/USDT",
                candidate_rank=2,
                composite_score=0.4,
                factors={},
                factor_coverage=1.0,
                volume_24h_usdt=2_000_000.0,
                selection_reason="rank_top_k",
            ),
        ],
    )


def test_bind_trade_candidates_without_evidence_is_local_block():
    bound = bind_trade_candidates(
        _selection(),
        evidence_lookup=lambda _symbol: None,
        horizon=6,
        direction="long",
    )
    assert len(bound) == 2
    assert all(candidate.certified is False for candidate in bound)
    assert {candidate.symbol for candidate in bound} == {"SOL/USDT", "BTC/USDT"}


def test_bind_trade_candidate_for_symbol_is_local():
    bound = bind_trade_candidate_for_symbol(
        _selection(),
        "SOL/USDT",
        evidence_lookup=lambda _symbol: None,
        horizon=6,
        direction="long",
    )
    assert bound is not None
    assert bound.symbol == "SOL/USDT"
    assert bound.certified is False
