from __future__ import annotations

from pathlib import Path
from typing import Any

from sigforge.core.config.settings import ForecastSettings, ProviderEnvSettings
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.registry_legacy import (
    register_forecast_models as _legacy_register_forecast_models,
)

__all__ = ["register_forecast_models"]


def register_forecast_models(
    engine: ForecastEngine,
    settings: ForecastSettings,
    *,
    env: ProviderEnvSettings | None = None,
    data_dir: str | Path | None = None,
    config_dir: str | Path | None = None,
    config_fingerprint_value: str = "",
    host: Any = None,
    host_enabled: bool | None = None,
) -> list[str]:
    """Compatibility facade: legacy path or Host.activate_many (sole authority)."""
    enabled = host_enabled
    if enabled is None:
        from sigforge.core.config.plugin_flag import resolve_plugin_host_enabled

        # ForecastSettings has no plugins.host_enabled; default OFF unless explicit.
        enabled = resolve_plugin_host_enabled(False)
    if not enabled:
        return _legacy_register_forecast_models(
            engine,
            settings,
            env=env,
            data_dir=data_dir,
            config_dir=config_dir,
            config_fingerprint_value=config_fingerprint_value,
        )
    if host is None:
        raise RuntimeError("PluginHost required when host_enabled")
    plugin_ids = [mid for mid in settings.models if mid != "chronos"]
    host.activate_many(
        plugin_ids,
        binds_engine="forecast",
        bind_target=engine,
    )
    _maybe_configure_ensemble(engine, settings, plugin_ids)
    return []


def _maybe_configure_ensemble(
    engine: ForecastEngine,
    settings: ForecastSettings,
    plugin_ids: list[str],
) -> None:
    ml_aliases = {"ml-direction", "ml_direction", "prediction"}
    if not settings.prediction.enabled:
        return
    if not any(mid in ml_aliases for mid in plugin_ids):
        return
    engine.configure_ensemble(
        drop_fallback_duplicates=settings.ensemble.drop_fallback_duplicates,
        min_models=settings.ensemble.min_models,
        research_only_models=settings.ensemble.research_only_models,
    )
