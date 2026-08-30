from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


def _daily(ts: str) -> dict:
    return {
        "passed": True,
        "truth_verified": True,
        "recovery_state": "synced",
        "venue_ready": True,
        "flat_verified": True,
        "approvals_created": 0,
        "orders_placed": 0,
        "safety_state": "normal",
        "ts": ts,
    }


def _build_verifier_tree(tmp_path: Path) -> Path:
    """REPO = tmp_path; EVIDENCE_DIR = tmp_path/repo/audits/2026-08-28-p5-continuity."""
    evidence = tmp_path / "repo" / "audits" / "2026-08-28-p5-continuity"
    soak = tmp_path / "pilot_data" / "pilot"
    evidence.mkdir(parents=True)
    soak.mkdir(parents=True)
    shutil.copy(
        Path("docs/audits/2026-08-28-p5-continuity/verifier.py"),
        evidence / "verifier.py",
    )
    anchor = "2026-08-28T14:43:25.630246+00:00"
    chain = [
        "2026-08-28",
        "2026-08-29",
        "2026-08-30",
        "2026-08-31",
        "2026-09-01",
        "2026-09-02",
        "2026-09-03",
    ]
    state = {
        "status": "P5_PASS",
        "day0_utc": "2026-08-28",
        "day0_anchor_ts_utc": anchor,
        "completion_target_utc": "2026-09-04T14:43:25.630246+00:00",
        "chain_days_utc": chain,
        "qualifying_days": chain,
        "pending_days": [],
        "failed_days": [],
        "missing_days": [],
    }
    (evidence / "p5_continuity_state.json").write_text(
        json.dumps(state, sort_keys=True), encoding="utf-8"
    )
    (evidence / "day0_daily_check_20260828T144325Z.json").write_text(
        json.dumps(_daily(anchor), sort_keys=True), encoding="utf-8"
    )
    (soak / "soak_daily_20260828T144325Z.json").write_text(
        json.dumps(_daily(anchor), sort_keys=True), encoding="utf-8"
    )
    for i, day in enumerate(chain):
        if i == 0:
            continue  # day-0 anchored file written above
        ts = f"2026-08-{28 + i:02d}T10:00:00+00:00"
        (soak / f"soak_daily_{day.replace('-', '')}T100000Z.json").write_text(
            json.dumps(_daily(ts), sort_keys=True), encoding="utf-8"
        )
    return tmp_path


def test_verifier_passes_on_full_7day_chain(tmp_path: Path) -> None:
    root = _build_verifier_tree(tmp_path)
    proc = subprocess.run(
        [sys.executable, "repo/audits/2026-08-28-p5-continuity/verifier.py"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    report_path = (
        root
        / "repo"
        / "audits"
        / "2026-08-28-p5-continuity"
        / "verify_report.json"
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["verdict"] == "PASS"


def test_verifier_fails_on_day0_mismatch(tmp_path: Path) -> None:
    root = _build_verifier_tree(tmp_path)
    ev = root / "repo" / "audits" / "2026-08-28-p5-continuity"
    day0_path = ev / "day0_daily_check_20260828T144325Z.json"
    doc = json.loads(day0_path.read_text(encoding="utf-8"))
    doc["ts"] = "2026-08-29T00:00:00+00:00"
    day0_path.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "repo/audits/2026-08-28-p5-continuity/verifier.py"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 1
