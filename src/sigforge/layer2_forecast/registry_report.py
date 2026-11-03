from __future__ import annotations

from pathlib import Path
from typing import Any

from sigforge.core.config.settings import ForecastSettings, ProviderEnvSettings, SigForgeSettings, load_provider_env_settings
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine


def _ml_artifact_paths(artifact_dir: Path) -> list[Path]:
    if not artifact_dir.exists():
        return []
    return sorted(artifact_dir.glob("*_h*.joblib"))


def _registered_key(model_id: str, registered: list[str]) -> bool:
    aliases = {
        "timesfm": "macro-timesfm",
        "macro": "macro-timesfm",
        "kronos": "kronos-small",
        "amazon-chronos": "chronos-2",
        "chronos2": "chronos-2",
    }
    key = aliases.get(model_id, model_id)
    return model_id in registered or key in registered


def forecast_registry_status(
    settings: ForecastSettings,
    engine: ForecastEngine | None = None,
    *,
    env: ProviderEnvSettings | None = None,
) -> dict[str, Any]:
    """Compare configured forecast layer models vs what is actually registered."""
    env = env or load_provider_env_settings()
    configured = list(settings.models)
    registered = sorted(engine._models.keys()) if engine is not None else []

    artifact_dir = Path(settings.prediction.artifact_dir)
    ml_artifacts = _ml_artifact_paths(artifact_dir)
    ml_registered = "ml-direction" in registered

    models: dict[str, dict[str, Any]] = {}
    for model_id in configured:
        is_reg = _registered_key(model_id, registered)
        entry: dict[str, Any] = {"configured": True, "registered": is_reg}
        if model_id == "chronos":
            entry["status"] = "deprecated"
            entry["hint"] = "use chronos-2 or macro-timesfm; 'chronos' is not Amazon Chronos"
        elif model_id in {"ml-direction", "ml_direction", "prediction"}:
            entry["artifact_count"] = len(ml_artifacts)
            if settings.prediction.enabled and not ml_artifacts:
                entry["status"] = "missing_artifact"
                entry["hint"] = f"run `sf forecast-train SYMBOL` to create joblib under {artifact_dir}"
            elif not settings.prediction.enabled:
                entry["status"] = "disabled"
            elif ml_registered:
                entry["status"] = "ok"
            else:
                entry["status"] = "not_registered"
        elif model_id in {"kronos-small", "kronos"}:
            from sigforge.layer2_forecast.optional_deps import kronos_deps_available

            if not settings.kronos.enabled:
                entry["status"] = "disabled"
            elif not is_reg:
                entry["status"] = "not_registered"
            else:
                entry["status"] = "registered"
                entry["torch"] = kronos_deps_available()
                entry["kronos_repo_path"] = bool(
                    env.kronos_repo_path or __import__("os").environ.get("KRONOS_REPO_PATH")
                )
        elif model_id in {"macro-timesfm", "timesfm", "macro"}:
            from sigforge.layer2_forecast.training.timesfm_inference import timesfm_runtime_status

            if not settings.timesfm.enabled:
                entry["status"] = "disabled"
            else:
                entry["status"] = "registered" if is_reg else "not_registered"
            entry["timesfm"] = timesfm_runtime_status()
        elif model_id in {"chronos-2", "amazon-chronos", "chronos2"}:
            from sigforge.layer2_forecast.optional_deps import chronos_deps_available

            if not settings.chronos2.enabled:
                entry["status"] = "disabled"
            elif not is_reg:
                entry["status"] = "not_registered"
            else:
                entry["status"] = "registered"
                entry["chronos"] = chronos_deps_available()
        elif model_id == "timegpt":
            entry["status"] = "registered" if is_reg else ("disabled" if not settings.timegpt.enabled else "not_registered")
        elif model_id in {"event-market", "polymarket"}:
            entry["status"] = "registered" if is_reg else ("disabled" if not settings.event_market_enabled else "not_registered")
        else:
            entry["status"] = "registered" if is_reg else "not_registered"
        models[model_id] = entry

    missing = [mid for mid, info in models.items() if info.get("status") in {"missing_artifact", "not_registered"}]
    return {
        "configured": configured,
        "registered": registered,
        "missing": missing,
        "models": models,
        "ml_direction": {
            "enabled": settings.prediction.enabled,
            "artifact_dir": str(artifact_dir),
            "artifact_count": len(ml_artifacts),
            "registered": ml_registered,
        },
    }


def _probe_snapshot() -> MarketSnapshot:
    ohlcv = [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100.0 + i * 0.1,
            high=101.0 + i * 0.1,
            low=99.0 + i * 0.1,
            close=100.5 + i * 0.1,
            volume=10.0,
        )
        for i in range(40)
    ]
    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        market_type="future",
        ohlcv=ohlcv,
        funding_rate=0.0001,
        open_interest=1_000_000.0,
        fear_greed_index=50,
        macro={"market_cap_change_24h_pct": 1.0, "dxy_index": 104.0},
    )


async def probe_forecast_runtime(engine: ForecastEngine, *, horizon: int = 6) -> dict[str, dict[str, Any]]:
    """Dry-run each registered model and surface fallback vs real engine."""
    snapshot = _probe_snapshot()
    report: dict[str, dict[str, Any]] = {}
    for model_id in sorted(engine._models.keys()):
        model = engine._models[model_id]
        try:
            raw = await model.predict(snapshot, horizon)
        except Exception as exc:  # noqa: BLE001
            report[model_id] = {"status": "error", "error": str(exc)}
            continue
        is_fallback = bool(raw.details.get("fallback"))
        engine_name = raw.details.get("engine") or raw.details.get("reason") or model_id
        report[model_id] = {
            "status": "fallback" if is_fallback else "ok",
            "engine": str(engine_name),
            "load_error": raw.details.get("load_error"),
        }
    return report


def build_forecast_engine_for_doctor(
    settings: SigForgeSettings,
    data_dir: Path,
    *,
    config_dir: str | Path | None = None,
    config_fingerprint_value: str = "",
) -> ForecastEngine:
    """Register forecast layer models without loading memory / market hub (doctor lightweight path)."""
    from sigforge.core.config.settings import load_provider_env_settings
    from sigforge.layer2_forecast.registry import register_forecast_models

    engine = ForecastEngine()
    register_forecast_models(
        engine,
        settings.forecast,
        env=load_provider_env_settings(),
        data_dir=data_dir,
        config_dir=config_dir,
        config_fingerprint_value=config_fingerprint_value,
    )
    return engine


def build_ml_direction_admission_status(
    settings: SigForgeSettings,
    data_dir: Path,
    *,
    config_dir: str | Path | None = None,
    config_fingerprint_value: str = "",
) -> list[dict]:
    """Read-only per-artifact admission status for doctor (Sprint 9 Commit 3).

    Never trains, never promotes, never writes artifacts/registry/canonical
    data, and never performs venue calls. Missing information is reported as
    ``available=false`` / ``None`` - never guessed.
    """
    from sigforge.layer2_forecast.admission import ModelAdmissionGate, runtime_target_stage
    from sigforge.layer2_forecast.lifecycle import (
        REQUIRE_LIFECYCLE_STAGES,
        ModelLifecycleRegistry,
    )
    from sigforge.layer2_forecast.training.artifact import (
        artifact_path_for,
        load_artifact_metadata,
    )
    from sigforge.layer2_forecast.training.manifest import (
        artifact_fingerprint,
        load_run_manifests,
        select_manifest_for_artifact,
    )
    from sigforge.promotion.registry import PromotionRegistry

    prediction = settings.forecast.prediction
    if not prediction.enabled:
        return []
    target_stage = runtime_target_stage(settings, config_dir=config_dir)
    if target_stage is None:
        return [
            {
                "available": False,
                "allowed": False,
                "model_id": None,
                "target_stage": None,
                "current_stage": None,
                "manifest_fingerprint": None,
                "artifact_fingerprint": None,
                "bootstrap": None,
                "reasons": ["target stage unresolvable (fail-closed)"],
            }
        ]

    artifact_dir = Path(prediction.artifact_dir)
    registry_path = data_dir / "promotion" / "promotion_registry.db"
    registry = PromotionRegistry(registry_path) if registry_path.exists() else None
    lifecycle_path = data_dir / "model_governance" / "model_lifecycle.db"
    lifecycle_registry = (
        ModelLifecycleRegistry(lifecycle_path) if lifecycle_path.exists() else None
    )
    manifests = load_run_manifests(artifact_dir) if artifact_dir.is_dir() else []
    horizons = settings.forecast.multi_horizon.horizons or [
        settings.forecast.default_horizon
    ]
    statuses: list[dict] = []
    for symbol in settings.symbols or ["BTC/USDT"]:
        for horizon in horizons:
            horizon = int(horizon)
            path = artifact_path_for(artifact_dir, symbol, horizon=horizon)
            if not path.exists():
                statuses.append(
                    {
                        "available": False,
                        "allowed": False,
                        "model_id": None,
                        "symbol": symbol,
                        "horizon": horizon,
                        "target_stage": target_stage,
                        "current_stage": None,
                        "manifest_fingerprint": None,
                        "artifact_fingerprint": None,
                        "bootstrap": None,
                        "reasons": ["artifact missing"],
                    }
                )
                continue
            metadata = load_artifact_metadata(path)
            actual_fp = artifact_fingerprint(path)
            metadata_horizon = int(metadata.get("horizon", horizon))
            manifest = select_manifest_for_artifact(
                manifests,
                symbol=symbol,
                horizon=metadata_horizon,
                artifact_fingerprint=actual_fp,
            )
            gate = ModelAdmissionGate(
                registry=registry, lifecycle_registry=lifecycle_registry
            )
            verdict = gate.admit(
                symbol=symbol,
                horizon=horizon,
                config_fingerprint_value=config_fingerprint_value,
                artifact_metadata=metadata,
                artifact_fingerprint=actual_fp,
                manifest=manifest,
                target_stage=target_stage,
            )
            current = (
                registry.current_stage(
                    verdict.model_id,
                    manifest_fingerprint=manifest.manifest_fingerprint if manifest is not None else "",
                )
                if registry is not None
                else None
            )
            lifecycle_state = (
                lifecycle_registry.effective_state(verdict.model_id)
                if lifecycle_registry is not None
                else None
            )
            statuses.append(
                {
                    "available": True,
                    "allowed": verdict.allowed,
                    "model_id": verdict.model_id,
                    "symbol": symbol,
                    "horizon": horizon,
                    "target_stage": target_stage,
                    "current_stage": current,
                    "lifecycle_state": lifecycle_state,
                    "manifest_fingerprint": (
                        manifest.manifest_fingerprint if manifest is not None else None
                    ),
                    "artifact_fingerprint": actual_fp,
                    "bootstrap": bool(metadata.get("bootstrap", False)),
                    "reasons": list(verdict.reasons),
                }
            )
    return statuses


async def build_model_health_runtime(engine: ForecastEngine) -> dict[str, Any]:
    """Heavy forecast layer dry-run probes (loads Kronos/TimesFM weights)."""
    runtime = await probe_forecast_runtime(engine)
    fallback_models = [mid for mid, info in runtime.items() if info.get("status") == "fallback"]
    return {
        "runtime": runtime,
        "fallback_models": fallback_models,
        "ok": not fallback_models,
    }
