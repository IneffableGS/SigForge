"""Offline tests for the OI/basis capability CLI (fixture-only)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_cli_fixture_only_writes_deterministic_evidence(tmp_path):
    out = tmp_path / "evidence.json"
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "official_metrics_capability_run.py"),
        "--fixture-only",
        "--out",
        str(out),
        "--root",
        str(tmp_path / "data"),
    ]
    r1 = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    assert r1.returncode == 0, r1.stderr
    ev1 = json.loads(out.read_text(encoding="utf-8"))
    assert ev1["verdict"] == "PASS"
    assert len(ev1["fingerprint"]) == 64

    # deterministic: same fixture input -> same fingerprint
    out2 = tmp_path / "evidence2.json"
    r2 = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "official_metrics_capability_run.py"),
         "--fixture-only", "--out", str(out2), "--root", str(tmp_path / "data2")],
        capture_output=True, text=True, cwd=ROOT,
    )
    assert r2.returncode == 0, r2.stderr
    ev2 = json.loads(out2.read_text(encoding="utf-8"))
    assert ev1["fingerprint"] == ev2["fingerprint"]
