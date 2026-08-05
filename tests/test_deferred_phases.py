"""Deferred phase completion: joint training, TimeGPT, FinRL GPU, API extensions."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def _bars(n: int = 120) -> list[OHLCVBar]:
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
        price += 0.25
    return out


def test_joint_trainer_produces_joint_artifact(tmp_path: Path):
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.training.artifact import joint_artifact_path_for, load_artifact
    from sigforge.layer2_forecast.training.multi_horizon_trainer import JointDirectionTrainer
    from sigforge.layer2_forecast.training.trainer import TrainConfig

    trainer = JointDirectionTrainer()
    result = trainer.train_joint(
        "BTC/USDT",
        _bars(180),
        [6, 12],
        TrainConfig(
            horizon=6,
            min_bars=30,
            min_train_samples=40,
            step=8,
            feature_set="extended",
        ),
        artifact_dir=tmp_path,
    )
    assert result.artifact_path
    assert joint_artifact_path_for(tmp_path, "BTC/USDT").exists()
    loaded = load_artifact(result.artifact_path)
    assert loaded.metadata.get("joint") is True
    assert "horizon_norm" in loaded.feature_names
    assert 6 in result.per_horizon_metrics or 12 in result.per_horizon_metrics


@pytest.mark.asyncio
async def test_ml_direction_loads_joint_artifact(tmp_path: Path):
    pytest.importorskip("sklearn")
    from sigforge.layer2_forecast.models.ml_direction import MLDirectionForecastModel
    from sigforge.layer2_forecast.training.multi_horizon_trainer import JointDirectionTrainer
    from sigforge.layer2_forecast.training.trainer import TrainConfig

    trainer = JointDirectionTrainer()
    trainer.train_joint(
        "BTC/USDT",
        _bars(180),
        [6, 12],
        TrainConfig(horizon=6, min_bars=30, min_train_samples=40, step=8, feature_set="extended"),
        artifact_dir=tmp_path,
    )
    model = MLDirectionForecastModel(artifact_dir=tmp_path)
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(60))
    raw = await model.predict(snap, horizon=12)
    assert raw.details.get("joint") is True
    assert raw.direction_prob is not None


@pytest.mark.asyncio
async def test_timegpt_model_fallback_without_api_key():
    from sigforge.layer2_forecast.models.timegpt import TimeGPTForecastModel

    model = TimeGPTForecastModel()
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(40))
    raw = await model.predict(snap, horizon=6)
    assert raw.model_id == "timegpt"
    assert raw.details.get("engine") == "timegpt"


@pytest.mark.asyncio
async def test_timegpt_model_live_with_mock():
    from sigforge.layer2_forecast.models.timegpt import TimeGPTForecastModel
    from sigforge.layer2_forecast.training.timegpt_inference import TimeGptForecastResult

    mock_result = TimeGptForecastResult(
        forecast_return=0.02,
        forecast_path=[101.0, 102.0],
        horizon=2,
        last_close=100.0,
        source="timegpt_mock",
    )
    with patch(
        "sigforge.layer2_forecast.models.timegpt.timegpt_forecast_closes",
        return_value=mock_result,
    ):
        raw = await TimeGPTForecastModel().predict(
            MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(30)),
            horizon=2,
        )
    assert raw.details.get("status") == "live"
    assert raw.trend == "up"


def test_gpu_trainer_fallback_without_sb3(tmp_path: Path):
    import asyncio
    import sqlite3

    from sigforge.layer7_evolution.rl.trainer import GPUPositionSizingTrainer

    db = tmp_path / "f.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            """
            CREATE TABLE forecast_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                direction_prob REAL,
                actual_return_pct REAL,
                outcome_checked INTEGER
            )
            """
        )
        for i in range(50):
            conn.execute(
                "INSERT INTO forecast_records (direction_prob, actual_return_pct, outcome_checked) VALUES (?, ?, 1)",
                (0.6, 1.5 if i % 2 == 0 else -0.8),
            )
    result = asyncio.run(GPUPositionSizingTrainer(timesteps=1000).train(str(db)))
    assert result["status"] in {"trained", "trained_cpu_fallback", "insufficient_data"}
    if result["status"] != "insufficient_data":
        assert result.get("policy") is not None


def test_ledger_sync_from_forecast_store(tmp_path: Path):
    from sigforge.layer2_forecast.evaluation import ForecastStore
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.layer7_evolution.ledger_sync import LedgerSyncService

    store = ForecastStore(tmp_path / "f.db")
    ledger = EvaluationLedger(tmp_path / "ledger.db")
    store.record(
        trace_id="t-sync",
        symbol="BTC/USDT",
        horizon=6,
        trend="up",
        forecast_return=0.01,
        confidence=0.6,
        price_at_forecast=100.0,
        direction_prob=0.62,
        models_used=["heuristic"],
    )
    import sqlite3

    with sqlite3.connect(store._path) as conn:
        conn.execute(
            """
            UPDATE forecast_records
            SET outcome_checked = 1, direction_correct = 1, actual_return_pct = 1.2
            WHERE trace_id = 't-sync'
            """
        )
    synced = LedgerSyncService(ledger, store).sync_evaluated_forecasts()
    assert synced >= 1
    rows = ledger.by_trace("t-sync")
    assert any(r["kind"] == "forecast_outcome" for r in rows)


def test_api_forecast_endpoints(tmp_path: Path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_app

    qf_app = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    client = TestClient(create_app(qf_app), headers={"X-API-Key": "test-secret-key"})

    quality = client.get("/forecast/quality")
    assert quality.status_code == 200
    assert "evaluated" in quality.json()

    sync = client.post("/ledger/sync")
    assert sync.status_code == 200
    assert "synced" in sync.json()
