from __future__ import annotations

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinglass.derivatives import CoinglassDerivativesSource
from sigforge.layer1_data.sources.coinglass.heatmap import derive_liquidation_heatmap_bias
from sigforge.layer1_data.sources.derivatives_stack import DerivativesStackSource, merge_derivatives_payloads


def test_derive_heatmap_from_liquidations():
    assert derive_liquidation_heatmap_bias(liquidation_long_usd=700, liquidation_short_usd=300) == "long_cascade_risk"
    assert derive_liquidation_heatmap_bias(liquidation_long_usd=200, liquidation_short_usd=800) == "short_squeeze_risk"


def test_derive_heatmap_from_long_short_ratio():
    assert derive_liquidation_heatmap_bias(long_short_ratio=1.5) == "long_cascade_risk"
    assert derive_liquidation_heatmap_bias(long_short_ratio=0.6) == "short_squeeze_risk"


@pytest.mark.asyncio
async def test_coinglass_missing_key():
    src = CoinglassDerivativesSource(api_key="")
    payload = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert payload["status"] == "fetch_failed"
    assert payload["reason"] == "missing_api_key"


def test_merge_derivatives_payloads():
    primary = {
        "status": "available",
        "source": "coinglass_derivatives",
        "liquidation_24h_usd": 1_000_000.0,
        "liquidation_long_usd": 700_000.0,
        "liquidation_short_usd": 300_000.0,
        "liquidation_heatmap_bias": "long_cascade_risk",
    }
    fallback = {
        "status": "available",
        "source": "binance_derivatives",
        "long_short_ratio": 1.1,
        "top_trader_long_short_ratio": 1.05,
        "taker_buy_sell_ratio": 0.98,
    }
    merged = merge_derivatives_payloads(primary, fallback)
    assert merged["long_short_ratio"] == 1.1
    assert merged["liquidation_24h_usd"] == 1_000_000.0
    assert merged["liquidation_heatmap_bias"] == "long_cascade_risk"


def _isolated(tmp_path):
    """No live liquidation feeds: an empty tmp rollup store, no WS listener, no network.

    The defaults read and feed the repo's data/liquidation_rollup.db, which holds
    real events since the forceOrder route fix, and call Coinalyze / Xoomar."""
    return {
        "binance_rollup_db_path": str(tmp_path / "liquidation_rollup.db"),
        "binance_ws_autostart": False,
        "coinalyze_enabled": False,
        "xoomar_enabled": False,
    }


@pytest.mark.asyncio
async def test_stack_without_coinglass_key_has_heatmap_bias(monkeypatch, tmp_path):
    async def fake_binance_fetch(query):
        return {
            "status": "available",
            "long_short_ratio": 1.5,
            "top_trader_long_short_ratio": 1.1,
            "taker_buy_sell_ratio": 1.0,
            "source": "binance_derivatives",
        }

    stack = DerivativesStackSource("", coinglass_enabled=True, **_isolated(tmp_path))
    monkeypatch.setattr(stack._binance, "fetch", fake_binance_fetch)
    payload = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert payload["long_short_ratio"] == 1.5
    assert payload.get("liquidation_heatmap_bias") is not None
    assert payload.get("liquidation_24h_usd") is None
    assert payload["status"] == "degraded"


@pytest.mark.asyncio
async def test_stack_with_coinglass_mock_fills_liquidation_usd(monkeypatch, tmp_path):
    async def fake_binance_fetch(query):
        return {
            "status": "available",
            "long_short_ratio": 1.1,
            "top_trader_long_short_ratio": 1.05,
            "taker_buy_sell_ratio": 0.98,
            "source": "binance_derivatives",
        }

    async def fake_coinglass_fetch(query):
        return {
            "status": "available",
            "source": "coinglass_derivatives",
            "liquidation_24h_usd": 2_500_000.0,
            "liquidation_long_usd": 1_500_000.0,
            "liquidation_short_usd": 1_000_000.0,
            "liquidation_heatmap_bias": "long_cascade_risk",
        }

    stack = DerivativesStackSource("fake-key", coinglass_enabled=True, **_isolated(tmp_path))
    monkeypatch.setattr(stack._binance, "fetch", fake_binance_fetch)
    monkeypatch.setattr(stack._coinglass, "fetch", fake_coinglass_fetch)
    payload = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert payload["liquidation_24h_usd"] == 2_500_000.0
    assert "coinglass" in payload["source"]
