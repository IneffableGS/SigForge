from __future__ import annotations

import logging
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
from sigforge.layer2_forecast.optional_deps import (
    chronos_deps_available,
    kronos_deps_available,
    timesfm_deps_available,
)

logger = logging.getLogger(__name__)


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
    config_dir: str | Path | None = None,
    config_fingerprint_value: str = "",
) -> list[str]:
    """Register configured L2 models. Returns hints for models skipped or degraded."""
    _prepare_kronos_path(env)
    hints: list[str] = []
    for model_id in settings.models:
        if model_id == "chronos":
            hints.append(
                "chronos: removed (was TimesFM/heuristic alias, not Amazon Chronos). "
                "Use chronos-2 or macro-timesfm"
            )
            logger.warning(
                "Configured model_id 'chronos' is deprecated and will not be registered. "
                "Use 'chronos-2' (Amazon Chronos-2) or 'macro-timesfm' (TimesFM 2.5)."
            )
            continue
        if model_id == "heuristic":
            engine.register(HeuristicForecastModel())
        elif model_id == "structural":
            engine.register(StructuralForecastModel())
        elif model_id in {"macro-timesfm", "timesfm", "macro"}:
            if not settings.timesfm.enabled:
                hints.append(f"{model_id}: disabled in forecast.timesfm.enabled")
                continue
            engine.register(MacroTimesFmModel())
            if not timesfm_deps_available():
                hints.append(
                    f"{model_id}: registered (macro-heuristic fallback); "
                    "pip install -e \".[timesfm]\" for real TimesFM inference"
                )
        elif model_id in {"kronos-small", "kronos"}:
            if not settings.kronos.enabled:
                hints.append(f"{model_id}: disabled in forecast.kronos.enabled")
                continue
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
            if not kronos_deps_available():
                hints.append(
                    f"{model_id}: registered (heuristic fallback); "
                    "pip install -e \".[forecast]\" for PyTorch + Kronos weights"
                )
        elif model_id in {"chronos-2", "amazon-chronos", "chronos2"}:
            if not settings.chronos2.enabled:
                hints.append(f"{model_id}: disabled in forecast.chronos2.enabled")
                continue
            from sigforge.layer2_forecast.models.chronos2 import Chronos2ForecastModel

            engine.register(
                Chronos2ForecastModel(
                    repo_id=settings.chronos2.repo_id,
                    device=settings.chronos2.device,
                    max_context=settings.chronos2.max_context,
                )
            )
            if not chronos_deps_available():
                hints.append(
                    f"{model_id}: registered (heuristic fallback); "
                    "pip install -e \".[chronos]\" for Amazon Chronos-2"
                )
        elif model_id in {"event-market", "polymarket"}:
            if settings.event_market_enabled:
                engine.register(EventMarketModel())
        elif model_id in {"ml-direction", "ml_direction", "prediction"}:
            if settings.prediction.enabled:
                _register_ml_direction(
                    engine,
                    settings,
                    hints,
                    data_dir=data_dir,
                    config_dir=config_dir,
                    config_fingerprint_value=config_fingerprint_value,
                )
        elif model_id == "timegpt":
            if settings.timegpt.enabled:
                from sigforge.layer2_forecast.models.timegpt import TimeGPTForecastModel

                engine.register(TimeGPTForecastModel())
        else:
            continue

    for hint in hints:
        logger.info("L2 model note: %s", hint)
    return hints


def _register_ml_direction(
    engine: ForecastEngine,
    settings: ForecastSettings,
    hints: list[str],
    *,
    data_dir: str | Path | None = None,
    config_dir: str | Path | None = None,
    config_fingerprint_value: str = "",
) -> None:
    from sigforge.layer2_forecast.models.ml_direction import MLDirectionForecastModel
    from sigforge.layer2_forecast.admission import ModelAdmissionGate, runtime_target_stage
    from sigforge.layer2_forecast.lifecycle import (
        REQUIRE_LIFECYCLE_STAGES,
        ModelLifecycleRegistry,
    )
    from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

    target_stage = runtime_target_stage(settings, config_dir=config_dir)
    if target_stage is None:
        hints.append(
            "ml-direction: not registered - runtime admission target stage "
            "unresolvable (fail-closed)"
        )
        return
    if not config_fingerprint_value:
        hints.append(
            "ml-direction: not registered - config fingerprint unavailable "
            "(fail-closed, identity chain incomplete)"
        )
        return
    data_dir_path = Path(data_dir) if data_dir else Path("data")
    artifact_dir = Path(settings.prediction.artifact_dir)
    if artifact_dir.exists() and any(artifact_dir.glob("*_h*.joblib")):
        registry_path = data_dir_path / "promotion" / "promotion_registry.db"
        if not registry_path.exists():
            hints.append(
                "ml-direction: not registered - promotion registry missing "
                "(fail-closed, read-only)"
            )
            return
        lifecycle_path = (
            data_dir_path / "model_governance" / "model_lifecycle.db"
        )
        if (
            target_stage in REQUIRE_LIFECYCLE_STAGES
            and not lifecycle_path.exists()
        ):
            hints.append(
                "ml-direction: not registered - lifecycle registry missing "
                f"(fail-closed for {target_stage}; run model-lifecycle init)"
            )
            return
        lifecycle_registry = (
            ModelLifecycleRegistry(lifecycle_path)
            if lifecycle_path.exists()
            else None
        )
        gate = ModelAdmissionGate(
            registry=PromotionRegistry(registry_path),
            lifecycle_registry=lifecycle_registry,
        )
        receipt_dir = (
            data_dir_path / "model_governance" / "admission_receipts.db"
            if data_dir_path.resolve() != Path("data").resolve()
            else None
        )
        engine.register(
            MLDirectionForecastModel(
                artifact_dir=artifact_dir,
                default_horizon=settings.default_horizon,
                admission_gate=gate,
                config_fingerprint_value=config_fingerprint_value,
                target_stage=target_stage,
                admission_receipt_dir=receipt_dir,
            )
        )
    else:
        hints.append(
            "ml-direction: no .joblib artifacts; run `sf forecast-train SYMBOL --all-horizons`"
        )

    engine.configure_ensemble(
        drop_fallback_duplicates=settings.ensemble.drop_fallback_duplicates,
        min_models=settings.ensemble.min_models,
        research_only_models=settings.ensemble.research_only_models,
    )
