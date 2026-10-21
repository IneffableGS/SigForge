import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_app

API_KEY = "test-secret-key-0001"


def _make_client(tmp_path, api_key="", with_execution=False):
    # api_key="" (explicit empty) forces default-deny regardless of the
    # conftest SIGFORGE_API_KEY test fixture; api_key=API_KEY enables access.
    qf_app = build_app(
        "paper",
        data_dir=tmp_path / "data",
        with_execution=with_execution,
        static_data=True,
    )
    return TestClient(create_app(qf_app, api_key=api_key))


def test_default_deny_without_key(tmp_path):
    client = _make_client(tmp_path)
    assert client.post("/analyze", json={"symbol": "BTC/USDT"}).status_code == 401
    assert client.get("/symbols").status_code == 401


def test_default_deny_trade_endpoint_without_key(tmp_path):
    client = _make_client(tmp_path, with_execution=True)
    resp = client.post("/trade", json={"symbol": "BTC/USDT", "dry_run": True})
    assert resp.status_code == 401


def test_valid_x_api_key_allows_analyze(tmp_path):
    client = _make_client(tmp_path, api_key=API_KEY)
    resp = client.post(
        "/analyze",
        json={"symbol": "BTC/USDT"},
        headers={"X-API-Key": API_KEY},
    )
    assert resp.status_code == 200
    assert resp.json()["trace_id"]


def test_valid_bearer_key_allows_analyze(tmp_path):
    client = _make_client(tmp_path, api_key=API_KEY)
    resp = client.post(
        "/analyze",
        json={"symbol": "BTC/USDT"},
        headers={"Authorization": f"Bearer {API_KEY}"},
    )
    assert resp.status_code == 200


def test_wrong_key_rejected(tmp_path):
    client = _make_client(tmp_path, api_key=API_KEY)
    assert client.get("/symbols", headers={"X-API-Key": "wrong-key"}).status_code == 401


def test_public_health_and_metrics_open(tmp_path):
    client = _make_client(tmp_path, api_key=API_KEY)
    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200

def test_api_key_compared_in_constant_time(tmp_path, monkeypatch):
    import hmac

    import sigforge.api.auth

    real_compare = hmac.compare_digest
    calls = []

    def spy(a, b):
        calls.append((a, b))
        return real_compare(a, b)

    monkeypatch.setattr(sigforge.api.auth.hmac, "compare_digest", spy)
    client = _make_client(tmp_path, api_key=API_KEY)
    resp = client.post(
        "/analyze",
        json={"symbol": "BTC/USDT"},
        headers={"X-API-Key": API_KEY},
    )
    assert resp.status_code == 200
    assert (API_KEY.encode(), API_KEY.encode()) in calls