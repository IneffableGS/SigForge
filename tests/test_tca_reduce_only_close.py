"""Regression tests: reduce-only close records realized fee when known."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.persistence.repository import Repository


def _oms(tmp_path: Path):
    repo = Repository(tmp_path / "ledger.db")
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("65183.5")})
    oms = OrderManagementSystem(
        ex,
        None,
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    return oms, ex, repo


def test_reduce_only_close_records_realized_fee_when_known(tmp_path):
    oms, ex, _repo = _oms(tmp_path)
    ex.set_position_size("BTC/USDT", Decimal("1.0"))
    ex.fill_fee = Decimal("0.5")
    res = oms.execute_reduce_only_close(
        symbol="BTC/USDT", amount=Decimal("0.5"), client_order_id="close-1"
    )
    assert res.success is True
    assert res.close_execution_verified is True
    assert res.fee_usdt == Decimal("0.5")


def test_reduce_only_close_preserves_fee_none_when_unknown(tmp_path):
    oms, ex, _repo = _oms(tmp_path)
    ex.set_position_size("BTC/USDT", Decimal("1.0"))
    res = oms.execute_reduce_only_close(
        symbol="BTC/USDT", amount=Decimal("0.5"), client_order_id="close-2"
    )
    assert res.success is True
    assert res.fee_usdt is None  # UNKNOWN stays None (no silent coercion to 0)
