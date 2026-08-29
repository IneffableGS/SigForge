"""Offline tests for the restart/recovery dry-run evidence runner."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

spec = importlib.util.spec_from_file_location(
    "restart_recovery_evidence", ROOT / "scripts" / "restart_recovery_evidence.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_dry_run_reports_reconciliation_zero(tmp_path):
    out = tmp_path / "evidence.json"
    ev = mod.run_dry_recovery_evidence(root=tmp_path / "data", out=out)
    assert ev["verdict"] == "PASS"
    assert ev["reconciliation_zero"] is True
    assert ev["truth_verified"] is True
    assert "REQUIRES_SANCTIONED_LIVE_EXECUTION" in ev["note"]


def test_dry_run_writes_json(tmp_path):
    out = tmp_path / "evidence.json"
    mod.run_dry_recovery_evidence(root=tmp_path / "data", out=out)
    assert out.exists()
    assert json.loads(out.read_text(encoding="utf-8"))["mode"] == "dry_run_test_verified"
