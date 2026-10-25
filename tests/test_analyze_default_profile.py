"""HG-AUDIT-1025-04: `sf analyze` without --profile runs analyze_fast."""

from types import SimpleNamespace

from sigforge.application.profile_router import (
    resolve_layer_health,
    resolve_runtime_flags,
    scenario_enabled_for_profile,
)
from sigforge.cli.analysis import _analyze_profile
from sigforge.core.config.settings import SigForgeSettings, load_sigforge_settings


def test_default_config_runs_analyze_fast_unless_a_profile_is_given():
    app = SimpleNamespace(settings=load_sigforge_settings("config"))
    assert _analyze_profile(SimpleNamespace(profile=None), app) == "analyze_fast"
    assert _analyze_profile(SimpleNamespace(profile="live_credible"), app) == "live_credible"


def test_code_default_keeps_the_historical_no_profile_behaviour():
    app = SimpleNamespace(settings=SigForgeSettings())
    assert _analyze_profile(SimpleNamespace(profile=None), app) is None


def test_analyze_fast_turns_off_llm_components_but_keeps_data_and_gates():
    settings = load_sigforge_settings("config")
    flags = resolve_runtime_flags(settings, "analyze_fast")
    assert (flags.debate_llm, flags.news_llm_enrich) == (False, False)
    assert scenario_enabled_for_profile(settings, "analyze_fast") is False
    # data inputs inherited from the global config, not switched off
    default = resolve_runtime_flags(settings, None)
    assert (flags.multi_horizon, flags.event_market_enrich, flags.derivative_history_enrich) == (
        default.multi_horizon, default.event_market_enrich, default.derivative_history_enrich)
    # no relaxed layer-health override (unlike watch_fast)
    assert resolve_layer_health(settings, "analyze_fast") == resolve_layer_health(settings, None)
    assert resolve_layer_health(settings, "watch_fast") != resolve_layer_health(settings, None)
