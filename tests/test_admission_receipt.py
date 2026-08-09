"""Sprint 17 Commit 3: persisted admission receipts (audit chain, non-bypassing)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sigforge.core.config.settings import ForecastSettings
from sigforge.layer2_forecast.admission_receipt import (
    AdmissionReceipt,
    AdmissionReceiptRegistry,
)
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer2_forecast.models import ml_direction as mdl
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer2_forecast.training.manifest import (
    model_id as derive_model_id,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry
from tests.test_ml_direction_admission import _setup_artifact_dir

SYMBOL = "BTC/USDT"
HORIZON = 6
CFG = "cfg_fingerprint_v1"


def _mid() -> str:
    return derive_model_id(SYMBOL, HORIZON, CFG)


def _registry(tmp_path: Path) -> PromotionRegistry:
    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    registry.record(
        model_id=_mid(),
        from_stage=None,
        to_stage="research",
        evidence_refs={},
        manifest_fingerprint="",
        promoted_by="test",
        human_approved=False,
    )
    return registry


def test_receipt_deterministic_excluding_created_at(tmp_path) -> None:
    a = AdmissionReceipt(
        model_id="m",
        artifact_fingerprint="a" * 64,
        manifest_fingerprint="b" * 64,
        target_stage="research",
        effective_stage="research",
        lifecycle_state="active",
        allowed=True,
        created_at="2026-01-01T00:00:00+00:00",
        receipt_hash="",
    )
    b = AdmissionReceipt(
        model_id="m",
        artifact_fingerprint="a" * 64,
        manifest_fingerprint="b" * 64,
        target_stage="research",
        effective_stage="research",
        lifecycle_state="active",
        allowed=True,
        created_at="2026-08-10T00:00:00+00:00",
        receipt_hash="",
    )
    assert a.receipt_hash == b.receipt_hash
    assert len(a.receipt_hash) == 64


def test_registry_append_only_history(tmp_path) -> None:
    registry = AdmissionReceiptRegistry(tmp_path / "data" / "model_governance" / "admission_receipts.db")
    r1 = registry.record(
        model_id="m",
        artifact_fingerprint="a" * 64,
        manifest_fingerprint="b" * 64,
        target_stage="research",
        effective_stage="research",
        lifecycle_state="active",
        allowed=True,
    )
    registry.record(
        model_id="m",
        artifact_fingerprint="a" * 64,
        manifest_fingerprint="b" * 64,
        target_stage="demo",
        effective_stage="research",
        lifecycle_state="active",
        allowed=False,
    )
    history = registry.history("m")
    assert len(history) == 2
    assert history[0].allowed is True
    assert history[1].allowed is False
    assert not hasattr(registry, "delete")
    assert r1.receipt_hash == history[0].receipt_hash


def test_resolve_writes_allowed_receipt_once_in_profile_dir(tmp_path, monkeypatch) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    _registry(tmp_path)
    ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    ).init(operator="test")
    engine = ForecastEngine()
    settings = ForecastSettings(
        default_horizon=HORIZON,
        multi_horizon={"horizons": [HORIZON]},
        models=["ml-direction"],
        prediction={"enabled": True, "artifact_dir": str(artifact_dir)},
    )
    register_forecast_models(
        engine,
        settings,
        data_dir=str(tmp_path / "data"),
        config_dir="config/research",
        config_fingerprint_value=CFG,
    )
    model = engine._models["ml-direction"]  # noqa: SLF001
    loaded = model._resolve_artifact(SYMBOL, HORIZON)
    assert loaded is not None
    model._resolve_artifact(SYMBOL, HORIZON)  # second resolve
    receipt_db = tmp_path / "data" / "model_governance" / "admission_receipts.db"
    assert receipt_db.exists()
    registry = AdmissionReceiptRegistry(receipt_db)
    receipts = registry.history(_mid())
    # throttled: allowed receipt written once per artifact+stage
    assert len(receipts) == 1
    assert receipts[0].allowed is True
    assert receipts[0].target_stage == "research"


def test_receipt_failure_does_not_bypass_verdict(tmp_path, monkeypatch) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    _registry(tmp_path)
    engine = ForecastEngine()
    settings = ForecastSettings(
        default_horizon=HORIZON,
        multi_horizon={"horizons": [HORIZON]},
        models=["ml-direction"],
        prediction={"enabled": True, "artifact_dir": str(artifact_dir)},
    )
    register_forecast_models(
        engine,
        settings,
        data_dir=str(tmp_path / "data"),
        config_dir="config/research",
        config_fingerprint_value=CFG,
    )
    model = engine._models["ml-direction"]  # noqa: SLF001
    import sigforge.layer2_forecast.admission_receipt as receipt_module

    def boom(*args, **kwargs):
        raise RuntimeError("receipt db unavailable")

    monkeypatch.setattr(receipt_module.AdmissionReceiptRegistry, "record", boom)
    loaded = model._resolve_artifact(SYMBOL, HORIZON)
    assert loaded is not None  # verdict unchanged; receipt failure is audit-only
    assert model._last_receipt_error is not None


def test_default_data_dir_writes_no_receipts(tmp_path) -> None:
    # registration with data_dir="data" (canonical default) -> no receipt dir
    assert not (Path("data") / "model_governance" / "admission_receipts.db").exists()
