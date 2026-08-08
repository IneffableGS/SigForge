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


def test_factory_bandit_recorder_wires_settings_values():
    """S1-C: _build_bandit_recorder consumes bandit_alpha/gamma + lambdas."""

    from types import SimpleNamespace

    from sigforge.application.factory import _build_bandit_recorder

    settings = SimpleNamespace(
        forecast=ForecastSettings(
            bandit_alpha=2.5,
            bandit_gamma=0.5,
            bandit_lambda_return=0.7,
            bandit_lambda_drawdown=0.4,
            bandit_lambda_volatility=0.2,
            bandit_lambda_cost=0.1,
        )
    )
    recorder = _build_bandit_recorder(settings, evaluation_ledger=object())

    assert recorder is not None
    assert recorder._policy.alpha == 2.5
    assert recorder._policy.gamma == 0.5
    assert recorder._reward_cfg.lambda_return == 0.7
    assert recorder._reward_cfg.lambda_drawdown == 0.4
    assert recorder._reward_cfg.lambda_volatility == 0.2
    assert recorder._reward_cfg.lambda_cost == 0.1
