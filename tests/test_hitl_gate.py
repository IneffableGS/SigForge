"""Sprint 4 Commit 1: Small-Live HITL Gate (read-only, fail-closed)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from sigforge.application.hitl_gate import run_hitl_gate
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.persistence.repository import Repository
from tests.conftest import seed_execution_truth_ok, seed_safety_normal


def _ok_preflight(app, symbol, profile):
    return SimpleNamespace(ok=True)


def _fail_preflight(app, symbol, profile):
    return SimpleNamespace(ok=False)


def _app(tmp_path, config="small_live"):
    from sigforge.application.factory import build_app

    config_dir = Path(__file__).resolve().parents[1] / "config" / config
    return build_app("paper", config_dir=str(config_dir), data_dir=str(tmp_path), with_execution=True)


def _seed_repo(tmp_path) -> Repository:
    repo = Repository(tmp_path / "sigforge.db")
    seed_execution_truth_ok(repo)
    seed_safety_normal(repo)
    return repo


def test_gate_ready_when_all_ok(tmp_path) -> None:
    app = _app(tmp_path)
    _seed_repo(tmp_path)
    verdict = run_hitl_gate(app, heartbeat_path=None, preflight_runner=_ok_preflight)
    assert verdict.verdict == "READY"
    assert verdict.reasons == ()


def test_gate_blocks_on_preflight_fail(tmp_path) -> None:
    app = _app(tmp_path)
    _seed_repo(tmp_path)
    verdict = run_hitl_gate(app, heartbeat_path=None, preflight_runner=_fail_preflight)
    assert verdict.verdict == "BLOCKED"
    assert any("preflight" in r for r in verdict.reasons)


def test_gate_blocks_on_readiness_fail(tmp_path) -> None:
    app = _app(tmp_path, config="soak_demo")  # force_open=true -> readiness fail
    _seed_repo(tmp_path)
    verdict = run_hitl_gate(app, heartbeat_path=None, preflight_runner=_ok_preflight)
    assert verdict.verdict == "BLOCKED"
    assert any("readiness" in r for r in verdict.reasons)


def test_gate_blocks_on_unverified_truth(tmp_path) -> None:
    app = _app(tmp_path)
    verdict = run_hitl_gate(app, heartbeat_path=None, preflight_runner=_ok_preflight)
    assert verdict.verdict == "BLOCKED"
    assert any("truth" in r for r in verdict.reasons)


def test_gate_blocks_on_pending_approval(tmp_path) -> None:
    app = _app(tmp_path)
    repo = _seed_repo(tmp_path)
    with sqlite3.connect(repo.db_path) as con:
        con.execute(
            "INSERT INTO pending_approvals (approval_id, intent_json, status, created_at)"
            " VALUES ('appr-test', '{}', 'pending', '2026-08-09T00:00:00Z')"
        )
        con.commit()
    verdict = run_hitl_gate(app, heartbeat_path=None, preflight_runner=_ok_preflight)
    assert verdict.verdict == "BLOCKED"
    assert any("pending approval" in r for r in verdict.reasons)


def test_gate_verdict_dict_has_boundary_statement(tmp_path) -> None:
    app = _app(tmp_path)
    _seed_repo(tmp_path)
    verdict = run_hitl_gate(app, heartbeat_path=None, preflight_runner=_ok_preflight)
    payload = verdict.to_dict()
    assert payload["verdict"] == "READY"
    assert "trade-confirm" in payload["human_approval_boundary"]


def test_cli_hitl_gate_fail_closed_and_check_fills_annex(tmp_path, capsys, monkeypatch) -> None:
    from sigforge.application import hitl_gate as hitl_mod
    from sigforge.cli import admin as admin_mod

    monkeypatch.setattr(hitl_mod, "_default_preflight", _ok_preflight)
    config_dir = str(Path(__file__).resolve().parents[1] / "config" / "small_live")
    rc = admin_mod.cmd_hitl_gate(
        SimpleNamespace(
            config_dir=config_dir,
            data_dir=str(tmp_path),
            symbol="BTC/USDT",
            check_fills=True,
            json=True,
        )
    )
    assert rc == 1  # fail-closed: unverified truth / no heartbeat -> BLOCKED
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == "BLOCKED"
    assert payload["evidence"]["status"] == "NO_LIVE_FILLS_YET"
    assert payload["evidence"]["verdict_impact"] == "none"


def test_cli_hitl_gate_ready_with_seeded_state(tmp_path, capsys, monkeypatch) -> None:
    from sigforge.application import hitl_gate as hitl_mod
    from sigforge.cli import admin as admin_mod

    monkeypatch.setattr(hitl_mod, "_default_preflight", _ok_preflight)
    _seed_repo(tmp_path)
    hb = tmp_path / "health" / "sigforge_heartbeat.json"
    hb.parent.mkdir(parents=True)
    hb.write_text("{}", encoding="utf-8")
    config_dir = str(Path(__file__).resolve().parents[1] / "config" / "small_live")
    rc = admin_mod.cmd_hitl_gate(
        SimpleNamespace(
            config_dir=config_dir,
            data_dir=str(tmp_path),
            symbol="BTC/USDT",
            check_fills=False,
            json=True,
        )
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == "READY"
