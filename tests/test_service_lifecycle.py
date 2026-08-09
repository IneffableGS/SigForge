"""Production Hardening Phase 2: service lifecycle + crash-drill verification."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from sigforge.runtime.service import (
    build_nssm_control_args,
    service_command_preview,
)

ROOT = Path(__file__).resolve().parents[1]


def test_nssm_control_args() -> None:
    assert build_nssm_control_args("SigForgeService", "start") == [
        "nssm",
        "start",
        "SigForgeService",
    ]
    assert build_nssm_control_args("SigForgeService", "restart") == [
        "nssm",
        "restart",
        "SigForgeService",
    ]
    assert build_nssm_control_args("SigForgeService", "remove") == [
        "nssm",
        "remove",
        "SigForgeService",
        "confirm",
    ]


def test_nssm_control_args_rejects_unknown_action() -> None:
    with pytest.raises(ValueError):
        build_nssm_control_args("SigForgeService", "explode")


def test_service_command_preview() -> None:
    assert service_command_preview("SigForgeService", "status") == (
        "nssm status SigForgeService"
    )


@pytest.mark.windows_only
def test_service_control_script_dry_run() -> None:
    script = ROOT / "scripts" / "ops" / "service_control.ps1"
    assert script.is_file()
    out = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-Action",
            "start",
            "-WhatIf",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    joined = (out.stdout or "") + (out.stderr or "")
    assert out.returncode == 0, joined
    assert "[DRY-RUN] nssm start SigForgeService" in joined


@pytest.mark.windows_only
def test_install_service_dry_run_reports_idempotent_mode() -> None:
    out = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            "scripts/ops/install_service.ps1",
            "-WhatIf",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    joined = (out.stdout or "") + (out.stderr or "")
    assert out.returncode == 0, joined
    assert "mode:" in joined and "idempotent" in joined


def _load_verify_module():
    path = ROOT / "scripts" / "ops" / "crash_drill_verify.py"
    spec = importlib.util.spec_from_file_location("crash_drill_verify", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _build_state_dir(
    tmp_path,
    *,
    instance: str,
    dup_coid: bool = False,
    name: str | None = None,
):
    from sigforge.layer5_execution.submission.ledger import IntentSubmissionLedger

    data = tmp_path / (name or f"data-{instance}")
    data.mkdir(parents=True)
    health = data / "health"
    health.mkdir(parents=True)
    health.joinpath("sigforge_heartbeat.json").write_text(
        json.dumps(
            {
                "service_instance_id": instance,
                "pid": 1234,
                "last_heartbeat_at": "2026-08-07T12:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )

    ledger = IntentSubmissionLedger(data / "submission_ledger.db")
    for i, coid in enumerate(
        [f"coid-{instance}", f"coid-{instance}"] if dup_coid else [f"coid-{instance}"]
    ):
        con = ledger._connect()
        con.execute(
            "INSERT OR REPLACE INTO intent_submissions "
            "(intent_id, state, client_order_id, exchange_order_id, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?)",
            (
                f"intent-{instance}-{i}",
                "submitted",
                coid,
                f"ex-{i}",
                "2026-08-07T12:00:00+00:00",
                "2026-08-07T12:00:00+00:00",
            ),
        )
        con.commit()
        con.close()

    import sqlite3

    con = sqlite3.connect(data / "sigforge.db")
    con.execute(
        "CREATE TABLE IF NOT EXISTS pending_approvals "
        "(approval_id TEXT, status TEXT)"
    )
    con.execute(
        "INSERT INTO pending_approvals VALUES (?, ?)",
        ("appr-keep", "pending"),
    )
    con.execute("CREATE TABLE IF NOT EXISTS execution_fills (fill_id TEXT)")
    con.execute("INSERT INTO execution_fills VALUES (?)", ("fill-1",))
    con.execute(
        "CREATE TABLE IF NOT EXISTS positions "
        "(pos_id TEXT, symbol TEXT, size TEXT)"
    )
    con.execute(
        "INSERT INTO positions VALUES (?, ?, ?)",
        ("pos-1", "BTC/USDT", "0.001"),
    )
    con.execute("CREATE TABLE IF NOT EXISTS app_state (key TEXT, value TEXT)")
    con.execute(
        "INSERT INTO app_state VALUES (?, ?)",
        (
            "execution_truth_state",
            json.dumps(
                {"truth_verified": True, "opens_blocked": False, "error": None}
            ),
        ),
    )
    con.commit()
    con.close()
    return data


def test_crash_verify_snapshot_and_compare(tmp_path) -> None:
    mod = _load_verify_module()
    before_dir = _build_state_dir(tmp_path, instance="inst-A")
    after_dir = _build_state_dir(tmp_path, instance="inst-B", name="data-B")

    before = mod.snapshot_state(before_dir)
    after = mod.snapshot_state(after_dir)
    assert before["heartbeat"]["service_instance_id"] == "inst-A"
    assert after["heartbeat"]["service_instance_id"] == "inst-B"
    assert mod.verify_invariants(after) == []
    assert after["positions"]["count"] == 1
    assert after["positions"]["symbols"] == ["BTC/USDT"]

    result = mod.compare_snapshots(before, after)
    assert result["instance_changed"] is True
    assert result["approvals_preserved"] is True
    assert result["truth_verified_after"] is True
    assert result["violations"] == []


def test_crash_verify_detects_duplicate_client_order_id(tmp_path) -> None:
    mod = _load_verify_module()
    state_dir = _build_state_dir(tmp_path, instance="dup", dup_coid=True)
    snapshot = mod.snapshot_state(state_dir)
    violations = mod.verify_invariants(snapshot)
    assert any("duplicate client_order_id" in v for v in violations)


def test_crash_verify_detects_duplicate_position_symbol(tmp_path) -> None:
    import sqlite3

    mod = _load_verify_module()
    state_dir = _build_state_dir(tmp_path, instance="posdup")
    con = sqlite3.connect(state_dir / "sigforge.db")
    con.execute(
        "INSERT INTO positions VALUES (?, ?, ?)",
        ("pos-2", "BTC/USDT", "0.002"),
    )
    con.commit()
    con.close()
    snapshot = mod.snapshot_state(state_dir)
    violations = mod.verify_invariants(snapshot)
    assert any("duplicate position symbol" in v for v in violations)


def test_crash_verify_main_snapshot_and_gate_exit_codes(tmp_path, capsys) -> None:
    mod = _load_verify_module()
    state_dir = _build_state_dir(tmp_path, instance="inst-A")
    out_path = tmp_path / "before.json"
    assert mod.main(["--data-dir", str(state_dir), "--snapshot", "--out", str(out_path)]) == 0
    assert out_path.is_file()

    after_dir = _build_state_dir(tmp_path, instance="inst-B", name="data-B2")
    rc = mod.main(
        [
            "--data-dir",
            str(after_dir),
            "--before",
            str(out_path),
        ]
    )
    assert rc == 0

    captured = capsys.readouterr().out
    assert '"instance_changed": true' in captured

    # Same instance -> restart did not happen -> gate must fail.
    rc_same = mod.main(
        [
            "--data-dir",
            str(state_dir),
            "--before",
            str(out_path),
        ]
    )
    assert rc_same == 1


def test_install_script_waits_for_service_states() -> None:
    """P1-3: re-apply must wait for STOPPED/RUNNING (no stop/start race)."""
    text = (ROOT / "scripts" / "ops" / "install_service.ps1").read_text(
        encoding="utf-8"
    )
    assert "function Wait-ServiceStatus" in text
    assert 'Expected "Stopped"' in text
    assert 'Expected "Running"' in text
    assert "STOP_PENDING" in text
