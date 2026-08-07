"""ccxt_factory endpoint isolation driven by Environment Profiles (Phase 1c)."""

from __future__ import annotations

import pytest

from sigforge.core.config.binance_env import BinanceEnvironment
from sigforge.core.exchange.ccxt_factory import (
    binance_fapi_urls_for,
    create_execution_exchange,
)


def test_binance_fapi_urls_for_mainnet():
    urls = binance_fapi_urls_for(BinanceEnvironment.MAINNET)
    assert urls["fapiPrivate"] == "https://fapi.binance.com/fapi/v1"
    assert urls["fapiPrivateV2"] == "https://fapi.binance.com/fapi/v2"
    assert urls["fapiPrivateV3"] == "https://fapi.binance.com/fapi/v3"


def test_binance_fapi_urls_for_demo():
    urls = binance_fapi_urls_for(BinanceEnvironment.DEMO)
    assert urls["fapiPrivate"] == "https://demo-fapi.binance.com/fapi/v1"
    assert urls["fapiPrivateV2"] == "https://demo-fapi.binance.com/fapi/v2"
    assert urls["fapiPrivateV3"] == "https://demo-fapi.binance.com/fapi/v3"


def test_binance_fapi_urls_for_testnet():
    urls = binance_fapi_urls_for(BinanceEnvironment.TESTNET)
    assert urls["fapiPrivate"] == "https://testnet.binancefuture.com/fapi/v1"


def test_demo_and_testnet_urls_are_distinct():
    demo = binance_fapi_urls_for(BinanceEnvironment.DEMO)
    testnet = binance_fapi_urls_for(BinanceEnvironment.TESTNET)
    assert demo["fapiPrivate"] != testnet["fapiPrivate"]


def test_create_execution_exchange_uses_environment_endpoint(monkeypatch):
    import ccxt

    class _Fake:
        def __init__(self, cfg):
            self.cfg = cfg

        def set_sandbox_mode(self, enabled):
            self.cfg["sandbox"] = enabled

        def __getitem__(self, key):
            return self.cfg[key]

    monkeypatch.setattr(ccxt, "binance", lambda cfg: _Fake(cfg))
    cfg = create_execution_exchange(
        exchange_id="binance",
        api_key="",
        api_secret="",
        testnet=True,
        market_type="future",
        environment=BinanceEnvironment.DEMO,
    )
    api = cfg["urls"]["api"]
    assert api["fapiPrivate"] == "https://demo-fapi.binance.com/fapi/v1"
    assert "demo" in api["fapiPrivate"]
    # Explicit environment must NOT call set_sandbox_mode (it would overwrite
    # demo URLs with the classic testnet host).
    assert "sandbox" not in cfg.cfg


def test_create_execution_exchange_default_keeps_classic_testnet(monkeypatch):
    import ccxt

    class _Fake:
        def __init__(self, cfg):
            self.cfg = cfg

        def set_sandbox_mode(self, enabled):
            self.cfg["sandbox"] = enabled

        def __getitem__(self, key):
            return self.cfg[key]

    monkeypatch.setattr(ccxt, "binance", lambda cfg: _Fake(cfg))
    cfg = create_execution_exchange(
        exchange_id="binance",
        api_key="",
        api_secret="",
        testnet=True,
        market_type="future",
    )
    api = cfg["urls"]["api"]
    assert api["fapiPrivate"] == "https://testnet.binancefuture.com/fapi/v1"
    assert cfg["sandbox"] is True


def test_create_execution_exchange_mainnet_uses_mainnet_urls_no_sandbox(monkeypatch):
    import ccxt

    class _Fake:
        def __init__(self, cfg):
            self.cfg = cfg

        def set_sandbox_mode(self, enabled):
            raise AssertionError("mainnet must never call set_sandbox_mode")

        def __getitem__(self, key):
            return self.cfg[key]

    monkeypatch.setattr(ccxt, "binance", lambda cfg: _Fake(cfg))
    cfg = create_execution_exchange(
        exchange_id="binance",
        api_key="",
        api_secret="",
        testnet=True,
        market_type="future",
        environment=BinanceEnvironment.MAINNET,
    )
    api = cfg["urls"]["api"]
    assert api["fapiPrivate"] == "https://fapi.binance.com/fapi/v1"
    assert "sandbox" not in cfg.cfg


def test_unknown_environment_raises():
    with pytest.raises(ValueError):
        binance_fapi_urls_for("unknown")  # type: ignore[arg-type]
