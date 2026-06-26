from __future__ import annotations

from sigforge.core.config.settings import AnalysisProfileSettings, SigForgeSettings


def resolve_profile(settings: SigForgeSettings, name: str | None = None) -> AnalysisProfileSettings:
    analysis = settings.analysis
    profile_name = name or analysis.default_profile
    profile = analysis.profiles.get(profile_name)
    if profile is None:
        profile = analysis.profiles.get("universe_momentum")
    if profile is None:
        profile = AnalysisProfileSettings()
    return profile
