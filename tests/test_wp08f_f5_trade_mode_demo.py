"""WP-08F F-5 P1: TradeRequest must accept demo mode and route to the
existing testnet/demo execution pipeline (no Mainnet, no gate bypass)."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from sigforge.api.app import TradeRequest  # noqa: E402
from sigforge.core.config.binance_env import BinanceEnvironment  # noqa: E402


def _demo_sf(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "demo-key")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "demo-secret")
    from sigforge.application.factory import build_app

    sf = build_app(
        "testnet",
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path_factory.mktemp("data")),
        with_execution=True,
        environment=BinanceEnvironment.DEMO,
        confirm_live=False,
    )
    sf._runtime_mode = "demo"
    return sf


def _client(sf):
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app

    return TestClient(create_app(sf, watch_loop=False))


_AUTH = {"X-API-Key": "test-secret-key"}


# ---------------------------------------------------------------------------
# RED core: demo mode must be a legal TradeRequest mode
# ---------------------------------------------------------------------------


def test_trade_request_accepts_demo_mode():
    req = TradeRequest(symbol="BTC/USDT", mode="demo")
    assert req.mode == "demo"


def test_trade_endpoint_accepts_demo_mode(tmp_path_factory, monkeypatch):
    """POST /trade with mode=demo must NOT be rejected by the request schema."""
    sf = _demo_sf(tmp_path_factory, monkeypatch)
    with _client(sf) as client:
        resp = client.post(
            "/trade",
            json={"symbol": "BTC/USDT", "mode": "demo"},
            headers=_AUTH,
        )
        # Before the fix this is 422 (pattern). After the fix the request is
        # accepted and proceeds to runtime gating (503 = blocked, not schema).
        assert resp.status_code != 422
        assert resp.status_code != 400


# ---------------------------------------------------------------------------
# demo routes to the existing testnet/demo execution pipeline
# ---------------------------------------------------------------------------


def test_demo_sf_uses_testnet_mode_and_demo_environment(tmp_path_factory, monkeypatch):
    sf = _demo_sf(tmp_path_factory, monkeypatch)
    # serve-trading --env demo builds the testnet-mode pipeline with DEMO env.
    assert sf.mode == "testnet"
    assert getattr(sf, "binance_environment", None) is BinanceEnvironment.DEMO
    assert sf.pipeline is not None
    assert sf.intent_handler is not None


def test_demo_sf_exchange_points_to_demo_not_mainnet(tmp_path_factory, monkeypatch):
    sf = _demo_sf(tmp_path_factory, monkeypatch)
    urls = sf.pipeline.exchange.raw.urls["api"]
    assert urls["fapiPrivate"] == "https://demo-fapi.binance.com/fapi/v1"
    assert not urls["fapiPrivate"].startswith("https://fapi.binance.com")


# ---------------------------------------------------------------------------
# paper / testnet / live behavior unchanged
# ---------------------------------------------------------------------------


def test_trade_request_still_accepts_legacy_modes():
    assert TradeRequest(symbol="BTC/USDT", mode="paper").mode == "paper"
    assert TradeRequest(symbol="BTC/USDT", mode="testnet").mode == "testnet"
    assert TradeRequest(symbol="BTC/USDT", mode="live").mode == "live"


def test_testnet_mode_still_routes_to_gate(tmp_path_factory, monkeypatch):
    sf = _demo_sf(tmp_path_factory, monkeypatch)
    sf._runtime_mode = "testnet"
    with _client(sf) as client:
        resp = client.post(
            "/trade",
            json={"symbol": "BTC/USDT", "mode": "testnet"},
            headers=_AUTH,
        )
        # Unchanged legacy behavior: schema-accepted, then runtime gate.
        assert resp.status_code != 422
