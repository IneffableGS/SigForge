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
                 "/api/experimental/demo/fills", "/api/experimental/mainnet/strategies"):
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
    # the signed scope in force (CHG-2026-11-050; the 2026-11-04 one is the superseded record)
    assert body["scope"]["exception_id"] == "EXPERIMENTAL-LIVE-2026-11-05-UNATTENDED"
    assert body["scope"]["expires_at"].startswith("2027-01-31")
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


def test_a_saved_plan_shows_its_target_book_orders_and_notes(tmp_path):
    client, data_dir = _client(tmp_path)
    plan = {"plan_id": "202611090211", "env": "mainnet", "created_at": "2026-11-09T02:11:29+00:00",
            "expires_at": "2026-11-09T04:11:29+00:00", "hedge": False, "opens": ["TRXUSDT"],
            "targets_usdt": {"BNBUSDT": 16.2, "ZECUSDT": -7.0},
            "orders": [{"symbol": "ETHUSDT", "side": "SELL", "quantity": "0.014", "reduce_only": True,
                        "notional_usdt": 30.0, "purpose": "reduce"}],
            "notes": ["ZECUSDT: 4.94 USDT below the 5 USDT minimum order, skipped"], "unattended": True}
    _write(data_dir / "experimental_live" / "mainnet" / "plans" / "202611090211.json", plan)
    anon = TestClient(client.app)
    assert anon.get("/api/experimental/mainnet/plans/202611090211").status_code == 401
    body = client.get("/api/experimental/mainnet/plans/202611090211").json()
    assert body["trading_authority"] is False
    assert body["plan"]["targets_usdt"] == {"BNBUSDT": 16.2, "ZECUSDT": -7.0}
    assert body["plan"]["orders"][0]["symbol"] == "ETHUSDT" and body["plan"]["notes"] == plan["notes"]
    assert body["plan"]["sleeve_targets"] is None  # absent in the file: null, never a default


def test_a_missing_or_malformed_plan_id_is_refused(tmp_path):
    client, _ = _client(tmp_path)
    assert client.get("/api/experimental/demo/plans/202611090000").status_code == 404
    assert client.get("/api/experimental/demo/plans/..%2Fstate").status_code in (404, 422)
    assert client.get("/api/experimental/demo/plans/a.b").status_code == 422


@pytest.mark.parametrize("limit", ["0", "abc"])
def test_a_bad_limit_is_rejected(tmp_path, limit):
    client, _ = _client(tmp_path)
    assert client.get(f"/api/experimental/demo/orders?limit={limit}").status_code == 422


def test_the_strategies_view_shows_each_strategy_its_exits_its_events_and_the_routes(tmp_path):
    # CHG-2026-11-050 (owner 2026-11-06: "先开始前端展示……的开发"): S1-S4, the S1 exit levels, the S4 events
    client, data_dir = _client(tmp_path)
    sd = data_dir / "experimental_live" / "mainnet"
    _write(sd / "sleeves.json", {"S1": {"cum_pnl_usdt": -2.5, "stopped": False, "last_at": "2026-11-09T00:45:00+00:00",
                                        "targets": {"SOLUSDT": 40.0, "UNIUSDT": -20.0}, "marks": {}, "history": []}})
    _write(sd / "ladder_report.json", {"strategies": [{"id": "S1", "tier": 1, "verdict": "OBSERVING", "weeks": 1,
                                                       "criteria": {"weeks": False}}]})
    _write(sd / "s1_exits.json", {"set_at": "2026-11-06T06:05:00+00:00", "levels": {
        "UNIUSDT": {"side": -1, "entry": 5.0, "stop": 6.0, "take": 4.0, "sigma_w": 0.1, "notional": -20.0, "qty": -4.0},
        "WLDUSDT": {"side": -1, "entry": 1.0, "stop": 1.2, "take": 0.8, "sigma_w": 0.1, "notional": -10.0, "qty": -10.0}},
        "orders": {"UNIUSDT": {"stop": {"trigger_price": "6"}, "take": {"trigger_price": "4"}}},
        "monitor_only": ["WLDUSDT"], "orders_failed": {}, "done": {"WLDUSDT": {"kind": "take", "mark": 0.79}}})
    _write(sd / "s4_events.json", {"events": {"NEWUSDT": {"symbol": "NEWUSDT", "kind": "futures_launch", "status": "OPEN",
                                                         "entry_day": "2026-11-08", "exit_day": "2026-11-29"}}})
    _lines(sd / "s4_runs.jsonl", [{"at": "2026-11-09T01:15:00+00:00", "result": "OK", "blockers": []}])
    _lines(sd / "routes.jsonl", [{"at": "2026-11-09T01:00:00+00:00", "result": "ok", "direct_ok": 3, "direct_fail": 1},
                                 {"at": "2026-11-09T01:05:00+00:00", "result": "failed", "direct_fail": 4,
                                  "fallback_fail": 4}])
    body = client.get("/api/experimental/mainnet/strategies").json()
    by_id = {s["id"]: s for s in body["strategies"]}
    assert {"S1", "S2", "S4"} <= set(by_id) and body["trading_authority"] is False
    assert by_id["S1"]["virtual"]["cum_pnl_usdt"] == -2.5 and by_id["S1"]["ladder"]["verdict"] == "OBSERVING"
    assert by_id["S2"]["tier"] == 1 and by_id["S2"]["active_from"] == "2026-11-16"
    levels = {lv["symbol"]: lv for lv in body["exits"]["levels"]}
    assert (levels["UNIUSDT"]["mode"], levels["UNIUSDT"]["state"]) == ("exchange", "open")
    assert (levels["WLDUSDT"]["mode"], levels["WLDUSDT"]["state"]) == ("monitor", "take")
    assert body["s4"]["events"][0]["symbol"] == "NEWUSDT" and body["s4"]["last_run"]["result"] == "OK"
    assert body["routes"]["runs"] == 2 and body["routes"]["failed_runs"] == 1
    assert body["routes"]["direct_fail"] == 5 and body["routes"]["fallback_fail"] == 4
    empty = client.get("/api/experimental/demo/strategies").json()  # nothing written: missing, never invented
    assert empty["exits"] is None and empty["s4"]["events"] == [] and empty["routes"]["runs"] == 0
