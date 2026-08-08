"""S1: classic-testnet fail-closed boundary (retire classic testnet migration).

Classic Futures Testnet (testnet.binancefuture.com) is retired. The
environment/credential boundary must reject ANY testnet resolution or
construction — regardless of which credential pair is present — and must never
fall back to legacy/mainnet/demo keys. ``environment=None`` at the execution
exchange factory is also fail-closed (it previously implied classic testnet).

Environment and TradingMode stay separated: the exchange factory derives the
endpoint from ``BinanceEnvironment`` only; no ``mode`` parameter exists.
"""

from __future__ import annotations

import inspect

import pytest

from sigforge.core.config.binance_env import (
    BinanceEnvironment,
    DeprecatedTestnetError,
    EnvironmentValidationError,
    validate_environment_consistency,
)
from sigforge.core.exchange.ccxt_factory import (
    binance_fapi_urls_for,
    create_execution_exchange,
)
from sigforge.core.secrets.provider import BinanceCredentialProvider


def _provider_with(**env: str) -> BinanceCredentialProvider:
    return BinanceCredentialProvider(environ=dict(env), dotenv_path=None)


# ---------------------------------------------------------------------------
# testnet + ANY credential -> FAIL (retired environment)
# ---------------------------------------------------------------------------


def test_testnet_with_legacy_key_fails_closed() -> None:
    with pytest.raises(DeprecatedTestnetError):
        _provider_with(
            BINANCE_API_KEY="legacy-key",
            BINANCE_API_SECRET="legacy-secret",
        ).get_credentials(BinanceEnvironment.TESTNET)


def test_testnet_with_mainnet_key_fails_closed() -> None:
    with pytest.raises(DeprecatedTestnetError):
        _provider_with(
            BINANCE_MAINNET_API_KEY="mainnet-key",
            BINANCE_MAINNET_API_SECRET="mainnet-secret",
        ).get_credentials(BinanceEnvironment.TESTNET)


def test_testnet_with_demo_key_fails_closed() -> None:
    with pytest.raises(DeprecatedTestnetError):
        _provider_with(
            BINANCE_DEMO_API_KEY="demo-key",
            BINANCE_DEMO_API_SECRET="demo-secret",
        ).get_credentials(BinanceEnvironment.TESTNET)


def test_testnet_with_testnet_key_fails_closed_retired() -> None:
    # Even a configured classic-testnet key must fail: the environment is retired.
    with pytest.raises(DeprecatedTestnetError):
        _provider_with(
            BINANCE_TESTNET_API_KEY="testnet-key",
            BINANCE_TESTNET_API_SECRET="testnet-secret",
        ).get_credentials(BinanceEnvironment.TESTNET)


def test_testnet_validation_fails_closed() -> None:
    with pytest.raises(DeprecatedTestnetError):
        validate_environment_consistency(
            BinanceEnvironment.TESTNET,
            endpoint="https://testnet.binancefuture.com",
            credential_source="BINANCE_TESTNET_API_KEY",
        )


def test_testnet_endpoint_resolution_fails_closed() -> None:
    with pytest.raises(DeprecatedTestnetError):
        binance_fapi_urls_for(BinanceEnvironment.TESTNET)


def test_execution_exchange_testnet_fails_closed() -> None:
    with pytest.raises(DeprecatedTestnetError):
        create_execution_exchange(
            exchange_id="binance",
            api_key="k",
            api_secret="s",
            testnet=True,
            market_type="future",
            environment=BinanceEnvironment.TESTNET,
        )


def test_deprecation_message_guides_to_demo() -> None:
    with pytest.raises(DeprecatedTestnetError) as excinfo:
        _provider_with().get_credentials(BinanceEnvironment.TESTNET)
    assert "--env demo" in str(excinfo.value)


# ---------------------------------------------------------------------------
# environment=None -> FAIL-CLOSED at the execution exchange factory
# ---------------------------------------------------------------------------


def test_execution_exchange_environment_none_fails_closed() -> None:
    with pytest.raises(EnvironmentValidationError):
        create_execution_exchange(
            exchange_id="binance",
            api_key="",
            api_secret="",
            testnet=True,
            market_type="future",
            environment=None,
        )


# ---------------------------------------------------------------------------
# demo / mainnet + matching credential -> PASS
# ---------------------------------------------------------------------------


def test_demo_with_demo_credential_passes() -> None:
    creds = _provider_with(
        BINANCE_DEMO_API_KEY="demo-key",
        BINANCE_DEMO_API_SECRET="demo-secret",
    ).get_credentials(BinanceEnvironment.DEMO)
    assert creds.api_key == "demo-key"
    assert creds.source == "BINANCE_DEMO_API_KEY"


def test_mainnet_with_mainnet_credential_passes() -> None:
    creds = _provider_with(
        BINANCE_MAINNET_API_KEY="mainnet-key",
        BINANCE_MAINNET_API_SECRET="mainnet-secret",
    ).get_credentials(BinanceEnvironment.MAINNET)
    assert creds.api_key == "mainnet-key"
    assert creds.source == "BINANCE_MAINNET_API_KEY"


def test_execution_exchange_demo_uses_demo_urls(monkeypatch) -> None:
    import ccxt

    captured: dict = {}

    class _Fake:
        def __init__(self, cfg):
            captured.update(cfg)

        def set_sandbox_mode(self, enabled):
            raise AssertionError("explicit environment must not set sandbox mode")

    monkeypatch.setattr(ccxt, "binance", lambda cfg: _Fake(cfg))
    create_execution_exchange(
        exchange_id="binance",
        api_key="k",
        api_secret="s",
        testnet=True,
        market_type="future",
        environment=BinanceEnvironment.DEMO,
    )
    api = captured["urls"]["api"]
    assert api["fapiPrivate"] == "https://demo-fapi.binance.com/fapi/v1"
    assert "testnet.binancefuture" not in api["fapiPrivate"]


def test_execution_exchange_mainnet_uses_mainnet_urls(monkeypatch) -> None:
    import ccxt

    captured: dict = {}

    class _Fake:
        def __init__(self, cfg):
            captured.update(cfg)

        def set_sandbox_mode(self, enabled):
            raise AssertionError("mainnet must never call set_sandbox_mode")

    monkeypatch.setattr(ccxt, "binance", lambda cfg: _Fake(cfg))
    create_execution_exchange(
        exchange_id="binance",
        api_key="k",
        api_secret="s",
        testnet=True,
        market_type="future",
        environment=BinanceEnvironment.MAINNET,
    )
    api = captured["urls"]["api"]
    assert api["fapiPrivate"] == "https://fapi.binance.com/fapi/v1"


# ---------------------------------------------------------------------------
# environment/endpoint semantic consistency (no mode -> endpoint inference)
# ---------------------------------------------------------------------------


def test_endpoint_derived_from_environment_only() -> None:
    demo = binance_fapi_urls_for(BinanceEnvironment.DEMO)
    mainnet = binance_fapi_urls_for(BinanceEnvironment.MAINNET)
    assert demo["fapiPrivate"] != mainnet["fapiPrivate"]
    assert demo["fapiPrivate"] == "https://demo-fapi.binance.com/fapi/v1"
    assert mainnet["fapiPrivate"] == "https://fapi.binance.com/fapi/v1"


def test_execution_factory_has_no_mode_parameter() -> None:
    """TradingMode must never influence the Binance endpoint: the factory
    accepts an environment only."""
    sig = inspect.signature(create_execution_exchange)
    assert "mode" not in sig.parameters


def test_no_credential_fallback_across_environments() -> None:
    # Demo provider must not read mainnet/legacy/testnet keys; mainnet must
    # not read demo/testnet keys; testnet is retired regardless.
    provider = _provider_with(
        BINANCE_DEMO_API_KEY="demo-key",
        BINANCE_DEMO_API_SECRET="demo-secret",
        BINANCE_MAINNET_API_KEY="mainnet-key",
        BINANCE_MAINNET_API_SECRET="mainnet-secret",
        BINANCE_API_KEY="legacy-key",
        BINANCE_API_SECRET="legacy-secret",
        BINANCE_TESTNET_API_KEY="testnet-key",
        BINANCE_TESTNET_API_SECRET="testnet-secret",
    )
    demo = provider.get_credentials(BinanceEnvironment.DEMO)
    assert demo.source == "BINANCE_DEMO_API_KEY"
    mainnet = provider.get_credentials(BinanceEnvironment.MAINNET)
    assert mainnet.source == "BINANCE_MAINNET_API_KEY"
    with pytest.raises(DeprecatedTestnetError):
        provider.get_credentials(BinanceEnvironment.TESTNET)
