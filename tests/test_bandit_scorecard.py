from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard


def test_update_and_snapshot_counts_and_hit_rate():
    sc = StrategyScorecard(decay=0.9)
    sc.update("school_turtle", 0.05)
    sc.update("school_turtle", -0.02)
    sc.update("school_turtle", 0.03)
    snap = sc.snapshot()["school_turtle"]
    assert snap["samples"] == 3
    assert snap["hit_rate"] == 2 / 3
    assert "reward_ewma" in snap and "risk_adjusted" in snap


def test_snapshot_only_contains_touched_arms():
    sc = StrategyScorecard()
    sc.update("school_macro", 0.01)
    assert set(sc.snapshot().keys()) == {"school_macro"}