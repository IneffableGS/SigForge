"""P5 continuity supervisor / independent verifier (observation-only)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SUP_PATH = ROOT / "scripts/p5_continuity_supervisor.py"
VER_PATH = ROOT / "scripts/p5_continuity_verify.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _sup():
    return _load("p5_supervisor_under_test", SUP_PATH)


def _ver():
    return _load("p5_verifier_under_test", VER_PATH)


ANCHOR = "2026-09-12T02:00:00+00:00"


def _state(status: str = "P5_IN_PROGRESS", anchor: str = ANCHOR) -> dict:
    anchor_dt = datetime.fromisoformat(anchor)
    chain = [
        (anchor_dt + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)
    ]
    return {
        "kind": "p5_continuity_state",
        "status": status,
        "day0_utc": anchor_dt.strftime("%Y-%m-%d"),
        "day0_anchor_ts_utc": anchor,
        "completion_target_utc": (anchor_dt + timedelta(hours=168)).isoformat(),
        "duration_hours": 168,
        "chain_days_utc": chain,
        "qualifying_days": [],
        "pending_days": chain,
        "failed_days": [],
        "missing_days": [],
    }


def _qualifying_payload(ts: str = ANCHOR) -> dict:
    return {
        "check": "p5-soak-daily",
        "passed": True,
        "truth_verified": True,
        "recovery_state": "synced",
        "venue_ready": True,
        "venue_rounds": 3,
        "ledger_count": 0,
        "ledger_unresolved": 0,
        "flat_verified": True,
        "oms_open_positions": 0,
        "safety_state": "normal",
        "approvals_created": 0,
        "orders_placed": 0,
        "ts": ts,
    }


def _write_state(tmp_path: Path, state: dict) -> Path:
    path = tmp_path / "p5_continuity_state.json"
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return path


def _write_envelope(
    state_path: Path, day: str, payload: dict, *, fingerprint: str | None = None
) -> Path:
    mod = _sup()
    directory = state_path.parent / "daily"
    directory.mkdir(parents=True, exist_ok=True)
    envelope = {
        "kind": "p5_daily_evidence_envelope",
        "date_utc": day,
        "checked_at_utc": f"{day}T03:00:00+00:00",
        "head_sha": "0" * 40,
        "scope": "p5-continuity-daily-read-only",
        "check_exit_code": 0,
        "source_evidence_file": None,
        "source_evidence_sha256": None,
        "payload": payload,
        "evidence_fingerprint": fingerprint
        if fingerprint is not None
        else mod.evidence_fingerprint(payload),
    }
    path = directory / f"{day}.json"
    path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
    return path


# --- pure logic -------------------------------------------------------------


def test_expected_chain_days_spans_seven_utc_days() -> None:
    mod = _sup()
    days = mod.expected_chain_days(ANCHOR)
    assert days[0] == "2026-09-12"
    assert days[-1] == "2026-09-18"
    assert len(days) == 7


def test_classify_flags_past_due_missing_day_as_failed_closed() -> None:
    mod = _sup()
    now = datetime.fromisoformat(ANCHOR) + timedelta(days=3, hours=1)
    evidence = {"2026-09-12": _qualifying_payload()}
    derived = mod.classify_chain(_state(), now=now, evidence=evidence)
    assert derived["status"] == "P5_FAIL_CLOSED"
    assert derived["missing_days"] == ["2026-09-13", "2026-09-14"]
    assert derived["qualifying_days"] == ["2026-09-12"]
    # the current UTC day is due, not yet missing
    assert "2026-09-15" not in derived["missing_days"]


def test_classify_cannot_pass_with_fewer_than_seven_days() -> None:
    mod = _sup()
    now = datetime.fromisoformat(ANCHOR) + timedelta(hours=2)
    evidence = {"2026-09-12": _qualifying_payload()}
    derived = mod.classify_chain(_state(), now=now, evidence=evidence)
    assert derived["status"] == "P5_IN_PROGRESS"
    assert derived["status"] != "P5_PASS"


def test_classify_passes_only_with_seven_qualifying_days() -> None:
    mod = _sup()
    now = datetime.fromisoformat(ANCHOR) + timedelta(days=9)
    state = _state()
    evidence = {
        day: _qualifying_payload() for day in state["chain_days_utc"]
    }
    derived = mod.classify_chain(state, now=now, evidence=evidence)
    assert derived["status"] == "P5_PASS"
    assert derived["missing_days"] == []


def test_qualifying_predicate_rejects_orders_or_approvals() -> None:
    mod = _sup()
    assert mod.qualifying_payload(_qualifying_payload()) is True
    assert mod.qualifying_payload({**_qualifying_payload(), "orders_placed": 1}) is False
    assert (
        mod.qualifying_payload({**_qualifying_payload(), "approvals_created": 1})
        is False
    )
    assert (
        mod.qualifying_payload({**_qualifying_payload(), "recovery_state": "unknown"})
        is False
    )


def test_evidence_fingerprint_is_deterministic() -> None:
    mod = _sup()
    a = mod.evidence_fingerprint({"b": 1, "a": 2})
    b = mod.evidence_fingerprint({"a": 2, "b": 1})
    assert a == b
    assert len(a) == 64
    assert a != mod.evidence_fingerprint({"a": 2, "b": 2})


def test_legacy_evidence_dir_is_opt_in(tmp_path) -> None:
    mod = _sup()
    evidence_dir = tmp_path / "daily"
    legacy = tmp_path / "pilot"
    legacy.mkdir()
    (legacy / "soak_daily_20260912T030000Z.json").write_text(
        json.dumps(_qualifying_payload()), encoding="utf-8"
    )
    # default: envelopes only -> the legacy file must not be picked up
    assert mod.load_daily_evidence(evidence_dir) == {}
    loaded = mod.load_daily_evidence(evidence_dir, legacy_dir=legacy)
    assert "2026-09-12" in loaded
    assert mod.qualifying_payload(loaded["2026-09-12"]) is True


# --- inertness: never touch mainnet without an active chain ------------------


def test_run_daily_is_inert_without_an_active_chain(tmp_path, monkeypatch, capsys) -> None:
    mod = _sup()
    state_path = _write_state(tmp_path, _state(status="P5_FAIL_CLOSED"))

    def _must_not_run(*args, **kwargs):  # pragma: no cover - guard
        raise AssertionError("daily check must not run without an active chain")

    monkeypatch.setattr(mod, "run_daily_check", _must_not_run)
    assert mod.main(["run-daily", "--state", str(state_path)]) == 0
    assert "CHAIN_TERMINAL" in capsys.readouterr().out


def test_run_daily_is_inert_when_no_chain_exists(tmp_path, monkeypatch, capsys) -> None:
    mod = _sup()
    state = _state()
    state["status"] = "NOT_STARTED"
    state_path = _write_state(tmp_path, state)

    def _must_not_run(*args, **kwargs):  # pragma: no cover - guard
        raise AssertionError("daily check must not run without an active chain")

    monkeypatch.setattr(mod, "run_daily_check", _must_not_run)
    assert mod.main(["run-daily", "--state", str(state_path)]) == 0
    assert "NO_ACTIVE_CHAIN" in capsys.readouterr().out


# --- daily run: evidence envelope + idempotency + fail-closed ---------------


def _stub_daily_check(monkeypatch, mod, tmp_path: Path, *, payload=None, exit_code=0):
    payload = payload or _qualifying_payload()
    pilot_dir = tmp_path / "pilot_data" / "pilot"
    pilot_dir.mkdir(parents=True, exist_ok=True)
    source = pilot_dir / "soak_daily_20260912T030000Z.json"
    source.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    monkeypatch.setattr(
        mod, "run_daily_check", lambda *a, **k: (exit_code, source)
    )
    return source


def test_run_daily_records_envelope_with_head_and_fingerprint(
    tmp_path, monkeypatch
) -> None:
    mod = _sup()
    monkeypatch.setattr(mod, "utcnow", lambda: datetime.fromisoformat(ANCHOR))
    monkeypatch.setattr(mod, "_head_sha", lambda: "a" * 40)
    state_path = _write_state(tmp_path, _state())
    source = _stub_daily_check(monkeypatch, mod, tmp_path)

    rc = mod.main(
        ["run-daily", "--state", str(state_path), "--data-dir", str(tmp_path / "pilot_data")]
    )
    assert rc == 0
    envelope_path = state_path.parent / "daily" / "2026-09-12.json"
    envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
    assert envelope["head_sha"] == "a" * 40
    assert envelope["scope"] == "p5-continuity-daily-read-only"
    assert envelope["source_evidence_sha256"]
    assert envelope["evidence_fingerprint"] == mod.evidence_fingerprint(
        json.loads(source.read_text(encoding="utf-8"))
    )
    updated = json.loads(state_path.read_text(encoding="utf-8"))
    assert updated["qualifying_days"] == ["2026-09-12"]
    assert updated["status"] == "P5_IN_PROGRESS"


def test_run_daily_is_idempotent_within_a_utc_day(tmp_path, monkeypatch, capsys) -> None:
    mod = _sup()
    monkeypatch.setattr(mod, "utcnow", lambda: datetime.fromisoformat(ANCHOR))
    monkeypatch.setattr(mod, "_head_sha", lambda: "b" * 40)
    state_path = _write_state(tmp_path, _state())
    _write_envelope(state_path, "2026-09-12", _qualifying_payload())

    def _must_not_run(*args, **kwargs):  # pragma: no cover - guard
        raise AssertionError("second check for the same UTC day must not run")

    monkeypatch.setattr(mod, "run_daily_check", _must_not_run)
    assert mod.main(["run-daily", "--state", str(state_path)]) == 0
    assert "ALREADY_DONE_TODAY" in capsys.readouterr().out


def test_run_daily_without_evidence_fails_closed(tmp_path, monkeypatch, capsys) -> None:
    mod = _sup()
    monkeypatch.setattr(mod, "utcnow", lambda: datetime.fromisoformat(ANCHOR))
    state_path = _write_state(tmp_path, _state())
    monkeypatch.setattr(mod, "run_daily_check", lambda *a, **k: (1, None))
    assert mod.main(["run-daily", "--state", str(state_path)]) == 1
    assert "DAILY_CHECK_FAILED" in capsys.readouterr().out
    assert not (state_path.parent / "daily" / "2026-09-12.json").exists()


# --- watchdog ---------------------------------------------------------------


def test_watchdog_flags_stale_when_today_evidence_is_late(
    tmp_path, monkeypatch, capsys
) -> None:
    mod = _sup()
    late = datetime.fromisoformat(ANCHOR) + timedelta(hours=6)  # > 04:00Z due hour
    monkeypatch.setattr(mod, "utcnow", lambda: late)
    state_path = _write_state(tmp_path, _state())
    health = tmp_path / "nested" / "health.json"  # parent must be created
    assert (
        mod.main(["watchdog", "--state", str(state_path), "--health", str(health)])
        == 1
    )
    out = json.loads(capsys.readouterr().out)
    assert out["stale"] is True
    assert "missing" in out["reason"]
    assert json.loads(health.read_text(encoding="utf-8"))["stale"] is True


def test_watchdog_is_quiet_without_an_active_chain(tmp_path, monkeypatch, capsys) -> None:
    mod = _sup()
    monkeypatch.setattr(mod, "utcnow", lambda: datetime.fromisoformat(ANCHOR))
    state_path = _write_state(tmp_path, _state(status="P5_FAIL_CLOSED"))
    assert (
        mod.main(
            [
                "watchdog",
                "--state",
                str(state_path),
                "--health",
                str(tmp_path / "health.json"),
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["stale"] is False
    assert out["applicable"] is False


# --- independent verifier ---------------------------------------------------


def test_verifier_reports_no_active_chain(tmp_path, monkeypatch) -> None:
    ver = _ver()
    state_path = _write_state(tmp_path, {"status": "NOT_STARTED"})
    report = ver.verify(state_path, now=datetime.fromisoformat(ANCHOR))
    assert report["verdict"] == "NO_ACTIVE_CHAIN"


def test_verifier_fails_closed_on_missing_past_due_day(tmp_path) -> None:
    ver = _ver()
    state_path = _write_state(tmp_path, _state())
    _write_envelope(state_path, "2026-09-12", _qualifying_payload())
    now = datetime.fromisoformat(ANCHOR) + timedelta(days=3)
    report = ver.verify(state_path, now=now)
    assert report["verdict"] == "FAIL"
    # the current UTC day is due, not yet missing
    assert report["checks"]["missing_days"] == ["2026-09-13", "2026-09-14"]


def test_verifier_fails_closed_for_a_closed_chain(tmp_path) -> None:
    ver = _ver()
    state_path = _write_state(tmp_path, _state(status="P5_FAIL_CLOSED"))
    now = datetime.fromisoformat(ANCHOR) + timedelta(days=2)
    report = ver.verify(state_path, now=now)
    assert report["verdict"] == "FAIL"
    assert report["checks"]["recomputed_status"] == "P5_FAIL_CLOSED"


def test_verifier_detects_tampered_evidence_fingerprint(tmp_path) -> None:
    ver = _ver()
    state_path = _write_state(tmp_path, _state())
    _write_envelope(
        state_path, "2026-09-12", _qualifying_payload(), fingerprint="deadbeef"
    )
    report = ver.verify(state_path, now=datetime.fromisoformat(ANCHOR) + timedelta(hours=1))
    assert report["verdict"] == "FAIL"
    assert any("fingerprint mismatch" in p for p in report["problems"])


def test_verifier_cannot_be_fooled_by_a_claimed_pass(tmp_path) -> None:
    ver = _ver()
    state = _state(status="P5_PASS")
    state["qualifying_days"] = state["chain_days_utc"]
    state_path = _write_state(tmp_path, state)
    report = ver.verify(state_path, now=datetime.fromisoformat(ANCHOR) + timedelta(days=9))
    assert report["verdict"] == "FAIL"
    assert report["checks"]["recomputed_status"] == "P5_FAIL_CLOSED"


def test_verifier_passes_only_with_seven_qualifying_days(tmp_path) -> None:
    ver = _ver()
    state = _state(status="P5_PASS")
    state["qualifying_days"] = list(state["chain_days_utc"])
    state["pending_days"] = []
    state_path = _write_state(tmp_path, state)
    for day in state["chain_days_utc"]:
        _write_envelope(state_path, day, _qualifying_payload())
    report = ver.verify(state_path, now=datetime.fromisoformat(ANCHOR) + timedelta(days=9))
    assert report["verdict"] == "PASS"
    assert report["checks"]["recomputed_status"] == "P5_PASS"


def test_verifier_refuses_to_overwrite_a_published_report(tmp_path, capsys) -> None:
    ver = _ver()
    state_path = _write_state(tmp_path, _state())
    (tmp_path / "verify_report.json").write_text("{}", encoding="utf-8")
    rc = ver.main(["--state", str(state_path)])
    assert rc == 3
    assert "REFUSED" in capsys.readouterr().out


# --- chain bootstrap (init) -------------------------------------------------


def _approval_record(tmp_path: Path) -> Path:
    path = tmp_path / "approval_record.md"
    path.write_text("# approval\n", encoding="utf-8")
    return path


def test_init_refuses_without_an_approval_record(tmp_path, monkeypatch, capsys) -> None:
    mod = _sup()
    state_path = tmp_path / "chain" / "p5_continuity_state.json"

    def _must_not_run(*args, **kwargs):  # pragma: no cover - guard
        raise AssertionError("init must not run the daily check without approval")

    monkeypatch.setattr(mod, "run_daily_check", _must_not_run)
    rc = mod.main(["init", "--state", str(state_path)])
    assert rc == 5
    assert not state_path.exists()
    assert "approval" in capsys.readouterr().out


def test_init_refuses_when_a_state_already_exists(tmp_path, monkeypatch, capsys) -> None:
    mod = _sup()
    state_path = _write_state(tmp_path, _state())

    def _must_not_run(*args, **kwargs):  # pragma: no cover - guard
        raise AssertionError("init must not clobber an existing chain")

    monkeypatch.setattr(mod, "run_daily_check", _must_not_run)
    rc = mod.main(
        [
            "init",
            "--state",
            str(state_path),
            "--approval-record",
            str(_approval_record(tmp_path)),
        ]
    )
    assert rc == 4
    assert "exists" in capsys.readouterr().out


def test_init_fails_closed_without_evidence(tmp_path, monkeypatch, capsys) -> None:
    mod = _sup()
    state_path = tmp_path / "chain" / "p5_continuity_state.json"
    monkeypatch.setattr(mod, "run_daily_check", lambda *a, **k: (1, None))
    rc = mod.main(
        [
            "init",
            "--state",
            str(state_path),
            "--approval-record",
            str(_approval_record(tmp_path)),
        ]
    )
    assert rc == 1
    assert not state_path.exists()
    assert "no evidence" in capsys.readouterr().out


def test_init_anchors_chain_on_real_evidence(tmp_path, monkeypatch) -> None:
    mod = _sup()
    monkeypatch.setattr(mod, "_head_sha", lambda: "c" * 40)
    # Freeze the clock at the Day-0 evidence time: classify_chain() judges the
    # chain against "now", so the wall clock drifting past the 168h window
    # would turn a freshly anchored chain into P5_FAIL_CLOSED.
    monkeypatch.setattr(
        mod, "utcnow", lambda: datetime.fromisoformat("2026-09-12T04:05:06+00:00")
    )
    state_path = tmp_path / "chain" / "p5_continuity_state.json"
    approval = _approval_record(tmp_path)
    payload = _qualifying_payload(ts="2026-09-12T04:05:06+00:00")
    source = _stub_daily_check(monkeypatch, mod, tmp_path, payload=payload)
    rc = mod.main(
        [
            "init",
            "--state",
            str(state_path),
            "--approval-record",
            str(approval),
            "--data-dir",
            str(tmp_path / "pilot_data"),
        ]
    )
    assert rc == 0
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["day0_anchor_ts_utc"] == "2026-09-12T04:05:06+00:00"
    assert state["day0_utc"] == "2026-09-12"
    assert state["completion_target_utc"] == "2026-09-19T04:05:06+00:00"
    assert state["chain_days_utc"][0] == "2026-09-12"
    assert len(state["chain_days_utc"]) == 7
    assert state["status"] == "P5_IN_PROGRESS"
    assert state["qualifying_days"] == ["2026-09-12"]
    assert state["approval"]["record"] == str(approval)
    envelope = json.loads(
        (state_path.parent / "daily" / "2026-09-12.json").read_text(encoding="utf-8")
    )
    assert envelope["head_sha"] == "c" * 40
    assert envelope["date_utc"] == "2026-09-12"
    assert envelope["evidence_fingerprint"] == mod.evidence_fingerprint(
        json.loads(source.read_text(encoding="utf-8"))
    )


def test_init_refuses_to_anchor_on_non_qualifying_evidence(
    tmp_path, monkeypatch, capsys
) -> None:
    """A Day-0 check that did not pass must not become a chain anchor."""
    mod = _sup()
    state_path = tmp_path / "chain" / "p5_continuity_state.json"
    approval = _approval_record(tmp_path)
    payload = _qualifying_payload(ts="2026-09-12T04:05:06+00:00")
    payload["passed"] = False
    payload["flat_verified"] = False
    _stub_daily_check(monkeypatch, mod, tmp_path, payload=payload, exit_code=1)
    rc = mod.main(
        [
            "init",
            "--state",
            str(state_path),
            "--approval-record",
            str(approval),
            "--data-dir",
            str(tmp_path / "pilot_data"),
        ]
    )
    assert rc == 1
    assert not state_path.exists()
    assert not (state_path.parent / "daily" / "2026-09-12.json").exists()
    assert "did not qualify" in capsys.readouterr().out
