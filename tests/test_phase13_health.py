"""Hermetic tests for the read-only Phase 13 watchdog (scripts/phase13_health.py)."""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "phase13_health.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("phase13_health", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def mod():
    return _load_module()


def _now():
    return datetime.now(timezone.utc)


def _write_ndjson(path: Path, records: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r, default=str) for r in records) + "\n", encoding="utf-8")


def _mock_env(monkeypatch, mod) -> None:
    monkeypatch.setattr(mod, "_phase10_hashes", lambda *a, **k: [])
    monkeypatch.setattr(mod, "_universe_fingerprint", lambda *a, **k: "fp")
    monkeypatch.setattr(mod, "_panel_counts", lambda *a, **k: {"duplicate_keys": 0, "monotonicity_ok": True})
    monkeypatch.setattr(mod, "_canonical_mtimes", lambda *a, **k: {})


def test_healthy_exit0_and_report(tmp_path, mod, monkeypatch):
    status = tmp_path / "phase13_accumulation_status.json"
    status.write_text(json.dumps({
        "run_timestamp": _now().isoformat(), "latest_closed_bar": _now().isoformat(),
        "post_approval_ts_count": 0, "phase10_hash_status": "MATCH",
        "universe_fingerprint": "fp", "readiness": "NOT_READY",
    }), encoding="utf-8")
    log = tmp_path / "phase13_accumulation.ndjson"
    _write_ndjson(log, [{"run_timestamp": _now().isoformat(), "exit_code": 0}])
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": True, "state": "Ready", "action": "phase13_accumulate.py"})
    _mock_env(monkeypatch, mod)
    rc = mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"])
    assert rc == 0
    reports = list((tmp_path / "watchdog").glob("health-*.json"))
    assert len(reports) == 1


def test_stale_heartbeat_alert(tmp_path, mod, monkeypatch):
    old = (_now() - timedelta(hours=48)).isoformat()
    log = tmp_path / "phase13_accumulation.ndjson"
    _write_ndjson(log, [{"run_timestamp": old, "exit_code": 0}])
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": True, "state": "Ready", "action": "phase13_accumulate.py"})
    _mock_env(monkeypatch, mod)
    rc = mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"])
    assert rc == 3


def test_consecutive_exit2_warning_then_alert(tmp_path, mod, monkeypatch):
    now = _now().isoformat()
    recs = [{"run_timestamp": now, "exit_code": 2}] * 3
    _write_ndjson(tmp_path / "phase13_accumulation.ndjson", recs)
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": True, "state": "Ready", "action": "phase13_accumulate.py"})
    _mock_env(monkeypatch, mod)
    assert mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"]) == 2
    recs = [{"run_timestamp": now, "exit_code": 2}] * 6
    _write_ndjson(tmp_path / "phase13_accumulation.ndjson", recs)
    assert mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"]) == 3


def test_phase10_hash_mismatch_alert(tmp_path, mod, monkeypatch):
    status = tmp_path / "phase13_accumulation_status.json"
    status.write_text(json.dumps({"run_timestamp": _now().isoformat()}), encoding="utf-8")
    _write_ndjson(tmp_path / "phase13_accumulation.ndjson", [{"run_timestamp": _now().isoformat(), "exit_code": 0}])
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": True, "state": "Ready", "action": "phase13_accumulate.py"})
    monkeypatch.setattr(mod, "_phase10_hashes", lambda *a, **k: [("phase10_r1/sigforge_evaluation.db", "deadbeef")])
    monkeypatch.setattr(mod, "_universe_fingerprint", lambda *a, **k: "fp")
    monkeypatch.setattr(mod, "_panel_counts", lambda *a, **k: {"duplicate_keys": 0, "monotonicity_ok": True})
    monkeypatch.setattr(mod, "_canonical_mtimes", lambda *a, **k: {})
    rc = mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"])
    assert rc == 3


def test_task_missing_alert(tmp_path, mod, monkeypatch):
    _write_ndjson(tmp_path / "phase13_accumulation.ndjson", [{"run_timestamp": _now().isoformat(), "exit_code": 0}])
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": False})
    _mock_env(monkeypatch, mod)
    assert mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"]) == 3


def test_task_action_tampered_alert(tmp_path, mod, monkeypatch):
    _write_ndjson(tmp_path / "phase13_accumulation.ndjson", [{"run_timestamp": _now().isoformat(), "exit_code": 0}])
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": True, "state": "Ready", "action": "sf alpha cycle advance"})
    _mock_env(monkeypatch, mod)
    assert mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"]) == 3


def test_watchdog_does_not_repair_or_call_accumulate(mod):
    src = Path(MODULE_PATH).read_text(encoding="utf-8")
    assert "import phase13_accumulate" not in src
    assert "runpy" not in src
    assert "importlib.util" not in src
    assert "mode=ro" in src  # DB access is strictly read-only
    assert "state.json" in src  # the only writes are its own report/state dir
