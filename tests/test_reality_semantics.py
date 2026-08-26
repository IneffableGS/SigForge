"""Reality / Evidence semantics regression tests.

Pin the five-layer distinction: IMPLEMENTED / EXECUTED / ADVISORY_ONLY /
DECISION_CAUSAL / MAINNET_VERIFIED must never be conflated in code behavior.
These tests are read-only assertions over real semantics (no fabrication).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.candidate_lifecycle import candidate_mainline_blocks_execution
from sigforge.application.readiness.small_live_readiness import (
    SmallLiveReadinessState,
    current_readiness_verdict,
    evaluate_small_live_readiness,
)
from sigforge.application.strategy_engine.contract import ExitPlan, MarketContext
from sigforge.application.strategy_engine.strategy_intent_resolver import (
    StrategyIntentResolver,
)
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.layer7_evolution.alpha.canonical_cost import expected_round_trip_cost
from sigforge.layer7_evolution.alpha.trade_attribution import (
    TradeAttributionInputs,
    compute_trade_attribution,
)
from sigforge.layer7_evolution.research.governance import (
    venue_cost_verified_from_provider,
)
from sigforge.layer7_evolution.research.validation import base_round_trip_cost_bps
from sigforge.pilot.intent import PilotConfig, build_pilot_intent, validate_pilot_intent
from sigforge.pilot.context import PilotPhase
from sigforge.contracts.intent_source import IntentSource


def test_a_human_outcome_is_not_alpha_evidence() -> None:
    """Pilot/HUMAN outcome must never be strategy alpha attribution."""
    attr = compute_trade_attribution(
        TradeAttributionInputs(
            strategy_id="pilot-run",
            candidate_id=None,
            evidence_id=None,
            model_version=None,
            feature_version=None,
            regime=None,
            horizon=None,
            direction="long",
            entry_price=Decimal("100"),
            exit_price=Decimal("101"),
            quantity=Decimal("0.06"),
            is_operational=True,
        )
    )
    assert attr.is_strategy_alpha is False


def test_a_pilot_intent_is_human_and_rejects_alpha_ref() -> None:
    cfg = PilotConfig(phase=PilotPhase.P4_MAINNET_200)
    intent = build_pilot_intent(
        cfg, symbol="SOL/USDT", side="long", equity_usdt=Decimal("200")
    )
    assert intent.intent_source == IntentSource.HUMAN
    assert intent.alpha_ref is None
    assert validate_pilot_intent(intent, cfg) == []


def test_b_uncertified_candidate_never_produces_alpha_intent() -> None:
    resolver = StrategyIntentResolver()
    candidate = FirstOrderCandidate(
        symbol="SOL/USDT",
        horizon=6,
        direction="long",
        gross_edge_bps=40.0,
        tca_bps=15.0,
        net_edge_bps=25.0,
        ci_low_bps=25.0,
        certified=False,
    )
    market = MarketContext(symbol="SOL/USDT", timestamp=datetime.now(timezone.utc))
    plan = ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    assert (
        resolver.resolve(
            candidate=candidate,
            market=market,
            equity_usdt=Decimal("200"),
            exit_plan=plan,
        )
        is None
    )
    assert candidate_mainline_blocks_execution(authorization_verdict="BLOCKED") is True


def test_c_advisory_intent_cannot_bypass_candidate_authorization() -> None:
    """A certified-required rejection must not map to an executable intent."""
    from sigforge.application.strategy_engine.contract import (
        StrategyAction,
        StrategyDecision,
        StrategyRejectionReason,
    )
    from sigforge.application.strategy_engine.intent_adapter import (
        strategy_decision_to_intent,
    )

    reject = StrategyDecision(
        action=StrategyAction.REJECT,
        rejection_reason=StrategyRejectionReason.CERTIFICATION_REQUIRED,
        decision_reason="no certification",
    )
    assert strategy_decision_to_intent(reject, symbol="SOL/USDT") is None


def test_d_cost_model_has_no_spread_double_counting() -> None:
    """18.1bps already contains a 4bps assumed round-trip spread; the venue
    provider only gates venue_verified and never adds spread on top."""
    total = base_round_trip_cost_bps()
    assert abs(total - 18.1) < 0.01

    cost = expected_round_trip_cost(
        one_leg_fee_bps=Decimal("5"),
        one_leg_spread_bps=Decimal("2"),
        one_leg_slippage_bps=Decimal("2"),
        one_leg_impact_bps=Decimal("0"),
        funding_bps=Decimal("0"),
        precision_bps=Decimal("0.1"),
    )
    assert cost.fee_bps == Decimal("10")
    assert cost.spread_bps == Decimal("4")
    assert cost.slippage_bps == Decimal("4")
    assert abs(float(cost.total_bps) - 18.1) < 0.01

    class _FakeProvider:
        def __init__(self, value):
            self._value = value

        def spread_bps(self, *, symbol, ts_ms):
            return self._value

    assert (
        venue_cost_verified_from_provider(
            _FakeProvider(Decimal("8")), symbol="SOL/USDT", probe_ts_ms=[1, 2]
        )
        is True
    )
    assert (
        venue_cost_verified_from_provider(
            _FakeProvider(None), symbol="SOL/USDT", probe_ts_ms=[1]
        )
        is False
    )


def test_e_real_trading_eligibility_is_false_by_derivation() -> None:
    """REAL_TRADING_ELIGIBLE=FALSE is derived from 33 required capabilities."""
    verdict = evaluate_small_live_readiness(SmallLiveReadinessState())
    assert verdict.eligible is False
    assert len(verdict.blockers) == len(SmallLiveReadinessState.__dataclass_fields__)
    assert current_readiness_verdict().eligible is False
