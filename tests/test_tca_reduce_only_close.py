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


class _CcxtFeeFakeExchange(FakeExchange):
    """Adapter-shaped exchange: ``fetch_order`` returns a ccxt-style fee dict.

    Mirrors the real BinanceExchange adapter (``fetch_order`` returns a ccxt
    order dict whose ``fee`` is a dict with ``cost``/``currency`` when known).
    """

    def __init__(self, fee, **kwargs):
        super().__init__(**kwargs)
        self._fee_override = fee

    def fetch_order(self, order_id: str, symbol: str) -> dict:
        order = super().fetch_order(order_id, symbol)
        order["fee"] = self._fee_override
        return order


def _oms_with(tmp_path: Path, exchange: FakeExchange):
    repo = Repository(tmp_path / "ledger.db")
    return OrderManagementSystem(
        exchange,
        None,
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )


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


def test_reduce_only_close_parses_ccxt_dict_fee(tmp_path):
    """Adapter-shaped: fee dict with cost must yield fee_usdt AND fill truth."""
    ex = _CcxtFeeFakeExchange(
        fee={"cost": "0.5", "currency": "USDT"},
        prices={"BTC/USDT": Decimal("65183.5")},
    )
    ex.set_position_size("BTC/USDT", Decimal("1.0"))
    oms = _oms_with(tmp_path, ex)
    res = oms.execute_reduce_only_close(
        symbol="BTC/USDT", amount=Decimal("0.5"), client_order_id="close-ccxt"
    )
    assert res.success is True
    assert res.close_execution_verified is True
    assert res.fill_price is not None
    assert res.fee_usdt == Decimal("0.5")


def test_reduce_only_close_missing_fee_cost_stays_none(tmp_path):
    """Fee dict without cost is UNKNOWN: fee None, fill truth still resolved."""
    ex = _CcxtFeeFakeExchange(
        fee={"currency": "USDT"},
        prices={"BTC/USDT": Decimal("65183.5")},
    )
    ex.set_position_size("BTC/USDT", Decimal("1.0"))
    oms = _oms_with(tmp_path, ex)
    res = oms.execute_reduce_only_close(
        symbol="BTC/USDT", amount=Decimal("0.5"), client_order_id="close-ccxt2"
    )
    assert res.success is True
    assert res.close_execution_verified is True
    assert res.fill_price is not None  # fee failure must not degrade fill truth
    assert res.fee_usdt is None


def test_reduce_only_close_unparseable_fee_never_blocks_fill(tmp_path):
    """Any fee parse failure decouples: fill recovery must still succeed."""
    ex = _CcxtFeeFakeExchange(
        fee="not-a-decimal",
        prices={"BTC/USDT": Decimal("65183.5")},
    )
    ex.set_position_size("BTC/USDT", Decimal("1.0"))
    oms = _oms_with(tmp_path, ex)
    res = oms.execute_reduce_only_close(
        symbol="BTC/USDT", amount=Decimal("0.5"), client_order_id="close-ccxt3"
    )
    assert res.success is True
    assert res.close_execution_verified is True
    assert res.fill_price is not None
    assert res.fee_usdt is None
