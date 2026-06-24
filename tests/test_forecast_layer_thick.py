import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer2_forecast.features import build_forecast_features
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.models.kronos import KronosForecastModel
from sigforge.layer2_forecast.models.structural import StructuralForecastModel
from sigforge.layer7_evolution.forecast_outcome import ForecastOutcomeService


@pytest.fixture
def rich_snapshot():
    bars = [
        OHLCVBar(timestamp=i, open=100 + i, high=101 + i, low=99 + i, close=100 + i, volume=10.0)
        for i in range(30)
    ]
    return MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=bars,
        funding_rate=0.0003,
        derivatives={"long_short_ratio": 1.1, "liquidation_heatmap_bias": "short_squeeze_risk"},
        orderflow={"cvd": 12.5},
        onchain={"exchange_netflow_proxy": 1_000_000},
    )


def test_feature_builder_uses_multimodal_fields(rich_snapshot):
    feats = build_forecast_features(rich_snapshot)
    assert feats.feature_count >= 4
    assert feats.momentum > 0


@pytest.mark.asyncio
async def test_structural_model_outputs_direction_prob(rich_snapshot):
    model = StructuralForecastModel()
    raw = await model.predict(rich_snapshot, horizon=6)
    assert raw.model_id == "structural"
    assert raw.direction_prob is not None
    assert len(raw.forecast_path) == 6
    assert "p50" in raw.quantiles


@pytest.mark.asyncio
async def test_engine_kronos_health_reflects_availability(rich_snapshot):
    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    engine.register(KronosForecastModel(repo_path="__missing__", auto_clone=False))
    engine.configure_ensemble(drop_fallback_duplicates=True)
    result = await engine.forecast("BTC/USDT", rich_snapshot, horizon=6, publish=False)
    assert "heuristic" in result.model_ensemble
    health = result.model_health.get("kronos-small")
    assert health in {"fallback", "ok"}
    if health == "fallback":
        assert "kronos-small" not in result.model_ensemble
    else:
        assert "kronos-small" in result.model_ensemble


@pytest.mark.asyncio
async def test_engine_ensemble_heuristic_and_structural(rich_snapshot):
    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    engine.register(StructuralForecastModel())
    result = await engine.forecast(
        "BTC/USDT",
        rich_snapshot,
        horizon=8,
        models=["heuristic", "structural"],
        publish=False,
    )
    assert len(result.model_ensemble) == 2
    assert result.direction_prob is not None


def test_forecast_store_and_outcome(tmp_path):
    store = ForecastStore(tmp_path / "fc.db")
    rid = store.record(
        trace_id="t1",
        symbol="BTC/USDT",
        horizon=6,
        trend="up",
        forecast_return=0.02,
        confidence=0.7,
        price_at_forecast=100.0,
        direction_prob=0.65,
    )
    svc = ForecastOutcomeService(store)
    ok = svc.evaluate_with_price(rid, "up", 0.02, 100.0, 102.0)
    assert ok is True
    summary = store.accuracy_summary()
    assert summary["total_evaluated"] == 1
