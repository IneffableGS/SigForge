"""WP-03: OrderStatus lifecycle, immutable fills, position recompute."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.order_lifecycle import OrderStatus, can_transition
from sigforge.core.config.settings import ExecutionSettings
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def _oms(tmp_path, *, oms_lifecycle_v0: bool = False, fill_immutable_v0: bool = False):
    repo = Repository(tmp_path / "oms.db")
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    oms = OrderManagementSystem(
        ex,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=oms_lifecycle_v0,
        fill_immutable_v0=fill_immutable_v0,
    )
    return oms, repo


def test_order_status_states_frozen() -> None:
    assert set(OrderStatus) == {
        OrderStatus.CREATED,
        OrderStatus.PENDING_APPROVAL,
        OrderStatus.ACCEPTED,
        OrderStatus.SUBMITTED,
        OrderStatus.PARTIAL_FILLED,
        OrderStatus.FILLED,
        OrderStatus.REJECTED,
        OrderStatus.CANCELED,
        OrderStatus.FAILED,
        OrderStatus.EXPIRED,
    }
    assert OrderStatus.CREATED == "created"
    assert OrderStatus.SUBMITTED == "submitted"
    assert OrderStatus.PARTIAL_FILLED == "partial_filled"
    assert OrderStatus.FILLED == "filled"


def test_order_status_happy_path_transitions() -> None:
    assert can_transition(OrderStatus.CREATED, OrderStatus.PENDING_APPROVAL)
    assert can_transition(OrderStatus.PENDING_APPROVAL, OrderStatus.ACCEPTED)
    assert can_transition(OrderStatus.ACCEPTED, OrderStatus.SUBMITTED)
    assert can_transition(OrderStatus.SUBMITTED, OrderStatus.PARTIAL_FILLED)
    assert can_transition(OrderStatus.PARTIAL_FILLED, OrderStatus.FILLED)
    assert can_transition(OrderStatus.SUBMITTED, OrderStatus.FILLED)


def test_order_status_exception_and_illegal_transitions() -> None:
    assert can_transition(OrderStatus.CREATED, OrderStatus.REJECTED)
    assert can_transition(OrderStatus.SUBMITTED, OrderStatus.CANCELED)
    assert can_transition(OrderStatus.ACCEPTED, OrderStatus.FAILED)
    assert can_transition(OrderStatus.PENDING_APPROVAL, OrderStatus.EXPIRED)
    assert not can_transition(OrderStatus.FILLED, OrderStatus.SUBMITTED)
    assert not can_transition(OrderStatus.REJECTED, OrderStatus.ACCEPTED)
    assert not can_transition(OrderStatus.CREATED, OrderStatus.FILLED)


def test_fill_immutable_v0_defaults_off() -> None:
    assert ExecutionSettings().fill_immutable_v0 is False
    assert ExecutionSettings().oms_lifecycle_v0 is False


def test_flag_off_record_fill_may_overwrite(tmp_path) -> None:
    oms, repo = _oms(tmp_path, fill_immutable_v0=False)
    oms.record_fill(
        fill_id="fill-1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.10"),
        price=Decimal("100"),
        intent_type="open_long",
    )
    oms.record_fill(
        fill_id="fill-1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.99"),
        price=Decimal("200"),
        intent_type="open_long",
    )
    fills = repo.list_fills()
    assert len(fills) == 1
    assert Decimal(fills[0]["amount"]) == Decimal("0.99")
    assert Decimal(fills[0]["price"]) == Decimal("200")


def test_flag_on_duplicate_fill_id_is_idempotent_noop(tmp_path) -> None:
    oms, repo = _oms(tmp_path, fill_immutable_v0=True)
    oms.record_fill(
        fill_id="fill-imm-1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.10"),
        price=Decimal("100"),
        intent_type="open_long",
        filled_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    oms.record_fill(
        fill_id="fill-imm-1",
        symbol="BTC/USDT",
        side="sell",
        amount=Decimal("9.99"),
        price=Decimal("999"),
        intent_type="close",
    )
    fills = [f for f in repo.list_fills() if f["fill_id"] == "fill-imm-1"]
    assert len(fills) == 1
    assert fills[0]["side"] == "buy"
    assert Decimal(fills[0]["amount"]) == Decimal("0.10")
    assert Decimal(fills[0]["price"]) == Decimal("100")
    assert fills[0]["intent_type"] == "open_long"


def test_recompute_position_converges_after_multiple_fills(tmp_path) -> None:
    oms, repo = _oms(tmp_path, oms_lifecycle_v0=True, fill_immutable_v0=True)
    oms.record_fill(
        fill_id="f-a",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.10"),
        price=Decimal("100"),
        intent_type="open_long",
        filled_at=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
    )
    oms.record_fill(
        fill_id="f-b",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.10"),
        price=Decimal("120"),
        intent_type="add",
        filled_at=datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc),
    )
    projected = oms.recompute_position("BTC/USDT")
    assert projected is not None
    assert projected.symbol == "BTC/USDT"
    assert projected.side == "long"
    assert projected.size == Decimal("0.20")
    assert projected.entry_price == Decimal("110")
    assert projected.status == "open"

    again = repo.recompute_position("BTC/USDT")
    assert again is not None
    assert again.size == projected.size
    assert again.entry_price == projected.entry_price
    assert again.side == projected.side

    stored = repo.get_open_position_for_symbol("BTC/USDT")
    assert stored is not None
    assert stored.size == Decimal("0.20")
    assert stored.entry_price == Decimal("110")


def test_oms_transition_order_enforces_lifecycle(tmp_path) -> None:
    oms, repo = _oms(tmp_path, oms_lifecycle_v0=True)
    oms.create_order(order_id="ord-1", symbol="BTC/USDT", client_order_id="c1")
    assert repo.get_order_status("ord-1") == OrderStatus.CREATED
    oms.transition_order("ord-1", OrderStatus.PENDING_APPROVAL)
    oms.transition_order("ord-1", OrderStatus.ACCEPTED)
    oms.transition_order("ord-1", OrderStatus.SUBMITTED)
    assert repo.get_order_status("ord-1") == OrderStatus.SUBMITTED
    with pytest.raises(ValueError, match="(?i)transition|illegal|invalid"):
        oms.transition_order("ord-1", OrderStatus.CREATED)
