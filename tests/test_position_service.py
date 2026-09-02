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


def test_build_preview_does_not_persist_when_repo_given(tmp_path):
    from sigforge.persistence.repository import Repository

    repo = Repository(tmp_path / "qf.db")
    pos = build_position_from_execution(_intent(), _result(), repository=repo)
    # T1/Wave C: preview-only — direct negative assertion, no repository write.
    assert repo.get_position(pos.position_id) is None
    assert repo.count_open_positions() == 0


def test_canonical_position_persists_via_fill_projection(tmp_path):
    from decimal import Decimal

    from sigforge.persistence.repository import Repository

    repo = Repository(tmp_path / "qf.db")
    repo.record_fill(
        fill_id="f1", symbol="BTC/USDT", side="buy", amount=Decimal("0.3"),
        price=Decimal("100"), intent_type="open_long", immutable=True,
    )
    pos = repo.recompute_position("BTC/USDT")
    assert pos is not None
    assert repo.get_position(pos.position_id) is not None
    assert repo.count_open_positions() == 1


def test_repeated_preview_does_not_change_canonical(tmp_path):
    from decimal import Decimal

    from sigforge.persistence.repository import Repository

    repo = Repository(tmp_path / "qf.db")
    repo.record_fill(
        fill_id="f1", symbol="BTC/USDT", side="buy", amount=Decimal("0.1"),
        price=Decimal("60000"), intent_type="open_long", immutable=True,
    )
    repo.record_fill(
        fill_id="f2", symbol="BTC/USDT", side="buy", amount=Decimal("0.1"),
        price=Decimal("61000"), intent_type="add", immutable=True,
    )
    canonical = repo.recompute_position("BTC/USDT")
    assert canonical is not None
    assert canonical.size == Decimal("0.2")
    build_position_from_execution(_intent(), _result(), repository=repo)
    build_position_from_execution(_intent(), _result(), repository=repo)
    after = repo.recompute_position("BTC/USDT")
    assert after is not None
    assert after.size == Decimal("0.2")
    assert after.entry_price == Decimal("60500")
