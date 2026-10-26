"""M06 closure: Path-A legacy cannot enter canonical production (focused)."""
from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal

def _now():
    return datetime(2026, 9, 18, 12, 0, 0, tzinfo=timezone.utc)

def _legacy_open_decision():
    from sigforge.application.strategy_engine.authority import evaluate_strategy_authority
    from sigforge.application.strategy_engine.contract import MarketContext, RiskContext
    from sigforge.layer7_evolution.alpha.strategy_candidate import CandidateStatus, StrategyCandidate
    cand = StrategyCandidate(candidate_id="cand-1", strategy_id="s1", model_version="v1", feature_version="v1", dataset_version="d1", cost_model_version="c1", symbol="BTC/USDT", horizon=6, direction="long", regime_scope="trending", expected_gross_edge_bps=Decimal("40"), expected_cost_bps=Decimal("15"), expected_net_edge_bps=Decimal("25"), net_ci_low_bps=Decimal("25"), net_ci_high_bps=Decimal("40"), sample_count=60, confidence=Decimal("0.7"), evidence_id="ev-1", created_at=_now(), status=CandidateStatus.CERTIFIED)
    market = MarketContext(symbol="BTC/USDT", timestamp=_now(), regime="trending", liquidity_usdt=Decimal("1000000"))
    risk = RiskContext(equity_usdt=Decimal("200"), available_balance_usdt=Decimal("200"), max_position_usdt=Decimal("20"), max_loss_usdt=Decimal("5"), allowed_leverage=1, max_leverage=3)
    d = evaluate_strategy_authority(candidate=cand, market=market, risk=risk, risk_budget_pct=Decimal("0.01"), stop_distance_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06"))
    return d

def test_f_legacy_decision_rejected_by_c06():
    """Legacy OPEN without authority/provenance must fail decision→intent adapter validation."""
    from sigforge.application.strategy_engine.contract import StrategyAction
    from sigforge.application.strategy_engine.strategy_decision_to_intent import StrategyDecisionToTradeIntentAdapter
    d = _legacy_open_decision()
    assert d.action in (StrategyAction.OPEN_LONG, StrategyAction.OPEN_SHORT)
    assert not getattr(d, "authority_id", "")
    try:
        StrategyDecisionToTradeIntentAdapter._validate_decision(d, now=_now())
    except Exception as exc:
        assert str(exc)
        return
    raise AssertionError("legacy decision passed C06 validation")

def test_g_legacy_intent_rejected_by_production_gate():
    """Legacy intent (non-canonical source) must fail production gate."""
    from sigforge.application.production_canonical_gate import ProductionCanonicalTradeIntentGate
    from sigforge.application.strategy_engine.intent_adapter import strategy_decision_to_intent
    d = _legacy_open_decision()
    intent = strategy_decision_to_intent(d, symbol="BTC/USDT")
    assert intent is not None
    gate = ProductionCanonicalTradeIntentGate(resolver=None)
    try:
        gate.validate(intent)
    except Exception as exc:
        assert str(exc)
        return
    raise AssertionError("legacy intent passed production gate")
