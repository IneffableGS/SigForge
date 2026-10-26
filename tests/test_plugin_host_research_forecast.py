from __future__ import annotations

import pytest

from sigforge.core.config.settings import (
    ForecastSettings,
    KronosForecastSettings,
    PluginHostSettings,
    SigForgeSettings,
)
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_research.plugin_registry import (
    ConflictingResearchPluginsError,
    UnknownResearchPluginError,
    register_research_plugins,
)
from sigforge.plugins.host import PluginHost


def test_flag_off_uses_legacy_path(monkeypatch):
    monkeypatch.setenv("SIGFORGE_PLUGIN_HOST", "0")
    engine = ResearchEngine()
    settings = SigForgeSettings(plugins=PluginHostSettings(host_enabled=True))
    ids = register_research_plugins(engine, ["rule_based"], settings=settings)
    assert ids == ["rule_based"]
    assert "rule_based" in engine._plugins


def test_flag_on_requires_host():
    engine = ResearchEngine()
    with pytest.raises(RuntimeError, match="PluginHost"):
        register_research_plugins(engine, ["rule_based"], host_enabled=True, host=None)


def test_flag_on_host_path_rejects_unknown_and_hybrid_conflict():
    from sigforge.application.plugin_builtins.research import register_builtin_research_manifests

    host = PluginHost(engine_version="0.6.0")
    register_builtin_research_manifests(host)
    engine = ResearchEngine()
    with pytest.raises(UnknownResearchPluginError):
        register_research_plugins(
            engine, ["not_a_plugin"], host=host, host_enabled=True
        )
    with pytest.raises(ConflictingResearchPluginsError):
        register_research_plugins(
            engine, ["hybrid", "crypto_sentiment"], host=host, host_enabled=True
        )


def test_forecast_flag_on_requires_host():
    forecast_settings = ForecastSettings(
        models=["heuristic"],
        kronos=KronosForecastSettings(enabled=False),
    )
    engine = ForecastEngine()
    with pytest.raises(RuntimeError, match="PluginHost"):
        register_forecast_models(
            engine, forecast_settings, host_enabled=True, host=None
        )


def test_flag_on_activates_via_host_once():
    from sigforge.application.plugin_builtins.research import register_builtin_research_manifests

    host = PluginHost(engine_version="0.6.0")
    register_builtin_research_manifests(host)
    engine = ResearchEngine()
    calls = {"n": 0}
    original = engine.register

    def counting_register(plugin):
        calls["n"] += 1
        return original(plugin)

    engine.register = counting_register  # type: ignore[method-assign]
    ids = register_research_plugins(
        engine, ["rule_based"], host=host, host_enabled=True
    )
    assert ids == ["rule_based"]
    assert calls["n"] == 1
    states = {row["plugin_id"]: row["state"] for row in host.list()}
    assert states["rule_based"] == "ACTIVE"
    assert "rule_based" in engine._plugins


def test_facade_has_no_independent_plugin_store():
    import sigforge.layer2_forecast.registry as forecast_facade
    import sigforge.layer3_research.plugin_registry as research_facade

    for mod in (research_facade, forecast_facade):
        assert not hasattr(mod, "_plugins")
        assert not hasattr(mod, "_models")
        assert not hasattr(mod, "_PLUGIN_STATE")
        assert not hasattr(mod, "_registry")


def test_forecast_flag_on_activates_heuristic_via_host():
    from sigforge.application.plugin_builtins.forecast import register_builtin_forecast_manifests

    host = PluginHost(engine_version="0.6.0")
    forecast_settings = ForecastSettings(
        models=["heuristic"],
        kronos=KronosForecastSettings(enabled=False),
    )
    register_builtin_forecast_manifests(host, forecast_settings)
    engine = ForecastEngine()
    calls = {"n": 0}
    original = engine.register

    def counting_register(model):
        calls["n"] += 1
        return original(model)

    engine.register = counting_register  # type: ignore[method-assign]
    hints = register_forecast_models(
        engine,
        forecast_settings,
        host=host,
        host_enabled=True,
    )
    assert hints == []
    assert calls["n"] == 1
    states = {row["plugin_id"]: row["state"] for row in host.list()}
    assert states["heuristic"] == "ACTIVE"
    assert "heuristic" in engine._models
