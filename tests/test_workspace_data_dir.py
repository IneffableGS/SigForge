"""Operations pages read the workspace data directory, where the scheduled jobs write (experimental trader,
account events, notifications, research), not the trading runtime's own store: the service runs
``serve-trading --data-dir data/soak_demo`` while those jobs write under ``data/``."""
from __future__ import annotations

import argparse
import json

from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.layer7_evolution.research import weekly_discovery as wd

KEY = {"X-API-Key": "k"}


def _client(tmp_path):
    workspace = tmp_path / "workspace"
    sf = build_paper_app(data_dir=tmp_path / "runtime", static_data=True, with_execution=False)
    app = create_app(sf, api_key="k")
    app.state.workspace_data_dir = workspace
    return TestClient(app), workspace


def _write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")


def test_research_screening_reads_the_workspace(tmp_path):
    client, ws = _client(tmp_path)
    _write(ws / "research" / "single_evaluations" / "status.json",
           {"units": [{"unit_id": "H-FUND-4H", "state": "WAITING", "progress": 58, "required": 360}]})
    assert [u["unit_id"] for u in client.get("/api/research/screening").json()["units"]] == ["H-FUND-4H"]


def test_a_candidate_decision_is_written_into_the_workspace(tmp_path):
    client, ws = _client(tmp_path)
    screen = {"batch_id": "DISCOVERY-WEEKLY-20261108", "passed": True, "status": "OK", "n_periods": 300}
    path = ws / "research" / "discovery" / "candidates.json"
    _write(path, {"candidates": {"MOM-28D-1W": {"candidate_id": "MOM-28D-1W", "factor": "ret_28d", "panel": "1w",
                                                "direction": "long", "status": wd.STATUS_PENDING, "screens": [screen],
                                                "latest": screen}}})
    response = client.post("/api/research/candidates/MOM-28D-1W/decline",
                           json={"confirm": "MOM-28D-1W", "approved_by": "IneffableGS"}, headers=KEY)
    assert response.status_code == 200, response.text
    assert json.loads(path.read_text(encoding="utf-8"))["candidates"]["MOM-28D-1W"]["status"] == wd.STATUS_DECLINED


def test_alert_history_reads_the_workspace(tmp_path):
    client, ws = _client(tmp_path)
    _write(ws / "notifications" / "events.jsonl", json.dumps(
        {"recorded_at": "2026-11-09T00:45:00+00:00", "event_type": "experimental_live.summary",
         "state": "rebalance_done", "human_priority": "P2", "delivered": True, "title": "调仓完成"}) + "\n")
    assert client.get("/api/notifications/history", headers=KEY).json()["total"] == 1


def test_the_experimental_page_reads_the_workspace(tmp_path):
    client, ws = _client(tmp_path)
    _write(ws / "experimental_live" / "demo" / "status.json",
           {"at": "2026-11-05T01:52:40+00:00", "env": "demo", "pnl_usdt": 0.19, "stopped": False, "positions": []})
    accounts = {a["env"]: a for a in client.get("/api/experimental/overview", headers=KEY).json()["accounts"]}
    assert accounts["demo"]["status"]["pnl_usdt"] == 0.19


def test_without_a_workspace_the_app_data_dir_is_used(tmp_path):
    sf = build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)
    client = TestClient(create_app(sf, api_key="k"))  # `serve`: one data dir for both
    _write(tmp_path / "data" / "research" / "single_evaluations" / "status.json",
           {"units": [{"unit_id": "H-XREV-4H", "state": "WAITING"}]})
    assert [u["unit_id"] for u in client.get("/api/research/screening").json()["units"]] == ["H-XREV-4H"]


def test_serve_trading_defaults_the_workspace_to_data():
    from sigforge.cli import analysis

    parser = argparse.ArgumentParser()
    analysis.register_parsers(parser.add_subparsers(dest="command"))
    args = parser.parse_args(["serve-trading", "--env", "demo", "--data-dir", "data/soak_demo"])
    assert args.workspace_data_dir == "data" and args.data_dir == "data/soak_demo"


def test_serve_trading_puts_the_workspace_on_the_app_it_serves(monkeypatch, tmp_path):
    from pathlib import Path
    from types import SimpleNamespace

    import uvicorn

    import sigforge.cli.analysis as ca

    served = []
    monkeypatch.setattr(ca, "_serve_trading_validate", lambda cfg, mode: None)
    monkeypatch.setattr("sigforge.application.factory.build_app", lambda *a, **k: SimpleNamespace(
        data_dir=tmp_path / "runtime", mode="testnet", settings=SimpleNamespace(profile_role="research")))
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: served.append(app))
    args = SimpleNamespace(config_dir="config/soak_demo", data_dir=str(tmp_path / "runtime"), env="demo", mode=None,
                           host="127.0.0.1", port=8123, watch=False, confirm_live=False,
                           workspace_data_dir=str(tmp_path / "workspace"))
    assert ca.cmd_serve_trading(args) == 0
    assert served[0].state.workspace_data_dir == Path(tmp_path / "workspace")
