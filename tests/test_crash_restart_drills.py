"""WP-08C: crash/restart drills — real OS processes over shared SQLite.

Covered windows (WP-08 design §9):
  A. approval claimed -> crash -> restart (no duplicate execution)
  B. ledger SUBMITTING/UNKNOWN -> crash -> restart -> recovery -> one decision
  C. fill persisted -> crash -> restart (no duplicate fill)
  D. outcome/event persisted -> crash -> restart (idempotent)
  Pending persistence -> confirm after restart executes exactly once
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from tests.crash_drill_helpers import build_intent, build_pipeline

ROOT = Path(__file__).resolve().parents[1]


def _child(args: list[str], *, expect_crash: bool = False) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-m", "tests.crash_drill_helpers", *args],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(ROOT),
    )
    out = (proc.stdout or "").strip()
    if expect_crash:
        assert proc.returncode != 0, f"expected crash, got rc=0: {out}"
    else:
        assert proc.returncode == 0, f"rc={proc.returncode}: {out}\n{proc.stderr}"
    return proc.returncode, out


def test_window_a_approval_crash_no_duplicate(tmp_path) -> None:
    db = tmp_path / "sigforge.db"
    data_dir = tmp_path
    pipe, _ex, _repo = build_pipeline(db, data_dir)
    proposal = pipe.propose(build_intent("crash-a"))
    approval_id = proposal.approval.approval_id

    _rc, crash_out = _child(
        ["approval-crash", str(db), str(data_dir), approval_id],
        expect_crash=True,
    )
    assert "CRASH_CONFIRM success=True buys=1" in crash_out

    _rc, restart_out = _child(
        ["approval-restart", str(db), str(data_dir), approval_id]
    )
    assert "first=False second=False buys=0" in restart_out


def test_pending_survives_crash_and_confirm_once(tmp_path) -> None:
    db = tmp_path / "sigforge.db"
    data_dir = tmp_path
    intent_id = "crash-pending"

    _rc, created = _child(
        ["pending-crash", str(db), str(data_dir), intent_id],
        expect_crash=True,
    )
    approval_id = created.split()[1]
    assert approval_id.startswith("appr-")

    _rc, restart_out = _child(
        ["pending-restart", str(db), str(data_dir), approval_id, intent_id]
    )
    assert "exists=True first=True second=False buys=1" in restart_out


def test_window_b_ledger_crash_no_blind_retry_then_executed(tmp_path) -> None:
    db = tmp_path / "sigforge.db"
    data_dir = tmp_path
    venue = tmp_path / "venue.json"
    intent_id = "crash-b1"

    _rc, submitted = _child(
        [
            "ledger-submit-crash",
            str(db),
            str(data_dir),
            intent_id,
            str(venue),
            "1",
        ],
        expect_crash=True,
    )
    approval_id = submitted.split()[1]
    assert submitted.startswith("LEDGER_SUBMITTING ")

    _rc, verify_out = _child(
        ["ledger-verify-restart", str(db), str(data_dir), intent_id, approval_id]
    )
    assert "approval=False single_flight=True buys=0" in verify_out

    _rc, reconcile_out = _child(
        ["ledger-reconcile", str(db), str(data_dir), str(venue)]
    )
    results = json.loads(reconcile_out)
    assert len(results) == 1
    assert results[0]["resolved_state"] == "submitted"


def test_window_b_ledger_crash_no_order_retryable_once(tmp_path) -> None:
    db = tmp_path / "sigforge.db"
    data_dir = tmp_path
    venue = tmp_path / "venue.json"
    intent_id = "crash-b2"

    _rc, submitted = _child(
        [
            "ledger-submit-crash",
            str(db),
            str(data_dir),
            intent_id,
            str(venue),
            "0",
        ],
        expect_crash=True,
    )
    approval_id = submitted.split()[1]
    assert submitted.startswith("LEDGER_SUBMITTING ")

    _rc, verify_out = _child(
        ["ledger-verify-restart", str(db), str(data_dir), intent_id, approval_id]
    )
    assert "approval=False single_flight=True buys=0" in verify_out

    _rc, reconcile_out = _child(
        ["ledger-reconcile", str(db), str(data_dir), str(venue)]
    )
    results = json.loads(reconcile_out)
    assert results[0]["resolved_state"] == "failed"

    _rc, retry_out = _child(["ledger-retry", str(db), str(data_dir), intent_id])
    assert retry_out == "RETRY_CLAIM True"


def test_window_c_fill_not_duplicated_across_processes(tmp_path) -> None:
    db = tmp_path / "sigforge.db"
    fill_id = "fill-crash-c1"

    _rc, write_out = _child(["fill-write", str(db), fill_id], expect_crash=True)
    assert write_out == "FILL_WRITE first=True"

    _rc, dup_out = _child(["fill-duplicate", str(db), fill_id])
    assert dup_out == "FILL_DUP first=False second=False count=1"


def test_window_d_event_idempotent_across_processes(tmp_path) -> None:
    db = tmp_path / "sigforge.db"
    event_id = "evt-crash-d1"
    approval_id = "appr-crash-d1"

    _rc, write_out = _child(
        ["event-write", str(db), event_id, approval_id], expect_crash=True
    )
    assert write_out == "EVENT_WRITE first=True"

    _rc, replay_out = _child(["event-replay", str(db), event_id, approval_id])
    assert replay_out == "EVENT_REPLAY first=False second=False"
