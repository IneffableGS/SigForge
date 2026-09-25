from sigforge.application.c08_execution_classification import classify_c08_path


def test_pilot_is_independent_human_authority():
    assert classify_c08_path("pilot") == "isolated_human"


def test_experiment_is_independent_experimental_authority():
    assert classify_c08_path("experiment") == "isolated_experimental"


def test_research_and_replay_are_non_production():
    assert classify_c08_path("research_advisory") == "paper_only"
    assert classify_c08_path("backtest") == "offline_only"


def test_emergency_close_is_not_strategy_fallback():
    assert classify_c08_path("emergency_close") == "emergency_protection"
