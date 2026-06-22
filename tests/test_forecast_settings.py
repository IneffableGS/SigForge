import pytest

from sigforge.core.config.settings import ForecastSettings, KronosForecastSettings, load_sigforge_settings
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.registry import register_forecast_models


def test_load_forecast_settings_from_yaml(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sigforge.yaml").write_text(
        "forecast:\n  default_horizon: 8\n  models: [heuristic, structural]\n",
        encoding="utf-8",
    )
    settings = load_sigforge_settings(cfg)
    assert settings.forecast.default_horizon == 8
    assert settings.forecast.models == ["heuristic", "structural"]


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
