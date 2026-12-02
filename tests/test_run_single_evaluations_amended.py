"""The scheduler after the 2026-11-04 unit amendment: amended units run group-sequentially,
withdrawn units are listed and never evaluated, interim looks are never recorded."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.application.single_evaluation import (
    STATE_FINAL,
    STATE_WAITING,
    STATE_WITHDRAWN,
    record_outcomes,
    withdrawn_rows,
)

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 4, 3, tzinfo=timezone.utc)


def _scheduler():
    spec = importlib.util.spec_from_file_location("run_single_evaluations",
                                                  ROOT / "scripts/research/run_single_evaluations.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_continue_is_not_recorded(tmp_path):
    result = {"unit_id": "H-FUND-4H", "verdict": "CONTINUE", "look": 1, "n_periods": 400, "next_look": 720}
    rows = record_outcomes([result], tmp_path, now=NOW)
    assert rows == [{"unit_id": "H-FUND-4H", "state": STATE_WAITING, "progress": 400, "required": 720}]
    assert not (tmp_path / "H-FUND-4H.json").exists()


def test_hard_stop_is_final(tmp_path):
    result = {"unit_id": "H-FUND-4H", "verdict": "HARD STOP — DATA BUDGET INSUFFICIENT", "look": 2,
              "n_periods": 800}
    assert record_outcomes([result], tmp_path, now=NOW)[0]["state"] == STATE_FINAL


def test_withdrawn_unit_row_and_no_file(tmp_path):
    rows = withdrawn_rows(("H-XREV-4H",), amendment="UNIT-AMENDMENT-2026-11-04")
    assert rows == [{"unit_id": "H-XREV-4H", "state": STATE_WITHDRAWN, "amendment": "UNIT-AMENDMENT-2026-11-04"}]
    assert list(tmp_path.iterdir()) == []


def test_scheduler_runs_the_amended_script_and_lists_withdrawn_units(tmp_path, monkeypatch):
    module = _scheduler()
    assert not hasattr(module, "RETIRED_WAITING_UNITS")
    assert [script for script, _ in module.UNITS] == ["scripts/research/amended_units_evaluate.py",
                                                       "scripts/research/low_vol_forward_evaluate.py"]
    calls = []

    def fake_run(script, data_dir):
        calls.append(script)
        return [{"unit_id": "H-ACTIVE-4H", "amendment": "UNIT-AMENDMENT-2026-11-04", "verdict": "EVIDENCE MISSING",
                 "look": 0, "n_periods": 55, "next_look": 360}]

    monkeypatch.setattr(module, "run_frozen", fake_run)
    assert module.main(["--data-dir", str(tmp_path)]) == 0
    status = json.loads((tmp_path / "research/single_evaluations/status.json").read_text(encoding="utf-8"))
    states = {row["unit_id"]: row["state"] for row in status["units"]}
    assert states == {
        "H-ACTIVE-4H": STATE_WAITING,
        "H-XREV-4H": STATE_WITHDRAWN,
        "H-OFLOW-1H": STATE_WITHDRAWN,
        "H-TAKER-4H": STATE_WITHDRAWN,
        "H-OICONF-4H": STATE_WITHDRAWN,
        "H-FUND-4H": STATE_WITHDRAWN,
        "H-HLPOS-24H": STATE_WITHDRAWN,
        "H-LOWVOL-1W": STATE_WITHDRAWN,
    }
    assert calls == ["scripts/research/amended_units_evaluate.py", "scripts/research/low_vol_forward_evaluate.py",
                     module.DISCOVERED_SCRIPT]
    assert {"finished_utc", "errors", "units"} <= set(status)


@pytest.mark.parametrize("which", ["original", "amendment"])
def test_lock_mismatch_marks_amended_units_invalid(tmp_path, monkeypatch, which):
    module = _scheduler()
    bad = tmp_path / "bad-lock.json"
    bad.write_text(json.dumps({"files": {"README.md": hashlib.sha256(b"x").hexdigest()}}), encoding="utf-8")
    if which == "original":
        monkeypatch.setattr(module, "ORIGINAL_LOCKS", (str(bad),))
    else:
        monkeypatch.setattr(module, "UNITS", (("scripts/research/amended_units_evaluate.py", str(bad)),))
    monkeypatch.setattr(module, "run_frozen", lambda script, data_dir: [
        {"unit_id": "H-ACTIVE-4H", "verdict": "EVIDENCE MISSING", "n_periods": 1, "next_look": 360}])
    assert module.main(["--data-dir", str(tmp_path / "d")]) == 2
    status = json.loads((tmp_path / "d/research/single_evaluations/status.json").read_text(encoding="utf-8"))
    assert {r["unit_id"]: r["state"] for r in status["units"]}["H-ACTIVE-4H"] == "INVALID"


def test_unit_withdrawn_after_its_holdout_replica_failed_is_never_recorded(tmp_path, monkeypatch):
    # HO-TAKER-4H failed on 2020-2025 history; H-TAKER-4H and the 2026-12-03 retired waiting units are withdrawn
    module = _scheduler()
    monkeypatch.setattr(module, "run_frozen", lambda script, data_dir: [
        {"unit_id": "H-TAKER-4H", "verdict": "FAIL", "reason": "FUTILITY", "look": 2, "n_periods": 720},
        {"unit_id": "H-OICONF-4H", "verdict": "FAIL", "reason": "MOCK", "look": 1, "n_periods": 360},
        {"unit_id": "H-FUND-4H", "verdict": "CONTINUE", "look": 1, "n_periods": 400, "next_look": 720},
        {"unit_id": "H-HLPOS-24H", "verdict": "PASS", "look": 1, "n_periods": 60},
        {"unit_id": "H-LOWVOL-1W", "verdict": "FAIL", "look": 1, "n_periods": 90},
        {"unit_id": "H-ACTIVE-4H", "verdict": "CONTINUE", "look": 1, "n_periods": 400, "next_look": 720}])
    assert module.main(["--data-dir", str(tmp_path)]) == 0
    out = tmp_path / "research/single_evaluations"
    for uid in ("H-TAKER-4H", "H-OICONF-4H", "H-FUND-4H", "H-HLPOS-24H", "H-LOWVOL-1W"):
        assert not (out / f"{uid}.json").exists()
    rows = {r["unit_id"]: r for r in json.loads((out / "status.json").read_text(encoding="utf-8"))["units"]}
    assert rows["H-TAKER-4H"] == {"unit_id": "H-TAKER-4H", "state": STATE_WITHDRAWN,
                                  "amendment": "UNIT-WITHDRAWAL-2026-11-04"}
    for uid in ("H-OICONF-4H", "H-FUND-4H", "H-HLPOS-24H", "H-LOWVOL-1W"):
        assert rows[uid] == {"unit_id": uid, "state": STATE_WITHDRAWN,
                             "amendment": "UNIT-WITHDRAWAL-2026-12-03"}
    assert rows["H-ACTIVE-4H"]["state"] == STATE_WAITING


def test_a_missing_lock_marks_only_its_units_invalid(tmp_path, monkeypatch):
    from sigforge.application.single_evaluation import lock_mismatches

    assert lock_mismatches(tmp_path / "absent-lock.json", root=tmp_path) == ["absent-lock.json (lock missing)"]


# 2026-11-05: units preregistered from the weekly discovery (HG-UNIVERSE-DISCOVERY-1105), each with its own lock.

def test_scheduler_evaluates_discovered_units_and_marks_a_broken_lock_invalid(tmp_path, monkeypatch):
    from sigforge.application.single_evaluation import STATE_INVALID

    module = _scheduler()

    def fake_run(script, data_dir):
        if script != module.DISCOVERED_SCRIPT:
            return []
        return [{"unit_id": "H-U100-A", "verdict": "EVIDENCE MISSING", "look": 0, "n_periods": 3, "next_look": 90,
                 "lock_problems": []},
                {"unit_id": "H-U100-B", "verdict": "INVALID", "lock_problems": ["H-U100-B.json"]}]

    monkeypatch.setattr(module, "run_frozen", fake_run)
    assert module.main(["--data-dir", str(tmp_path)]) == 2
    status = json.loads((tmp_path / "research/single_evaluations/status.json").read_text(encoding="utf-8"))
    states = {row["unit_id"]: row["state"] for row in status["units"]}
    assert states["H-U100-A"] == STATE_WAITING and states["H-U100-B"] == STATE_INVALID
    assert any("H-U100-B" in e for e in status["errors"])
    assert not (tmp_path / "research/single_evaluations/H-U100-B.json").exists()
