"""Offline tests for the OI/basis capability CLI (fixture-only)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location(
    "official_metrics_capability_run",
    ROOT / "scripts" / "official_metrics_capability_run.py",
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Golden fingerprint of the deterministic fixture (verified across 3 runs
# spanning second boundaries after the fixed ZIP serialization; hard-coded,
# never regenerated to make the test pass).
GOLDEN_FIXTURE_FINGERPRINT = (
    "9d3e339a5246d437802a394fac4e76320e415bf53cab434df8de41590aa82535"
)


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
    assert ev1["fingerprint"] == GOLDEN_FIXTURE_FINGERPRINT

    # deterministic: same fixture input -> same fingerprint, even across a
    # second boundary (fixture ZIP serialization must be fully deterministic).
    out2 = tmp_path / "evidence2.json"
    time.sleep(1.1)
    r2 = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "official_metrics_capability_run.py"),
         "--fixture-only", "--out", str(out2), "--root", str(tmp_path / "data2")],
        capture_output=True, text=True, cwd=ROOT,
    )
    assert r2.returncode == 0, r2.stderr
    ev2 = json.loads(out2.read_text(encoding="utf-8"))
    assert ev1["fingerprint"] == ev2["fingerprint"]
    assert ev2["fingerprint"] == GOLDEN_FIXTURE_FINGERPRINT


def test_fixture_zip_bytes_deterministic_across_seconds(tmp_path):
    """Same logical fixture must produce byte-identical ZIPs across seconds."""
    import hashlib

    rel = "data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-01-01.zip"
    content = "create_time,symbol,sum_open_interest\n1,BTCUSDT,1000\n"
    mod._write_fixture_zip(tmp_path / "r1", rel, content)
    time.sleep(1.1)
    mod._write_fixture_zip(tmp_path / "r2", rel, content)
    b1 = (tmp_path / "r1" / "zips" / rel).read_bytes()
    b2 = (tmp_path / "r2" / "zips" / rel).read_bytes()
    assert b1 == b2
    assert hashlib.sha256(b1).hexdigest() == hashlib.sha256(b2).hexdigest()
