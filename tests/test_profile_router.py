from sigforge.application.profile_router import resolve_layer_health, scenario_enabled_for_profile
from sigforge.application.factory import build_app


def test_resolve_layer_health_applies_universe_momentum_override(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    base = sf.settings.layer_health
    # Base default (and cloud-merged yaml) leave scenario optional; profile still relaxes score.
    assert base.require_scenario_when_enabled is False

    lh = resolve_layer_health(sf.settings, "universe_momentum")
    assert lh.min_data_quality_score == 60
    assert lh.require_scenario_when_enabled is False
    assert lh.require_memory_operational is False


def test_resolve_layer_health_factor_research_relaxed_ml(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    lh = resolve_layer_health(sf.settings, "factor_research")
    assert lh.min_data_quality_score == 50
    assert lh.require_ml_direction_ok is False


def test_resolve_layer_health_unknown_profile_returns_base(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    lh = resolve_layer_health(sf.settings, "nonexistent_profile")
    assert lh.min_data_quality_score == sf.settings.layer_health.min_data_quality_score


def test_scenario_enabled_for_profile_respects_profile_flag(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    assert scenario_enabled_for_profile(sf.settings, "universe_momentum") is False
    assert scenario_enabled_for_profile(sf.settings, "watch_fast") is False
    assert scenario_enabled_for_profile(sf.settings, "single_deep") is True


def test_resolve_runtime_flags_watch_fast(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    from sigforge.application.profile_router import resolve_runtime_flags

    flags = resolve_runtime_flags(sf.settings, "watch_fast")
    assert flags.multi_horizon is False
    assert flags.news_llm_enrich is False
    assert flags.event_market_enrich is False
    assert flags.derivative_history_enrich is False
    assert flags.debate_llm is False


def test_resolve_watch_profile(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    from sigforge.application.profile_router import resolve_watch_profile

    assert resolve_watch_profile(sf.settings) == "watch_fast"


def test_resolve_layer_health_watch_fast(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    lh = resolve_layer_health(sf.settings, "watch_fast")
    assert lh.require_ml_direction_ok is False
