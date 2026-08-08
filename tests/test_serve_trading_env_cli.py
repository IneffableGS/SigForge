"""serve-trading --env / --mode legacy alias consistency (Phase 1e)."""

from __future__ import annotations

import pytest

from sigforge.cli.analysis import (
    resolve_serve_trading_environment,
)
from sigforge.core.config.binance_env import (
    BinanceEnvironment,
    DeprecatedTestnetError,
    EnvironmentValidationError,
)


def test_env_explicit():
    assert resolve_serve_trading_environment(env="demo", mode=None) is BinanceEnvironment.DEMO
    assert resolve_serve_trading_environment(env="mainnet", mode=None) is BinanceEnvironment.MAINNET
    with pytest.raises(DeprecatedTestnetError):
        resolve_serve_trading_environment(env="testnet", mode=None)


def test_mode_legacy_alias_without_env():
    assert resolve_serve_trading_environment(env=None, mode="live") is BinanceEnvironment.MAINNET
    with pytest.raises(DeprecatedTestnetError):
        resolve_serve_trading_environment(env=None, mode="testnet")


def test_neither_env_nor_mode_fails_closed():
    with pytest.raises(EnvironmentValidationError):
        resolve_serve_trading_environment(env=None, mode=None)


def test_env_and_mode_matching_is_ok():
    assert resolve_serve_trading_environment(env="mainnet", mode="live") is BinanceEnvironment.MAINNET
    with pytest.raises(DeprecatedTestnetError):
        resolve_serve_trading_environment(env="testnet", mode="testnet")


def test_env_and_mode_conflict_fails_closed():
    with pytest.raises(EnvironmentValidationError):
        resolve_serve_trading_environment(env="demo", mode="live")
    with pytest.raises(EnvironmentValidationError):
        resolve_serve_trading_environment(env="mainnet", mode="testnet")
    with pytest.raises(EnvironmentValidationError):
        resolve_serve_trading_environment(env="testnet", mode="live")
