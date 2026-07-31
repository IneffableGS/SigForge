import pytest
from sigforge.layer7_evolution.bandit.reward import RewardConfig, counterfactual_reward


def test_reward_formula_matches_closed_form():
    cfg = RewardConfig(lambda_return=1.0, lambda_drawdown=0.5,
                       lambda_volatility=0.3, lambda_cost=0.2)
    r = counterfactual_reward(ret=0.10, drawdown=0.04, volatility=0.06,
                              execution_cost=0.01, config=cfg)
    assert r == pytest.approx(0.06)


def test_default_config_values():
    cfg = RewardConfig()
    assert (cfg.lambda_return, cfg.lambda_drawdown,
            cfg.lambda_volatility, cfg.lambda_cost) == (1.0, 0.5, 0.3, 0.2)