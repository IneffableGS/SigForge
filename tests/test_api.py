import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_app
from sigforge.core.config.settings import (
    ExecutionSettings,
    SigForgeSettings,
    load_sigforge_settings,
)


def _execution_settings() -> SigForgeSettings:
    """Root config + U2 execution combo (keep universe/feed settings intact)."""
    base = load_sigforge_settings("config")
    return base.model_copy(
        update={
            "execution": base.execution.model_copy(
                update={"risk_guard_v0": True}
            )
        }
    )


def test_api_health_and_analyze(tmp_path):
    qf_app = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    client = TestClient(create_app(qf_app), headers={"X-API-Key": "test-secret-key"})

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    metrics = client.get("/metrics")
    assert metrics.status_code == 200

    resp = client.post("/analyze", json={"symbol": "BTC/USDT"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["trace_id"]
    assert body["event_count"] >= 8
    assert "message" not in body


def test_api_trade_endpoint(tmp_path):
    qf_app = build_app(
        "paper",
        data_dir=tmp_path / "data",
        with_execution=True,
        static_data=True,
        settings=_execution_settings(),
    )
    client = TestClient(create_app(qf_app), headers={"X-API-Key": "test-secret-key"})

    resp = client.post("/trade", json={"symbol": "BTC/USDT", "dry_run": True})
    assert resp.status_code == 200
    body = resp.json()
    assert body["trace_id"]
    assert "message" in body


def test_api_positions_and_pending(tmp_path):
    qf_app = build_app("paper", data_dir=tmp_path / "data", with_execution=True, static_data=True)
    client = TestClient(create_app(qf_app), headers={"X-API-Key": "test-secret-key"})

    pos = client.get("/positions")
    assert pos.status_code == 200
    assert "positions" in pos.json()

    pending = client.get("/trade/pending")
    assert pending.status_code == 200
    assert "pending" in pending.json()


def test_api_trade_forwards_strategy_decision_id_without_execution(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from sigforge.application.trade_service import TradeService
    from sigforge.application import trading_runtime

    qf_app = build_app(
        "paper",
        data_dir=tmp_path / "data-forward-id",
        with_execution=True,
        static_data=True,
        settings=_execution_settings(),
    )
    captured = {}

    async def fake_trade(self, symbol, **kwargs):
        captured.update(symbol=symbol, **kwargs)
        return SimpleNamespace(
            trace_id="api-decision-binding-test",
            symbol=symbol,
            regime=None,
            decision=None,
            intent=None,
            message="captured without executing",
            event_count=0,
            reasoning_steps=[],
            order=None,
            proposal=None,
            layer_health=None,
        )

    monkeypatch.setattr(trading_runtime, "runtime_blocked_reason", lambda _app: None)
    monkeypatch.setattr(TradeService, "trade", fake_trade)
    client = TestClient(create_app(qf_app), headers={"X-API-Key": "test-secret-key"})
    decision_id = "a" * 64

    response = client.post(
        "/trade",
        json={"symbol": "SOL/USDT", "dry_run": True, "strategy_decision_id": decision_id},
    )

    assert response.status_code == 200
    assert captured["symbol"] == "SOL/USDT"
    assert captured["strategy_decision_id"] == decision_id
