from __future__ import annotations

import os
import sys
from pathlib import Path

from sigforge.core.config.settings import ForecastSettings, ProviderEnvSettings
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.event_market import EventMarketModel
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.models.kronos import KronosForecastModel
from sigforge.layer2_forecast.models.macro import MacroTimesFmModel
from sigforge.layer2_forecast.models.structural import StructuralForecastModel
from sigforge.layer2_forecast.optional_deps import kronos_deps_available, timesfm_deps_available


def _prepare_kronos_path(env: ProviderEnvSettings | None = None) -> None:
    env = env or ProviderEnvSettings()
    repo = os.environ.get("KRONOS_REPO_PATH") or env.kronos_repo_path
    if repo and repo not in sys.path:
        sys.path.insert(0, repo)


def register_forecast_models(
    engine: ForecastEngine,
    settings: ForecastSettings,
    *,
    env: ProviderEnvSettings | None = None,
    data_dir: str | Path | None = None,
) -> None:
    _prepare_kronos_path(env)
    for model_id in settings.models:
        if model_id == "heuristic":
            engine.register(HeuristicForecastModel())
        elif model_id == "structural":
            engine.register(StructuralForecastModel())
        elif model_id in {"macro-timesfm", "timesfm", "macro"}:
            if settings.timesfm.enabled and timesfm_deps_available():
                engine.register(MacroTimesFmModel())
        elif model_id in {"kronos-small", "kronos"}:
            if settings.kronos.enabled and kronos_deps_available():
                engine.register(
                    KronosForecastModel(
                        model_name=settings.kronos.model_name,
                        tokenizer_name=settings.kronos.tokenizer_name,
                        device=settings.kronos.device,
                        max_context=settings.kronos.max_context,
                        repo_path=settings.kronos.repo_path or (env.kronos_repo_path if env else ""),
                        data_dir=str(data_dir) if data_dir else None,
                        auto_clone=settings.kronos.auto_clone,
                    )
                )
        elif model_id in {"event-market", "polymarket"}:
            if settings.event_market_enabled:
                engine.register(EventMarketModel())
        elif model_id in {"ml-direction", "ml_direction", "prediction"}:
            if settings.prediction.enabled:
                _register_ml_direction(engine, settings)
        elif model_id == "timegpt":
            if settings.timegpt.enabled:
                from sigforge.layer2_forecast.models.timegpt import TimeGPTForecastModel

                engine.register(TimeGPTForecastModel())
        else:
            continue


def _register_ml_direction(engine: ForecastEngine, settings: ForecastSettings) -> None:
    from sigforge.layer2_forecast.models.ml_direction import MLDirectionForecastModel

    artifact_dir = Path(settings.prediction.artifact_dir)
    if artifact_dir.exists() and any(artifact_dir.glob("*_h*.joblib")):
        engine.register(
            MLDirectionForecastModel(
                artifact_dir=artifact_dir,
                default_horizon=settings.default_horizon,
            )
        )

    engine.configure_ensemble(
        drop_fallback_duplicates=settings.ensemble.drop_fallback_duplicates,
        min_models=settings.ensemble.min_models,
    )
