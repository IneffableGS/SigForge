"""Tests for Phase 3 remaining: multi-horizon, auto-retrain, research layer full replay."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.schema import Forecast


def _bars(n: int = 80, step: float = 0.5) -> list[OHLCVBar]:
    out = []
    price = 100.0
    for i in range(n):
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price,
                high=price + 1,
                low=price - 1,
                close=price,
                volume=10.0,
            )
        )
        price += step
    return out


@pytest.mark.asyncio
async def test_term_structure_builds_multiple_horizons():
    from sigforge.layer2_forecast.term_structure import build_term_structure

    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(40))
    forecast = await build_term_structure(
        engine,
        "BTC/USDT",
        snap,
        horizons=[6, 12, 24],
    )
    assert len(forecast.term_structure) == 3
    assert forecast.term_consistency is not None
    assert 0.0 <= forecast.term_consistency <= 1.0
    horizons = {s.horizon for s in forecast.term_structure}
    assert horizons == {6, 12, 24}


def test_term_consistency_high_when_aligned():
    from sigforge.layer2_forecast.term_structure import compute_term_consistency
    from sigforge.layer2_forecast.schema import HorizonSlice

    slices = [
        HorizonSlice(horizon=6, trend="up", direction_prob=0.7, forecast_return=0.02, confidence=0.6),
        HorizonSlice(horizon=12, trend="up", direction_prob=0.68, forecast_return=0.03, confidence=0.65),
        HorizonSlice(horizon=24, trend="up", direction_prob=0.72, forecast_return=0.04, confidence=0.62),
    ]
    score = compute_term_consistency(slices)
    assert score > 0.8


def test_auto_retrain_skips_when_quality_ok(tmp_path: Path):
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.evaluation import ForecastStore
    from sigforge.layer7_evolution.forecast_outcome import ForecastOutcomeService
    from sigforge.layer7_evolution.prediction_retrain import run_auto_retrain

    store = ForecastStore(tmp_path / "fc.db")
    svc = ForecastOutcomeService(store)
    for i in range(25):
        store.record(
            trace_id=f"good{i}",
            symbol="BTC/USDT",
            horizon=12,
            trend="up",
            forecast_return=0.01,
            confidence=0.7,
            price_at_forecast=100.0,
            direction_prob=0.8,
        )
    for rec in store.pending(limit=25):
        svc.evaluate_record(rec, price_after=101.0)

    result = run_auto_retrain(
        store,
        "BTC/USDT",
        _bars(120),
        artifact_dir=tmp_path / "models",
        min_evaluated=20,
        accuracy_threshold=0.4,
    )
    assert result.trained is False
    assert result.checked.should_retrain is False


def test_auto_retrain_runs_training_when_needed(tmp_path: Path):
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.evaluation import ForecastStore
    from sigforge.layer7_evolution.forecast_outcome import ForecastOutcomeService
    from sigforge.layer7_evolution.prediction_retrain import run_auto_retrain

    store = ForecastStore(tmp_path / "fc.db")
    svc = ForecastOutcomeService(store)
    for i in range(25):
        store.record(
            trace_id=f"bad{i}",
            symbol="BTC/USDT",
            horizon=12,
            trend="up",
            forecast_return=0.01,
            confidence=0.6,
            price_at_forecast=100.0,
            direction_prob=0.9,
        )
    for rec in store.pending(limit=25):
        svc.evaluate_record(rec, price_after=99.0)

    result = run_auto_retrain(
        store,
        "BTC/USDT",
        _bars(160),
        artifact_dir=tmp_path / "models",
        min_evaluated=20,
        accuracy_threshold=0.55,
    )
    assert result.checked.should_retrain is True
    assert result.trained is True
    assert result.artifact_path
    assert Path(result.artifact_path).exists()


@pytest.mark.asyncio
async def test_full_replay_includes_research_and_scenario(tmp_path):
    from sigforge.application.factory import build_paper_app
    from sigforge.application.full_replay_backtest import FullReplayBacktestService
    from sigforge.layer3_scenario.engine import ScenarioEngine

    app = build_paper_app(data_dir=tmp_path, static_data=True, with_execution=False)
    scenario = ScenarioEngine(run_only_when_news=False)
    svc = FullReplayBacktestService(
        app.forecast_engine,
        app.decision,
        app.research_engine,
        scenario_engine=scenario,
    )
    bars = _bars(80)
    # inject news on last window for scenario richness
    result = await svc.run("BTC/USDT", bars, horizon=6, min_bars=30, step=15)
    assert result.evaluated >= 2
    assert result.l3_enabled is True
    assert any(p.research_sentiment is not None for p in result.points)


@pytest.mark.asyncio
async def test_analyze_includes_term_structure_when_enabled(tmp_path, monkeypatch):
    from sigforge.application.factory import AnalyzeService, build_paper_app
    from sigforge.core.config.settings import SigForgeSettings

    settings = SigForgeSettings()
    settings.forecast.multi_horizon.enabled = True
    settings.forecast.multi_horizon.horizons = [6, 12]
    app = build_paper_app(data_dir=tmp_path, static_data=True, with_execution=False, settings=settings)
    svc = AnalyzeService(app)
    result = await svc.analyze("BTC/USDT")
    assert result.forecast.term_structure
    assert len(result.forecast.term_structure) == 2
