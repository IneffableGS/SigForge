"""Sprint 9 Commit 3: doctor admission status - read-only + field coverage."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.core.config.settings import ForecastSettings, SigForgeSettings
from sigforge.layer2_forecast.registry_report import (
    build_forecast_engine_for_doctor,
    build_ml_direction_admission_status,
)
from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer2_forecast.training.manifest import (
    config_fingerprint,
    model_id as derive_model_id,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry
from tests.test_ml_direction_admission import _setup_artifact_dir

SYMBOL = "BTC/USDT"
HORIZON = 6


def _settings(tmp_path: Path, artifact_dir: Path) -> SigForgeSettings:
    return SigForgeSettings(
        symbols=[SYMBOL],
        forecast=ForecastSettings(
            default_horizon=HORIZON,
            prediction={"enabled": True, "artifact_dir": str(artifact_dir)},
        ),
    )


def _with_registry(tmp_path: Path, stage: str, mid: str) -> PromotionRegistry:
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
    return registry


def test_doctor_admission_status_fields_and_verdict(tmp_path) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    settings = _settings(tmp_path, artifact_dir)
    cfg = "cfg_fingerprint_v1"
    mid = derive_model_id(SYMBOL, HORIZON, cfg)
    _with_registry(tmp_path, "research", mid)

    statuses = build_ml_direction_admission_status(
        settings,
        tmp_path / "data",
        config_dir="config/research",
        config_fingerprint_value=cfg,
    )
    assert statuses, "one status entry expected"
    entry = statuses[0]
    assert entry["allowed"] is True
    assert entry["model_id"] == mid
    assert entry["target_stage"] == "research"
    assert entry["current_stage"] == "research"
    assert entry["manifest_fingerprint"]
    assert entry["artifact_fingerprint"]
    assert entry["bootstrap"] is False
    assert entry["reasons"] == []


def test_doctor_admission_status_reports_blocked_with_reasons(tmp_path) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path, manifest=False)
    settings = _settings(tmp_path, artifact_dir)
    cfg = "cfg_fingerprint_v1"
    mid = derive_model_id(SYMBOL, HORIZON, cfg)
    _with_registry(tmp_path, "research", mid)

    statuses = build_ml_direction_admission_status(
        settings,
        tmp_path / "data",
        config_dir="config/research",
        config_fingerprint_value=cfg,
    )
    entry = statuses[0]
    assert entry["allowed"] is False
    assert any("manifest missing" in r for r in entry["reasons"])
    assert entry["manifest_fingerprint"] is None  # unknown, not guessed


def test_doctor_admission_status_reports_lifecycle_state(tmp_path) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    settings = _settings(tmp_path, artifact_dir)
    cfg = "cfg_fingerprint_v1"
    mid = derive_model_id(SYMBOL, HORIZON, cfg)
    _with_registry(tmp_path, "demo", mid)
    lifecycle = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    lifecycle.init(operator="test")
    lifecycle.record_event(mid, "SUSPENDED", reason="decay", operator="test")
    statuses = build_ml_direction_admission_status(
        settings,
        tmp_path / "data",
        config_dir="config/soak_demo",
        config_fingerprint_value=cfg,
    )
    entry = statuses[0]
    assert entry["lifecycle_state"] == "suspended"
    assert entry["allowed"] is False
    assert any("lifecycle state: suspended" in r for r in entry["reasons"])


def test_doctor_admission_status_read_only(tmp_path) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    settings = _settings(tmp_path, artifact_dir)
    cfg = "cfg_fingerprint_v1"
    mid = derive_model_id(SYMBOL, HORIZON, cfg)
    registry = _with_registry(tmp_path, "research", mid)
    db_path = Path(registry._path)  # noqa: SLF001
    before_bytes = db_path.read_bytes()
    artifact_before = artifact_dir / "btc_usdt_h6.joblib"
    artifact_bytes = artifact_before.read_bytes()
    meta_before = (artifact_before.with_suffix(".meta.json")).read_bytes()

    statuses = build_ml_direction_admission_status(
        settings,
        tmp_path / "data",
        config_dir="config/research",
        config_fingerprint_value=cfg,
    )
    assert statuses
    # no registry write
    assert db_path.read_bytes() == before_bytes
    # no artifact / metadata write
    assert artifact_before.read_bytes() == artifact_bytes
    assert (artifact_before.with_suffix(".meta.json")).read_bytes() == meta_before
    # no new manifests
    manifests = list(artifact_dir.glob("run_manifest-*.json"))
    assert len(manifests) == 1  # fixture only; status builder adds nothing
    # no promotion db created in a different location
    assert not (tmp_path / "data2").exists()


def test_doctor_engine_builder_does_not_create_registry(tmp_path) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    settings = _settings(tmp_path, artifact_dir)
    engine = build_forecast_engine_for_doctor(
        settings,
        tmp_path / "data_doctor",
        config_dir="config/research",
        config_fingerprint_value="cfg_fingerprint_v1",
    )
    assert engine is not None
    assert not (tmp_path / "data_doctor" / "promotion" / "promotion_registry.db").exists()
    assert "ml-direction" not in engine._models  # noqa: SLF001 - fail-closed without registry


def test_doctor_admission_status_unknown_profile() -> None:
    statuses = build_ml_direction_admission_status(
        _settings(Path("x"), Path("y")),
        Path("data"),
        config_dir="config",
        config_fingerprint_value="cfg",
    )
    assert len(statuses) == 1
    entry = statuses[0]
    assert entry["available"] is False
    assert entry["allowed"] is False
    assert any("target stage unresolvable" in r for r in entry["reasons"])
