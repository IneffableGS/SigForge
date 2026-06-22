from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


def _intent(**overrides):
    base = dict(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )
    base.update(overrides)
    return TradeIntent(**base)


def test_intent_defaults_to_spot_no_leverage():
    intent = _intent()
    assert intent.leverage == 1
    assert intent.margin_mode == "isolated"


def test_intent_accepts_leverage_and_margin_mode():
    intent = _intent(leverage=3, margin_mode="cross")
    assert intent.leverage == 3
    assert intent.margin_mode == "cross"


def test_leverage_must_be_at_least_one():
    with pytest.raises(ValidationError):
        _intent(leverage=0)


def test_size_pct_bounds_enforced():
    with pytest.raises(ValidationError):
        EntrySpec(type="market", size_pct_equity=Decimal("0.5"))
