import pytest
from unittest.mock import AsyncMock, patch

from sigforge.application.factory import build_app
from sigforge.layer1_data.models import OHLCVBar, MarketSnapshot
from sigforge.layer2_factor.engine import FactorEngine
from sigforge.layer2_factor.schema import FactorRow, ScanResult


@pytest.mark.asyncio
async def test_factor_engine_compute_with_mock_hub(tmp_path, monkeypatch):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    sf.settings = sf.settings.model_copy(
        update={
            "universe": sf.settings.universe.model_copy(update={"mode": "watchlist"}),
            "symbols": ["BTC/USDT", "ETH/USDT"],
        }
    )

    bars = [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100 + i,
            high=101 + i,
            low=99 + i,
            close=100 + i,
            volume=1000,
        )
        for i in range(120)
    ]

    async def fake_snapshot(query, *, publish=True, require_min_bars=None):
        _ = (publish, require_min_bars)
        return MarketSnapshot(
            symbol=query.symbol,
            timeframe=query.timeframe,
            ohlcv=bars,
            funding_rate=0.0001,
            derivatives={"long_short_ratio": 1.05},
        )

    monkeypatch.setattr(sf.hub, "get_snapshot", fake_snapshot)

    engine = FactorEngine(sf)
    ts, panel = await engine.compute(["BTC/USDT", "ETH/USDT"], timeframe="1h")
    assert len(panel) == 2
    assert "return_7d" in panel["BTC/USDT"]
    stored = engine.store.load_panel(ts=ts, exchange="binance")
    assert "BTC/USDT" in stored


def test_scan_api_dry_run(tmp_path):
    from fastapi.testclient import TestClient
    from sigforge.api.app import create_app

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    client = TestClient(create_app(sf, watch_loop=False), headers={"X-API-Key": "test-secret-key"})

    mock_result = ScanResult(
        profile="universe_momentum",
        ts="t0",
        timeframe="1h",
        symbols_scanned=2,
        ranked=[FactorRow(symbol="BTC/USDT", factors={"return_7d": 0.1}, composite_score=0.5)],
    )

    with patch("sigforge.layer2_factor.engine.FactorEngine") as mock_cls:
        mock_cls.return_value.scan = AsyncMock(return_value=mock_result)
        resp = client.post("/scan", json={"profile": "universe_momentum", "dry_run": True})

    assert resp.status_code == 200
    assert resp.json()["symbols_scanned"] == 2


def test_factor_research_api_endpoints(tmp_path):
    from fastapi.testclient import TestClient
    from sigforge.api.app import create_app
    from tests.test_factor_research import _seed_panel
    from sigforge.layer2_factor.store import FactorPanelStore

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    store = FactorPanelStore(tmp_path / "data" / "factor_panel.db")
    _seed_panel(store)
    client = TestClient(create_app(sf, watch_loop=False), headers={"X-API-Key": "test-secret-key"})

    report = client.get("/factor/report?factor_id=return_7d&horizon=4h&window=20d")
    assert report.status_code == 200
    body = report.json()
    assert body["factor_id"] == "return_7d"
    assert body["ic"]["sample_n"] > 0
    assert body["value_percentiles"] is not None  # the report route asks for the distribution

    corr = client.get("/factor/correlate?profile=factor_research&window=20d")
    assert corr.status_code == 200
    assert "matrix" in corr.json()

    lb = client.get("/factor/leaderboard?profile=factor_research&horizon=4h&window=20d")
    assert lb.status_code == 200
    assert len(lb.json()["rows"]) >= 1

    pbt = client.get("/factor/portfolio-backtest?profile=universe_momentum&horizon=4h&window=20d&top=3")
    assert pbt.status_code == 200
    assert pbt.json()["periods"] > 0

    heat = client.get("/factor/ic/heatmap?profile=factor_research&window=20d")
    assert heat.status_code == 200
    assert heat.json()["factor_ids"]
