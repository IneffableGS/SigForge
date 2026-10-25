"""/api/simulation/paper/*: quote-based paper account bridge (paper evidence only)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.layer1_data.stream_accumulation import MarketStreamStore

API_KEY = "k"
AUTH = {"X-API-Key": API_KEY}


@pytest.fixture
def ctx(tmp_path):
    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key=API_KEY)), data_dir


def _record_quotes(data_dir, symbol, start_s, end_s, bid=100.0, ask=100.1, size=5.0):
    store = MarketStreamStore(data_dir / "market_streams" / "stream_1s.db")
    store.upsert([{"symbol": symbol, "ts_s": t, "bid": bid, "bid_qty": size, "ask": ask, "ask_qty": size,
                   "buy_qty": 0.0, "sell_qty": 0.0, "trades": 0, "high": None, "low": None}
                  for t in range(start_s, end_s + 1)])


def _assert_paper_only(body):
    assert body["authority"] == "PAPER_EVIDENCE_ONLY"
    assert body["trading_authority"] is False


def test_writes_require_the_api_key(ctx):
    client, _ = ctx
    assert client.post("/api/simulation/paper/orders", json={}).status_code == 401
    assert client.post("/api/simulation/paper/settle").status_code == 401


def test_state_is_empty_and_writes_nothing_before_any_order(ctx):
    client, data_dir = ctx
    res = client.get("/api/simulation/paper/state")
    assert res.status_code == 200
    body = res.json()
    _assert_paper_only(body)
    assert body["state"] == {"orders": [], "fills": [], "positions": [], "quotes_available": False}
    assert not (data_dir / "paper").exists()
    assert not (data_dir / "market_streams").exists()


def test_orders_fail_closed_without_recorded_quotes(ctx):
    client, data_dir = ctx
    res = client.post("/api/simulation/paper/orders", headers=AUTH,
                      json={"symbol": "BTCUSDT", "side": "buy", "qty": 0.01})
    assert res.status_code == 503
    assert res.json()["error"].startswith("PAPER_QUOTES_UNAVAILABLE")
    assert not (data_dir / "paper").exists()


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({"symbol": "BTC", "side": "buy", "qty": 1}, "INVALID_SYMBOL"),
        ({"symbol": "BTCUSDT", "side": "hold", "qty": 1}, "INVALID_SIDE"),
        ({"symbol": "BTCUSDT", "side": "buy", "qty": 0}, "INVALID_QTY"),
        ({"symbol": "BTCUSDT", "side": "buy", "qty": "nan"}, "INVALID_QTY"),
        ({"symbol": "BTCUSDT", "side": "buy", "qty": 1, "orderType": "stop"}, "INVALID_ORDER_TYPE"),
        ({"symbol": "BTCUSDT", "side": "buy", "qty": 1, "orderType": "limit", "ttlS": 30}, "INVALID_LIMITPRICE"),
        ({"symbol": "BTCUSDT", "side": "buy", "qty": 1, "clientRef": ""}, "INVALID_CLIENTREF"),
        ({"symbol": "BTCUSDT", "side": "buy", "qty": 1, "clientRef": "x" * 129}, "INVALID_CLIENTREF"),
    ],
)
def test_invalid_orders_are_rejected(ctx, body, error):
    client, _ = ctx
    res = client.post("/api/simulation/paper/orders", headers=AUTH, json=body)
    assert res.status_code == 422
    assert res.json()["error"].startswith(error)


def test_order_settles_on_recorded_quotes_and_shows_a_position(ctx):
    client, data_dir = ctx
    now = int(time.time())
    _record_quotes(data_dir, "BTCUSDT", now - 5, now + 5)
    res = client.post("/api/simulation/paper/orders", headers=AUTH,
                      json={"symbol": "BTC/USDT", "side": "long", "qty": 0.5, "clientRef": "intent-abc"})
    assert res.status_code == 200
    order = res.json()["order"]
    assert (order["symbol"], order["side"], order["status"], order["client_ref"]) == (
        "BTCUSDT", "buy", "OPEN", "intent-abc")

    # Settle after the latency second has passed (quotes up to now + 5 are recorded).
    while int(time.time()) < order["decision_ts_s"] + 1:
        time.sleep(0.05)
    settled = client.post("/api/simulation/paper/settle", headers=AUTH).json()
    _assert_paper_only(settled)
    assert settled["count"] == 1
    assert (settled["fills"][0]["price"], settled["fills"][0]["liquidity"]) == (100.1, "taker")
    # Implementation shortfall against the decision mid (100.05): half the spread.
    assert settled["fills"][0]["slippage_bps"] == pytest.approx(0.05 / 100.05 * 10_000)

    state = client.get("/api/simulation/paper/state").json()["state"]
    assert [o["status"] for o in state["orders"]] == ["FILLED"]
    [pos] = state["positions"]
    assert pos["qty"] == pytest.approx(0.5)
    assert pos["avgEntry"] == pytest.approx(100.1)
    assert pos["mark"] == pytest.approx(100.05)
    assert pos["unrealizedPnl"] == pytest.approx((100.05 - 100.1) * 0.5)
