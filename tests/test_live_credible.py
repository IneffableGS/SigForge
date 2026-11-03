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


def test_live_preflight_btc_has_ml_artifact_when_required(tmp_path):
    from sigforge.application.factory import build_app
    from sigforge.application.live_credible import run_live_preflight

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False)
    sf.settings.layer_health.enabled = True
    sf.settings.layer_health.require_ml_direction_ok = True
    report = run_live_preflight(sf, "BTC/USDT", profile="live_credible")
    names = {c.name for c in report.checks}
    assert "ml-direction artifact" in names


def _paper_app(
    tmp_path,
    *,
    require_ml: bool = True,
    min_score: int = 70,
    layer_health_enabled: bool = True,
    models=("heuristic", "structural", "ml-direction"),
):
    from sigforge.application.factory import build_app

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    sf.settings.layer_health.enabled = layer_health_enabled
    sf.settings.layer_health.min_data_quality_score = min_score
    sf.settings.layer_health.require_ml_direction_ok = require_ml
    sf.settings.forecast.models = list(models)
    return sf


def test_live_preflight_require_ml_true_unregistered_fails(tmp_path):
    """require_ml=true + ml-direction unregistered -> preflight FAIL on ml-direction."""
    from sigforge.application.live_credible import run_live_preflight

    sf = _paper_app(tmp_path, require_ml=True)
    report = run_live_preflight(sf, "BTC/USDT", profile="live_credible")
    by_name = {c.name: c for c in report.checks}
    assert by_name["L2 ml-direction"].ok is False
    assert report.ok is False


def test_live_preflight_require_ml_false_skips_ml_gates(tmp_path):
    """require_ml=false + ml-direction unregistered -> no ml-direction FAIL."""
    from sigforge.application.live_credible import run_live_preflight

    sf = _paper_app(tmp_path, require_ml=False)
    report = run_live_preflight(sf, "BTC/USDT", profile="live_credible")
    by_name = {c.name: c for c in report.checks}
    assert "L2 ml-direction" not in by_name
    assert "ml-direction artifact" not in by_name
    assert by_name["layer_health profile"].ok is True
    # No ml-direction gate may cause a FAIL (other gates like llm_api_key are
    # environment-dependent and out of scope for this contract).
    assert all("ml-direction" not in c.name for c in report.checks)


def test_live_preflight_require_ml_false_still_enforces_other_gates(tmp_path):
    """Other layer_health gates still run when require_ml=false."""
    from sigforge.application.live_credible import run_live_preflight

    # layer_health.enabled=false still fails the layer_health check.
    sf = _paper_app(tmp_path, require_ml=False, layer_health_enabled=False)
    report = run_live_preflight(sf, "BTC/USDT", profile="live_credible")
    by_name = {c.name: c for c in report.checks}
    assert by_name["layer_health"].ok is False
    assert report.ok is False

    # min_data_quality_score below threshold still fails the profile check.
    sf2 = _paper_app(tmp_path, require_ml=False, min_score=30)
    report2 = run_live_preflight(sf2, "BTC/USDT", profile="live_credible")
    by_name2 = {c.name: c for c in report2.checks}
    assert by_name2["layer_health profile"].ok is False
    assert report2.ok is False


def test_live_preflight_accepts_cloud_min_score_70(tmp_path):
    """P0/cloud runbook uses min_data_quality_score 60–70; preflight must not hard-require 80."""
    from sigforge.application.factory import build_app
    from sigforge.application.live_credible import run_live_preflight

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    sf.settings.layer_health.enabled = True
    sf.settings.layer_health.min_data_quality_score = 70
    sf.settings.layer_health.require_ml_direction_ok = True
    # Avoid optional forecast layer model checks when artifacts are absent in tmp data_dir
    sf.settings.forecast.models = ["heuristic", "structural", "ml-direction"]

    report = run_live_preflight(sf, "BTC/USDT", profile="live_credible")
    by_name = {c.name: c for c in report.checks}
    assert by_name["layer_health profile"].ok is True
    assert "min_score=70" in by_name["layer_health profile"].message
