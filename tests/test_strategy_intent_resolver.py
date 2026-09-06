"""P1: certified candidate -> StrategyEngine -> TradeIntent (sole producer)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import ExitPlan, MarketContext
from sigforge.application.strategy_engine.strategy_intent_resolver import (
    EvidenceMeta,
    StrategyIntentResolver,
)
from sigforge.contracts.first_order_candidate import FirstOrderCandidate


def _candidate(*, certified: bool = True) -> FirstOrderCandidate:
    decision_ref = "cert-" + "0" * 59
    decision_fp = "0" * 64
    return FirstOrderCandidate(
        symbol="BTC/USDT",
        horizon=6,
        direction="long",
        strategy_id="s1",
        model_id="m1",
        gross_edge_bps=40.0,
        tca_bps=15.0,
        net_edge_bps=25.0,
        ci_low_bps=25.0,
        ci_high_bps=40.0,
        certified=certified,
        evidence_fingerprint="ev-1",
        certification_decision_ref=decision_ref if certified else "",
        certification_decision_fingerprint=decision_fp if certified else "",
    )


def _market() -> MarketContext:
    return MarketContext(symbol="BTC/USDT", timestamp=datetime.now(timezone.utc), regime="trending")


def _plan() -> ExitPlan:
    return ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )


def test_certified_candidate_produces_strategy_intent() -> None:
    intent = StrategyIntentResolver().resolve(
        candidate=_candidate(),
        market=_market(),
        equity_usdt=Decimal("200"),
        exit_plan=_plan(),
        evidence=EvidenceMeta(
            evidence_id="ev-1",
            model_version="m1",
            feature_version="f1",
            sample_count=60,
            confidence=Decimal("0.7"),
        ),
    )
    assert intent is not None
    assert intent.strategy_source is not None
    assert intent.strategy_source["candidate_id"] == "s1"
    assert intent.strategy_source["evidence_id"] == "ev-1"


def test_missing_exit_plan_fails_closed() -> None:
    intent = StrategyIntentResolver().resolve(
        candidate=_candidate(),
        market=_market(),
        equity_usdt=Decimal("200"),
        exit_plan=None,
    )
    assert intent is None


def test_uncertified_candidate_fails_closed() -> None:
    intent = StrategyIntentResolver().resolve(
        candidate=_candidate(certified=False),
        market=_market(),
        equity_usdt=Decimal("200"),
        exit_plan=_plan(),
    )
    assert intent is None


def test_missing_equity_fails_closed() -> None:
    intent = StrategyIntentResolver().resolve(
        candidate=_candidate(),
        market=_market(),
        equity_usdt=Decimal("0"),
        exit_plan=_plan(),
    )
    assert intent is None
