from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.onchain.merge import merge_onchain
from sigforge.layer1_data.sources.santiment.onchain import SantimentOnChainSource
from sigforge.layer1_data.sources.santiment.social import SantimentSocialSource
from sigforge.layer1_data.sources.social_stack import SocialStackSource


def _write_metric(cache_dir: Path, slug: str, metric: str, *, value: float, lag_days: int) -> None:
    path = cache_dir / slug / f"{metric}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "metric": metric,
                "slug": slug,
                "value": value,
                "as_of": "2026-06-13T00:00:00Z",
                "lag_days": lag_days,
                "restricted": lag_days > 0,
                "source": "santiment",
            }
        ),
        encoding="utf-8",
    )


def test_merge_cq_beats_santiment_netflow():
    merged = merge_onchain(
        [
            {"exchange_netflow_proxy": 10.0, "source": "cryptoquant_onchain", "status": "available"},
            {
                "santiment_exchange_inflow": 5.0,
                "santiment_exchange_outflow": 8.0,
                "exchange_netflow_proxy": 3.0,
                "lag_days": 0,
                "source": "santiment_onchain",
                "status": "available",
            },
        ]
    )
    assert merged["exchange_netflow_proxy"] == 10.0
    assert merged.get("netflow_quality") != "santiment"
    assert merged["santiment_exchange_inflow"] == 5.0
    assert merged["santiment_exchange_outflow"] == 8.0


def test_merge_cq_beats_santiment_even_when_santiment_first():
    merged = merge_onchain(
        [
            {
                "santiment_exchange_inflow": 5.0,
                "exchange_netflow_proxy": 3.0,
                "lag_days": 0,
                "source": "santiment_onchain",
                "status": "available",
            },
            {"exchange_netflow_proxy": 10.0, "source": "cryptoquant_onchain", "status": "available"},
        ]
    )
    assert merged["exchange_netflow_proxy"] == 10.0
    assert merged["netflow_quality"] == "cryptoquant"


def test_lagged_santiment_does_not_set_primary_netflow_quality():
    merged = merge_onchain(
        [
            {
                "santiment_exchange_inflow": 5.0,
                "santiment_exchange_outflow": 8.0,
                "exchange_netflow_proxy": 3.0,
                "lag_days": 30,
                "source": "santiment_onchain",
                "status": "degraded",
            },
        ]
    )
    assert merged.get("netflow_quality") != "santiment"
    assert merged.get("santiment_exchange_inflow") is not None
    assert merged.get("exchange_netflow_proxy") != 3.0 or merged.get("netflow_quality") != "santiment"


def test_fresh_santiment_alone_sets_santiment_netflow_quality():
    merged = merge_onchain(
        [
            {
                "santiment_exchange_inflow": 5.0,
                "santiment_exchange_outflow": 8.0,
                "exchange_netflow_proxy": -3.0,
                "lag_days": 0,
                "source": "santiment_onchain",
                "status": "available",
            },
        ]
    )
    assert merged["exchange_netflow_proxy"] == -3.0
    assert merged["netflow_quality"] == "santiment"


@pytest.mark.asyncio
async def test_onchain_reader_skips_unknown_slug():
    src = SantimentOnChainSource(cache_dir="unused", max_lag_days_for_primary=0)
    result = await src.fetch(DataQuery(symbol="HYPE/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "skipped"


@pytest.mark.asyncio
async def test_onchain_reader_lag_gate_keeps_fields_without_primary_proxy(tmp_path):
    _write_metric(tmp_path, "bitcoin", "exchange_inflow", value=5.0, lag_days=30)
    _write_metric(tmp_path, "bitcoin", "exchange_outflow", value=8.0, lag_days=30)
    _write_metric(
        tmp_path,
        "bitcoin",
        "whale_transaction_volume_100k_usd_to_inf",
        value=100.0,
        lag_days=30,
    )
    src = SantimentOnChainSource(cache_dir=tmp_path, max_lag_days_for_primary=0)
    result = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["santiment_exchange_inflow"] == 5.0
    assert result["santiment_exchange_outflow"] == 8.0
    assert result["santiment_whale_volume_usd"] == 100.0
    assert result["lag_days"] == 30
    assert "exchange_netflow_proxy" not in result or result.get("exchange_netflow_proxy") is None
    assert result["status"] == "degraded"


@pytest.mark.asyncio
async def test_onchain_reader_fresh_sets_netflow_proxy(tmp_path):
    _write_metric(tmp_path, "ethereum", "exchange_inflow", value=10.0, lag_days=0)
    _write_metric(tmp_path, "ethereum", "exchange_outflow", value=4.0, lag_days=0)
    src = SantimentOnChainSource(cache_dir=tmp_path, max_lag_days_for_primary=0)
    result = await src.fetch(DataQuery(symbol="ETH/USDT", kind=DataKind.ONCHAIN))
    assert result["exchange_netflow_proxy"] == 6.0
    assert result["lag_days"] == 0
    assert result["status"] == "available"


@pytest.mark.asyncio
async def test_social_reader_maps_volume(tmp_path):
    _write_metric(tmp_path, "solana", "social_volume_total", value=42.0, lag_days=0)
    src = SantimentSocialSource(cache_dir=tmp_path)
    result = await src.fetch(DataQuery(symbol="SOL/USDT", kind=DataKind.SOCIAL))
    assert result["santiment_social_volume"] == 42.0
    assert result["status"] == "available"


@pytest.mark.asyncio
async def test_social_stack_merges_santiment_after_panic(monkeypatch):
    class FakeSan:
        source_id = "santiment_social"

        async def fetch(self, query):
            return {
                "santiment_social_volume": 9.0,
                "lag_days": 0,
                "status": "available",
                "source": "santiment_social",
            }

    stack = SocialStackSource(cryptopanic_enabled=False, santiment=FakeSan())

    async def fake_fgi(query):
        return {"fear_greed_index": 50, "event_risk": False}

    monkeypatch.setattr(stack._fgi, "fetch", fake_fgi)
    result = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL))
    assert result["fear_greed_index"] == 50
    assert result["santiment_social_volume"] == 9.0
    assert "santiment_social" in result["source"]


@pytest.mark.asyncio
async def test_social_stack_not_degraded_when_optional_cryptopanic_key_absent(monkeypatch):
    stack = SocialStackSource(cryptopanic_enabled=True, cryptopanic_api_key="")

    async def fake_fgi(query):
        return {"fear_greed_index": 25, "event_risk": False}

    monkeypatch.setattr(stack._fgi, "fetch", fake_fgi)
    result = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL))
    assert result["fear_greed_index"] == 25
    assert result.get("status") != "degraded"
    assert result["cryptopanic_status"] == "missing_cryptopanic_api_key"
