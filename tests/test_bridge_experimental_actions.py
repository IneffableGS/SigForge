"""Owner close actions on the experimental trader from the OMS page (owner 2026-11-10: "OMS 这页实现前端点击平仓功能",
option "单个平仓 + 全部平仓"; CHG-2026-11-062). The route only runs the trader's own `close` / `flatten` commands; these
tests replace the runner, so nothing reaches a venue."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from sigforge.api import bridge_experimental_actions as actions
from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app

API_KEY = "experimental-actions-key"


@pytest.fixture()
def runner(monkeypatch):
    calls: list[list[str]] = []
    reply = {"rc": 0, "out": json.dumps({"symbol": "SOLUSDT", "excluded": True, "orders": 1, "acknowledged": 1,
                                         "plan_id": "close-20261110120000", "error": None}), "err": ""}

    def fake(args, *, timeout):
        calls.append(list(args))
        return reply["rc"], reply["out"], reply["err"]

    monkeypatch.setattr(actions, "run_trader", fake)
    return calls, reply


def _client(tmp_path):
    sf = build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key=API_KEY), headers={"X-API-Key": API_KEY})


def _close(client, env="demo", symbol="SOLUSDT", **body):
    return client.post(f"/api/experimental/{env}/positions/{symbol}/close",
                       json={"confirm": symbol, "operator": "IneffableGS", **body})


def test_a_close_needs_the_api_key(tmp_path, runner):
    client = _client(tmp_path)
    anon = TestClient(client.app)
    assert anon.post("/api/experimental/demo/positions/SOLUSDT/close",
                     json={"confirm": "SOLUSDT", "operator": "x"}).status_code == 401
    assert anon.post("/api/experimental/demo/flatten", json={"confirm": "FLATTEN", "operator": "x"}).status_code == 401
    assert runner[0] == []


def test_a_close_runs_the_trader_close_command_and_returns_its_result(tmp_path, runner):
    calls, _ = runner
    res = _close(_client(tmp_path), reason="OMS")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True and body["result"]["orders"] == 1 and body["result"]["excluded"] is True
    args = calls[0]
    assert args[:3] == ["close", "--symbol", "SOLUSDT"] and args[args.index("--env") + 1] == "demo"
    assert args[args.index("--operator") + 1] == "IneffableGS" and args[args.index("--reason") + 1] == "OMS"
    assert "--confirm-live" not in args  # demo
    assert args[args.index("--data-dir") + 1].endswith("data")


def test_mainnet_passes_confirm_live_only_after_the_operator_retyped_the_contract(tmp_path, runner):
    calls, _ = runner
    client = _client(tmp_path)
    assert client.post("/api/experimental/mainnet/positions/SOLUSDT/close",
                       json={"confirm": "ETH", "operator": "IneffableGS"}).status_code == 422
    assert calls == []
    assert client.post("/api/experimental/mainnet/positions/SOLUSDT/close",
                       json={"confirm": "sol"}).status_code == 200
    assert "--confirm-live" in calls[0]
    assert calls[0][calls[0].index("--operator") + 1] == "owner"
    assert _close(client, env="mainnet").status_code == 200
    assert "--confirm-live" in calls[1]


@pytest.mark.parametrize("path, body", [
    ("/api/experimental/demo/positions/SOLUSDT/close", {"confirm": "", "operator": "x"}),
    ("/api/experimental/demo/positions/SOLUSDT/close", {"confirm": "BTC"}),
    ("/api/experimental/demo/positions/solusdt/close", {"confirm": "solusdt", "operator": "x"}),
    ("/api/experimental/demo/positions/SOL-USDT/close", {"confirm": "SOL-USDT", "operator": "x"}),
    ("/api/experimental/demo/flatten", {"confirm": "flatten", "operator": "x"}),
    ("/api/experimental/demo/flatten", {"confirm": "FLATTEN", "operator": "  "}),
])
def test_bad_input_is_refused_before_the_trader_runs(tmp_path, runner, path, body):
    assert _client(tmp_path).post(path, json=body).status_code == 422
    assert runner[0] == []


def test_an_unknown_environment_is_404(tmp_path, runner):
    assert _close(_client(tmp_path), env="testnet").status_code == 404
    assert runner[0] == []


@pytest.mark.parametrize("rc, status", [(2, 409), (4, 409), (3, 502), (1, 500)])
def test_a_refused_or_failed_close_says_why(tmp_path, runner, rc, status):
    calls, reply = runner
    reply["rc"] = rc
    reply["out"] = json.dumps({"symbol": "SOLUSDT", "excluded": rc in (3, 4), "orders": 0, "acknowledged": 0,
                               "plan_id": None, "error": "NOT_OWNED: the trader never opened SOLUSDT in demo"})
    reply["err"] = "Traceback ..." if rc == 1 else ""
    res = _close(_client(tmp_path))
    assert res.status_code == status
    body = res.json()
    assert body["ok"] is False and body["returncode"] == rc
    assert body["detail"].startswith("NOT_OWNED") or "Traceback" in body["detail"]


def test_flatten_runs_the_trader_flatten_with_who_asked(tmp_path, runner):
    calls, reply = runner
    reply["out"] = json.dumps({"closed": 10})
    res = _client(tmp_path).post("/api/experimental/mainnet/flatten",
                                 json={"confirm": "FLATTEN", "operator": "IneffableGS"})
    assert res.status_code == 200 and res.json()["result"] == {"closed": 10}
    args = calls[0]
    assert args[0] == "flatten" and "--confirm-live" in args
    assert args[args.index("--operator") + 1] == "IneffableGS"


def test_a_trader_run_that_does_not_finish_in_time_is_a_504(tmp_path, monkeypatch):
    import subprocess

    def slow(args, *, timeout):
        raise subprocess.TimeoutExpired(cmd="experimental_trader.py", timeout=timeout)

    monkeypatch.setattr(actions, "run_trader", slow)
    res = _close(_client(tmp_path))
    assert res.status_code == 504 and res.json()["ok"] is False
