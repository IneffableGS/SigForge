"""Demo factory (S2/S5): build_demo_app semantics + testnet retirement."""

from __future__ import annotations

import pytest

from sigforge.application.factory import build_demo_app, build_testnet_app
from sigforge.core.config.settings import EnvSettings


def _demo_env(monkeypatch) -> None:
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "demo-fake-key")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "demo-fake-secret")


def test_build_testnet_app_execution_is_retired_fail_closed(tmp_path) -> None:
    """S1/S5: legacy testnet execution construction is retired (fail-closed)."""
    from sigforge.core.config.binance_env import DeprecatedTestnetError

    with pytest.raises(DeprecatedTestnetError):
        build_testnet_app(
            config_dir="config",
            data_dir=tmp_path / "data",
            with_execution=True,
            env=EnvSettings(api_key="", api_secret=""),
        )


def test_build_demo_app_analysis_without_execution(tmp_path, monkeypatch) -> None:
    """S5: analysis-only builds use the demo factory; internal mode label
    stays 'testnet' (TradingMode.TESTNET semantics unchanged)."""
    _demo_env(monkeypatch)
    app = build_demo_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
    )
    assert app.mode == "testnet"
    assert app.data_market_mode == "mainnet"


def test_build_demo_app_registers_mode(tmp_path, monkeypatch) -> None:
    _demo_env(monkeypatch)
    app = build_demo_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
    )
    assert app.mode == "testnet"
    assert app.settings is not None
    assert app.env.is_configured
    assert app.data_market_mode == "mainnet"
