"""Offline contract checks for the measurement-only order client."""

from __future__ import annotations

import json
import urllib.request
from decimal import Decimal

import pytest

from sigforge.application.binance_funding_income import BinanceCredentials
from sigforge.application.futures_measurement_order_client import (
    FuturesOrderClientError,
    BinanceFuturesMeasurementOrderClient,
)
from sigforge.contracts.futures_measurement import VenueFilter


def _client() -> BinanceFuturesMeasurementOrderClient:
    return BinanceFuturesMeasurementOrderClient(
        credentials=BinanceCredentials(api_key="k", api_secret="s")
    )


def _urlopen(monkeypatch, pages: list[tuple[int, str]], captured: list[str]):
    calls = {"n": 0}

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return pages[min(calls["n"], len(pages) - 1)][1].encode("utf-8")

        @property
        def status(self):
            return pages[min(calls["n"], len(pages) - 1)][0]

    def fake(request, timeout=None):
        assert request.method == "POST"
        captured.append(request.full_url)
        status, _ = pages[min(calls["n"], len(pages) - 1)]
        calls["n"] += 1
        return _Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake)


def test_submit_entry_sends_a_bounded_hedge_market_order(monkeypatch) -> None:
    captured: list[str] = []
    _urlopen(monkeypatch, [(200, json.dumps({"orderId": 99, "status": "FILLED"}))], captured)
    client = _client()
    ack = client.submit_entry(
        {
            "symbol": "ETHUSDT",
            "side": "BUY",
            "position_side": "LONG",
            "quantity": "0.018",
            "client_order_id": "BM1-E-1",
        }
    )
    assert ack["orderId"] == 99
    query = captured[0].split("?", 1)[1]
    assert "symbol=ETHUSDT" in query
    assert "side=BUY" in query
    assert "positionSide=LONG" in query
    assert "type=MARKET" in query
    assert "quantity=0.018" in query
    assert "newClientOrderId=BM1-E-1" in query
    assert "signature=" in query


def test_order_rejection_never_retries(monkeypatch) -> None:
    captured: list[str] = []
    body = json.dumps({"code": -2019, "msg": "margin is insufficient"})
    _urlopen(monkeypatch, [(400, body), (400, body)], captured)
    with pytest.raises(FuturesOrderClientError):
        _client().submit_entry(
            {
                "symbol": "ETHUSDT",
                "side": "BUY",
                "position_side": "LONG",
                "quantity": "0.018",
                "client_order_id": "BM1-E-1",
            }
        )
    assert len(captured) == 1


def test_fetch_user_trades_returns_rows(monkeypatch) -> None:
    rows = [{"id": 7, "orderId": 99, "qty": "0.018", "commission": "0.009"}]

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(rows).encode("utf-8")

    def fake_signed_get(path, params):
        assert path == "/fapi/v1/userTrades"
        assert params["orderId"] == 99
        return rows

    client = _client()
    monkeypatch.setattr(client, "_signed_get", fake_signed_get)
    assert client.fetch_user_trades(symbol="ETHUSDT", order_id=99)[0]["id"] == 7


def test_fetch_venue_filter_parses_the_live_contract(monkeypatch) -> None:
    payload = {
        "symbols": [
            {
                "symbol": "ETHUSDT",
                "contractType": "PERPETUAL",
                "quoteAsset": "USDT",
                "status": "TRADING",
                "filters": [
                    {"filterType": "LOT_SIZE", "minQty": "0.001", "stepSize": "0.001"},
                    {"filterType": "MIN_NOTIONAL", "notional": "20"},
                ],
            }
        ]
    }

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")

    def fake(request, timeout=None):
        assert request.method == "GET"
        return _Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    venue_filter = _client().fetch_venue_filter("ETHUSDT")
    assert venue_filter == VenueFilter(
        symbol="ETHUSDT",
        min_notional=Decimal("20"),
        min_qty=Decimal("0.001"),
        qty_step=Decimal("0.001"),
        status="TRADING",
    )
