from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.authority import evaluate_strategy_authority
from sigforge.application.strategy_engine.contract import (
    MarketContext,
    RiskContext,
    StrategyAction,
    StrategyRejectionReason,
)
from sigforge.layer7_evolution.alpha.strategy_candidate import (
    CandidateStatus,
    StrategyCandidate,
)


def _candidate() -> StrategyCandidate:
    return StrategyCandidate(
        candidate_id="cand-1",
        strategy_id="s1",
        model_version="v1",
        feature_version="v1",
        dataset_version="d1",
        cost_model_version="c1",
        symbol="BTC/USDT",
        horizon=6,
        direction="long",
        regime_scope="trending",
        expected_gross_edge_bps=Decimal("40"),
        expected_cost_bps=Decimal("15"),
        expected_net_edge_bps=Decimal("25"),
        net_ci_low_bps=Decimal("25"),
        net_ci_high_bps=Decimal("40"),
        sample_count=60,
        confidence=Decimal("0.7"),
        evidence_id="ev-1",
        created_at=datetime.now(timezone.utc),
        status=CandidateStatus.CERTIFIED,
    )


def _market() -> MarketContext:
    return MarketContext(
        symbol="BTC/USDT",
        timestamp=datetime.now(timezone.utc),
        regime="trending",
        liquidity_usdt=Decimal("1000000"),
        spread_bps=Decimal("2"),
    )


def _risk() -> RiskContext:
    return RiskContext(
        equity_usdt=Decimal("200"),
        available_balance_usdt=Decimal("200"),
        max_position_usdt=Decimal("20"),
        max_loss_usdt=Decimal("5"),
        allowed_leverage=1,
        max_leverage=3,
    )


def test_no_candidate_rejects() -> None:
    decision = evaluate_strategy_authority(candidate=None, market=_market(), risk=_risk())
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.CERTIFICATION_REQUIRED


def test_certified_candidate_opens_long() -> None:
    decision = evaluate_strategy_authority(
        candidate=_candidate(),
        market=_market(),
        risk=_risk(),
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    assert decision.action == StrategyAction.OPEN_LONG
    assert decision.direction == "long"
