"""The weekly ladder report script and its daily-report lines (CHG-2026-11-033): it reads the signed scope's
strategies, each strategy's virtual history, the unattended runs and the fills of the executed plans."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 7, 1, 0, tzinfo=timezone.utc)


def _script():
    spec = importlib.util.spec_from_file_location("ladder_report", ROOT / "scripts" / "ops" / "ladder_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _seed(data: Path, env: str = "demo"):
    sd = data / "experimental_live" / env
    (sd / "plans").mkdir(parents=True)
    hist = [{"at": f"2026-11-{d:02d}T00:45:00+00:00", "pnl_usdt": p, "cum_pnl_usdt": 0, "gross_usdt": 90}
            for d, p in ((16, 1.2), (23, -0.4), (30, 0.8))] + [{"at": "2026-12-07T00:45:00+00:00", "pnl_usdt": 0.5,
                                                                "cum_pnl_usdt": 0, "gross_usdt": 90}]
    last = "2026-12-07T00:45:00+00:00"
    state = {"S1": {"history": hist, "stopped": False, "targets": {}, "marks": {}, "cum_pnl_usdt": 2.1, "last_at": last},
             "S2": {"history": hist[:1], "stopped": False, "targets": {}, "marks": {}, "cum_pnl_usdt": 1.2,
                    "last_at": "2026-11-16T00:45:00+00:00"}}
    (sd / "sleeves.json").write_text(json.dumps(state), encoding="utf-8")
    (sd / "unattended_runs.jsonl").write_text("".join(json.dumps({"at": h["at"], "result": "OK"}) + "\n" for h in hist),
                                              encoding="utf-8")
    plan = {"plan_id": "202611160045", "orders": [{"symbol": "SOLUSDT", "side": "BUY", "quantity": "0.5", "notional_usdt": 50.0}]}
    (sd / "plans" / "202611160045.json").write_text(json.dumps(plan), encoding="utf-8")
    db = data / "account_events" / env / "account_events.db"
    db.parent.mkdir(parents=True)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE fills (symbol TEXT, trade_id TEXT, order_id TEXT, client_order_id TEXT, side TEXT, "
                     "position_side TEXT, qty TEXT, price TEXT, commission TEXT, commission_asset TEXT, maker INTEGER, "
                     "realized_pnl TEXT, trade_ms INTEGER, source TEXT, received_at TEXT)")
        conn.execute("INSERT INTO fills VALUES ('SOLUSDT','1','9','sfx-202611160045-0','BUY','BOTH','0.5','100.05','0.025',"
                     "'USDT',0,'0',0,'ws','x')")
    return sd


def test_the_report_gives_each_strategy_its_tier_criteria_and_verdict(tmp_path):
    data = tmp_path / "data"
    sd = _seed(data)
    script = _script()
    assert script.main(["--env", "demo", "--data-dir", str(data), "--now", NOW.isoformat()]) == 0
    report = json.loads((sd / "ladder_report.json").read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in report["strategies"]}
    assert rows["S1"]["tier"] == 1 and rows["S1"]["weeks"] == 4
    # UNIT-WITHDRAWAL-2026-12-03 removed the weekly expectation for S1.
    assert rows["S1"]["verdict"] == "OBSERVING"
    assert rows["S1"]["criteria"] == {"weeks": True, "operations": True, "cost": True, "returns": False}
    cost = rows["S1"]["cost"]  # 0.025 USDT on 50.025 USDT; filled 5 bps above the planned 100
    assert abs(cost["fee_bps_per_side"] - 4.9975) < 1e-3 and abs(cost["slippage_bps_per_side"] - 5.0) < 1e-6
    assert rows["S2"]["tier"] == 0 and rows["S2"]["verdict"] == "PROMOTABLE"  # two rebalances executed, none failed


def test_the_daily_report_shows_the_ladder_and_asks_for_the_transfer_when_promotable(tmp_path):
    from sigforge.notifications import daily_report as dr

    data = tmp_path / "data"
    _seed(data)
    _script().main(["--env", "demo", "--data-dir", str(data), "--now", NOW.isoformat()])
    actions: list[str] = []
    lines = [i["text"] for i in dr._ladder(data, actions)]
    assert any(line.startswith("资金阶梯（模拟环境）S1 第 1 级") and "可进级" not in line for line in lines)
    assert not any("S1" in a and "转入" in a for a in actions)
    assert any(line.startswith("资金阶梯（模拟环境）S2 第 0 级") and "可进级" in line for line in lines)
    assert any("S2" in a and "转入" in a for a in actions)


def test_the_event_strategy_is_reported_by_its_completed_events(tmp_path):
    # mainnet declares S1 and the event strategy S4 (CHG-2026-11-038)
    data = tmp_path / "data"
    sd = data / "experimental_live" / "mainnet"
    sd.mkdir(parents=True)
    events = {"AUSDT": {"status": "CLOSED", "opened_at": "2026-11-10T00:05:00+00:00"},
              "BUSDT": {"status": "GONE", "opened_at": "2026-11-12T00:05:00+00:00"},
              "CUSDT": {"status": "OPEN", "opened_at": "2026-12-01T00:05:00+00:00"},
              "DUSDT": {"status": "MISSED"}}
    (sd / "s4_events.json").write_text(json.dumps({"events": events}), encoding="utf-8")
    (sd / "status.json").write_text(json.dumps({"at": NOW.isoformat(), "strategies": {"S4": {"pnl_usdt": 1.5}}}),
                                    encoding="utf-8")
    (sd / "s4_runs.jsonl").write_text(json.dumps({"at": "2026-11-11T00:05:00+00:00", "result": "OK"}) + "\n",
                                      encoding="utf-8")
    assert _script().main(["--env", "mainnet", "--data-dir", str(data), "--now", NOW.isoformat()]) == 0
    rows = {r["id"]: r for r in json.loads((sd / "ladder_report.json").read_text(encoding="utf-8"))["strategies"]}
    s4 = rows["S4"]
    assert (s4["tier"], s4["events_completed"], s4["events_open"], s4["weeks"], s4["cum_pnl_usdt"]) == (1, 2, 1, 3, 1.5)
    assert s4["verdict"] == "OBSERVING" and s4["criteria"]["events"] is False and s4["runs_failed"] == 0


def test_the_first_execution_counts_before_any_history(tmp_path):
    data = tmp_path / "data"
    sd = _seed(data)
    state = json.loads((sd / "sleeves.json").read_text(encoding="utf-8"))
    state["S2"] = {"history": [], "stopped": False, "targets": {"TRXUSDT": -26.5}, "marks": {}, "cum_pnl_usdt": 0.0,
                   "last_at": "2026-11-05T17:01:05+00:00"}
    (sd / "sleeves.json").write_text(json.dumps(state), encoding="utf-8")
    _script().main(["--env", "demo", "--data-dir", str(data), "--now", NOW.isoformat()])
    rows = {r["id"]: r for r in json.loads((sd / "ladder_report.json").read_text(encoding="utf-8"))["strategies"]}
    assert rows["S2"]["executions"] == 1 and rows["S2"]["verdict"] == "OBSERVING"
