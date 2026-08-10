"""Sprint 10: training provenance closure - artifact metadata -> manifest -> admission."""

from __future__ import annotations

import hashlib
from pathlib import Path

from sigforge.core.config.settings import ForecastSettings
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models import ml_direction as mdl
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer2_forecast.training.artifact import load_artifact_metadata
from sigforge.layer2_forecast.training.bootstrap import _synthetic_bars
from sigforge.layer2_forecast.training.manifest import (
    load_run_manifests,
    model_id as derive_model_id,
    write_manifests_for_results,
)
from sigforge.layer2_forecast.training.multi_horizon_trainer import JointDirectionTrainer
from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
HORIZON = 6
CFG = "cfg_fingerprint_v1"


def _train_config(**overrides) -> TrainConfig:
    fields = dict(
        horizon=HORIZON,
        min_bars=40,
        min_train_samples=20,
        step=6,
        calibrate=False,
        tune=False,
        feature_set="ohlcv",
        config_fingerprint=CFG,
    )
    fields.update(overrides)
    return TrainConfig(**fields)


def test_trainer_stamps_config_fingerprint_and_model_id(tmp_path) -> None:
    artifact_dir = tmp_path / "models"
    trainer = DirectionTrainer()
    result = trainer.train_walkforward(
        SYMBOL,
        _synthetic_bars(),
        _train_config(),
        artifact_dir=str(artifact_dir),
    )
    assert result.artifact_path
    meta = load_artifact_metadata(result.artifact_path)
    assert meta.get("model_id") == derive_model_id(SYMBOL, HORIZON, CFG)
    assert meta.get("config_fingerprint") == CFG
    assert meta.get("artifact_fingerprint") == hashlib.sha256(
        Path(result.artifact_path).read_bytes()
    ).hexdigest()
    assert meta.get("horizon") == HORIZON


def test_trainer_without_fingerprint_keeps_legacy_metadata(tmp_path) -> None:
    artifact_dir = tmp_path / "models"
    trainer = DirectionTrainer()
    result = trainer.train_walkforward(
        SYMBOL,
        _synthetic_bars(),
        _train_config(config_fingerprint=""),
        artifact_dir=str(artifact_dir),
    )
    meta = load_artifact_metadata(result.artifact_path)
    assert "model_id" not in meta
    assert "config_fingerprint" not in meta


def test_joint_trainer_stamps_identity(tmp_path) -> None:
    artifact_dir = tmp_path / "models"
    trainer = JointDirectionTrainer()
    result = trainer.train_joint(
        SYMBOL,
        _synthetic_bars(),
        [6, 12],
        _train_config(),
        artifact_dir=str(artifact_dir),
    )
    assert result.artifact_path
    meta = load_artifact_metadata(result.artifact_path)
    assert meta.get("joint") is True
    assert meta.get("horizon") == 6
    assert meta.get("model_id") == derive_model_id(SYMBOL, 6, CFG)
    assert meta.get("config_fingerprint") == CFG


def test_manifest_override_matches_trained_artifact(tmp_path) -> None:
    artifact_dir = tmp_path / "models"
    trainer = DirectionTrainer()
    result = trainer.train_walkforward(
        SYMBOL,
        _synthetic_bars(),
        _train_config(),
        artifact_dir=str(artifact_dir),
    )
    manifests = write_manifests_for_results(
        [result],
        bars=_synthetic_bars(),
        settings=None,
        artifact_dir=artifact_dir,
        config_fingerprint_override=CFG,
    )
    assert len(manifests) == 1
    loaded = load_run_manifests(artifact_dir)
    assert len(loaded) == 1
    manifest = loaded[0]
    meta = load_artifact_metadata(result.artifact_path)
    assert manifest.model_id == meta["model_id"] == derive_model_id(SYMBOL, HORIZON, CFG)
    assert manifest.artifact_fingerprints["model"] == meta["artifact_fingerprint"]


def test_trained_artifact_full_closure_to_runtime(tmp_path) -> None:
    """training -> artifact metadata -> manifest -> promotion -> admission -> runtime load."""
    artifact_dir = tmp_path / "models"
    trainer = DirectionTrainer()
    result = trainer.train_walkforward(
        SYMBOL,
        _synthetic_bars(),
        _train_config(),
        artifact_dir=str(artifact_dir),
    )
    write_manifests_for_results(
        [result],
        bars=_synthetic_bars(),
        settings=None,
        artifact_dir=artifact_dir,
        config_fingerprint_override=CFG,
    )
    mid = derive_model_id(SYMBOL, HORIZON, CFG)
    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    registry.record(
        model_id=mid,
        from_stage=None,
        to_stage="paper",
        evidence_refs={},
        manifest_fingerprint="",
        promoted_by="test",
        human_approved=False,
    )
    engine = ForecastEngine()
    settings = ForecastSettings(
        default_horizon=HORIZON,
        multi_horizon={"horizons": [HORIZON]},
        models=["ml-direction"],
        prediction={"enabled": True, "artifact_dir": str(artifact_dir)},
    )
    hints = register_forecast_models(
        engine,
        settings,
        data_dir=str(tmp_path / "data"),
        config_dir="config/paper",
        config_fingerprint_value=CFG,
    )
    model = engine._models.get("ml-direction")  # noqa: SLF001
    assert model is not None, hints
    loaded = model._resolve_artifact(SYMBOL, HORIZON)
    assert loaded is not None
    assert model._last_admission.allowed is True
    assert str(loaded.path).endswith("btc_usdt_h6.joblib")
