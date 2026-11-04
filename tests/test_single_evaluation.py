"""Write-once recording of preregistered single evaluations (07 DP-1 / DP-3)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.application.single_evaluation import (
    STATE_FINAL,
    STATE_INVALID,
    STATE_WAITING,
    lock_mismatches,
    projected_completion,
    record_outcomes,
)

NOW = datetime(2026, 12, 24, 21, tzinfo=timezone.utc)


def _missing(n: int) -> dict:
    return {"unit_id": "H-X", "verdict": "EVIDENCE MISSING", "n_periods": n, "min_periods": 360}


def test_waiting_units_write_no_verdict(tmp_path: Path) -> None:
    rows = record_outcomes([_missing(300)], tmp_path, now=NOW)
    assert rows == [{"unit_id": "H-X", "state": STATE_WAITING, "progress": 300, "required": 360}]
    assert not (tmp_path / "H-X.json").exists()


def test_the_first_eligible_verdict_is_final(tmp_path: Path) -> None:
    first = {"unit_id": "H-X", "verdict": "FAIL", "n_periods": 362, "min_periods": 360, "net_edge_bps": -3.0}
    record_outcomes([first], tmp_path, now=NOW)
    later = {**first, "verdict": "PASS", "n_periods": 380}  # more data later must not change the result
    rows = record_outcomes([later], tmp_path, now=NOW + timedelta(days=3))
    saved = json.loads((tmp_path / "H-X.json").read_text(encoding="utf-8"))
    assert rows[0]["state"] == STATE_FINAL and rows[0]["verdict"] == "FAIL"
    assert saved["verdict"] == "FAIL" and saved["result"]["n_periods"] == 362
    assert saved["evaluated_at"] == NOW.isoformat()


def test_hlpos_progress_fields_are_normalized(tmp_path: Path) -> None:
    hl = {"unit_id": "H-HLPOS-24H", "verdict": "EVIDENCE MISSING", "n_trades": 70, "min_decisions": 120}
    assert record_outcomes([hl], tmp_path, now=NOW)[0] == {
        "unit_id": "H-HLPOS-24H", "state": STATE_WAITING, "progress": 70, "required": 120}


def test_projected_completion_from_the_recent_rate() -> None:
    history = [{"at": (NOW - timedelta(days=7)).isoformat(), "unit_id": "H-X", "progress": 258},
               {"at": NOW.isoformat(), "unit_id": "H-X", "progress": 300}]  # 6 periods a day
    assert projected_completion(history, "H-X", required=360, now=NOW) == (NOW + timedelta(days=10)).date().isoformat()
    assert projected_completion(history[-1:], "H-X", required=360, now=NOW) is None  # no rate yet


def test_lock_mismatch_blocks_evaluation(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_bytes(b"x = 1\r\n")
    digest = hashlib.sha256(b"x = 1\n").hexdigest()  # hash rule: CRLF normalized to LF
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"files": {"a.py": digest}}), encoding="utf-8")
    assert lock_mismatches(lock, root=tmp_path) == []
    (tmp_path / "a.py").write_bytes(b"x = 2\n")
    assert lock_mismatches(lock, root=tmp_path) == ["a.py"]
    rows = record_outcomes([_missing(1)], tmp_path / "out", now=NOW, invalid_reason="lock mismatch: a.py")
    assert rows[0]["state"] == STATE_INVALID and not (tmp_path / "out" / "H-X.json").exists()
