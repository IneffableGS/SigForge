"""WP-08 T5: Exchange failure → OMS OrderStatus mapping."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import (
    ExchangeFailureKind,
    OrderManagementSystem,
    classify_exchange_failure,
)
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


def _oms(tmp_path):
    repo = Repository(tmp_path / "fail.db")
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    oms = OrderManagementSystem(
        ex,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    return oms, repo


def _submitted(oms: OrderManagementSystem, order_id: str = "ord-f1") -> str:
    oms.create_order(order_id=order_id, symbol="BTC/USDT", client_order_id="cf1")
    oms.transition_order(order_id, OrderStatus.ACCEPTED)
    oms.transition_order(order_id, OrderStatus.SUBMITTED)
    return order_id


def test_classify_timeout_rate_limit_disconnect_and_hard_reject() -> None:
    assert classify_exchange_failure(TimeoutError("timed out")) == ExchangeFailureKind.TIMEOUT
    assert classify_exchange_failure(Exception("429 rate limit")) == ExchangeFailureKind.RATE_LIMIT
    assert (
        classify_exchange_failure(ConnectionError("connection reset"))
        == ExchangeFailureKind.DISCONNECT
    )
    assert (
        classify_exchange_failure(Exception("Order rejected: insufficient margin"))
        == ExchangeFailureKind.HARD_REJECT
    )


def test_retryable_failure_keeps_submitted_then_fails(tmp_path) -> None:
    oms, repo = _oms(tmp_path)
    oid = _submitted(oms)

    status = oms.apply_exchange_failure(oid, ExchangeFailureKind.TIMEOUT)
    assert status == OrderStatus.SUBMITTED
    assert repo.get_order_status(oid) == OrderStatus.SUBMITTED

    status = oms.apply_exchange_failure(
        oid, ExchangeFailureKind.RATE_LIMIT, finalize=True
    )
    assert status == OrderStatus.FAILED
    assert repo.get_order_status(oid) == OrderStatus.FAILED


def test_disconnect_keeps_submitted_until_finalize(tmp_path) -> None:
    oms, repo = _oms(tmp_path)
    oid = _submitted(oms, "ord-disc")
    assert oms.apply_exchange_failure(oid, ExchangeFailureKind.DISCONNECT) == OrderStatus.SUBMITTED
    assert (
        oms.apply_exchange_failure(oid, ExchangeFailureKind.DISCONNECT, finalize=True)
        == OrderStatus.FAILED
    )
    assert repo.get_order_status(oid) == OrderStatus.FAILED


def test_hard_reject_from_submitted_is_rejected(tmp_path) -> None:
    oms, repo = _oms(tmp_path)
    oid = _submitted(oms, "ord-hr")
    status = oms.apply_exchange_failure(oid, ExchangeFailureKind.HARD_REJECT)
    assert status == OrderStatus.REJECTED
    assert repo.get_order_status(oid) == OrderStatus.REJECTED


def test_hard_reject_from_partial_filled_is_failed(tmp_path) -> None:
    oms, repo = _oms(tmp_path)
    oid = _submitted(oms, "ord-pf")
    oms.transition_order(oid, OrderStatus.PARTIAL_FILLED)
    status = oms.apply_exchange_failure(oid, ExchangeFailureKind.HARD_REJECT)
    assert status == OrderStatus.FAILED
    assert repo.get_order_status(oid) == OrderStatus.FAILED


def test_retryable_failure_keeps_partial_filled_until_finalize(tmp_path) -> None:
    oms, repo = _oms(tmp_path)
    oid = _submitted(oms, "ord-pf-retry")
    oms.transition_order(oid, OrderStatus.PARTIAL_FILLED)

    status = oms.apply_exchange_failure(oid, ExchangeFailureKind.TIMEOUT)
    assert status == OrderStatus.PARTIAL_FILLED
    assert repo.get_order_status(oid) == OrderStatus.PARTIAL_FILLED

    status = oms.apply_exchange_failure(
        oid, ExchangeFailureKind.DISCONNECT, finalize=True
    )
    assert status == OrderStatus.FAILED
    assert repo.get_order_status(oid) == OrderStatus.FAILED


def test_apply_exchange_failure_requires_lifecycle_flag(tmp_path) -> None:
    repo = Repository(tmp_path / "fail-off.db")
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    oms = OrderManagementSystem(
        ex,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=False,
    )
    oms.create_order(order_id="ord-x", symbol="BTC/USDT")
    with pytest.raises(RuntimeError, match="oms_lifecycle_v0"):
        oms.apply_exchange_failure("ord-x", ExchangeFailureKind.HARD_REJECT)
