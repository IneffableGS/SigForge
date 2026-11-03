"""WP-08F F-2A: BinanceExchange query / open_orders / cancel / cid idempotency.

Asserts the final ccxt method/parameter mapping for the non-happy lifecycle
(query -> open_orders -> cancel -> final query) and client_order_id
idempotency. Uses a mock ccxt client; never touches the network.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.layer5_execution.exchange.binance import (
    BinanceExchange,
    stable_client_order_id,
)


class _RecordingCcxt:
    def __init__(self) -> None:
        self.fetch_order_calls: list[tuple] = []
        self.fetch_open_orders_calls: list[tuple] = []
        self.cancel_order_calls: list[tuple] = []
        self.create_order_calls: list[tuple] = []
        self.order_state: dict | None = None
        self.open_orders: list[dict] = []
        self.existing_for_cid: dict | None = None

    def fetch_order(self, order_id, symbol, params=None):
        self.fetch_order_calls.append((order_id, symbol, params))
        if self.existing_for_cid is not None and params and params.get("origClientOrderId") == self.existing_for_cid.get("clientOrderId"):
            return self.existing_for_cid
        return self.order_state

    def fetch_open_orders(self, symbol=None):
        self.fetch_open_orders_calls.append((symbol,))
        return self.open_orders

    def cancel_order(self, order_id, symbol, params=None):
        self.cancel_order_calls.append((order_id, symbol, params))
        return {"id": order_id, "symbol": symbol, "status": "canceled"}

    def create_order(self, symbol, order_type, side, amount, price=None, params=None):
        self.create_order_calls.append((symbol, order_type, side, amount, price, dict(params or {})))
        return {
            "id": "f2a-order-1",
            "clientOrderId": (params or {}).get("newClientOrderId"),
            "symbol": symbol,
            "status": "new",
            "filled": 0.0,
            "remaining": amount,
            "average": None,
            "price": price,
        }

    def fetch_balance(self):
        return {"free": {"USDT": Decimal("5000")}}


def _make_exchange(*, idempotent: bool = True) -> tuple[BinanceExchange, _RecordingCcxt]:
    client = _RecordingCcxt()
    ex = BinanceExchange(
        client=client,
        market_type="future",
        adapter_idempotency_v0=idempotent,
    )
    return ex, client


# ---------------------------------------------------------------------------
# query_order
# ---------------------------------------------------------------------------


def test_query_order_by_id_maps_to_fetch_order():
    ex, client = _make_exchange()
    client.order_state = {"id": "o1", "status": "new"}
    result = ex.query_order("BTC/USDT:USDT", order_id="o1")
    assert result == client.order_state
    assert client.fetch_order_calls == [("o1", "BTC/USDT:USDT", None)]


def test_query_order_by_client_order_id_uses_orig_client_order_id_param():
    ex, client = _make_exchange()
    client.order_state = {"id": "o1", "status": "canceled"}
    result = ex.query_order("BTC/USDT:USDT", client_order_id="f2a-cid")
    assert result == client.order_state
    assert client.fetch_order_calls == [
        (None, "BTC/USDT:USDT", {"origClientOrderId": "f2a-cid"})
    ]


def test_query_order_not_found_returns_none():
    ex, client = _make_exchange()
    client.order_state = None
    # Venue returns None (no order row): query_order surfaces None.
    result = ex.query_order("BTC/USDT:USDT", client_order_id="gone")
    assert result is None


# ---------------------------------------------------------------------------
# fetch_open_orders
# ---------------------------------------------------------------------------


def test_fetch_open_orders_forwards_symbol():
    ex, client = _make_exchange()
    client.open_orders = [{"id": "o1", "status": "new"}]
    result = ex.fetch_open_orders("BTC/USDT:USDT")
    assert result == client.open_orders
    assert client.fetch_open_orders_calls == [("BTC/USDT:USDT",)]


# ---------------------------------------------------------------------------
# cancel_order
# ---------------------------------------------------------------------------


def test_cancel_order_maps_id_and_symbol():
    ex, client = _make_exchange()
    result = ex.cancel_order("o1", "BTC/USDT:USDT")
    assert result["status"] == "canceled"
    assert client.cancel_order_calls == [("o1", "BTC/USDT:USDT", None)]


# ---------------------------------------------------------------------------
# order status classification
# ---------------------------------------------------------------------------


def test_order_is_open_and_filled_classification():
    ex, client = _make_exchange()

    client.order_state = {"status": "new"}
    assert ex.order_is_open("o1", "BTC/USDT:USDT") is True
    assert ex.order_is_filled("o1", "BTC/USDT:USDT") is False

    client.order_state = {"status": "closed"}
    assert ex.order_is_open("o1", "BTC/USDT:USDT") is False
    assert ex.order_is_filled("o1", "BTC/USDT:USDT") is True

    client.order_state = {"status": "canceled"}
    assert ex.order_is_open("o1", "BTC/USDT:USDT") is False
    assert ex.order_is_filled("o1", "BTC/USDT:USDT") is False


# ---------------------------------------------------------------------------
# client_order_id idempotency (real-venue behavior pre-check)
# ---------------------------------------------------------------------------


def test_same_client_order_id_returns_existing_without_second_create():
    """Stable cid: a second create with the same cid must return the existing
    order (query-before-create), never submit a duplicate real order."""

    ex, client = _make_exchange()
    cid = stable_client_order_id("f2a-intent-entry")
    existing = {
        "id": "existing-1",
        "clientOrderId": cid,
        "status": "new",
        "symbol": "BTC/USDT:USDT",
        "side": "buy",
        "timestamp": int(__import__("time").time() * 1000),
    }
    client.existing_for_cid = existing

    # Submit with a stable cid: adapter queries by cid first; mock returns the
    # existing order, so the adapter must NOT issue a second create_order.
    result = ex.create_entry_order(
        "BTC/USDT:USDT",
        "buy",
        "limit",
        Decimal("0.001"),
        price=Decimal("60000"),
        client_order_id=cid,
    )
    assert result == existing
    assert client.create_order_calls == []
    assert client.fetch_order_calls[-1] == (None, "BTC/USDT:USDT", {"origClientOrderId": cid})
