"""Sprint 9 Commit 3: bootstrap provenance + real-runtime admission integration."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from sigforge.core.config.settings import ForecastSettings, SigForgeSettings
from sigforge.layer2_forecast.admission import ModelAdmissionGate, resolve_target_stage
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models import ml_direction as mdl
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer2_forecast.training.bootstrap import ensure_ml_artifacts
from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer2_forecast.training.manifest import (
    config_fingerprint,
    load_run_manifests,
    model_id as derive_model_id,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
HORIZON = 6

_STAGE_CONFIG_DIR = {
    "research": "config/research",
    "backtest": "config/backtest",
    "paper": "config/paper",
    "dry_run": "config/dry_run",
    "demo": "config/soak_demo",
    "small_live": "config/small_live",
}


def _settings(artifact_dir: Path) -> SigForgeSettings:
    return SigForgeSettings(
        symbols=[SYMBOL],
        forecast=ForecastSettings(
            default_horizon=HORIZON,
            multi_horizon={"horizons": [HORIZON]},
            prediction={
                "enabled": True,
                "artifact_dir": str(artifact_dir),
                "bootstrap_if_missing": True,
                "min_train_samples": 20,
            },
        ),
    )


def _registry(tmp_path: Path, stage: str, mid: str) -> PromotionRegistry:
    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    registry.record(
        model_id=mid,
        from_stage=None,
        to_stage=stage,
        evidence_refs={},
        manifest_fingerprint="",
        promoted_by="test",
        human_approved=stage == "small_live",
    )
    if stage in ("demo", "small_live"):
        lifecycle = ModelLifecycleRegistry(
            tmp_path / "data" / "model_governance" / "model_lifecycle.db"
        )
        lifecycle.init(operator="test")
    return registry


def test_bootstrap_artifact_provenance_complete(tmp_path) -> None:
    """ensure_ml_artifacts stamps bootstrap + source + full identity + manifest."""
    artifact_dir = tmp_path / "artifacts"
    settings = _settings(artifact_dir)
    created = ensure_ml_artifacts(settings, symbols=[SYMBOL])
    assert created, "bootstrap should create artifacts"
    path = artifact_dir / "btc_usdt_h6.joblib"
    assert path.exists()
    meta = __import__(
        "sigforge.layer2_forecast.training.artifact", fromlist=["load_artifact_metadata"]
    ).load_artifact_metadata(path)
    assert meta.get("bootstrap") is True
    assert meta.get("bootstrap_source") == "synthetic_ohlcv"
    assert meta.get("model_id") == derive_model_id(SYMBOL, HORIZON, config_fingerprint(settings))
    assert meta.get("config_fingerprint") == config_fingerprint(settings)
    assert meta.get("artifact_fingerprint") == hashlib.sha256(path.read_bytes()).hexdigest()

    manifests = load_run_manifests(artifact_dir)
    assert len(manifests) == 1
    manifest = manifests[0]
    assert manifest.model_id == derive_model_id(SYMBOL, HORIZON, config_fingerprint(settings))
    assert manifest.artifact_fingerprints["model"] == meta["artifact_fingerprint"]
    assert manifest.data.get("bootstrap") is True
    assert manifest.data.get("bootstrap_source") == "synthetic_ohlcv"


def _resolve_via_runtime(
    tmp_path: Path,
    artifact_dir: Path,
    *,
    stage: str,
    load_calls: list,
    cfg: str | None = None,
    config_dir: str | None = None,
) -> tuple[object, object]:
    """Register through the real runtime path and resolve the artifact."""
    cfg = cfg if cfg is not None else config_fingerprint(_settings(artifact_dir))
    config_dir = config_dir or _STAGE_CONFIG_DIR[stage]
    mid = derive_model_id(SYMBOL, HORIZON, cfg)
    _registry(tmp_path, stage, mid)
    engine = ForecastEngine()
    settings = ForecastSettings(
        default_horizon=HORIZON,
        multi_horizon={"horizons": [HORIZON]},
        models=["ml-direction"],
        prediction={
            "enabled": True,
            "artifact_dir": str(artifact_dir),
            "bootstrap_if_missing": False,
        },
    )
    hints = register_forecast_models(
        engine,
        settings,
        data_dir=str(tmp_path / "data"),
        config_dir=config_dir,
        config_fingerprint_value=cfg,
    )
    model = engine._models.get("ml-direction")  # noqa: SLF001
    assert model is not None, hints
    real_load = mdl.load_artifact

    def fake_load(path):
        load_calls.append(Path(path))
        return real_load(path)

    mdl.load_artifact = fake_load
    try:
        loaded = model._resolve_artifact(SYMBOL, HORIZON)
    finally:
        mdl.load_artifact = real_load
    return loaded, model


def _bootstrap_dir(tmp_path: Path) -> Path:
    artifact_dir = tmp_path / "artifacts"
    _settings(artifact_dir)
    ensure_ml_artifacts(_settings(artifact_dir), symbols=[SYMBOL])
    return artifact_dir


def test_bootstrap_research_allowed_through_runtime(tmp_path, monkeypatch) -> None:
    artifact_dir = _bootstrap_dir(tmp_path)
    load_calls: list[Path] = []
    loaded, model = _resolve_via_runtime(
        tmp_path, artifact_dir, stage="research", load_calls=load_calls
    )
    assert loaded is not None
    assert model._last_admission.allowed is True
    assert len(load_calls) == 1


def test_bootstrap_backtest_allowed_through_runtime(tmp_path) -> None:
    artifact_dir = _bootstrap_dir(tmp_path)
    load_calls: list[Path] = []
    loaded, _ = _resolve_via_runtime(
        tmp_path, artifact_dir, stage="backtest", load_calls=load_calls
    )
    assert loaded is not None
    assert len(load_calls) == 1


@pytest.mark.parametrize("stage", ["paper", "dry_run", "demo", "small_live"])
def test_bootstrap_blocked_above_backtest_through_runtime(tmp_path, stage) -> None:
    artifact_dir = _bootstrap_dir(tmp_path)
    load_calls: list[Path] = []
    loaded, model = _resolve_via_runtime(
        tmp_path, artifact_dir, stage=stage, load_calls=load_calls
    )
    assert loaded is None
    assert model._last_admission.allowed is False
    assert any(
        "bootstrap artifact not allowed" in r for r in model._last_admission.reasons
    )
    assert load_calls == []  # no load on BLOCKED


def test_registration_blocked_when_promotion_registry_missing(tmp_path) -> None:
    artifact_dir = _bootstrap_dir(tmp_path)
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
        data_dir=str(tmp_path / "data_no_registry"),
        config_dir="config/research",
        config_fingerprint_value=config_fingerprint(_settings(artifact_dir)),
    )
    assert "ml-direction" not in engine._models  # noqa: SLF001
    assert any("promotion registry missing" in h for h in hints)
    # no registry file created (read-only fail-closed)
    assert not (tmp_path / "data_no_registry" / "promotion" / "promotion_registry.db").exists()


def test_registration_blocked_when_lifecycle_missing_for_demo(tmp_path) -> None:
    artifact_dir = _bootstrap_dir(tmp_path)
    mid = derive_model_id(SYMBOL, HORIZON, config_fingerprint(_settings(artifact_dir)))
    promo = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    promo.record(
        model_id=mid,
        from_stage=None,
        to_stage="demo",
        evidence_refs={},
        manifest_fingerprint="",
        promoted_by="test",
        human_approved=False,
    )
    # NOTE: lifecycle registry intentionally NOT initialized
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
        config_dir="config/soak_demo",
        config_fingerprint_value=config_fingerprint(_settings(artifact_dir)),
    )
    assert "ml-direction" not in engine._models  # noqa: SLF001
    assert any("lifecycle registry missing" in h for h in hints)
    assert not (tmp_path / "data" / "model_governance" / "model_lifecycle.db").exists()


def test_unknown_profile_fail_closed_registration(tmp_path) -> None:
    artifact_dir = _bootstrap_dir(tmp_path)
    assert resolve_target_stage(config_dir="config") is None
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
        config_dir="config",
        config_fingerprint_value=config_fingerprint(_settings(artifact_dir)),
    )
    assert "ml-direction" not in engine._models  # noqa: SLF001
    assert any("target stage unresolvable" in h for h in hints)


def test_non_bootstrap_full_identity_allowed_through_runtime(tmp_path) -> None:
    # normal (non-bootstrap) artifact with full identity + promotion record
    from tests.test_ml_direction_admission import (
        _setup_artifact_dir,
    )

    artifact_dir = _setup_artifact_dir(tmp_path)
    load_calls: list[Path] = []
    loaded, model = _resolve_via_runtime(
        tmp_path,
        artifact_dir,
        stage="demo",
        load_calls=load_calls,
        cfg="cfg_fingerprint_v1",
    )
    assert loaded is not None
    assert model._last_admission.allowed is True
    assert len(load_calls) == 1


def test_identity_drift_blocks_through_runtime(tmp_path) -> None:
    from tests.test_ml_direction_admission import _mid, _setup_artifact_dir

    artifact_dir = _setup_artifact_dir(
        tmp_path, metadata_mid=_mid(horizon=6, cfg="old_cfg")
    )
    load_calls: list[Path] = []
    loaded, model = _resolve_via_runtime(
        tmp_path,
        artifact_dir,
        stage="research",
        load_calls=load_calls,
        cfg="cfg_fingerprint_v1",
    )
    assert loaded is None
    assert any(
        "artifact metadata model_id mismatch" in r
        for r in model._last_admission.reasons
    )
    assert load_calls == []
