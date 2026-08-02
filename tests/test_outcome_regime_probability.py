"""OUTCOME payload carries regime_probability (additive, backward compatible)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.application.outcome import build_outcome
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity="0.05"),
        exit=ExitSpec(stop_loss_pct="0.02", take_profit_pct="0.06"),
        valid_until=datetime(2026, 8, 2, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="test",
    )


def _order() -> OrderResult:
    return OrderResult(success=True, order_id="o1")


def test_build_outcome_carries_regime_probability():
    outcome = build_outcome(
        "t1",
        _intent(),
        _order(),
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
    )
    assert outcome.regime == "trending"
    assert outcome.regime_probability == {"trending": 0.7, "ranging": 0.3}


def test_build_outcome_without_probability_defaults_none():
    outcome = build_outcome("t1", _intent(), _order(), regime="trending")
    assert outcome.regime == "trending"
    assert outcome.regime_probability is None
