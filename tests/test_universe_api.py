from sigforge.application.factory import build_app


def test_universe_api_exchanges(tmp_path):
    from fastapi.testclient import TestClient
    from sigforge.api.app import create_app

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    client = TestClient(create_app(sf, watch_loop=False), headers={"X-API-Key": "test-secret-key"})
    resp = client.get("/universe/exchanges")
    assert resp.status_code == 200
    data = resp.json()
    assert any(ex["id"] == "binance" for ex in data["exchanges"])


def test_universe_api_symbols_from_cache(tmp_path):
    import json

    from fastapi.testclient import TestClient
    from sigforge.api.app import create_app
    from sigforge.application.universe_helpers import universe_service_for

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    svc = universe_service_for(sf)
    cache = svc.markets_cache_path()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"symbols": ["BTC/USDT", "ETH/USDT"]}), encoding="utf-8")

    client = TestClient(create_app(sf, watch_loop=False), headers={"X-API-Key": "test-secret-key"})
    resp = client.get("/universe/symbols", params={"mode": "universe", "limit": 10})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert "BTC/USDT" in body["symbols"]
