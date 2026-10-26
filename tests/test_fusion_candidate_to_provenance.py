"""P0-D Step C: P0-C CandidateSelection -> fusion -> intent -> provenance (TDD)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer2_factor.opportunity import (
    CandidateOpportunity,
    CandidateSelection,
    UniverseProvenance,
)
from sigforge.layer4_decision.fusion import apply_fusion_to_intent, fuse_decision
from sigforge.layer4_decision.provenance import build_provenance, validate_provenance
from sigforge.layer4_decision.sizing import risk_based_size


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="it-f",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.AI,
        correlation_id="trace-f",
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="test",
    )


def _selection() -> CandidateSelection:
    return CandidateSelection(
        profile="universe_momentum",
        ts="2026-08-11T04:00:00+00:00",
        timeframe="4h",
        universe_provenance=UniverseProvenance(
            universe_version="binance_spot_v1",
            fingerprint="fp",
            exchange="binance",
            market_type="spot",
            fresh=True,
        ),
        candidates=[
            CandidateOpportunity(
                symbol="BTC/USDT",
                candidate_rank=1,
                composite_score=2.0,
                factors={"ret_24h": 0.01},
                factor_coverage=1.0,
                selection_reason="rank_top_k",
            )
        ],
    )


def test_p0c_to_provenance_chain() -> None:
    selection = _selection()
    forecast = SimpleNamespace(direction_prob=0.6, confidence=0.7)
    verdict = fuse_decision(
        forecast=forecast,
        alpha_edge_bps=30.0,
        alpha_bias="long",
        regime="trending",
        candidate_rank=selection.candidates[0].candidate_rank,
    )
    assert verdict.action == "open_long"
    limits = SimpleNamespace(max_position_pct=0.08, max_risk_per_trade_pct=0.015)
    sizing = risk_based_size(
        risk_limits=limits,
        volatility_pct=0.03,
        edge_bps=30.0,
        stop_loss_pct=0.02,
        confidence=verdict.confidence,
    )
    fused = apply_fusion_to_intent(_intent(), verdict, sizing)
    assert fused is not None
    assert fused.intent_type is IntentType.OPEN_LONG
    assert float(fused.entry.size_pct_equity) == sizing.size_pct_equity

    provenanced = build_provenance(
        fused,
        decision_id="d-f",
        strategy_id="s-f",
        opportunity=selection.candidates[0],
        universe_provenance=selection.universe_provenance,
        regime="trending",
        direction_reason=verdict.direction_reason,
        sizing_rationale=sizing.sizing_rationale,
    )
    block = provenanced.decision_provenance
    assert block is not None
    assert block.candidate_rank == 1
    assert block.universe_provenance is not None
    assert block.direction_reason == verdict.direction_reason
    assert block.sizing_rationale["method"] == "risk_budget_v0"
    assert validate_provenance(provenanced).passed is True
