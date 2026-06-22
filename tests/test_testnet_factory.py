import pytest

from sigforge.application.factory import build_testnet_app
from sigforge.core.config.settings import EnvSettings


def test_build_testnet_app_requires_api_keys_for_execution(tmp_path):
    with pytest.raises(ValueError, match="BINANCE_API_KEY"):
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
