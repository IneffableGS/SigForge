import numpy as np
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from sigforge.layer7_evolution.bandit.reward import RewardConfig
from sigforge.layer7_evolution.bandit.replay import replay_from_records


def test_replay_drives_scorecard_deterministically():
    pol = DiscountedLinUCB(arms=("school_livermore", "school_turtle"), dim=2, alpha=0.0, gamma=0.98)
    sc = StrategyScorecard(decay=0.9)
    records = [
        {"context": [1.0, 0.0], "price_at_signal": 100.0, "price_after": 110.0,
         "drawdown": 0.01, "volatility": 0.02, "execution_cost": 0.001},
        {"context": [0.0, 1.0], "price_at_signal": 100.0, "price_after": 95.0,
         "drawdown": 0.05, "volatility": 0.03, "execution_cost": 0.001},
    ]
    snap = replay_from_records(records, policy=pol, scorecard=sc, reward_config=RewardConfig())
    assert sum(v["samples"] for v in snap.values()) == 2