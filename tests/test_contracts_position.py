from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.position import Position


def _position(**overrides):
    base = dict(
        position_id="p1",
        symbol="BTC/USDT",
        side="long",
        size=Decimal("0.1"),
        entry_price=Decimal("100"),
        signal_id="i1",
        opened_at=datetime.now(timezone.utc),
    )
    base.update(overrides)
    return Position(**base)


def test_position_defaults():
    pos = _position()
    assert pos.status == "open"
    assert pos.leverage == 1
    assert pos.liquidation_price is None
    assert pos.take_profit_order_ids == []


def test_position_with_leverage_and_liquidation():
    pos = _position(leverage=3, liquidation_price=Decimal("70"))
    assert pos.leverage == 3
    assert pos.liquidation_price == Decimal("70")
