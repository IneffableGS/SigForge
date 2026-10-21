"""Runtime admission stage: explicit config stage wins, unknown stage fails closed."""

from __future__ import annotations

from types import SimpleNamespace

from sigforge.core.config.settings import PredictionSettings
from sigforge.layer2_forecast.admission import runtime_target_stage


def _settings(stage):
    prediction = PredictionSettings(admission_stage=stage)
    return SimpleNamespace(forecast=SimpleNamespace(prediction=prediction))


def test_explicit_stage_wins_over_unmapped_profile():
    assert runtime_target_stage(_settings("research"), config_dir="config") == "research"


def test_explicit_stage_wins_over_mapped_profile():
    assert runtime_target_stage(_settings("research"), config_dir="config/soak_demo") == "research"


def test_unknown_explicit_stage_fails_closed():
    assert runtime_target_stage(_settings("production"), config_dir="config/soak_demo") is None


def test_without_explicit_stage_profile_mapping_is_unchanged():
    assert runtime_target_stage(_settings(None), config_dir="config") is None
    assert runtime_target_stage(_settings(None), config_dir="config/soak_demo") == "demo"
    assert runtime_target_stage(_settings(None), config_dir=None) is None


def test_accepts_forecast_section_directly():
    forecast = SimpleNamespace(prediction=PredictionSettings(admission_stage="research"))
    assert runtime_target_stage(forecast, config_dir="config") == "research"


def test_frozen_live_profiles_do_not_declare_a_stage():
    from sigforge.core.config.settings import load_sigforge_settings

    for profile in ("config/soak_demo", "config/small_live"):
        settings = load_sigforge_settings(profile)
        assert settings.forecast.prediction.admission_stage is None, profile
