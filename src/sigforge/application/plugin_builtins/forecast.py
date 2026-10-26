from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from sigforge.core.config.settings import ForecastSettings, ProviderEnvSettings
from sigforge.plugins.sdk.manifest import PluginManifest

if TYPE_CHECKING:
    from sigforge.plugins.host import PluginHost


def _manifest(plugin_id: str) -> PluginManifest:
    return PluginManifest(
        plugin_id=plugin_id,
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["compute.run"],
        contract_version="1",
        engine_version_range="*",
    )


def register_builtin_forecast_manifests(
    host: PluginHost,
    settings: ForecastSettings,
    *,
    env: ProviderEnvSettings | None = None,
    data_dir: str | Path | None = None,
    config_dir: str | Path | None = None,
    config_fingerprint_value: str = "",
) -> None:
    """Register forecast model manifests+factories the Host may activate."""
    from sigforge.layer2_forecast.registry_legacy import _prepare_kronos_path

    _prepare_kronos_path(env)
    env = env or ProviderEnvSettings()

    factories: dict[str, Callable[[], Any]] = {}

    for model_id in settings.models:
        if model_id == "chronos":
            continue
        if model_id == "heuristic":
            factories.setdefault(
                "heuristic",
                _heuristic_factory(),
            )
        elif model_id == "structural":
            factories.setdefault("structural", _structural_factory())
        elif model_id in {"macro-timesfm", "timesfm", "macro"}:
            if settings.timesfm.enabled:
                factories.setdefault(model_id, _macro_factory())
        elif model_id in {"kronos-small", "kronos"}:
            if settings.kronos.enabled:
                factories.setdefault(
                    model_id,
                    _kronos_factory(settings, env=env, data_dir=data_dir),
                )
        elif model_id in {"chronos-2", "amazon-chronos", "chronos2"}:
            if settings.chronos2.enabled:
                factories.setdefault(model_id, _chronos2_factory(settings))
        elif model_id in {"event-market", "polymarket"}:
            if settings.event_market_enabled:
                factories.setdefault(model_id, _event_market_factory())
        elif model_id in {"ml-direction", "ml_direction", "prediction"}:
            if settings.prediction.enabled:
                factory = _ml_direction_factory(
                    settings,
                    config_dir=config_dir,
                    data_dir=data_dir,
                    config_fingerprint_value=config_fingerprint_value,
                )
                if factory is not None:
                    factories.setdefault(model_id, factory)
        elif model_id == "timegpt":
            if settings.timegpt.enabled:
                factories.setdefault("timegpt", _timegpt_factory())

    for plugin_id, factory in factories.items():
        host.register(_manifest(plugin_id), factory=factory)


def _heuristic_factory() -> Callable[[], Any]:
    def factory() -> Any:
        from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel

        return HeuristicForecastModel()

    return factory


def _structural_factory() -> Callable[[], Any]:
    def factory() -> Any:
        from sigforge.layer2_forecast.models.structural import StructuralForecastModel

        return StructuralForecastModel()

    return factory


def _macro_factory() -> Callable[[], Any]:
    def factory() -> Any:
        from sigforge.layer2_forecast.models.macro import MacroTimesFmModel

        return MacroTimesFmModel()

    return factory


def _kronos_factory(
    settings: ForecastSettings,
    *,
    env: ProviderEnvSettings,
    data_dir: str | Path | None,
) -> Callable[[], Any]:
    def factory() -> Any:
        from sigforge.layer2_forecast.models.kronos import KronosForecastModel

        return KronosForecastModel(
            model_name=settings.kronos.model_name,
            tokenizer_name=settings.kronos.tokenizer_name,
            device=settings.kronos.device,
            max_context=settings.kronos.max_context,
            repo_path=settings.kronos.repo_path or env.kronos_repo_path,
            data_dir=str(data_dir) if data_dir else None,
            auto_clone=settings.kronos.auto_clone,
        )

    return factory


def _chronos2_factory(settings: ForecastSettings) -> Callable[[], Any]:
    def factory() -> Any:
        from sigforge.layer2_forecast.models.chronos2 import Chronos2ForecastModel

        return Chronos2ForecastModel(
            repo_id=settings.chronos2.repo_id,
            device=settings.chronos2.device,
            max_context=settings.chronos2.max_context,
        )

    return factory


def _event_market_factory() -> Callable[[], Any]:
    def factory() -> Any:
        from sigforge.layer2_forecast.models.event_market import EventMarketModel

        return EventMarketModel()

    return factory


def _ml_direction_factory(
    settings: ForecastSettings,
    *,
    config_dir: str | Path | None = None,
    data_dir: str | Path | None = None,
    config_fingerprint_value: str = "",
) -> Callable[[], Any] | None:
    from pathlib import Path as PathCls

    artifact_dir = PathCls(settings.prediction.artifact_dir)
    if not (artifact_dir.exists() and any(artifact_dir.glob("*_h*.joblib"))):
        return None
    from sigforge.layer2_forecast.admission import ModelAdmissionGate, runtime_target_stage
    from sigforge.layer2_forecast.lifecycle import (
        REQUIRE_LIFECYCLE_STAGES,
        ModelLifecycleRegistry,
    )
    from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

    target_stage = runtime_target_stage(settings, config_dir=config_dir)
    if target_stage is None or not config_fingerprint_value:
        return None
    data_dir_path = PathCls(data_dir) if data_dir else PathCls("data")
    registry_path = data_dir_path / "promotion" / "promotion_registry.db"
    if not registry_path.exists():
        return None
    lifecycle_path = data_dir_path / "model_governance" / "model_lifecycle.db"
    if (
        target_stage in REQUIRE_LIFECYCLE_STAGES
        and not lifecycle_path.exists()
    ):
        return None
    lifecycle_registry = (
        ModelLifecycleRegistry(lifecycle_path) if lifecycle_path.exists() else None
    )
    gate = ModelAdmissionGate(
        registry=PromotionRegistry(registry_path),
        lifecycle_registry=lifecycle_registry,
    )
    receipt_dir = (
        data_dir_path / "model_governance" / "admission_receipts.db"
        if data_dir_path.resolve() != PathCls("data").resolve()
        else None
    )

    def factory() -> Any:
        from sigforge.layer2_forecast.models.ml_direction import MLDirectionForecastModel

        return MLDirectionForecastModel(
            artifact_dir=artifact_dir,
            default_horizon=settings.default_horizon,
            admission_gate=gate,
            config_fingerprint_value=config_fingerprint_value,
            target_stage=target_stage,
            admission_receipt_dir=receipt_dir,
        )

    return factory


def _timegpt_factory() -> Callable[[], Any]:
    def factory() -> Any:
        from sigforge.layer2_forecast.models.timegpt import TimeGPTForecastModel

        return TimeGPTForecastModel()

    return factory
