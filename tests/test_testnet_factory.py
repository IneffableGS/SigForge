import pytest

from sigforge.application.factory import build_testnet_app
from sigforge.core.config.settings import EnvSettings


def test_build_testnet_app_execution_is_retired_fail_closed(tmp_path):
    """S1: legacy testnet execution construction is retired (fail-closed)."""
    from sigforge.core.config.binance_env import DeprecatedTestnetError

    with pytest.raises(DeprecatedTestnetError):
        build_testnet_app(
            config_dir="config",
            data_dir=tmp_path / "data",
            with_execution=True,
            env=EnvSettings(api_key="", api_secret=""),
        )


def test_build_testnet_app_analysis_without_keys(tmp_path):
    app = build_testnet_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="", api_secret=""),
    )
    assert app.mode == "testnet"
    assert app.data_market_mode == "mainnet"


def test_build_testnet_app_registers_mode(tmp_path):
    app = build_testnet_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="test-key", api_secret="test-secret"),
    )
    assert app.mode == "testnet"
    assert app.settings is not None
    assert app.env.is_configured
    assert app.data_market_mode == "mainnet"
