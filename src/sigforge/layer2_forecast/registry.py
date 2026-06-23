from __future__ import annotations

import os
import sys

from sigforge.core.config.settings import ForecastSettings, ProviderEnvSettings
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.event_market import EventMarketModel
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.models.kronos import KronosForecastModel
from sigforge.layer2_forecast.models.macro import MacroTimesFmModel
from sigforge.layer2_forecast.models.structural import StructuralForecastModel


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
) -> None:
    _prepare_kronos_path(env)
    for model_id in settings.models:
        if model_id == "heuristic":
            engine.register(HeuristicForecastModel())
        elif model_id == "structural":
            engine.register(StructuralForecastModel())
        elif model_id in {"macro-timesfm", "timesfm", "macro"}:
            engine.register(MacroTimesFmModel())
        elif model_id in {"kronos-small", "kronos"}:
            if settings.kronos.enabled:
                engine.register(
                    KronosForecastModel(
                        model_name=settings.kronos.model_name,
                        tokenizer_name=settings.kronos.tokenizer_name,
                        device=settings.kronos.device,
                        max_context=settings.kronos.max_context,
                    )
                )
        elif model_id in {"event-market", "polymarket"}:
            if settings.event_market_enabled:
                engine.register(EventMarketModel())
        else:
            continue

    engine.configure_ensemble(
        drop_fallback_duplicates=settings.ensemble.drop_fallback_duplicates,
        min_models=settings.ensemble.min_models,
    )
