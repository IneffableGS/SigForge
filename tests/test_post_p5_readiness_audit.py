"""Offline tests for the Post-P5 Production Readiness Audit runner."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

spec = importlib.util.spec_from_file_location(
    "post_p5_readiness_audit", ROOT / "scripts" / "post_p5_readiness_audit.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_audit_requires_seven_qualifying_days(tmp_path):
    state = {
        "status": "P5_IN_PROGRESS",
        "qualifying_days": ["2026-08-28", "2026-08-29"],
        "failed_days": [],
        "missing_days": [],
    }
    out = mod.audit_p5(state)
    assert out["verdict"] == "INCOMPLETE"
    assert out["qualifying_count"] == 2


def test_audit_fails_closed_on_failed_or_missing_day(tmp_path):
    state = {
        "status": "P5_IN_PROGRESS",
        "qualifying_days": ["2026-08-28"],
        "failed_days": ["2026-08-29"],
        "missing_days": [],
    }
    out = mod.audit_p5(state)
    assert out["verdict"] == "FAIL_CLOSED"


def test_audit_passes_with_seven_clean_days(tmp_path):
    state = {
        "status": "P5_PASS",
        "qualifying_days": [f"2026-08-{d:02d}" for d in range(28, 32)]
        + ["2026-09-01", "2026-09-02", "2026-09-03"],
        "failed_days": [],
        "missing_days": [],
    }
    out = mod.audit_p5(state)
    assert out["verdict"] == "READY"
    assert out["qualifying_count"] == 7


def test_audit_writes_evidence_json(tmp_path):
    state = {
        "status": "P5_PASS",
        "qualifying_days": [f"2026-08-{d:02d}" for d in range(28, 32)]
        + ["2026-09-01", "2026-09-02", "2026-09-03"],
        "failed_days": [],
        "missing_days": [],
    }
    out_path = tmp_path / "audit.json"
    result = mod.audit_p5(state, out_path=out_path)
    assert out_path.exists()
    assert json.loads(out_path.read_text(encoding="utf-8"))["verdict"] == result["verdict"]
