from __future__ import annotations

import json

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinalyze.client import CoinalyzeClient
from sigforge.layer1_data.sources.coinalyze.symbols import coinalyze_binance_symbol
from sigforge.layer1_data.sources.derivatives_stack import DerivativesStackSource
from sigforge.layer1_data.sources.liquidation.binance_ws import _parse_force_order_message
from sigforge.layer1_data.sources.liquidation.merge import pick_liquidation_payload
from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore


def test_coinalyze_symbol_mapping():
    assert coinalyze_binance_symbol("BTC/USDT") == "BTCUSDT_PERP.A"
    assert coinalyze_binance_symbol("SOL/USDT:USDT") == "SOLUSDT_PERP.A"


def test_coinalyze_client_url_path():
    client = CoinalyzeClient("test-key")
    url = f"{client._base_url}/{'/liquidation-history'.lstrip('/')}"
    assert url == "https://api.coinalyze.net/v1/liquidation-history"


def test_parse_binance_force_order_message():
    raw = json.dumps(
        {
            "e": "forceOrder",
            "E": 1_700_000_000_000,
            "o": {
                "s": "BTCUSDT",
                "S": "SELL",
                "q": "0.01",
                "p": "50000",
                "ap": "50000",
                "z": "0.01",
                "T": 1_700_000_000_000,
            },
        }
    )
    parsed = _parse_force_order_message(raw)
    assert parsed == ("BTCUSDT", "SELL", 500.0, 1_700_000_000_000)


def test_rollup_store_24h(tmp_path):
    import time

    now_ms = int(time.time() * 1000)
    store = LiquidationRollupStore(tmp_path / "liq.db")
    store.record_event(symbol="BTCUSDT", side="SELL", notional_usd=1000.0, event_ts_ms=now_ms)
    store.record_event(symbol="BTCUSDT", side="BUY", notional_usd=400.0, event_ts_ms=now_ms + 100)
    rollup = store.rollup_24h("BTC/USDT")
    assert rollup["liquidation_long_usd"] == 1000.0
    assert rollup["liquidation_short_usd"] == 400.0
    assert rollup["liquidation_24h_usd"] == 1400.0


def test_pick_liquidation_priority():
    picked = pick_liquidation_payload(
        [
            {"source": "coinalyze_derivatives", "liquidation_24h_usd": 100.0},
            {
                "source": "binance_liquidation_rollup",
                "liquidation_24h_usd": 200.0,
                "liquidation_long_usd": 120.0,
                "liquidation_short_usd": 80.0,
            },
        ]
    )
    assert picked is not None
    assert picked["source"] == "binance_liquidation_rollup"
    assert picked["liquidation_24h_usd"] == 200.0


@pytest.mark.asyncio
async def test_stack_uses_coinalyze_liquidation(monkeypatch, tmp_path):
    async def fake_binance_fetch(query):
        return {
            "status": "available",
            "long_short_ratio": 1.1,
            "source": "binance_derivatives",
        }

    async def fake_coinalyze_fetch(query):
        return {
            "status": "available",
            "source": "coinalyze_derivatives",
            "liquidation_24h_usd": 1_500_000.0,
            "liquidation_long_usd": 900_000.0,
            "liquidation_short_usd": 600_000.0,
            "liquidation_heatmap_bias": "long_cascade_risk",
        }

    async def fake_rollup_fetch(query):
        return {"status": "fetch_failed", "source": "binance_liquidation_rollup"}

    async def fake_xoomar_fetch(query):
        return {
            "status": "available",
            "source": "xoomar_market_liquidation",
            "scope": "market_wide",
            "liquidation_24h_usd": 9_000_000_000.0,
            "liquidation_long_usd": 5_000_000_000.0,
            "liquidation_short_usd": 4_000_000_000.0,
        }

    stack = DerivativesStackSource(
        "",
        coinglass_enabled=False,
        coinalyze_api_key="fake",
        binance_rollup_db_path=str(tmp_path / "liq.db"),
        binance_ws_autostart=False,
    )
    monkeypatch.setattr(stack._binance, "fetch", fake_binance_fetch)
    monkeypatch.setattr(stack._coinalyze, "fetch", fake_coinalyze_fetch)
    monkeypatch.setattr(stack._binance_rollup, "fetch", fake_rollup_fetch)
    monkeypatch.setattr(stack._xoomar, "fetch", fake_xoomar_fetch)

    payload = await stack.fetch(DataQuery(symbol="SOL/USDT", kind=DataKind.DERIVATIVES))
    assert payload["liquidation_24h_usd"] == 1_500_000.0
    assert payload["long_short_ratio"] == 1.1
    assert payload.get("market_liquidation_24h_usd") == 9_000_000_000.0
    assert "coinalyze_derivatives" in payload["source"]
