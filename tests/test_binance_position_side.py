"""B2: Binance Hedge-mode positionSide semantics (no reduceOnly in dual mode)."""

from __future__ import annotations

import time
from decimal import Decimal

import pytest

from sigforge.layer5_execution.exchange.binance import (
    BinanceExchange,
    IdempotencyCollisionError,
)


class _FakeCcxt:
    def __init__(self, existing=None):
        self.created = []
        self._existing = existing
        self._dual = True

    def fapiprivate_get_positionside_dual(self):
        return {"dualSidePosition": self._dual}

    def create_order(self, symbol, type_, side, amount, price=None, params=None):
        params = params or {}
        self.created.append(
            {
                "symbol": symbol,
                "type": type_,
                "side": side,
                "amount": amount,
                "price": price,
                "params": params,
            }
        )
        return {
            "id": f"o{len(self.created)}",
            "symbol": symbol,
            "side": side,
            "amount": amount,
            "price": price,
            "status": "closed",
            "average": float(price or 0),
            "info": {"positionSide": params.get("positionSide", "BOTH")},
        }

    def fetch_order(self, order_id=None, symbol=None, params=None):
        if params and "origClientOrderId" in params and self._existing is not None:
            return self._existing
        raise Exception("order not found")


def _adapter(fake, *, hedge=False, idem=False):
    exchange = BinanceExchange(client=fake, adapter_idempotency_v0=idem)
    if hedge:
        exchange.set_hedge_mode(True)
    return exchange


def test_fetch_position_mode_reads_dual_side_position() -> None:
    fake = _FakeCcxt()
    adapter = _adapter(fake)
    assert adapter.fetch_position_mode() is True


def test_one_way_preserves_legacy_reduce_only_params() -> None:
    fake = _FakeCcxt()
    adapter = _adapter(fake)
    adapter.create_entry_order(
        "SOL/USDT", "sell", "market", Decimal("1"), client_order_id="c1",
        reduce_only=True,
    )
    params = fake.created[0]["params"]
    assert params["reduceOnly"] is True
    assert "positionSide" not in params


def test_hedge_open_long_sends_position_side_long_without_reduce_only() -> None:
    fake = _FakeCcxt()
    adapter = _adapter(fake, hedge=True)
    adapter.create_entry_order(
        "SOL/USDT", "buy", "market", Decimal("1"), client_order_id="c1"
    )
    params = fake.created[0]["params"]
    assert params["positionSide"] == "LONG"
    assert "reduceOnly" not in params


def test_hedge_open_short_sends_position_side_short() -> None:
    fake = _FakeCcxt()
    adapter = _adapter(fake, hedge=True)
    adapter.create_entry_order(
        "SOL/USDT", "sell", "market", Decimal("1"), client_order_id="c1"
    )
    params = fake.created[0]["params"]
    assert params["positionSide"] == "SHORT"
    assert "reduceOnly" not in params


def test_hedge_explicit_position_side_wins() -> None:
    fake = _FakeCcxt()
    adapter = _adapter(fake, hedge=True)
    adapter.create_entry_order(
        "SOL/USDT", "sell", "market", Decimal("1"), client_order_id="c1",
        position_side="LONG",
    )
    params = fake.created[0]["params"]
    assert params["positionSide"] == "LONG"
    assert "reduceOnly" not in params


def test_hedge_reduce_only_buy_maps_to_short_without_reduce_only() -> None:
    """Flatten path: reduce_only=True + buy must become SHORT (no reduceOnly)."""
    fake = _FakeCcxt()
    adapter = _adapter(fake, hedge=True)
    adapter.create_entry_order(
        "SOL/USDT", "buy", "market", Decimal("1"), client_order_id="c1",
        reduce_only=True,
    )
    params = fake.created[0]["params"]
    assert params["positionSide"] == "SHORT"
    assert "reduceOnly" not in params


def test_hedge_stop_loss_sell_gets_long_position_side() -> None:
    fake = _FakeCcxt()
    adapter = _adapter(fake, hedge=True)
    adapter.create_stop_loss(
        "SOL/USDT", "sell", Decimal("1"), Decimal("75.0")
    )
    params = fake.created[0]["params"]
    assert params["positionSide"] == "LONG"
    # Binance USDT-M market-stop: ccxt maps type=market + stopLossPrice to
    # STOP_MARKET (venue stopPrice). This is the live-verified contract used by
    # the P3/P4 protection orders (algo namespace, accepted by the venue);
    # ``stopLossPrice`` is the adapter-level trigger key, never ``stopPrice``.
    assert params["stopLossPrice"] == 75.0


def test_hedge_take_profit_buy_gets_short_position_side() -> None:
    fake = _FakeCcxt()
    adapter = _adapter(fake, hedge=True)
    adapter.create_take_profit(
        "SOL/USDT", "buy", Decimal("1"), Decimal("76.0")
    )
    params = fake.created[0]["params"]
    assert params["positionSide"] == "SHORT"


def test_idempotency_hedge_position_side_mismatch_fails_closed() -> None:
    existing = {
        "symbol": "SOL/USDT",
        "side": "sell",
        "timestamp": time.time() * 1000,
        "info": {"positionSide": "LONG"},
    }
    fake = _FakeCcxt(existing=existing)
    adapter = _adapter(fake, hedge=True, idem=True)
    with pytest.raises(IdempotencyCollisionError):
        adapter.create_entry_order(
            "SOL/USDT", "sell", "market", Decimal("1"), client_order_id="c1",
            position_side="SHORT",
        )


def test_idempotency_hedge_position_side_match_returns_existing() -> None:
    existing = {
        "symbol": "SOL/USDT",
        "side": "sell",
        "timestamp": time.time() * 1000,
        "info": {"positionSide": "SHORT"},
    }
    fake = _FakeCcxt(existing=existing)
    adapter = _adapter(fake, hedge=True, idem=True)
    result = adapter.create_entry_order(
        "SOL/USDT", "sell", "market", Decimal("1"), client_order_id="c1",
        position_side="SHORT",
    )
    assert result is existing
    assert fake.created == []
