"""Phase 2c: heartbeat exposes environment metadata without leaking secrets."""

from __future__ import annotations

from sigforge.application.runtime_health import build_heartbeat_payload
from sigforge.core.config.binance_env import BinanceEnvironment


class _FakeApp:
    def __init__(self, environment=None, settings=None, repository=None):
        self.binance_environment = environment
        self.settings = settings
        self.repository = repository
        self.mode = "testnet"


class _Settings:
    profile_role = "trading"


class _Repo:
    def load_safety_state(self):
        return {"state": "normal"}

    def load_execution_truth_state(self):
        return {"truth_verified": True}


def test_heartbeat_includes_environment_metadata():
    app = _FakeApp(
        environment=BinanceEnvironment.DEMO,
        settings=_Settings(),
        repository=_Repo(),
    )
    payload = build_heartbeat_payload(app)
    data = payload.model_dump()
    assert data["binance_environment"] == "demo"
    assert data["binance_endpoint"] == "https://demo-fapi.binance.com"


def test_heartbeat_without_environment_is_null():
    app = _FakeApp(environment=None, settings=_Settings(), repository=_Repo())
    payload = build_heartbeat_payload(app)
    data = payload.model_dump()
    assert data["binance_environment"] is None
    assert data["binance_endpoint"] is None


def test_heartbeat_never_contains_secret_fields():
    app = _FakeApp(
        environment=BinanceEnvironment.DEMO,
        settings=_Settings(),
        repository=_Repo(),
    )
    raw = build_heartbeat_payload(app).model_dump_json()
    assert "api_secret" not in raw.lower()
    assert "secret" not in raw.lower()
