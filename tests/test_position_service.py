from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.position_service import build_position_from_execution


def _intent(intent_type=IntentType.OPEN_LONG, leverage=3, trailing=None):
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06"), trailing_pct=trailing),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
        leverage=leverage,
    )


def _result():
    return OrderResult(
        success=True,
        order_id="o1",
        fill_price=Decimal("100"),
        amount=Decimal("0.3"),
        stop_loss_order_id="sl1",
        take_profit_order_id="tp1",
        stop_loss_price=Decimal("98"),
        take_profit_price=Decimal("106"),
        position_id="pos-1",
        leverage=3,
        liquidation_price=Decimal("67"),
    )


def test_build_long_position_carries_leverage_and_liquidation():
    pos = build_position_from_execution(_intent(), _result())
    assert pos.side == "long"
    assert pos.leverage == 3
    assert pos.liquidation_price == Decimal("67")
    assert pos.size == Decimal("0.3")
    assert pos.take_profit_order_ids == ["tp1"]


def test_build_short_position_side():
    pos = build_position_from_execution(_intent(intent_type=IntentType.OPEN_SHORT), _result())
    assert pos.side == "short"


def test_build_persists_when_repo_given(tmp_path):
    from sigforge.persistence.repository import Repository

    repo = Repository(tmp_path / "qf.db")
    pos = build_position_from_execution(_intent(), _result(), repository=repo)
    assert repo.get_position(pos.position_id) is not None
