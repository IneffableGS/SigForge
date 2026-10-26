from sigforge.application.execution_seam_classification import classify_execution_seam


def test_pilot_is_independent_human_authority():
    assert classify_execution_seam("pilot") == "isolated_human"


def test_experiment_is_independent_experimental_authority():
    assert classify_execution_seam("experiment") == "isolated_experimental"


def test_research_and_replay_are_non_production():
    assert classify_execution_seam("research_advisory") == "paper_only"
    assert classify_execution_seam("backtest") == "offline_only"


def test_emergency_close_is_not_strategy_fallback():
    assert classify_execution_seam("emergency_close") == "emergency_protection"
