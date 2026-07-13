from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from sigforge.core.config.settings import ForecastSettings, ProviderEnvSettings, SigForgeSettings, load_provider_env_settings
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp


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
    """Compare configured L2 models vs what is actually registered."""
    env = env or load_provider_env_settings()
    configured = list(settings.models)
    registered = sorted(engine._models.keys()) if engine is not None else []

    artifact_dir = Path(settings.prediction.artifact_dir)
    ml_artifacts = _ml_artifact_paths(artifact_dir)
    ml_configured = any(m in {"ml-direction", "ml_direction", "prediction"} for m in configured)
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
                entry["hint"] = f"run `sig-forge forecast-train SYMBOL` to create joblib under {artifact_dir}"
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


def build_forecast_engine_for_doctor(settings: SigForgeSettings, data_dir: Path) -> ForecastEngine:
    """Register L2 models without loading memory / market hub (doctor lightweight path)."""
    from sigforge.core.config.settings import load_provider_env_settings
    from sigforge.layer2_forecast.registry import register_forecast_models

    engine = ForecastEngine()
    register_forecast_models(
        engine,
        settings.forecast,
        env=load_provider_env_settings(),
        data_dir=data_dir,
    )
    return engine


async def build_model_health_runtime(engine: ForecastEngine) -> dict[str, Any]:
    """Heavy L2 dry-run probes (loads Kronos/TimesFM weights)."""
    runtime = await probe_forecast_runtime(engine)
    fallback_models = [mid for mid, info in runtime.items() if info.get("status") == "fallback"]
    return {
        "runtime": runtime,
        "fallback_models": fallback_models,
        "ok": not fallback_models,
    }


async def build_model_health_report(
    app: SigForgeApp,
    *,
    include_runtime: bool = False,
) -> dict[str, Any]:
    """Aggregate registry (+ optional runtime probe) for doctor / API."""
    registry = forecast_registry_status(app.settings.forecast, app.forecast_engine)
    result: dict[str, Any] = {
        "registry": registry,
        "ok": not registry["missing"],
    }
    if include_runtime:
        runtime_block = await build_model_health_runtime(app.forecast_engine)
        result["runtime"] = runtime_block["runtime"]
        result["fallback_models"] = runtime_block["fallback_models"]
        result["ok"] = result["ok"] and runtime_block["ok"]
    return result
