from __future__ import annotations

from sigforge.core.config.settings import LayerHealthSettings, SigForgeSettings
from sigforge.layer2_factor.profiles import resolve_profile


def resolve_layer_health(settings: SigForgeSettings, profile_name: str | None) -> LayerHealthSettings:
    """Merge layer_health.profile_overrides for scan/factor profiles."""
    base = settings.layer_health
    if not profile_name:
        return base
    override = base.profile_overrides.get(profile_name)
    if override is None and profile_name in settings.analysis.profiles:
        prof = settings.analysis.profiles[profile_name]
        if prof.deep_analysis in ("top_k", "none", "factor_only"):
            override = base.profile_overrides.get("universe_momentum")
    if override is None:
        return base
    patch = {k: v for k, v in override.model_dump().items() if v is not None}
    return base.model_copy(update=patch)


def scenario_enabled_for_profile(settings: SigForgeSettings, profile_name: str | None) -> bool:
    if not profile_name:
        return settings.scenario.enabled
    prof = resolve_profile(settings, profile_name)
    return prof.scenario_enabled and settings.scenario.enabled
