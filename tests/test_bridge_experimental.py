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
    assert body["ladder_generated_at"] is None  # the seeded ladder report carries no time: missing, never invented
    empty = client.get("/api/experimental/demo/strategies").json()  # nothing written: missing, never invented
    assert empty["exits"] is None and empty["s4"]["events"] == [] and empty["routes"]["runs"] == 0
    assert empty["ladder_generated_at"] is None


def test_each_strategy_carries_its_kind_evidence_expectation_and_risk_parameters_from_the_scope(tmp_path):
    # The strategy page links research to the running book: what each strategy is, where its evidence is, the
    # expectation the ladder measures it against and its own risk parameters, all copied from the signed scope.
    client, data_dir = _client(tmp_path)
    _write(data_dir / "experimental_live" / "mainnet" / "ladder_report.json",
           {"generated_at": "2026-11-09T02:11:29+00:00", "strategies": []})
    body = client.get("/api/experimental/mainnet/strategies").json()
    assert body["ladder_generated_at"] == "2026-11-09T02:11:29+00:00"
    by_id = {s["id"]: s for s in body["strategies"]}
    s1, s2, s4 = by_id["S1"], by_id["S2"], by_id["S4"]
    assert (s1["kind"], s2["kind"], s4["kind"]) == ("weekly_book", "weekly_book", "event")
    assert s1["evidence"] is None  # the scope gives S1 no evidence path: missing, never invented
    assert s2["evidence"].startswith("config/research/incubation/")
    assert s1["rule"] == "S1-COUNCIL-LOWVOL-1W"
    assert s1["expectation"] is None  # DG-2 (CHG-2026-12-004): obsolete crypto_index_20 expectation cleared
    assert s1["exits"]["legs"] == "short" and s1["exits"]["stop_sigma"] == 2.0
    assert s1["exits"]["exchange_environments"] == ["mainnet"]
    assert s2["exits"] is None and s2["target_annual_vol"] == 0.25 and s2["max_gross_usdt"] == 240.0
    assert s2["requires_demo_promotable"] == ["mainnet"]
    assert s4["event"]["hold_days"] == 21 and s4["event"]["max_concurrent"] == 6
    assert s4["expectation"]["event_return"] == 0.0307 and s4["expectation"]["weekly_return"] is None
    assert "funded" not in s4["event"]  # the owner's funding record stays in the scope file
    assert s1["gross_cap_usdt"] == 110.0 and s1["environments"] == ["demo", "mainnet"]


def test_the_overview_carries_the_unattended_envelope_and_the_stop_markers(tmp_path):
    client, data_dir = _client(tmp_path)
    _seed(data_dir)
    sd = data_dir / "experimental_live" / "demo"
    (sd / "STOP_UNATTENDED").write_text("2 unattended failures in a row", encoding="utf-8")
    _write(sd / "monitor_health.json", {"consecutive_failures": 1, "last_ok_at": "2026-11-10T12:28:53+00:00",
                                        "last_error": "VENUE_UNREACHABLE"})
    body = client.get("/api/experimental/overview").json()
    scope = body["scope"]
    assert scope["mainnet_unattended"] is True and scope["max_run_orders"] == 40
    assert scope["max_run_notional_usdt"] == 240.0 and scope["max_price_deviation"] == 0.15
    assert scope["consecutive_failure_limit"] == 2 and scope["monitor_max_age_minutes"] == 30
    assert scope["warning_loss_usdt"] == 20.0 and scope["plan_ttl_minutes"] == 120
    accounts = {a["env"]: a for a in body["accounts"]}
    demo, mainnet = accounts["demo"], accounts["mainnet"]
    assert demo["stop_unattended_file"] is True and demo["stop_s4_file"] is False
    assert demo["monitor_health"]["consecutive_failures"] == 1
    assert mainnet["stop_unattended_file"] is False and mainnet["monitor_health"] is None


def _fills_db(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE fills (symbol TEXT, trade_id TEXT, order_id TEXT, client_order_id TEXT, side TEXT, "
                     "position_side TEXT, qty TEXT, price TEXT, commission TEXT, commission_asset TEXT, maker INTEGER, "
                     "realized_pnl TEXT, trade_ms INTEGER, source TEXT, received_at TEXT, "
                     "PRIMARY KEY (symbol, trade_id))")
        conn.executemany("INSERT INTO fills VALUES (?, ?, ?, ?, ?, 'BOTH', ?, ?, ?, ?, 0, ?, ?, 'stream', 'x')", rows)


def test_attribution_splits_the_real_fills_by_book_and_contract(tmp_path):
    # Owner 2026-11-10: "「交易归因」这一页为什么都没有数据？" -- it read the production chain's ledger, which has no
    # fills; the trader's real fills are attributed here (CHG-2026-11-063).
    client, data_dir = _client(tmp_path)
    sd = data_dir / "experimental_live" / "mainnet"
    _lines(sd / "ledger.jsonl", [
        {"at": "2026-11-09T02:11:00+00:00", "client_order_id": "sfx-202611090211-0",
         "order": {"symbol": "SOLUSDT", "side": "BUY", "quantity": "0.2"}, "ack": {"status": "FILLED", "orderId": 11}},
        {"at": "2026-11-09T02:11:01+00:00", "client_order_id": "sfx-s4202611090915-0",
         "order": {"symbol": "NEWUSDT", "side": "SELL", "quantity": "10"}, "ack": {"status": "FILLED", "orderId": 12}},
        {"at": "2026-11-09T02:11:02+00:00", "client_order_id": "sfx-202611090211-1",
         "order": {"symbol": "UNIUSDT", "side": "SELL", "quantity": "1"}, "ack": {"status": "FILLED", "orderId": 13}}])
    _fills_db(data_dir / "account_events" / "mainnet" / "account_events.db", [
        # symbol, trade_id, order_id, client_order_id, side, qty, price, commission, asset, realized_pnl, trade_ms
        ("SOLUSDT", "1", "11", "sfx-202611090211-0", "BUY", "0.2", "100", "0.01", "USDT", "0", 1_794_000_000_000),
        ("SOLUSDT", "2", "21", "sfx-x202611100101-0", "SELL", "0.2", "110", "0.011", "USDT", "2.0", 1_794_100_000_000),
        ("NEWUSDT", "3", "12", "sfx-s4202611090915-0", "SELL", "10", "1", "0.004", "USDT", "0", 1_794_000_100_000),
        ("UNIUSDT", "4", "13", "", "SELL", "1", "7", "0.003", "USDT", "-0.5", 1_794_000_200_000),  # REST backfill
        ("BTCUSDT", "5", "99", "web_abc", "BUY", "0.001", "70000", "0.00001", "BNB", "0", 1_794_000_300_000),
    ])
    body = client.get("/api/experimental/mainnet/attribution").json()
    assert body["trading_authority"] is False and body["env"] == "mainnet"
    totals = body["totals"]
    assert totals["fills"] == 5 and totals["realized_pnl_usdt"] == 1.5
    assert totals["fees_usdt"] == 0.028 and totals["other_fee_fills"] == 1 and totals["net_usdt"] == 1.472
    books = {b["book"]: b for b in body["by_book"]}
    assert books["weekly_book"]["fills"] == 3 and books["weekly_book"]["realized_pnl_usdt"] == 1.5
    assert books["event"]["symbols"] == ["NEWUSDT"] and books["other"]["symbols"] == ["BTCUSDT"]
    rows = {r["symbol"]: r for r in body["by_symbol"]}
    assert rows["UNIUSDT"]["book"] == "weekly_book"  # no client id: tied to the ledger by the exchange order id
    assert rows["SOLUSDT"]["net_usdt"] == round(2.0 - 0.021, 6) and rows["SOLUSDT"]["notional_usdt"] == 42.0
    assert body["by_symbol"][0]["symbol"] == "SOLUSDT"  # largest absolute net first
    assert body["since_ms"] == 1_794_000_000_000 and body["until_ms"] == 1_794_100_000_000
    empty = client.get("/api/experimental/demo/attribution").json()  # no journal: missing, never invented
    assert empty["totals"] is None and empty["by_symbol"] == [] and empty["by_book"] == []


def test_the_overview_names_the_kill_switch_the_trader_obeys_and_its_last_reading(tmp_path):
    # CHG-2026-11-064: which store's Kill Switch stops new risk, and what the trader last read there
    client, data_dir = _client(tmp_path)
    _seed(data_dir)
    sd = data_dir / "experimental_live" / "demo"
    status = json.loads((sd / "status.json").read_text(encoding="utf-8"))
    status["kill_switch"] = {"state": "stopped", "detail": "state halted", "store": "D:/SigForge/data/soak_demo/sigforge.db",
                             "read_at": "2026-11-11T01:00:00+00:00"}
    _write(sd / "status.json", status)
    body = client.get("/api/experimental/overview").json()
    assert body["scope"]["kill_switch"]["store"] == "data/soak_demo/sigforge.db"
    assert body["scope"]["kill_switch"]["on_unreadable"] == "no_new_risk"
    demo = {a["env"]: a for a in body["accounts"]}["demo"]
    assert demo["status"]["kill_switch"]["state"] == "stopped"
    assert demo["liquidation_risk"]["scope_leverage"] == 3
    assert demo["liquidation_risk"]["positions_count"] == 1
    strat_body = client.get("/api/experimental/demo/strategies").json()
    assert strat_body["liquidation_risk"]["positions_count"] == 1
    assert "rebalance_drift" in strat_body


def test_orders_and_runs_include_realized_pnl_and_net_pnl(tmp_path):
    client, data_dir = _client(tmp_path)
    _seed(data_dir)
    sd = data_dir / "experimental_live" / "mainnet"
    sd.mkdir(parents=True, exist_ok=True)
    _lines(sd / "ledger.jsonl", [{
        "at": "2026-11-11T00:00:00+00:00",
        "client_order_id": "sfx-planpnl-0",
        "order": {"symbol": "ETHUSDT", "side": "SELL", "quantity": "1.0"},
        "ack": {"orderId": 777, "status": "FILLED", "executedQty": "1.0", "avgPrice": "3000"},
    }])
    _lines(sd / "unattended_runs.jsonl", [{
        "plan_id": "planpnl",
        "at": "2026-11-11T00:00:00+00:00",
        "orders_submitted": 1,
        "outcomes": [{"client_order_id": "sfx-planpnl-0", "symbol": "ETHUSDT", "status": "FILLED"}],
    }])
    _fills_db(data_dir / "account_events" / "mainnet" / "account_events.db", [
        ("ETHUSDT", "901", "777", "sfx-planpnl-0", "SELL", "1.0", "3000", "1.2", "USDT", "18.7", 1_794_355_200_000),
    ])
    orders = client.get("/api/experimental/mainnet/orders").json()["orders"]
    order_row = next(o for o in orders if o["client_order_id"] == "sfx-planpnl-0")
    assert order_row["realized_pnl_usdt"] == pytest.approx(18.7)
    assert order_row["fee_usdt"] == pytest.approx(1.2)
    assert order_row["net_pnl_usdt"] == pytest.approx(17.5)

    runs_body = client.get("/api/experimental/mainnet/runs").json()
    run_row = next(r for r in runs_body["runs"] if r["plan_id"] == "planpnl")
    assert run_row["realized_pnl_usdt"] == pytest.approx(18.7)
    assert run_row["fee_usdt"] == pytest.approx(1.2)
    assert run_row["net_pnl_usdt"] == pytest.approx(17.5)
