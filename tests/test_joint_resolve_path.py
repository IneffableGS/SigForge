"""Sprint 14 Commit 2: joint artifact selection in the real resolve path."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from sigforge.layer2_forecast.admission import ModelAdmissionGate
from sigforge.layer2_forecast.models import ml_direction as mdl
from sigforge.layer2_forecast.training.manifest import (
    RunManifest,
    model_id as derive_model_id,
    save_run_manifest,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
CFG = "cfg_fingerprint_v1"
FP = "f" * 64


def _mid(first_horizon: int) -> str:
    return derive_model_id(SYMBOL, first_horizon, CFG)


def _write_artifact(
    artifact_dir: Path,
    *,
    name: str,
    mid: str,
    horizon: int | None,
    horizons: list[int] | None = None,
    joint: bool = False,
) -> str:
    import joblib

    path = artifact_dir / name
    joblib.dump({"model": object(), "feature_names": ["close"], "calibrator": None, "metadata": {}}, path)
    actual_fp = hashlib.sha256(path.read_bytes()).hexdigest()
    meta = {
        "model_id": mid,
        "artifact_fingerprint": actual_fp,
        "symbol": SYMBOL,
        "joint": joint,
    }
    if horizon is not None:
        meta["horizon"] = horizon
    if horizons is not None:
        meta["horizons"] = horizons
    path.with_suffix(".meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return actual_fp


def _write_manifest(
    artifact_dir: Path, *, mid: str, horizon: int, joint: bool, fp: str
) -> None:
    data = {"joint": joint, "count": 100}
    core = {
        "model_id": mid,
        "symbol": SYMBOL,
        "horizon": horizon,
        "config_fingerprint": CFG,
        "feature_schema_version": 3,
        "data": data,
        "artifact_fingerprints": {"model": fp},
    }
    manifest_fingerprint = hashlib.sha256(
        json.dumps(
            core,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    manifest = RunManifest(
        model_id=mid,
        symbol=SYMBOL,
        horizon=horizon,
        config_fingerprint=CFG,
        feature_schema_version=3,
        data=data,
        artifact_fingerprints={"model": fp},
        generated_at="2026-08-10T00:00:00+00:00",
        manifest_fingerprint=manifest_fingerprint,
    )
    save_run_manifest(artifact_dir, manifest)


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
    return registry


def _model(tmp_path: Path, artifact_dir: Path, mid: str) -> mdl.MLDirectionForecastModel:
    return mdl.MLDirectionForecastModel(
        artifact_dir=artifact_dir,
        default_horizon=12,
        admission_gate=ModelAdmissionGate(
            registry=_registry(tmp_path, "research", mid)
        ),
        config_fingerprint_value=CFG,
        target_stage="research",
    )


def test_joint_preferred_when_horizon_covered(tmp_path, monkeypatch) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    mid = _mid(6)
    fp = _write_artifact(
        artifact_dir,
        name="btc_usdt_joint.joblib",
        mid=mid,
        horizon=6,
        horizons=[6, 12, 24],
        joint=True,
    )
    _write_manifest(artifact_dir, mid=mid, horizon=6, joint=True, fp=fp)
    model = _model(tmp_path, artifact_dir, mid)
    calls: list[Path] = []
    monkeypatch.setattr(
        mdl,
        "load_artifact",
        lambda path: calls.append(Path(path))
        or SimpleNamespace(metadata={}, path=str(path)),
    )
    model._resolve_artifact(SYMBOL, 12)
    assert len(calls) == 1
    assert calls[0].name == "btc_usdt_joint.joblib"
    assert model._last_admission.allowed is True


def test_joint_preferred_at_first_horizon(tmp_path, monkeypatch) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    mid = _mid(6)
    fp = _write_artifact(
        artifact_dir,
        name="btc_usdt_joint.joblib",
        mid=mid,
        horizon=6,
        horizons=[6, 12, 24],
        joint=True,
    )
    _write_manifest(artifact_dir, mid=mid, horizon=6, joint=True, fp=fp)
    model = _model(tmp_path, artifact_dir, mid)
    calls: list[Path] = []
    monkeypatch.setattr(
        mdl,
        "load_artifact",
        lambda path: calls.append(Path(path))
        or SimpleNamespace(metadata={}, path=str(path)),
    )
    model._resolve_artifact(SYMBOL, 6)
    assert calls[0].name == "btc_usdt_joint.joblib"


def test_per_horizon_selected_when_joint_does_not_cover(tmp_path, monkeypatch) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    mid = _mid(6)
    fp = _write_artifact(
        artifact_dir,
        name="btc_usdt_joint.joblib",
        mid=mid,
        horizon=6,
        horizons=[6, 12],
        joint=True,
    )
    _write_manifest(artifact_dir, mid=mid, horizon=6, joint=True, fp=fp)
    fp48 = _write_artifact(
        artifact_dir,
        name="btc_usdt_h48.joblib",
        mid=derive_model_id(SYMBOL, 48, CFG),
        horizon=48,
    )
    _write_manifest(
        artifact_dir,
        mid=derive_model_id(SYMBOL, 48, CFG),
        horizon=48,
        joint=False,
        fp=fp48,
    )
    registry = _registry(tmp_path, "research", mid)
    registry.record(
        model_id=derive_model_id(SYMBOL, 48, CFG),
        from_stage=None,
        to_stage="research",
        evidence_refs={},
        manifest_fingerprint="",
        promoted_by="test",
        human_approved=False,
    )
    model = mdl.MLDirectionForecastModel(
        artifact_dir=artifact_dir,
        default_horizon=12,
        admission_gate=ModelAdmissionGate(registry=registry),
        config_fingerprint_value=CFG,
        target_stage="research",
    )
    calls: list[Path] = []
    monkeypatch.setattr(
        mdl,
        "load_artifact",
        lambda path: calls.append(Path(path))
        or SimpleNamespace(metadata={}, path=str(path)),
    )
    model._resolve_artifact(SYMBOL, 48)
    assert len(calls) == 1
    assert calls[0].name == "btc_usdt_h48.joblib"
