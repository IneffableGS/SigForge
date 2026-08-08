"""WP-08B: trading runtime API gating (BLOCKED = fail-closed)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")


def _trading_sf(tmp_path_factory, monkeypatch):
    # S1: legacy testnet construction is retired; build the trading app with an
    # explicit DEMO environment (mode label stays "testnet" internally).
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "wp08b-fake-demo-key")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "wp08b-fake-demo-secret")
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import BinanceEnvironment

    sf = build_app(
        "testnet",
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path_factory.mktemp("data")),
        with_execution=True,
        environment=BinanceEnvironment.DEMO,
    )
    sf._runtime_mode = "testnet"
    return sf


def _client(sf):
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app

    return TestClient(create_app(sf, watch_loop=False))


_AUTH = {"X-API-Key": "test-secret-key"}


def test_health_reports_blocked_without_truth(tmp_path_factory, monkeypatch):
    sf = _trading_sf(tmp_path_factory, monkeypatch)
    with _client(sf) as client:
        body = client.get("/health").json()
        assert body["runtime"]["phase"] == "blocked"
        assert body["health_status"] == "blocked"


def test_trade_rejected_when_blocked(tmp_path_factory, monkeypatch):
    sf = _trading_sf(tmp_path_factory, monkeypatch)
    with _client(sf) as client:
        resp = client.post(
            "/trade",
            json={"symbol": "BTC/USDT", "mode": "testnet"},
            headers=_AUTH,
        )
        assert resp.status_code == 503
        assert resp.json()["detail"]["error"] == "runtime blocked"


def test_trade_mode_mismatch_rejected(tmp_path_factory, monkeypatch):
    sf = _trading_sf(tmp_path_factory, monkeypatch)
    with _client(sf) as client:
        resp = client.post(
            "/trade",
            json={"symbol": "BTC/USDT", "mode": "paper"},
            headers=_AUTH,
        )
        assert resp.status_code == 400
        assert resp.json()["detail"]["error"] == "runtime mode mismatch"


def test_confirm_rejected_when_blocked(tmp_path_factory, monkeypatch):
    sf = _trading_sf(tmp_path_factory, monkeypatch)
    with _client(sf) as client:
        resp = client.post(
            "/trade/confirm",
            json={"approval_id": "appr-x"},
            headers=_AUTH,
        )
        assert resp.status_code == 503
        assert resp.json()["detail"]["error"] == "runtime blocked"


def test_health_ready_after_truth_verified(tmp_path_factory, monkeypatch):
    sf = _trading_sf(tmp_path_factory, monkeypatch)
    sf.repository.save_execution_truth_state(
        SimpleNamespace(
            truth_verified=True,
            opens_blocked=False,
            recovery_state="synced",
            reconciliation=SimpleNamespace(passed=True, sev1_count=0),
            recover_count=0,
            symbols_synced=(),
            error=None,
        )
    )
    with _client(sf) as client:
        body = client.get("/health").json()
        assert body["runtime"]["phase"] == "ready"
