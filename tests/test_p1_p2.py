"""P1/P2 strengthening tests."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def _bars(n: int = 40) -> list[OHLCVBar]:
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
        price += 0.2
    return out


def test_feature_store_round_trip(tmp_path: Path):
    from sigforge.layer1_data.feature_store import FeatureStore

    store = FeatureStore(tmp_path / "derivatives.db")
    series = [(1_700_000_000_000 + i * 1000, 0.0001 * i) for i in range(10)]
    store.put_series("BTC/USDT", "funding", series)
    loaded = store.get_series("BTC/USDT", "funding")
    assert loaded == series
    assert store.has_series("BTC/USDT", "funding")


def test_news_archive_stores_headlines(tmp_path: Path):
    from sigforge.layer1_data.news_archive import NewsArchive

    archive = NewsArchive(tmp_path / "news.db")
    n = archive.store(
        "BTC/USDT",
        [{"title": "BTC rally", "url": "https://example.com", "source": "rss"}],
    )
    assert n == 1
    assert archive.count("BTC/USDT") == 1
    assert archive.recent("BTC/USDT")[0]["title"] == "BTC rally"


def test_normalize_oi_period_maps_sub_hour():
    from sigforge.layer1_data.sources.funding_history import normalize_oi_period

    assert normalize_oi_period("15m") == "5m"
    assert normalize_oi_period("1h") == "1h"


def test_build_memory_store_defaults_to_chroma_or_fallback(tmp_path: Path):
    from sigforge.application.factory import _build_memory_store
    from sigforge.core.config.settings import MemorySettings, SigForgeSettings

    settings = SigForgeSettings(memory=MemorySettings(backend="chroma", chroma_path="chroma_test"))
    store = _build_memory_store(settings, tmp_path)
    assert hasattr(store, "write")


def test_schools_enabled_swaps_technical_agent():
    from sigforge.layer4_decision.orchestrator import DecisionOrchestrator

    orch = DecisionOrchestrator(schools_enabled=True)
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(30))
    report = orch._technical.analyze(snap)
    assert report.agent_id == "school_livermore"


def test_quality_monitor_sets_gauges(tmp_path: Path):
    from sigforge.core.observability.metrics import Metrics
    from sigforge.layer2_forecast.evaluation import ForecastStore
    from sigforge.layer7_evolution.quality_monitor import observe_model_quality

    store = ForecastStore(tmp_path / "forecasts.db")
    metrics = Metrics()
    snap = observe_model_quality(store, metrics, min_evaluated=1)
    assert snap.evaluated == 0
    assert b"qf_forecast_evaluated_count" in metrics.render()


def test_rule_based_position_sizer(tmp_path: Path):
    import sqlite3

    from sigforge.layer7_evolution.rl.placeholder import RuleBasedPositionSizer

    db = tmp_path / "forecasts.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            """
            CREATE TABLE forecast_records (
                direction_prob REAL,
                direction_correct INTEGER,
                outcome_checked INTEGER
            )
            """
        )
        for i in range(30):
            conn.execute(
                "INSERT INTO forecast_records VALUES (?, ?, 1)",
                (0.7 if i % 2 == 0 else 0.3, 1 if i % 3 else 0),
            )
    result = asyncio.run(RuleBasedPositionSizer().train(str(db)))
    assert result["status"] == "trained"
    assert "recommended_size_pct_equity" in result


@pytest.mark.asyncio
async def test_execution_backtest_runs_with_pipeline(tmp_path: Path):
    from sigforge.application.execution_backtest import ExecutionBacktestService
    from sigforge.application.factory import build_paper_app
    from sigforge.core.config.settings import (
        ExecutionSettings,
        MemorySettings,
        SigForgeSettings,
    )

    app = build_paper_app(
        data_dir=tmp_path,
        static_data=True,
        with_execution=True,
        settings=SigForgeSettings(
            memory=MemorySettings(backend="memory"),
            execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True),
        ),
    )
    assert app.pipeline is not None
    svc = ExecutionBacktestService(app.forecast_engine, app.decision, app.pipeline)
    bars = _bars(80)
    result = await svc.run("BTC/USDT", bars, horizon=6, min_bars=30, step=15)
    assert result.evaluated > 0


@pytest.mark.asyncio
async def test_run_auto_retrain_all_horizons(tmp_path: Path):
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.evaluation import ForecastStore
    from sigforge.layer7_evolution.prediction_retrain import run_auto_retrain_all_horizons

    store = ForecastStore(tmp_path / "f.db")
    result = run_auto_retrain_all_horizons(
        store,
        "BTC/USDT",
        _bars(160),
        horizons=[6, 12],
        artifact_dir=tmp_path / "models",
        min_evaluated=999,
    )
    assert result.trained is False
