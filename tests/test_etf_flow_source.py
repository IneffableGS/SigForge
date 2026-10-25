from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.core.config.settings import DataProvidersSettings, EtfFlowSettings, SigForgeSettings
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.derivatives_stack import DerivativesStackSource
from sigforge.layer1_data.sources.etf_flow import EtfFlowSource, parse_etf_flow_payload
from sigforge.layer1_data.sources.registry import _register_diverse_data
from sigforge.layer1_data.sources.static_alt_data import StaticDerivativesSource


def test_parse_etf_flow_payload_shapes():
    assert parse_etf_flow_payload({"etf_flow_24h_usd": 12_500_000.0}) == 12_500_000.0
    assert parse_etf_flow_payload({"totalNetInflow": -3_200_000.5}) == -3_200_000.5
    assert parse_etf_flow_payload({"data": [{"totalNetInflow": 1_000_000.0}]}) == 1_000_000.0
    assert parse_etf_flow_payload({"data": []}) is None
    assert parse_etf_flow_payload(None) is None


@pytest.mark.asyncio
async def test_etf_flow_httpx_parses_flow(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"totalNetInflow": 42_000_000.0}]}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, headers=None):
            assert "example.test" in url
            return FakeResponse()

    monkeypatch.setattr("sigforge.layer1_data.sources.etf_flow.httpx.AsyncClient", FakeClient)
    source = EtfFlowSource(
        enabled=True,
        provider="http",
        url="https://example.test/etf/flow",
    )
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["status"] == "available"
    assert result["etf_flow_24h_usd"] == 42_000_000.0
    assert result["source"] == "etf_flow"
    assert result["source"] != "static_derivatives"


@pytest.mark.asyncio
async def test_etf_flow_degraded_without_url():
    source = EtfFlowSource(enabled=True, provider="auto", url="")
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["status"] == "degraded"
    assert result["etf_flow_24h_usd"] is None
    assert result["etf_flow_24h_usd"] != 150_000_000.0


@pytest.mark.asyncio
async def test_stack_merges_etf_flow(monkeypatch, tmp_path):
    async def fake_binance(query):
        return {
            "status": "degraded",
            "long_short_ratio": 1.2,
            "liquidation_heatmap_bias": "long_cascade_risk",
            "source": "binance_derivatives",
        }

    async def fake_etf(query):
        return {
            "status": "available",
            "etf_flow_24h_usd": 8_000_000.0,
            "source": "etf_flow",
        }

    # Isolated from live liquidation feeds (repo rollup store, WS listener, Coinalyze / Xoomar).
    stack = DerivativesStackSource(
        "",
        coinglass_enabled=True,
        etf_source=EtfFlowSource(url="https://x"),
        binance_rollup_db_path=str(tmp_path / "liquidation_rollup.db"),
        binance_ws_autostart=False,
        coinalyze_enabled=False,
        xoomar_enabled=False,
    )
    monkeypatch.setattr(stack._binance, "fetch", fake_binance)
    monkeypatch.setattr(stack._etf, "fetch", fake_etf)
    payload = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert payload["etf_flow_24h_usd"] == 8_000_000.0
    assert "etf_flow" in payload["source"]


def test_production_registry_not_static_etf():
    hub = MarketDataHub()
    settings = SigForgeSettings(
        data_providers=DataProvidersSettings(
            derivatives_extra_enabled=True,
            etf_flow=EtfFlowSettings(enabled=True, provider="auto", url=""),
        )
    )
    _register_diverse_data(hub, settings)
    source = hub._sources[DataKind.DERIVATIVES]  # noqa: SLF001
    assert source.source_id == "derivatives_stack"
    assert not isinstance(source, StaticDerivativesSource)


def _etf_status(tmp_path, monkeypatch):
    from sigforge.layer1_data.sources.registry import data_providers_status

    # data_providers_status resolves data/<etf_flow.dir> from the working
    # directory; run in tmp so the real local data/etf_flow is never read.
    monkeypatch.chdir(tmp_path)
    return data_providers_status(
        SigForgeSettings(
            data_providers=DataProvidersSettings(
                derivatives_extra_enabled=True,
                etf_flow=EtfFlowSettings(enabled=True, provider="auto", url=""),
            )
        )
    )


def test_data_providers_status_includes_etf_flow(tmp_path, monkeypatch):
    status = _etf_status(tmp_path, monkeypatch)
    assert "etf_flow" in status
    assert status["etf_flow"]["status"] == "enabled_no_url"
    assert "coinglass" in status
    assert "cryptoquant" in status


def test_data_providers_status_etf_flow_active_with_synced_file(tmp_path, monkeypatch):
    (tmp_path / "data" / "etf_flow").mkdir(parents=True)
    (tmp_path / "data" / "etf_flow" / "btc.json").write_text("{}", encoding="utf-8")
    assert _etf_status(tmp_path, monkeypatch)["etf_flow"]["status"] == "active"


@pytest.mark.asyncio
async def test_etf_flow_reads_local_file(tmp_path):
    # Dynamic as_of (yesterday, UTC) so the fixture stays inside max_age_days=30
    # regardless of when the suite runs (date-drift fix).
    as_of = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
    (tmp_path / "btc.json").write_text(
        json.dumps(
            {
                "etf_flow_24h_usd": 5_000_000.0,
                "as_of": as_of,
                "source": "farside",
                "asset": "btc",
            }
        ),
        encoding="utf-8",
    )
    src = EtfFlowSource(enabled=True, provider="auto", dir_path=str(tmp_path), max_age_days=30)
    result = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["etf_flow_24h_usd"] == 5_000_000.0
    assert result["status"] == "available"


@pytest.mark.asyncio
async def test_etf_flow_stale_is_degraded(tmp_path):
    (tmp_path / "btc.json").write_text(
        json.dumps(
            {
                "etf_flow_24h_usd": 5_000_000.0,
                "as_of": "2020-01-01",
                "source": "farside",
                "asset": "btc",
            }
        ),
        encoding="utf-8",
    )
    src = EtfFlowSource(enabled=True, provider="auto", dir_path=str(tmp_path), max_age_days=3)
    result = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["etf_flow_24h_usd"] == 5_000_000.0
    assert result["status"] == "degraded"
    assert result.get("reason") == "stale"


def test_staleness_counts_weekdays_only():
    from datetime import date

    from sigforge.layer1_data.sources.etf_flow import _as_of_is_stale

    # 2026-10-23 is a Friday: Monday -> 1 weekday, the following Wednesday -> 3, Thursday -> 4.
    assert not _as_of_is_stale("2026-10-23", 3, today=date(2026, 10, 26))
    assert not _as_of_is_stale("2026-10-23", 3, today=date(2026, 10, 28))
    assert _as_of_is_stale("2026-10-23", 3, today=date(2026, 10, 29))
    # A Thursday row read on Sunday is 1 weekday old (Friday).
    assert not _as_of_is_stale("2026-10-22", 1, today=date(2026, 10, 25))
    assert _as_of_is_stale("2026-10-22", 1, today=date(2026, 10, 27))
    assert not _as_of_is_stale("2026-10-25", 1, today=date(2026, 10, 25))
    assert _as_of_is_stale(None, 3) and _as_of_is_stale("bad", 3)
