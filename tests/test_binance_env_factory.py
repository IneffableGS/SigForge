"""Factory integration: environment-driven credentials + endpoints (Phase 1d)."""

from __future__ import annotations

import pytest

from sigforge.application.factory import build_live_app, build_testnet_app
from sigforge.core.config.binance_env import (
    BinanceEnvironment,
    EnvironmentValidationError,
)
from sigforge.core.config.settings import EnvSettings
from sigforge.core.secrets.provider import BinanceCredential, CredentialNotFoundError


class _FakeProvider:
    def __init__(self, environment: BinanceEnvironment):
        self._environment = environment

    def get_credentials(self, environment: BinanceEnvironment) -> BinanceCredential:
        assert environment is self._environment
        return BinanceCredential(
            api_key=f"{environment.value}-key",
            api_secret=f"{environment.value}-secret",
            environment=environment,
            source=f"BINANCE_{environment.value.upper()}_API_KEY",
        )


def test_build_testnet_app_demo_uses_demo_endpoint(tmp_path):
    app = build_testnet_app(
        config_dir="config/soak_testnet",
        data_dir=tmp_path / "data",
        with_execution=True,
        env=EnvSettings(api_key="ignored", api_secret="ignored", testnet=True),
        environment=BinanceEnvironment.DEMO,
        credential_provider=_FakeProvider(BinanceEnvironment.DEMO),
    )
    assert app.pipeline is not None
    urls = app.pipeline.exchange.raw.urls["api"]
    assert urls["fapiPrivate"] == "https://demo-fapi.binance.com/fapi/v1"


def test_build_live_app_mainnet_with_confirm_uses_mainnet_endpoint(tmp_path):
    app = build_live_app(
        config_dir="config/soak_testnet",
        data_dir=tmp_path / "data",
        with_execution=True,
        env=EnvSettings(api_key="ignored", api_secret="ignored", testnet=True),
        environment=BinanceEnvironment.MAINNET,
        confirm_live=True,
        credential_provider=_FakeProvider(BinanceEnvironment.MAINNET),
    )
    assert app.pipeline is not None
    urls = app.pipeline.exchange.raw.urls["api"]
    assert urls["fapiPrivate"] == "https://fapi.binance.com/fapi/v1"


def test_build_live_app_mainnet_without_confirm_fails_closed(tmp_path):
    with pytest.raises(EnvironmentValidationError):
        build_live_app(
            config_dir="config/soak_testnet",
            data_dir=tmp_path / "data",
            with_execution=False,
            env=EnvSettings(api_key="ignored", api_secret="ignored", testnet=True),
            environment=BinanceEnvironment.MAINNET,
            confirm_live=False,
            credential_provider=_FakeProvider(BinanceEnvironment.MAINNET),
        )


def test_build_testnet_app_demo_without_demo_credentials_fails(monkeypatch, tmp_path):
    # Windows user-level Mainnet env exists; Demo source absent => FAIL CLOSED.
    monkeypatch.setenv("BINANCE_API_KEY", "mainnet-key")
    monkeypatch.setenv("BINANCE_API_SECRET", "mainnet-secret")
    monkeypatch.delenv("BINANCE_DEMO_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_DEMO_API_SECRET", raising=False)

    class _EmptyProvider:
        def get_credentials(self, environment):
            from sigforge.core.secrets.provider import CredentialNotFoundError

            raise CredentialNotFoundError(
                f"credentials missing for {environment.value!r} (test isolation)"
            )

    with pytest.raises(CredentialNotFoundError):
        build_testnet_app(
            config_dir="config/soak_testnet",
            data_dir=tmp_path / "data",
            with_execution=False,
            env=EnvSettings(api_key="ignored", api_secret="ignored", testnet=True),
            environment=BinanceEnvironment.DEMO,
            credential_provider=_EmptyProvider(),
        )
