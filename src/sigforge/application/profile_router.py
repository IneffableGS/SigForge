from __future__ import annotations

from dataclasses import dataclass

from sigforge.core.config.settings import LayerHealthSettings, SigForgeSettings
from sigforge.layer2_factor.profiles import resolve_profile


@dataclass(frozen=True)
class AnalysisRuntimeFlags:
    multi_horizon: bool
    news_llm_enrich: bool
    event_market_enrich: bool
    derivative_history_enrich: bool
    debate_llm: bool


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


def resolve_runtime_flags(settings: SigForgeSettings, profile_name: str | None) -> AnalysisRuntimeFlags:
    """Merge per-profile runtime toggles with global forecast settings."""
    prof = resolve_profile(settings, profile_name) if profile_name else None
    rt = prof.runtime if prof else None
    fc = settings.forecast

    def _flag(profile_val: bool | None, global_val: bool) -> bool:
        return global_val if profile_val is None else profile_val

    return AnalysisRuntimeFlags(
        multi_horizon=_flag(
            rt.multi_horizon if rt else None,
            fc.multi_horizon.enabled,
        ),
        news_llm_enrich=_flag(
            rt.news_llm_enrich if rt else None,
            fc.news.llm_enabled,
        ),
        event_market_enrich=_flag(
            rt.event_market_enrich if rt else None,
            fc.event_market_enabled,
        ),
        derivative_history_enrich=_flag(
            rt.derivative_history_enrich if rt else None,
            fc.prediction.enabled
            and fc.prediction.feature_set == "extended"
            and fc.prediction.fetch_funding_history,
        ),
        debate_llm=_flag(
            rt.debate_llm if rt else None,
            settings.evolution.debate_llm_enabled,
        ),
    )


def scenario_enabled_for_profile(settings: SigForgeSettings, profile_name: str | None) -> bool:
    if not profile_name:
        return settings.scenario.enabled
    prof = resolve_profile(settings, profile_name)
    return prof.scenario_enabled and settings.scenario.enabled


def resolve_watch_profile(settings: SigForgeSettings) -> str:
    return settings.alerts.watch_profile or settings.analysis.default_profile
