"""Sprint 9 Commit 2: runtime ml-direction admission wiring (production path).

Verifies that ModelAdmissionGate is enforced on the REAL runtime path:
  register_forecast_models (registration barrier) and
  MLDirectionForecastModel._resolve_artifact (admission before load_artifact).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from sigforge.core.config.settings import ForecastSettings
from sigforge.layer2_forecast.admission import ModelAdmissionGate, resolve_target_stage
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models import ml_direction as mdl
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer2_forecast.training.manifest import (
    RunManifest,
    model_id as derive_model_id,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
HORIZON = 6
DEFAULT_HORIZON = 12
CFG = "cfg_fingerprint_v1"


def _mid(*, symbol: str = SYMBOL, horizon: int = HORIZON, cfg: str = CFG) -> str:
    return derive_model_id(symbol, horizon, cfg)


def _artifact_bytes() -> bytes:
    return b"dummy-joblib-payload-2026"


def _setup_artifact_dir(
    tmp_path: Path,
    *,
    mid: str | None = None,
    fp: str | None = None,
    horizon: int = HORIZON,
    bootstrap: bool = False,
    bootstrap_source: str | None = None,
    manifest: bool = True,
    manifest_mid: str | None = None,
    manifest_fp: str | None = None,
    metadata_mid: str | None = None,
    metadata_fp: str | None = None,
) -> Path:
    mid = mid or _mid(horizon=horizon)
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    path = artifact_dir / f"btc_usdt_h{horizon}.joblib"
    import joblib

    joblib.dump(
        {
            "model": object(),
            "feature_names": ["close"],
            "calibrator": None,
            "metadata": {},
        },
        path,
    )
    fp = fp or hashlib.sha256(path.read_bytes()).hexdigest()
    meta = {
        "model_id": metadata_mid if metadata_mid is not None else mid,
        "artifact_fingerprint": metadata_fp if metadata_fp is not None else fp,
        "horizon": horizon,
        "symbol": SYMBOL,
    }
    if bootstrap:
        meta["bootstrap"] = True
        if bootstrap_source:
            meta["bootstrap_source"] = bootstrap_source
    path.with_suffix(".meta.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    if manifest:
        manifest_fp_value = manifest_fp if manifest_fp is not None else fp
        manifest_mid_value = manifest_mid if manifest_mid is not None else mid
        core = {
            "model_id": manifest_mid_value,
            "symbol": SYMBOL,
            "horizon": horizon,
            "config_fingerprint": CFG,
            "feature_schema_version": 3,
            "data": {"count": 100},
            "artifact_fingerprints": {"model": manifest_fp_value},
        }
        manifest_fingerprint = hashlib.sha256(
            json.dumps(
                core,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        manifest_obj = RunManifest(
            model_id=manifest_mid_value,
            symbol=SYMBOL,
            horizon=horizon,
            config_fingerprint=CFG,
            feature_schema_version=3,
            data={"count": 100},
            artifact_fingerprints={"model": manifest_fp_value},
            generated_at="2026-08-09T00:00:00+00:00",
            manifest_fingerprint=manifest_fingerprint,
        )
        from sigforge.layer2_forecast.training.manifest import save_run_manifest

        save_run_manifest(artifact_dir, manifest_obj)
    return artifact_dir


def record_bound_promotion(
    registry: PromotionRegistry, mid: str, stage: str, artifact_dir: Path, **kw
) -> None:
    """Promote ``mid`` for each of its run manifests on disk (promotions are bound
    to a run manifest, HG-AUDIT-1025-01); unbound when no manifest exists."""
    from sigforge.layer2_forecast.training.manifest import load_run_manifests

    bound = [m.manifest_fingerprint for m in load_run_manifests(artifact_dir) if m.model_id == mid]
    for manifest_fingerprint in bound or [""]:
        registry.record(
            model_id=mid,
            from_stage=None,
            to_stage=stage,
            evidence_refs={},
            manifest_fingerprint=manifest_fingerprint,
            promoted_by="test",
            human_approved=kw.get("human_approved", stage == "small_live"),
            **{k: v for k, v in kw.items() if k != "human_approved"},
        )


def _registry(
    tmp_path: Path, stage: str, mid: str | None = None, artifact_dir: Path | None = None
) -> PromotionRegistry:
    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    record_bound_promotion(
        registry, mid if mid is not None else _mid(), stage, artifact_dir or tmp_path / "artifacts"
    )
    return registry


def _gate(tmp_path: Path, stage: str, mid: str | None = None) -> ModelAdmissionGate:
    return ModelAdmissionGate(registry=_registry(tmp_path, stage, mid=mid))


def _model(
    tmp_path: Path,
    artifact_dir: Path,
    *,
    stage: str = "research",
    cfg: str = CFG,
    registry: PromotionRegistry | None = None,
    default_horizon: int = DEFAULT_HORIZON,
) -> mdl.MLDirectionForecastModel:
    gate = ModelAdmissionGate(
        registry=registry
        if registry is not None
        else PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    )
    return mdl.MLDirectionForecastModel(
        artifact_dir=artifact_dir,
        default_horizon=default_horizon,
        admission_gate=gate,
        config_fingerprint_value=cfg,
        target_stage=stage,
    )


def _register(
    *,
    artifact_dir: Path,
    config_dir: str | None = "config/research",
    data_dir: Path | None = None,
    cfg: str = CFG,
) -> tuple[ForecastEngine, list[str]]:
    engine = ForecastEngine()
    settings = ForecastSettings(
        models=["ml-direction"],
        prediction={"enabled": True, "artifact_dir": str(artifact_dir)},
        default_horizon=DEFAULT_HORIZON,
    )
    hints = register_forecast_models(
        engine,
        settings,
        data_dir=str(data_dir) if data_dir else None,
        config_dir=config_dir,
        config_fingerprint_value=cfg,
    )
    return engine, hints


def test_admitted_artifact_registers_and_loads(tmp_path, monkeypatch) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    registry = _registry(tmp_path, "research")
    model = _model(tmp_path, artifact_dir, stage="research", registry=registry)

    calls: list[Path] = []
    real_load = mdl.load_artifact

    def fake_load(path):
        calls.append(Path(path))
        return real_load(path)

    monkeypatch.setattr(mdl, "load_artifact", fake_load)
    loaded = model._resolve_artifact(SYMBOL, HORIZON)
    assert loaded is not None
    assert model._last_admission is not None
    assert model._last_admission.allowed is True
    assert len(calls) == 1
    assert calls[0].name == f"btc_usdt_h{HORIZON}.joblib"

    # registration path: ml-direction registered
    engine, _ = _register(
        artifact_dir=artifact_dir,
        config_dir="config/research",
        data_dir=tmp_path / "data",
    )
    assert "ml-direction" in engine._models  # noqa: SLF001


def test_registration_blocked_when_stage_unresolvable(tmp_path) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    engine, hints = _register(
        artifact_dir=artifact_dir,
        config_dir="config",  # unknown profile -> fail-closed
        data_dir=tmp_path / "data",
    )
    assert "ml-direction" not in engine._models  # noqa: SLF001
    assert any("target stage unresolvable" in h for h in hints)


def test_registration_blocked_when_no_promotion_registry_dir(tmp_path) -> None:
    # data_dir has no promotion registry at all -> gate still constructed with
    # an empty registry; per-artifact resolve must block (no promotion record).
    artifact_dir = _setup_artifact_dir(tmp_path)
    model = _model(tmp_path, artifact_dir, stage="demo")
    assert model._resolve_artifact(SYMBOL, HORIZON) is None
    assert not model._last_admission.allowed
    assert any("not promoted" in r for r in model._last_admission.reasons)


@pytest.mark.parametrize(
    "mutate,expect_reason",
    [
        ({"manifest": False}, "manifest missing"),
        (
            {"metadata_mid": _mid(horizon=HORIZON, cfg="old_cfg")},
            "artifact metadata model_id mismatch",
        ),
        (
            {"manifest_mid": _mid(horizon=HORIZON, cfg="old_cfg")},
            "manifest model_id mismatch",
        ),
        ({"metadata_fp": "d" * 64}, "artifact metadata fingerprint mismatch"),
        ({"manifest_fp": "e" * 64}, "artifact fingerprint not present in manifest"),
    ],
)
def test_identity_chain_failures_blocked(tmp_path, monkeypatch, mutate, expect_reason):
    artifact_dir = _setup_artifact_dir(tmp_path, **mutate)
    registry = _registry(tmp_path, "research")
    model = _model(tmp_path, artifact_dir, stage="research", registry=registry)

    calls: list[Path] = []
    monkeypatch.setattr(
        mdl,
        "load_artifact",
        lambda path: calls.append(Path(path)) or None,
    )
    assert model._resolve_artifact(SYMBOL, HORIZON) is None
    assert model._last_admission.allowed is False
    assert any(expect_reason in r for r in model._last_admission.reasons)
    assert calls == []  # no load side effect on BLOCKED


def test_config_fingerprint_drift_blocks(tmp_path, monkeypatch) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    registry = _registry(tmp_path, "research")
    _model(tmp_path, artifact_dir, stage="research", registry=registry)
    calls: list[Path] = []
    monkeypatch.setattr(
        mdl, "load_artifact", lambda path: calls.append(Path(path)) or None
    )
    # runtime now uses a different config -> expected model_id differs
    drifted = mdl.MLDirectionForecastModel(
        artifact_dir=artifact_dir,
        default_horizon=DEFAULT_HORIZON,
        admission_gate=_gate(tmp_path, "research"),
        config_fingerprint_value="new_cfg",
        target_stage="research",
    )
    assert drifted._resolve_artifact(SYMBOL, HORIZON) is None
    assert any("model_id mismatch" in r for r in drifted._last_admission.reasons)
    assert calls == []


def test_promotion_stage_insufficient_blocks(tmp_path, monkeypatch) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    registry = _registry(tmp_path, "research")  # promoted only to research
    model = _model(tmp_path, artifact_dir, stage="demo", registry=registry)
    calls: list[Path] = []
    monkeypatch.setattr(
        mdl, "load_artifact", lambda path: calls.append(Path(path)) or None
    )
    assert model._resolve_artifact(SYMBOL, HORIZON) is None
    assert any(
        "promotion stage insufficient" in r for r in model._last_admission.reasons
    )
    assert calls == []


def test_bootstrap_policy_by_stage(tmp_path, monkeypatch) -> None:
    bootstrap_src = "synthetic_ohlcv"
    # research: allowed
    artifact_dir = _setup_artifact_dir(
        tmp_path / "r", bootstrap=True, bootstrap_source=bootstrap_src
    )
    registry = _registry(tmp_path, "research", artifact_dir=artifact_dir)
    model = _model(tmp_path / "r", artifact_dir, stage="research", registry=registry)
    assert model._resolve_artifact(SYMBOL, HORIZON) is not None
    assert model._last_admission.allowed is True

    # backtest with provenance: allowed
    artifact_dir = _setup_artifact_dir(
        tmp_path / "b", bootstrap=True, bootstrap_source=bootstrap_src
    )
    registry_b = _registry(tmp_path, "backtest", artifact_dir=artifact_dir)
    model_b = _model(
        tmp_path / "b", artifact_dir, stage="backtest", registry=registry_b
    )
    assert model_b._resolve_artifact(SYMBOL, HORIZON) is not None
    assert model_b._last_admission.allowed is True

    # backtest without provenance: blocked
    artifact_dir = _setup_artifact_dir(tmp_path / "b2", bootstrap=True)
    registry_b2 = _registry(tmp_path, "backtest", artifact_dir=artifact_dir)
    model_b2 = _model(
        tmp_path / "b2", artifact_dir, stage="backtest", registry=registry_b2
    )
    assert model_b2._resolve_artifact(SYMBOL, HORIZON) is None
    assert any(
        "bootstrap provenance missing" in r for r in model_b2._last_admission.reasons
    )

    # paper/dry_run/demo/small_live: blocked
    for idx, stage in enumerate(("paper", "dry_run", "demo", "small_live")):
        artifact_dir = _setup_artifact_dir(
            tmp_path / f"s{idx}", bootstrap=True, bootstrap_source=bootstrap_src
        )
        registry_s = _registry(tmp_path, stage, artifact_dir=artifact_dir)
        model_s = _model(
            tmp_path / f"s{idx}", artifact_dir, stage=stage, registry=registry_s
        )
        assert model_s._resolve_artifact(SYMBOL, HORIZON) is None, stage
        assert any(
            "bootstrap artifact not allowed" in r
            for r in model_s._last_admission.reasons
        )


def test_default_horizon_fallback_cannot_bypass_admission(tmp_path, monkeypatch) -> None:
    # only h12 artifact exists; requested h6 -> fallback path -> identity mismatch
    artifact_dir = _setup_artifact_dir(
        tmp_path, horizon=DEFAULT_HORIZON, mid=_mid(horizon=DEFAULT_HORIZON)
    )
    registry = _registry(tmp_path, "research", mid=_mid(horizon=DEFAULT_HORIZON))
    model = mdl.MLDirectionForecastModel(
        artifact_dir=artifact_dir,
        default_horizon=DEFAULT_HORIZON,
        admission_gate=ModelAdmissionGate(registry=registry),
        config_fingerprint_value=CFG,
        target_stage="research",
    )
    calls: list[Path] = []
    monkeypatch.setattr(
        mdl, "load_artifact", lambda path: calls.append(Path(path)) or None
    )
    assert model._resolve_artifact(SYMBOL, HORIZON) is None
    assert any("horizon identity mismatch" in r for r in model._last_admission.reasons)
    assert calls == []


def test_no_artifact_dir_registration_hint(tmp_path) -> None:
    artifact_dir = tmp_path / "empty_artifacts"
    artifact_dir.mkdir()
    engine, hints = _register(
        artifact_dir=artifact_dir,
        config_dir="config/research",
        data_dir=tmp_path / "data",
    )
    assert "ml-direction" not in engine._models  # noqa: SLF001
    assert any("no .joblib artifacts" in h for h in hints)


def test_resolve_target_stage_fail_closed_mapping() -> None:
    assert resolve_target_stage(config_dir="config/soak_demo") == "demo"
    assert resolve_target_stage(config_dir="config/small_live") == "small_live"
    assert resolve_target_stage(config_dir="config") is None


def _write_stale_manifest(artifact_dir: Path, *, horizon: int = HORIZON) -> None:
    """A superseded run's manifest for the same model, sorted ahead of the current one."""
    core = {
        "model_id": _mid(horizon=horizon),
        "symbol": SYMBOL,
        "horizon": horizon,
        "config_fingerprint": CFG,
        "feature_schema_version": 3,
        "data": {"count": 90},
        "artifact_fingerprints": {"model": "0" * 64},
    }
    fingerprint = hashlib.sha256(
        json.dumps(core, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    payload = dict(core, generated_at="2026-08-01T00:00:00+00:00", manifest_fingerprint=fingerprint)
    # load_run_manifests reads files in reverse name order; "ffff..." comes first.
    (artifact_dir / "run_manifest-ffffffffffff.json").write_text(json.dumps(payload), encoding="utf-8")


def test_retrained_artifact_binds_to_its_own_manifest(tmp_path) -> None:
    artifact_dir = _setup_artifact_dir(tmp_path)
    _write_stale_manifest(artifact_dir)
    registry = _registry(tmp_path, "research")
    model = _model(tmp_path, artifact_dir, stage="research", registry=registry)

    assert model._resolve_artifact(SYMBOL, HORIZON) is not None
    assert model._last_admission.allowed is True


def test_admission_status_report_binds_to_the_artifact_manifest(tmp_path) -> None:
    from sigforge.layer2_forecast.training.manifest import (
        artifact_fingerprint,
        load_run_manifests,
        select_manifest_for_artifact,
    )

    artifact_dir = _setup_artifact_dir(tmp_path)
    _write_stale_manifest(artifact_dir)
    manifests = load_run_manifests(artifact_dir)
    assert len(manifests) == 2
    actual = artifact_fingerprint(artifact_dir / f"btc_usdt_h{HORIZON}.joblib")
    chosen = select_manifest_for_artifact(
        manifests, symbol=SYMBOL, horizon=HORIZON, artifact_fingerprint=actual
    )
    assert chosen is not None and actual in chosen.artifact_fingerprints.values()
    # No manifest lists the artifact: fall back to the first match so the gate reports the mismatch.
    fallback = select_manifest_for_artifact(
        manifests, symbol=SYMBOL, horizon=HORIZON, artifact_fingerprint="f" * 64
    )
    assert fallback is manifests[0]
