"""Read-only bridge of the experimental trader and the account event stream (HG-EXEC-INFRA-1105; owner
2026-11-05: "增加对应的前端页面"). Real-account data: every read needs the API key."""
from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app

API_KEY = "experimental-bridge-key"


def _client(tmp_path):
    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key=API_KEY), headers={"X-API-Key": API_KEY}), data_dir


def _write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")


def _lines(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _seed(data_dir):
    sd = data_dir / "experimental_live" / "demo"
    _write(sd / "status.json", {"at": "2026-11-05T01:52:40+00:00", "env": "demo", "pnl_usdt": 0.19,
                                "stop_at_usdt": -30.0, "stopped": False, "last_plan_id": "202611041519",
                                "positions": [{"symbol": "ETHUSDT", "amount": 0.015, "unrealized_usdt": -0.004}],
                                "last_unattended_run": None})
    _lines(sd / "ledger.jsonl", [
        {"at": "2026-11-04T15:16:43+00:00", "client_order_id": "sfx-202611041516-0",
         "order": {"symbol": "BNBUSDT", "side": "BUY", "quantity": "0.04", "purpose": "increase",
                   "notional_usdt": 28.8}, "ack": {"status": "FILLED", "executedQty": "0.04", "avgPrice": "720.14"}},
        {"at": "2026-11-04T15:16:45+00:00", "client_order_id": "sfx-202611041516-5",
         "order": {"symbol": "PUMPUSDT", "side": "SELL", "quantity": "1000", "purpose": "increase",
                   "notional_usdt": 3.0}, "error": "HTTP_400: -4140"}])
    _lines(sd / "unattended_runs.jsonl", [
        {"at": "2026-11-09T00:45:10+00:00", "env": "demo", "plan_id": "202611090045", "executed": 5, "result": "OK"}])
    ae = data_dir / "account_events" / "demo"
    _write(ae / "status.json", {"environment": "demo", "connected": True, "sessions": 1, "reconnects": 0,
                                "fills_by_source": {"rest_backfill": 11}, "updated_at": "2026-11-05T06:43:34+00:00"})
    with sqlite3.connect(ae / "account_events.db") as conn:
        conn.execute("CREATE TABLE fills (symbol TEXT, trade_id TEXT, order_id TEXT, client_order_id TEXT, side TEXT, "
                     "position_side TEXT, qty TEXT, price TEXT, commission TEXT, commission_asset TEXT, maker INTEGER, "
                     "realized_pnl TEXT, trade_ms INTEGER, source TEXT, received_at TEXT, "
                     "PRIMARY KEY (symbol, trade_id))")
        conn.execute("INSERT INTO fills VALUES ('BNBUSDT', '184583517', '2675186467', '', 'BUY', 'BOTH', '0.04', "
                     "'720.140', '0.01152224', 'USDT', 0, '0', 1793805403251, 'rest_backfill', 'x')")


def test_every_read_needs_the_api_key(tmp_path):
    client, data_dir = _client(tmp_path)
    _seed(data_dir)
    anon = TestClient(client.app)
    for path in ("/api/experimental/overview", "/api/experimental/demo/orders", "/api/experimental/demo/runs",
                 "/api/experimental/demo/fills"):
        assert anon.get(path).status_code == 401
        assert client.get(path).status_code == 200


def test_the_overview_reports_each_account_and_marks_a_missing_one_as_missing(tmp_path):
    client, data_dir = _client(tmp_path)
    _seed(data_dir)
    body = client.get("/api/experimental/overview").json()
    accounts = {a["env"]: a for a in body["accounts"]}
    demo = accounts["demo"]
    assert demo["status"]["pnl_usdt"] == 0.19 and demo["stop_file"] is False
    assert demo["last_unattended_run"]["result"] == "OK"
    assert demo["account_events"]["connected"] is True
    assert accounts["mainnet"]["status"] is None and accounts["mainnet"]["account_events"] is None
    assert body["scope"]["exception_id"] == "EXPERIMENTAL-LIVE-2026-11-04"
    assert body["trading_authority"] is False


def test_the_order_log_comes_newest_first_with_its_outcome(tmp_path):
    client, data_dir = _client(tmp_path)
    _seed(data_dir)
    rows = client.get("/api/experimental/demo/orders").json()["orders"]
    assert [(r["symbol"], r["outcome"]) for r in rows] == [("PUMPUSDT", "ERROR"), ("BNBUSDT", "FILLED")]
    assert rows[0]["detail"] == "HTTP_400: -4140" and rows[1]["avg_price"] == "720.14"


def test_fills_are_read_from_the_journal_without_creating_one(tmp_path):
    client, data_dir = _client(tmp_path)
    _seed(data_dir)
    fills = client.get("/api/experimental/demo/fills").json()["fills"]
    assert [(f["symbol"], f["trade_id"], f["commission"], f["maker"]) for f in fills] == [
        ("BNBUSDT", "184583517", "0.01152224", False)]
    assert client.get("/api/experimental/mainnet/fills").json()["fills"] == []
    assert not (data_dir / "account_events" / "mainnet").exists()  # a read never creates a store


def test_an_unknown_environment_is_404(tmp_path):
    client, _ = _client(tmp_path)
    assert client.get("/api/experimental/testnet/orders").status_code == 404


def test_runs_come_newest_first(tmp_path):
    client, data_dir = _client(tmp_path)
    _seed(data_dir)
    _lines(data_dir / "experimental_live" / "demo" / "unattended_runs.jsonl", [
        {"at": "2026-11-09T00:45:10+00:00", "result": "OK"}, {"at": "2026-11-16T00:45:10+00:00", "result": "FAILED"}])
    runs = client.get("/api/experimental/demo/runs").json()["runs"]
    assert [r["result"] for r in runs] == ["FAILED", "OK"]


@pytest.mark.parametrize("limit", ["0", "abc"])
def test_a_bad_limit_is_rejected(tmp_path, limit):
    client, _ = _client(tmp_path)
    assert client.get(f"/api/experimental/demo/orders?limit={limit}").status_code == 422
