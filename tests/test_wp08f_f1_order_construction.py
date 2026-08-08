"""WP-08F F1-C: OrderIntent -> BinanceExchange -> ccxt create_order mapping.

Asserts the *final* ccxt request parameters (symbol, side, type, amount,
price, reduce_only, client_order_id, precision), not merely that a mock was
called. Uses a mock ccxt client; never touches the network or submits orders.
"""

from __future__ import annotations

import time
from decimal import Decimal

from sigforge.layer5_execution.exchange.binance import (
    BinanceExchange,
    stable_client_order_id,
)


class _RecordingCcxt:
    """Records the final args/params passed to ccxt create_order."""

    def __init__(self) -> None:
        self.created: list[tuple] = []
        self.query_results: list[object | None] = []
        self.amount_precision_calls: list[tuple] = []
        self.price_precision_calls: list[tuple] = []

    def create_order(self, symbol, order_type, side, amount, price=None, params=None):
        self.created.append((symbol, order_type, side, amount, price, dict(params or {})))
        return {
            "id": "demo-order-1",
            "clientOrderId": (params or {}).get("newClientOrderId"),
            "symbol": symbol,
            "status": "closed",
            "filled": amount,
            "remaining": 0.0,
            "average": price or 100.0,
            "price": price,
            "timestamp": 1750000000000,
        }

    def fetch_order(self, order_id, symbol, params=None):
        _ = (order_id, symbol, params)
        if self.query_results:
            return self.query_results.pop(0)
        raise Exception("order not found")

    def amount_to_precision(self, symbol, amount):
        self.amount_precision_calls.append((symbol, amount))
        return f"{float(amount):.4f}"

    def price_to_precision(self, symbol, price):
        self.price_precision_calls.append((symbol, price))
        return f"{float(price):.2f}"

    def fetch_balance(self):
        return {"free": {"USDT": Decimal("5000")}}

    def fetch_ticker(self, symbol):
        return {"last": 100.0}

    def set_leverage(self, leverage, symbol):
        _ = (leverage, symbol)

    def load_markets(self):
        return {}


def _make_exchange(*, idempotent: bool = True) -> tuple[BinanceExchange, _RecordingCcxt]:
    client = _RecordingCcxt()
    ex = BinanceExchange(
        client=client,
        market_type="future",
        adapter_idempotency_v0=idempotent,
    )
    return ex, client


# ---------------------------------------------------------------------------
# Market order mapping
# ---------------------------------------------------------------------------


def test_market_order_maps_symbol_side_type_amount_and_client_order_id():
    ex, client = _make_exchange()
    cid = stable_client_order_id("intent-abc_entry")
    ex.create_entry_order(
        "BTC/USDT:USDT",
        "buy",
        "market",
        Decimal("0.001"),
        client_order_id=cid,
    )
    assert len(client.created) == 1
    symbol, order_type, side, amount, price, params = client.created[0]
    assert symbol == "BTC/USDT:USDT"
    assert order_type == "market"
    assert side == "buy"
    assert amount == float(Decimal("0.001"))
    assert price is None  # market order must not pass a price
    # Idempotent adapter normalizes the client order id deterministically.
    assert params["newClientOrderId"] == stable_client_order_id(cid)


def test_market_order_does_not_pass_price_or_tif_params():
    ex, client = _make_exchange()
    ex.create_entry_order(
        "BTC/USDT:USDT",
        "buy",
        "market",
        Decimal("0.001"),
        client_order_id="raw-cid",
    )
    _, _, _, _, price, params = client.created[0]
    assert price is None
    # Adapter does not inject TIF; ccxt defaults apply (documented behavior).
    assert "timeInForce" not in params
    assert "reduceOnly" not in params


# ---------------------------------------------------------------------------
# Limit order mapping
# ---------------------------------------------------------------------------


def test_limit_order_maps_price_and_preserves_client_order_id():
    ex, client = _make_exchange()
    ex.create_entry_order(
        "BTC/USDT:USDT",
        "sell",
        "limit",
        Decimal("0.5"),
        price=Decimal("64000.0"),
        client_order_id="limit-cid",
    )
    symbol, order_type, side, amount, price, params = client.created[0]
    assert symbol == "BTC/USDT:USDT"
    assert order_type == "limit"
    assert side == "sell"
    assert amount == 0.5
    assert price == 64000.0
    assert params["newClientOrderId"] == stable_client_order_id("limit-cid")
    # Adapter does not inject TIF; ccxt default (GTC) applies.
    assert "timeInForce" not in params


# ---------------------------------------------------------------------------
# reduce_only
# ---------------------------------------------------------------------------


def test_reduce_only_maps_to_ccxt_reduceOnly_param():
    ex, client = _make_exchange()
    ex.create_entry_order(
        "BTC/USDT:USDT",
        "sell",
        "market",
        Decimal("0.001"),
        client_order_id="reduce-cid",
        reduce_only=True,
    )
    _, _, _, _, _, params = client.created[0]
    assert params["reduceOnly"] is True


def test_reduce_only_false_omits_reduceOnly_param():
    ex, client = _make_exchange()
    ex.create_entry_order(
        "BTC/USDT:USDT",
        "buy",
        "market",
        Decimal("0.001"),
        client_order_id="plain-cid",
        reduce_only=False,
    )
    _, _, _, _, _, params = client.created[0]
    assert "reduceOnly" not in params


# ---------------------------------------------------------------------------
# Precision handling
# ---------------------------------------------------------------------------


def test_precision_delegates_to_ccxt_exchange():
    ex, client = _make_exchange()
    assert ex.amount_to_precision("BTC/USDT:USDT", Decimal("0.001234567")) == Decimal(
        "0.0012"
    )
    assert ex.price_to_precision("BTC/USDT:USDT", Decimal("64000.123")) == Decimal(
        "64000.12"
    )
    # Adapter forwards float to ccxt (ccxt API shape), so the mock records float.
    assert client.amount_precision_calls == [("BTC/USDT:USDT", 0.001234567)]
    assert client.price_precision_calls == [("BTC/USDT:USDT", 64000.123)]


# ---------------------------------------------------------------------------
# Idempotency (adapter-level, WP-07 semantics preserved)
# ---------------------------------------------------------------------------


def test_idempotent_adapter_queries_existing_order_before_create():
    client = _RecordingCcxt()
    existing = {
        "id": "already-there",
        "status": "open",
        "symbol": "BTC/USDT:USDT",
        "side": "buy",
        "timestamp": int(time.time() * 1000),
    }
    client.query_results.append(existing)
    ex = BinanceExchange(
        client=client,
        market_type="future",
        adapter_idempotency_v0=True,
    )
    result = ex.create_entry_order(
        "BTC/USDT:USDT",
        "buy",
        "market",
        Decimal("0.001"),
        client_order_id="dup-cid",
    )
    assert result == existing
    assert client.created == []  # no duplicate create_order


def test_submit_order_with_business_key_uses_stable_client_order_id():
    ex, client = _make_exchange()
    ex.submit_order(
        "BTC/USDT:USDT",
        "buy",
        "market",
        Decimal("0.001"),
        business_key="intent-xyz",
    )
    _, _, _, _, _, params = client.created[0]
    assert params["newClientOrderId"] == stable_client_order_id("intent-xyz")


# ---------------------------------------------------------------------------
# OrderIntent-derived request (adapter-level, mirrors OMS derivation)
# ---------------------------------------------------------------------------


def test_intent_derived_fields_flow_to_ccxt_request():
    """A TradeIntent's fields, as derived by OMS, reach the ccxt request."""
    from datetime import datetime, timedelta, timezone

    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent

    intent = TradeIntent(
        intent_id="f1-intent-001",
        symbol="BTC/USDT:USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="f1-c",
    )
    ex, client = _make_exchange()
    # OMS derivation: side from intent_type, client_order_id = <intent>_entry.
    cid = f"{intent.intent_id}_entry"
    ex.create_entry_order(
        intent.symbol,
        "buy",
        intent.entry.type,
        Decimal("0.002"),
        client_order_id=cid,
    )
    symbol, order_type, side, amount, price, params = client.created[0]
    assert symbol == "BTC/USDT:USDT"
    assert order_type == "market"
    assert side == "buy"
    assert amount == 0.002
    assert price is None
    assert params["newClientOrderId"] == stable_client_order_id(cid)
