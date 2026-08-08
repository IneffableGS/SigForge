"""Production Hardening P1-4: /health exposes runtime environment + credential source."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")


def _trading_sf(tmp_path_factory, monkeypatch, environment):
    from sigforge.core.config.binance_env import BinanceEnvironment

    if environment == BinanceEnvironment.DEMO:
        monkeypatch.setenv("BINANCE_DEMO_API_KEY", "demo-key")
        monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "demo-secret")
    else:
        monkeypatch.setenv("BINANCE_API_KEY", "legacy-key")
        monkeypatch.setenv("BINANCE_API_SECRET", "legacy-secret")

    from sigforge.application.factory import build_app

    return build_app(
        "testnet",
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path_factory.mktemp("data")),
        with_execution=True,
        environment=environment,
    )


def _client(sf):
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app

    return TestClient(create_app(sf, watch_loop=False))


def test_health_exposes_demo_environment(tmp_path_factory, monkeypatch) -> None:
    from sigforge.core.config.binance_env import BinanceEnvironment

    sf = _trading_sf(tmp_path_factory, monkeypatch, BinanceEnvironment.DEMO)
    with _client(sf) as client:
        body = client.get("/health").json()
    assert body["binance"]["environment"] == "demo"
    assert body["binance"]["endpoint"] == "https://demo-fapi.binance.com"
    assert body["binance"]["credential_source"] == "BINANCE_DEMO_API_KEY"
    assert body["binance"]["credential_fingerprint"] is not None
    assert body["runtime"]["environment"] == "demo"


def test_health_analysis_profile_has_no_binance_block(
    tmp_path_factory,
    monkeypatch,
) -> None:
    from sigforge.application.factory import build_app

    sf = build_app(
        "paper",
        config_dir="config",
        data_dir=str(tmp_path_factory.mktemp("data")),
        with_execution=False,
    )
    with _client(sf) as client:
        body = client.get("/health").json()
    assert body["binance"]["environment"] is None
    assert body["binance"]["endpoint"] is None
    assert body["runtime"]["environment"] is None
