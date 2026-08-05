import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app

pytestmark = pytest.mark.parametrize(
    "method,path,kwargs",
    [
        ("get", "/health", {}),
        ("get", "/metrics", {}),
        ("get", "/symbols", {}),
        ("get", "/ohlcv", {"params": {"symbol": "BTC/USDT", "timeframe": "1h", "limit": 10}}),
        ("get", "/signals/summary", {}),
        ("get", "/alerts/history", {}),
        ("get", "/ui/config", {}),
        ("get", "/alpha/report", {}),
        ("get", "/alpha/execution-gap", {}),
    ],
)
def test_api_routes_ok(tmp_path, method, path, kwargs):
    client = TestClient(
        create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True)),
        headers={"X-API-Key": "test-secret-key"},
    )
    resp = getattr(client, method)(path, **kwargs)
    assert resp.status_code == 200, f"{method.upper()} {path} -> {resp.status_code}"
