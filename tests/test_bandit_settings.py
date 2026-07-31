from sigforge.core.config.settings import ForecastSettings


def test_bandit_defaults_off_and_config_values():
    fc = ForecastSettings()
    assert fc.bandit_enabled is False
    assert fc.bandit_lambda_return == 1.0
    assert fc.bandit_lambda_drawdown == 0.5
    assert fc.bandit_lambda_volatility == 0.3
    assert fc.bandit_lambda_cost == 0.2
    assert fc.bandit_gamma == 0.98
    assert fc.bandit_alpha == 1.0
    assert fc.bandit_horizon_bars == 6
