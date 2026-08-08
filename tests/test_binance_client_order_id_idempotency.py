"""WP-07: Binance client_order_id idempotency (mock ccxt)."""

from __future__ import annotations

import time
from decimal import Decimal

import pytest

from sigforge.layer5_execution.exchange.binance import (
    BinanceExchange,
    stable_client_order_id,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange


class OrderNotFound(Exception):
    """ccxt-shaped not-found for mock fetch_order."""


class _MockCcxt:
    """Minimal ccxt-like client for idempotency tests."""

    def __init__(self) -> None:
        self.create_order_calls = 0
        self.fetch_order_calls = 0
        self._by_client: dict[str, dict] = {}
        self._by_id: dict[str, dict] = {}
        self._next = 1
        self.fetch_order_error: Exception | None = None

    def amount_to_precision(self, symbol: str, amount: float) -> str:
        return str(amount)

    def price_to_precision(self, symbol: str, price: float) -> str:
        return str(price)

    def create_order(
        self,
        symbol: str,
        order_type: str,
        side: str,
        amount: float,
        price: float | None = None,
        params: dict | None = None,
    ) -> dict:
        self.create_order_calls += 1
        params = params or {}
        cid = params.get("newClientOrderId")
        if cid and cid in self._by_client:
            raise Exception(f"Duplicate clientOrderId: {cid}")
        oid = f"ex-{self._next}"
        self._next += 1
        order = {
            "id": oid,
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "amount": amount,
            "price": price,
            "average": price or 100.0,
            "status": "open",
            "clientOrderId": cid,
            "filled": 0.0,
            "timestamp": int(time.time() * 1000),
        }
        self._by_id[oid] = order
        if cid:
            self._by_client[cid] = order
        return order

    def fetch_order(
        self,
        order_id: str | None,
        symbol: str | None = None,
        params: dict | None = None,
    ) -> dict:
        self.fetch_order_calls += 1
        if self.fetch_order_error is not None:
            raise self.fetch_order_error
        params = params or {}
        cid = params.get("origClientOrderId") or params.get("clientOrderId")
        if cid:
            if cid not in self._by_client:
                raise OrderNotFound("Order not found")
            return self._by_client[cid]
        if order_id and order_id in self._by_id:
            return self._by_id[order_id]
        raise OrderNotFound("Order not found")

    def fetch_ticker(self, symbol: str) -> dict:
        return {"last": 100.0, "timestamp": 1_700_000_000_000}

    def fetch_balance(self) -> dict:
        return {"free": {"USDT": 1000}}

    def set_leverage(self, leverage: int, symbol: str) -> None:
        return None

    def load_markets(self) -> dict:
        return {"BTC/USDT": {}}

    def fetch_open_orders(self, symbol: str | None = None) -> list[dict]:
        return [o for o in self._by_id.values() if o["status"] == "open"]

    def cancel_order(self, order_id: str, symbol: str) -> dict:
        order = self._by_id[order_id]
        order["status"] = "canceled"
        return order


def test_same_business_key_yields_same_client_order_id() -> None:
    a = stable_client_order_id("intent-abc_entry")
    b = stable_client_order_id("intent-abc_entry")
    assert a == b
    assert 1 <= len(a) <= 36
    assert a != stable_client_order_id("intent-xyz_entry")


def test_idempotent_submit_queries_before_resubmit_when_flag_on() -> None:
    client = _MockCcxt()
    ex = BinanceExchange(client=client, adapter_idempotency_v0=True)
    business_key = "cmd-001_entry"

    first = ex.submit_order(
        "BTC/USDT",
        "buy",
        "market",
        Decimal("0.01"),
        business_key=business_key,
    )
    second = ex.submit_order(
        "BTC/USDT",
        "buy",
        "market",
        Decimal("0.01"),
        business_key=business_key,
    )

    assert first["id"] == second["id"]
    assert client.create_order_calls == 1
    assert client.fetch_order_calls >= 1
    assert first["clientOrderId"] == stable_client_order_id(business_key)


def test_flag_off_blind_resubmit_does_not_query_first() -> None:
    client = _MockCcxt()
    ex = BinanceExchange(client=client, adapter_idempotency_v0=False)
    business_key = "cmd-002_entry"
    cid = stable_client_order_id(business_key)

    ex.create_entry_order(
        "BTC/USDT",
        "buy",
        "market",
        Decimal("0.01"),
        client_order_id=cid,
    )
    with pytest.raises(Exception, match="Duplicate|clientOrderId"):
        ex.create_entry_order(
            "BTC/USDT",
            "buy",
            "market",
            Decimal("0.01"),
            client_order_id=cid,
        )
    assert client.create_order_calls == 2
    assert client.fetch_order_calls == 0


def test_create_entry_order_idempotent_when_flag_on() -> None:
    client = _MockCcxt()
    ex = BinanceExchange(client=client, adapter_idempotency_v0=True)
    cid = "intent42_entry"

    a = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.01"), client_order_id=cid
    )
    b = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.01"), client_order_id=cid
    )
    assert a["id"] == b["id"]
    assert client.create_order_calls == 1


def test_adapter_has_no_fill_or_position_writers() -> None:
    client = _MockCcxt()
    ex = BinanceExchange(client=client, adapter_idempotency_v0=True)
    for name in (
        "record_fill",
        "save_position",
        "publish_outcome",
        "repository",
        "write_fill",
    ):
        assert not hasattr(ex, name)


def test_query_and_fill_stream_do_not_persist() -> None:
    client = _MockCcxt()
    ex = BinanceExchange(client=client, adapter_idempotency_v0=True)
    order = ex.submit_order(
        "BTC/USDT",
        "buy",
        "market",
        Decimal("0.01"),
        business_key="stream-1",
    )
    client._by_id[order["id"]]["status"] = "closed"
    client._by_id[order["id"]]["filled"] = 0.01
    client._by_id[order["id"]]["average"] = 100.0

    found = ex.query_order("BTC/USDT", client_order_id=stable_client_order_id("stream-1"))
    assert found is not None
    fills = list(ex.fill_stream("BTC/USDT", client_order_id=stable_client_order_id("stream-1")))
    assert len(fills) == 1
    assert fills[0]["id"] == order["id"]


def test_fake_submit_query_compatible_when_idempotency_on() -> None:
    ex = FakeExchange(
        balance=Decimal("1000"),
        prices={"BTC/USDT": Decimal("100")},
        adapter_idempotency_v0=True,
    )
    a = ex.submit_order(
        "BTC/USDT",
        "buy",
        "market",
        Decimal("0.01"),
        business_key="fake-key-1",
    )
    b = ex.submit_order(
        "BTC/USDT",
        "buy",
        "market",
        Decimal("0.01"),
        business_key="fake-key-1",
    )
    assert a["id"] == b["id"]
    q = ex.query_order("BTC/USDT", client_order_id=a["clientOrderId"])
    assert q is not None
    assert q["id"] == a["id"]


def test_fake_flag_off_keeps_legacy_create_entry_behavior() -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("50")})
    a = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("1"), client_order_id="same"
    )
    b = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("1"), client_order_id="same"
    )
    # Legacy Fake: each create_entry_order allocates a new order id.
    assert a["id"] != b["id"]


def test_query_transient_error_fail_closed_does_not_create() -> None:
    """Idempotency ON: query API/network failure must not silently create."""
    client = _MockCcxt()
    client.fetch_order_error = RuntimeError("network timeout")
    ex = BinanceExchange(client=client, adapter_idempotency_v0=True)

    with pytest.raises(RuntimeError, match="network timeout"):
        ex.create_entry_order(
            "BTC/USDT",
            "buy",
            "market",
            Decimal("0.01"),
            client_order_id="cmd-fail-closed",
        )

    assert client.create_order_calls == 0
    assert client.fetch_order_calls >= 1


def test_query_not_found_may_proceed_to_create_when_flag_on() -> None:
    client = _MockCcxt()
    ex = BinanceExchange(client=client, adapter_idempotency_v0=True)
    order = ex.create_entry_order(
        "BTC/USDT",
        "buy",
        "market",
        Decimal("0.01"),
        client_order_id="cmd-not-found-ok",
    )
    assert order["id"]
    assert client.create_order_calls == 1
    assert client.fetch_order_calls >= 1
