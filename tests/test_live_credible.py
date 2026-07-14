from __future__ import annotations

import pytest

from sigforge.core.config.settings import ForecastSettings, KronosForecastSettings, TimesFmSettings
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.registry import register_forecast_models


def test_register_forecast_models_from_settings():
    engine = ForecastEngine()
    settings = ForecastSettings(
        models=["heuristic", "structural"],
        kronos=KronosForecastSettings(enabled=False),
    )
    register_forecast_models(engine, settings)
    assert "heuristic" in engine._models  # noqa: SLF001
    assert "structural" in engine._models  # noqa: SLF001
    assert "kronos-small" not in engine._models  # noqa: SLF001


def test_register_kronos_and_timesfm_when_enabled():
    engine = ForecastEngine()
    settings = ForecastSettings(
        models=["heuristic", "kronos-small", "macro-timesfm"],
        kronos=KronosForecastSettings(enabled=True),
        timesfm=TimesFmSettings(enabled=True),
    )
    hints = register_forecast_models(engine, settings)
    assert "kronos-small" in engine._models  # noqa: SLF001
    assert "macro-timesfm" in engine._models  # noqa: SLF001
    assert isinstance(hints, list)


def test_live_credible_profile_runtime_flags(tmp_path):
    from sigforge.application.factory import build_app
    from sigforge.application.profile_router import resolve_runtime_flags

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    flags = resolve_runtime_flags(sf.settings, "live_credible")
    assert flags.multi_horizon is True
    assert flags.news_llm_enrich is True
    assert flags.debate_llm is True


def test_live_preflight_btc_has_ml_artifact(tmp_path):
    from sigforge.application.factory import build_app
    from sigforge.application.live_credible import run_live_preflight

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False)
    report = run_live_preflight(sf, "BTC/USDT", profile="watch_fast")
    names = {c.name for c in report.checks}
    assert "ml-direction artifact" in names


def test_live_preflight_accepts_cloud_min_score_70(tmp_path):
    """P0/cloud runbook uses min_data_quality_score 60–70; preflight must not hard-require 80."""
    from sigforge.application.factory import build_app
    from sigforge.application.live_credible import run_live_preflight

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    sf.settings.layer_health.enabled = True
    sf.settings.layer_health.min_data_quality_score = 70
    sf.settings.layer_health.require_ml_direction_ok = True
    # Avoid optional L2 model checks when artifacts are absent in tmp data_dir
    sf.settings.forecast.models = ["heuristic", "structural", "ml-direction"]

    report = run_live_preflight(sf, "BTC/USDT", profile="live_credible")
    by_name = {c.name: c for c in report.checks}
    assert by_name["layer_health profile"].ok is True
    assert "min_score=70" in by_name["layer_health profile"].message
