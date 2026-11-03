"""VS-01D environment boundary: Demo is unambiguously isolated (no venue contact).

Pure unit checks on ``binance_env`` + ``ccxt_factory`` URL resolution.
No network, no credentials, no orders. Real Demo execution stays BLOCKED
until human approval (symbol/notional + production authorization); these tests only lock the
boundary that execution will be checked against.
"""

from __future__ import annotations

import pytest

from sigforge.core.config.binance_env import (
    BinanceEnvironment,
    BinanceEnvironmentProfile,
    DeprecatedTestnetError,
    EnvironmentValidationError,
    resolve_binance_environment,
    validate_environment_consistency,
)
from sigforge.core.exchange.ccxt_factory import binance_fapi_urls_for


def test_demo_endpoint_is_demo_only() -> None:
    profile = BinanceEnvironmentProfile.for_environment(BinanceEnvironment.DEMO)
    assert profile.endpoint == "https://demo-fapi.binance.com"
    assert profile.allow_live is False
    assert profile.deprecated is False
    urls = binance_fapi_urls_for(BinanceEnvironment.DEMO)
    assert urls["fapiPrivate"].startswith("https://demo-fapi.binance.com")
    assert "fapi.binance.com " not in urls["fapiPrivate"] + " "
    assert "testnet" not in urls["fapiPrivate"]


def test_mainnet_endpoint_is_distinct() -> None:
    mainnet = BinanceEnvironmentProfile.for_environment(BinanceEnvironment.MAINNET)
    demo = BinanceEnvironmentProfile.for_environment(BinanceEnvironment.DEMO)
    assert mainnet.endpoint != demo.endpoint
    assert mainnet.endpoint == "https://fapi.binance.com"


def test_testnet_is_fail_closed() -> None:
    with pytest.raises(DeprecatedTestnetError):
        validate_environment_consistency(BinanceEnvironment.TESTNET)
    with pytest.raises(DeprecatedTestnetError):
        binance_fapi_urls_for(BinanceEnvironment.TESTNET)
    with pytest.raises(DeprecatedTestnetError):
        binance_fapi_urls_for("testnet")


def test_cross_environment_credentials_rejected() -> None:
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(
            BinanceEnvironment.DEMO, credential_source="BINANCE_MAINNET_API_KEY"
        )
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(
            BinanceEnvironment.MAINNET,
            credential_source="BINANCE_DEMO_API_KEY",
            confirm_live=True,
        )


def test_wrong_endpoint_rejected() -> None:
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(
            BinanceEnvironment.DEMO, endpoint="https://fapi.binance.com"
        )


def test_mainnet_requires_explicit_confirm() -> None:
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(BinanceEnvironment.MAINNET)


def test_environment_resolution_never_guesses() -> None:
    with pytest.raises(EnvironmentValidationError):
        resolve_binance_environment(None)
    with pytest.raises(EnvironmentValidationError):
        resolve_binance_environment("prod")
    assert resolve_binance_environment("demo") is BinanceEnvironment.DEMO
    assert resolve_binance_environment("DEMO") is BinanceEnvironment.DEMO
