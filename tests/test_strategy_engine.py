from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.application.strategy_engine.contract import (
    EconomicOpportunityContext,
    MarketContext,
    ResearchAlphaContext,
    RiskContext,
    StrategyAction,
    StrategyContext,
    StrategyDecision,
    StrategyRejectionReason,
)
from sigforge.application.strategy_engine.engine import StrategyEngine
from sigforge.application.strategy_engine.legacy_adapter import (
    LegacyPortfolioDecisionAdapter,
)


NOW = datetime.now(timezone.utc)


def _valid_context(**overrides) -> StrategyContext:
    market = MarketContext(
        symbol="BTC/USDT",
        timestamp=NOW,
        regime="trending",
        liquidity_usdt=Decimal("1000000"),
        spread_bps=Decimal("2"),
        volatility=Decimal("0.01"),
    )
    research = ResearchAlphaContext(
        probability=Decimal("0.65"),
        expected_return=Decimal("0.004"),
        expected_gross_edge_bps=Decimal("40"),
        expected_cost_bps=Decimal("15"),
        expected_net_edge_bps=Decimal("25"),
        confidence=Decimal("0.7"),
        horizon=6,
        model_version="v1",
        feature_version="v1",
        evidence_ref="ev-1",
        evidence_timestamp=NOW,
    )
    opportunity = EconomicOpportunityContext(
        candidate_id="cand-1",
        certification_status="certified",
        ci_low_bps=Decimal("25"),
        ci_high_bps=Decimal("40"),
        net_edge_bps=Decimal("25"),
        sample_count=60,
        scope_symbol="BTC/USDT",
        scope_horizon=6,
        scope_regime="trending",
        scope_direction="long",
        evidence_id="ev-1",
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    risk = RiskContext(
        equity_usdt=Decimal("200"),
        available_balance_usdt=Decimal("200"),
        existing_exposure_usdt=Decimal("0"),
        max_position_usdt=Decimal("20"),
        max_loss_usdt=Decimal("5"),
        allowed_leverage=1,
        max_leverage=3,
    )
    ctx = StrategyContext(market=market, research=research, opportunity=opportunity, risk=risk)
    for key, value in overrides.items():
        if key == "market":
            ctx = StrategyContext(market=value, research=ctx.research, opportunity=ctx.opportunity, risk=ctx.risk)
        elif key == "research":
            ctx = StrategyContext(market=ctx.market, research=value, opportunity=ctx.opportunity, risk=ctx.risk)
        elif key == "opportunity":
            ctx = StrategyContext(market=ctx.market, research=ctx.research, opportunity=value, risk=ctx.risk)
        elif key == "risk":
            ctx = StrategyContext(market=ctx.market, research=ctx.research, opportunity=ctx.opportunity, risk=value)
        else:
            raise KeyError(key)
    return ctx


def _engine() -> StrategyEngine:
    return StrategyEngine(min_confidence=Decimal("0.5"), min_samples=50)


def test_valid_certified_positive_net_edge_opens_long() -> None:
    decision = _engine().decide(_valid_context())
    assert decision.action == StrategyAction.OPEN_LONG
    assert decision.direction == "long"
    assert decision.expected_net_edge_bps == Decimal("25")
    assert decision.net_edge_ci_low_bps == Decimal("25")
    assert decision.leverage == 1
    assert decision.is_explainable() is True


def test_negative_net_edge_rejects() -> None:
    research = _valid_context().research
    bad = ResearchAlphaContext(**{**research.__dict__, "expected_net_edge_bps": Decimal("-5")})
    decision = _engine().decide(_valid_context(research=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.NEGATIVE_NET_EDGE


def test_net_edge_below_the_cost_buffer_rejects() -> None:
    # per-trade gate (CHG-2026-11-012): expected net edge after cost must clear 22 - 17 = 5 bps
    research = _valid_context().research
    thin = ResearchAlphaContext(**{**research.__dict__, "expected_net_edge_bps": Decimal("4.9")})
    decision = _engine().decide(_valid_context(research=thin))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.EDGE_BELOW_COST_BUFFER


def test_research_ci_low_is_judged_by_certification_not_per_trade() -> None:
    # the certified status already carries the statistical verdict; the engine no longer re-checks a CI low
    opp = _valid_context().opportunity
    low = EconomicOpportunityContext(**{**opp.__dict__, "ci_low_bps": Decimal("10")})
    decision = _engine().decide(_valid_context(opportunity=low))
    assert decision.action == StrategyAction.OPEN_LONG


def test_missing_cost_rejects() -> None:
    research = _valid_context().research
    bad = ResearchAlphaContext(**{**research.__dict__, "expected_cost_bps": None, "expected_net_edge_bps": None})
    decision = _engine().decide(_valid_context(research=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.COST_UNAVAILABLE


def test_missing_evidence_rejects() -> None:
    research = _valid_context().research
    bad = ResearchAlphaContext(**{**research.__dict__, "evidence_ref": None})
    decision = _engine().decide(_valid_context(research=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.EVIDENCE_INVALID


def test_stale_evidence_rejects() -> None:
    research = _valid_context().research
    bad = ResearchAlphaContext(**{**research.__dict__, "evidence_timestamp": NOW - timedelta(hours=2)})
    decision = _engine().decide(_valid_context(research=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.SIGNAL_EXPIRED


def test_horizon_mismatch_rejects() -> None:
    research = _valid_context().research
    bad = ResearchAlphaContext(**{**research.__dict__, "horizon": 12})
    decision = _engine().decide(_valid_context(research=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.HORIZON_MISMATCH


def test_unsupported_regime_rejects() -> None:
    market = _valid_context().market
    bad = MarketContext(**{**market.__dict__, "regime": "unknown"})
    decision = _engine().decide(_valid_context(market=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.REGIME_UNSUPPORTED


def test_excessive_risk_rejects() -> None:
    risk = _valid_context().risk
    bad = RiskContext(**{**risk.__dict__, "equity_usdt": Decimal("0")})
    decision = _engine().decide(_valid_context(risk=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.RISK_BUDGET_EXCEEDED


def test_excessive_leverage_rejects() -> None:
    risk = _valid_context().risk
    bad = RiskContext(**{**risk.__dict__, "allowed_leverage": 0})
    decision = _engine().decide(_valid_context(risk=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.LEVERAGE_UNSAFE


def test_insufficient_liquidity_rejects() -> None:
    market = _valid_context().market
    bad = MarketContext(**{**market.__dict__, "liquidity_usdt": Decimal("0")})
    decision = _engine().decide(_valid_context(market=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.LIQUIDITY_INSUFFICIENT


def test_existing_position_conflict_rejects() -> None:
    risk = _valid_context().risk
    bad = RiskContext(**{**risk.__dict__, "existing_exposure_usdt": Decimal("10")})
    decision = _engine().decide(_valid_context(risk=bad))
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.POSITION_ALREADY_OPEN


def test_legacy_pm_input_is_marked_unvalidated() -> None:
    from sigforge.layer4_decision.schema import TradeDecision

    legacy = TradeDecision(
        symbol="BTC/USDT",
        action="open_long",
        confidence=0.8,
        position_size=0.05,
        stop_loss_pct=0.02,
        take_profit_pct=0.06,
        rationale="legacy pm vote",
        reasoning_chain=[],
    )
    adapter = LegacyPortfolioDecisionAdapter()
    ctx = adapter.to_strategy_context(legacy)
    assert ctx.research.evidence_ref is None
    assert ctx.opportunity.certification_status is None
    assert adapter.legacy_status == "LEGACY_UNVALIDATED"
    decision = _engine().decide(ctx)
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.CERTIFICATION_REQUIRED


def test_no_fallback_to_portfolio_manager() -> None:
    import sigforge.application.strategy_engine.engine as engine_module

    source = engine_module.__file__
    text = open(source, encoding="utf-8").read()
    assert "PortfolioManagerAgent" not in text
    assert "portfolio_manager" not in text


def test_explainability_complete_for_open() -> None:
    decision = _engine().decide(_valid_context())
    assert decision.is_explainable() is True
    for field in (
        "direction", "expected_gross_edge_bps", "expected_cost_bps",
        "expected_net_edge_bps", "net_edge_ci_low_bps", "confidence", "horizon",
        "stop_distance_bps", "take_profit_bps", "max_holding_seconds",
        "exit_policy_ref", "risk_budget_usdt", "position_size", "notional_usdt",
        "leverage", "candidate_id", "evidence_id", "model_version",
        "feature_version", "regime", "decision_reason",
    ):
        assert getattr(decision, field) is not None, field


def test_intent_metadata_preserves_decision_fields() -> None:
    decision = _engine().decide(_valid_context())
    meta = decision.to_intent_metadata()
    assert meta.strategy_decision_id is not None
    assert meta.candidate_id == "cand-1"
    assert meta.evidence_id == "ev-1"
    assert meta.model_version == "v1"
    assert meta.feature_version == "v1"
    assert meta.expected_net_edge_bps == Decimal("25")
    assert meta.net_edge_ci_low_bps == Decimal("25")
