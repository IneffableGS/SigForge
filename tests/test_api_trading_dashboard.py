from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app


def test_api_symbols_and_ohlcv(tmp_path):
    app = create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True))
    client = TestClient(app, headers={"X-API-Key": "test-secret-key"})
    sym = client.get("/symbols")
    assert sym.status_code == 200
    assert "BTC/USDT" in sym.json()["watchlist"]
    ohlcv = client.get("/ohlcv", params={"symbol": "BTC/USDT", "timeframe": "1h", "limit": 20})
    assert ohlcv.status_code == 200
    assert ohlcv.json()["timeframe"] == "1h"
