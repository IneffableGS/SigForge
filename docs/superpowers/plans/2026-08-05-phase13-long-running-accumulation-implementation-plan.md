# Phase 13 Long-Running Accumulation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the existing Phase 13 accumulation into a reliable, auditable, monitored long-running Windows Task Scheduler system (heartbeat schema, write-path boundary, read-only watchdog, hardened registration, unregister, optional systemd artifacts, ops docs) without touching any alpha/claim/lifecycle/Phase-10 semantics.

**Architecture:** Additive hardening of `scripts/phase13_accumulate.py` (heartbeat fields, run_id/stage, startup write-path guard, runtime write assertions, files_touched audit); new read-only `scripts/phase13_health.py` watchdog (10 checks, exit 0/2/3, writes only its own report dir); hardened `phase13_register_cron.ps1`; new `phase13_unregister_cron.ps1`; optional systemd artifacts; ops doc. All tests hermetic (tmp_path + monkeypatch + fake sources; no real data/, no canonical writes).

**Tech Stack:** Python 3.11 (stdlib only for new code: argparse/sqlite3/json/uuid/subprocess), Windows Task Scheduler (powershell), optional systemd.

**Design spec:** `docs/superpowers/specs/2026-08-05-phase13-long-running-accumulation-design.md` (approved, Option B).

---

## Task 1: RED tests - heartbeat schema / readiness fields / exit mapping

**Files:**
- Modify: `tests/test_phase13_accumulate.py`

- [ ] **Step 1: Add failing tests**

Append to `tests/test_phase13_accumulate.py`:

```python
def test_heartbeat_schema_fields_present(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch)
    assert _run(mod, tmp_path, universe_file=u_file) == 0
    status = json.loads(_status_path(tmp_path).read_text(encoding="utf-8"))
    assert status["schema_version"] == 1
    assert len(status["run_id"]) == 36
    assert status["stage"] == "complete"
    assert status["exit_code"] == 0
    assert status["C1_remaining"] == 210
    assert status["C2_remaining"] == 420
    assert status["C3_remaining"] == 630
    assert "duplicate_keys" in status
    assert status["monotonicity_status"] == "OK"
    assert "pit_violation_count" in status
    assert "universe_fingerprint" in status
    assert status["coverage"]
    assert status["canonical_touched"] is False
    assert set(status["files_touched"]) == {str(tmp_path / "ohlcv_history_phase13.db"), str(tmp_path / "factor_panel_phase13.db"), str(_status_path(tmp_path)), str(_log_path(tmp_path))}


def test_failure_record_has_run_id_and_stage(mod, tmp_path, monkeypatch):
    u_file, _ = _write_universe(tmp_path)
    _patch_sources(monkeypatch, raise_once=True)
    assert _run(mod, tmp_path, universe_file=u_file) == 2
    rec = json.loads(_log_path(tmp_path).read_text(encoding="utf-8").strip().splitlines()[-1])
    assert rec["exit_code"] == 2
    assert rec["stage"] == "backfill"
    assert len(rec["run_id"]) == 36


def test_remaining_bars_boundaries(mod):
    assert mod.remaining_bars(0) == (210, 420, 630)
    assert mod.remaining_bars(210) == (0, 210, 420)
    assert mod.remaining_bars(420) == (0, 0, 210)
    assert mod.remaining_bars(630) == (0, 0, 0)
    assert mod.remaining_bars(700) == (0, 0, 0)


def test_exit_code_constants(mod):
    assert mod.EXIT_OK == 0
    assert mod.EXIT_RETRYABLE == 2
    assert mod.EXIT_GUARD == 3
```

- [ ] **Step 2: Run to verify RED**

Run: `python -m pytest tests/test_phase13_accumulate.py::test_heartbeat_schema_fields_present tests/test_phase13_accumulate.py::test_failure_record_has_run_id_and_stage tests/test_phase13_accumulate.py::test_remaining_bars_boundaries tests/test_phase13_accumulate.py::test_exit_code_constants -q -p no:cacheprovider --basetemp "$env:TEMP\p13_t1"`

Expected: 4 FAILED (missing `schema_version`/`run_id`/`stage`/`remaining_bars`/`EXIT_*`).

## Task 2: RED tests - write-path boundary

**Files:**
- Create: `tests/test_phase13_write_boundary.py`

- [ ] **Step 1: Add failing tests**

```python
"""Hermetic write-path boundary tests for phase13 accumulation (E0/P1-style security gate)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "phase13_accumulate.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("phase13_accumulate_wb", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def mod():
    return _load_module()


def test_allowed_write_paths_are_phase13_only(mod):
    assert set(mod.ALLOWED_WRITE_NAMES) == {
        "ohlcv_history_phase13.db",
        "factor_panel_phase13.db",
        "phase13_accumulation_status.json",
        "phase13_accumulation.ndjson",
    }


def test_denied_paths_include_canonical(mod):
    denied = set(mod.CANONICAL_DENIED_NAMES)
    assert {"alpha_cycle.db", "alpha_lifecycle.db", "sigforge_evaluation.db"} <= denied


def test_assert_write_allowed_rejects_canonical(tmp_path, mod):
    allowed = {tmp_path / name for name in mod.ALLOWED_WRITE_NAMES}
    denied = {tmp_path / name for name in mod.CANONICAL_DENIED_NAMES}
    for name in mod.CANONICAL_DENIED_NAMES:
        with pytest.raises(mod.Phase13GuardError):
            mod.assert_write_allowed(tmp_path / name, allowed, denied)


def test_assert_write_allowed_rejects_phase10(tmp_path, mod):
    allowed = {tmp_path / name for name in mod.ALLOWED_WRITE_NAMES}
    denied = {tmp_path / "phase10_r1" / "sigforge_evaluation.db"}
    with pytest.raises(mod.Phase13GuardError):
        mod.assert_write_allowed(tmp_path / "phase10_r1" / "sigforge_evaluation.db", allowed, denied)


def test_startup_guard_rejects_artifact_outside_data_dir(tmp_path, mod, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir(exist_ok=True)
    outside = tmp_path / "outside.json"
    problems = mod.startup_guard(data_dir=data_dir, phase10_root=tmp_path, status_out=outside, log_out=data_dir / "phase13_accumulation.ndjson")
    assert any("artifact_outside_data_dir" in p for p in problems)
```

- [ ] **Step 2: Run to verify RED**

Run: `python -m pytest tests/test_phase13_write_boundary.py -q -p no:cacheprovider --basetemp "$env:TEMP\p13_t2"`

Expected: 5 FAILED (missing module attributes/functions).

## Task 3: RED tests - watchdog

**Files:**
- Create: `tests/test_phase13_health.py`

- [ ] **Step 1: Add failing tests**

```python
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
    monkeypatch.setattr(mod, "_phase10_hashes", lambda *a, **k: [])
    monkeypatch.setattr(mod, "_universe_fingerprint", lambda *a, **k: "fp")
    monkeypatch.setattr(mod, "_panel_counts", lambda *a, **k: {"duplicate_keys": 0, "monotonicity_ok": True})
    monkeypatch.setattr(mod, "_canonical_mtimes", lambda *a, **k: {})
    rc = mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"])
    assert rc == 0
    reports = list((tmp_path / "watchdog").glob("health-*.json"))
    assert len(reports) == 1


def test_stale_heartbeat_alert(tmp_path, mod, monkeypatch):
    old = (_now() - timedelta(hours=48)).isoformat()
    log = tmp_path / "phase13_accumulation.ndjson"
    _write_ndjson(log, [{"run_timestamp": old, "exit_code": 0}])
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": True, "state": "Ready", "action": "phase13_accumulate.py"})
    rc = mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"])
    assert rc == 3


def test_consecutive_exit2_warning_then_alert(tmp_path, mod, monkeypatch):
    now = _now().isoformat()
    recs = [{"run_timestamp": now, "exit_code": 2}] * 3
    _write_ndjson(tmp_path / "phase13_accumulation.ndjson", recs)
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": True, "state": "Ready", "action": "phase13_accumulate.py"})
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
    assert mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"]) == 3


def test_task_action_tampered_alert(tmp_path, mod, monkeypatch):
    _write_ndjson(tmp_path / "phase13_accumulation.ndjson", [{"run_timestamp": _now().isoformat(), "exit_code": 0}])
    monkeypatch.setattr(mod, "_task_status", lambda *a, **k: {"present": True, "state": "Ready", "action": "sf alpha cycle advance"})
    assert mod.main(["--data-dir", str(tmp_path), "--report-dir", str(tmp_path / "watchdog"), "--json"]) == 3


def test_watchdog_does_not_repair_or_call_accumulate(mod):
    src = Path(MODULE_PATH).read_text(encoding="utf-8")
    assert "import phase13_accumulate" not in src
    assert "runpy" not in src
    assert "importlib.util" not in src
    assert 'mode=ro' in src  # DB access is strictly read-only
    assert 'state.json' in src  # the only writes are its own report/state dir
```

- [ ] **Step 2: Run to verify RED**

Run: `python -m pytest tests/test_phase13_health.py -q -p no:cacheprovider --basetemp "$env:TEMP\p13_t3"`

Expected: 7 FAILED (module missing / functions missing / main missing).

## Task 4: Implement heartbeat + write-path boundary in `phase13_accumulate.py`

**Files:**
- Modify: `scripts/phase13_accumulate.py`

- [ ] **Step 1: Add imports and constants**

After the existing `import sqlite3` block add `import uuid`, and after the Phase 13 constants add:

```python
EXIT_OK = 0
EXIT_RETRYABLE = 2
EXIT_GUARD = 3

ALLOWED_WRITE_NAMES = (
    OHLCV_DB_NAME,
    PANEL_DB_NAME,
    STATUS_NAME,
    LOG_NAME,
)
CANONICAL_DENIED_NAMES = (
    CYCLE_DB_NAME,
    "alpha_lifecycle.db",
    "sigforge_evaluation.db",
)


class Phase13GuardError(RuntimeError):
    """Raised when a write path violates the phase13 boundary."""
```

- [ ] **Step 2: Add guard/readiness helpers (module level, after `compute_readiness`)**

```python
def remaining_bars(post_approval_ts_count: int) -> tuple[int, int, int]:
    c1 = max(0, REQUIRED_WINDOW_DAYS - post_approval_ts_count)
    c2 = max(0, REQUIRED_WINDOW_DAYS * 2 - post_approval_ts_count)
    c3 = max(0, REQUIRED_WINDOW_DAYS * 3 - post_approval_ts_count)
    return c1, c2, c3


def assert_write_allowed(path: Path, allowed: set[Path], denied: set[Path]) -> None:
    resolved = path.resolve()
    if resolved in {d.resolve() for d in denied}:
        raise Phase13GuardError(f"denied write path: {path}")
    if resolved not in {a.resolve() for a in allowed}:
        raise Phase13GuardError(f"write path not allowed: {path}")


def startup_guard(data_dir: Path, phase10_root: Path, status_out: Path, log_out: Path) -> list[str]:
    problems: list[str] = []
    allowed = {data_dir / name for name in ALLOWED_WRITE_NAMES}
    denied = {data_dir / name for name in CANONICAL_DENIED_NAMES}
    for rel, _expected in PHASE10_FILES:
        denied.add(phase10_root / rel)
    denied.add(data_dir / "claim_submissions")
    overlap = allowed & denied
    if overlap:
        problems.append(f"allow_deny_overlap:{sorted(str(p) for p in overlap)}")
    for p in (status_out, log_out):
        if p.parent != data_dir and data_dir not in p.parents:
            problems.append(f"artifact_outside_data_dir:{p}")
    return problems
```

- [ ] **Step 3: Extend `_fail` with `run_id` and `stage`**

Replace the `_fail` function with:

```python
def _fail(
    log_out: Path,
    run_ts: str,
    approval_ts: str,
    code: int,
    message: str,
    *,
    run_id: str,
    stage: str,
) -> int:
    append_ndjson(
        log_out,
        {
            "schema_version": 1,
            "run_id": run_id,
            "run_timestamp": run_ts,
            "approval_timestamp": approval_ts,
            "exit_code": code,
            "stage": stage,
            "error": message,
        },
    )
    print(f"phase13_accumulate: exit={code} error={message}")
    return code
```

- [ ] **Step 4: Wire guard + heartbeat into `main()`**

After the `run_ts`/`universe`/path resolution lines and before `mtime_before`, add:

```python
    run_id = str(uuid.uuid4())
    guard_problems = startup_guard(data_dir, phase10_root, status_out, log_out)
    if guard_problems:
        return _fail(
            log_out, run_ts, approval_ts, EXIT_GUARD,
            f"startup guard: {guard_problems}",
            run_id=run_id, stage="startup_guard",
        )
    allowed = {data_dir / name for name in ALLOWED_WRITE_NAMES}
    denied = {data_dir / name for name in CANONICAL_DENIED_NAMES}
    for rel, _expected in PHASE10_FILES:
        denied.add(phase10_root / rel)
    denied.add(data_dir / "claim_submissions")
    assert_write_allowed(ohlcv_db, allowed, denied)
    assert_write_allowed(panel_db, allowed, denied)
```

Update every `_fail(...)` call to pass `run_id=run_id` and the correct `stage`:
- backfill failure → `stage="backfill"`, code `EXIT_RETRYABLE`
- panel rebuild failure → `stage="panel"`, code `EXIT_GUARD`
- integrity failure → `stage="integrity"`, code `EXIT_GUARD`
- canonical guard failure → `stage="canonical"`, code `EXIT_GUARD`

After `readiness = compute_readiness(...)`, add heartbeat counters:

```python
    c1, c2, c3 = remaining_bars(readiness["post_approval_ts_count"])
    dup_keys = store.duplicate_keys()
    con2 = sqlite3.connect(f"file:{panel_db}?mode=ro", uri=True)
    con2.execute("PRAGMA query_only=ON")
    try:
        factor_dup = con2.execute(
            "SELECT COUNT(*) - COUNT(DISTINCT ts || '|' || exchange || '|' || "
            "symbol || '|' || factor_id) FROM factor_values"
        ).fetchone()[0]
        ts_rows = [r[0] for r in con2.execute("SELECT DISTINCT ts FROM factor_values ORDER BY ts")]
        parsed = [_parse_dt(t) for t in ts_rows]
        monotonic_ok = all(parsed[i] < parsed[i + 1] for i in range(len(parsed) - 1))
    finally:
        con2.close()
```

Before `write_status(...)`, add the files_touched audit and extend the status dict with:

```python
    files_touched = [str(ohlcv_db), str(panel_db), str(status_out), str(log_out)]
    for f in files_touched:
        assert_write_allowed(Path(f), allowed, denied)
```

Add to the `status` dict:

```python
        "schema_version": 1,
        "run_id": run_id,
        "stage": "complete",
        "C1_remaining": c1,
        "C2_remaining": c2,
        "C3_remaining": c3,
        "backfill_result": {
            "ok": True,
            "rows_fetched": backfill_summary.get("rows_fetched"),
            "rows_written": backfill_summary.get("rows_written"),
            "skipped_incomplete": backfill_summary.get("rows_skipped_incomplete"),
        },
        "panel_result": {
            "ok": True,
            "symbols_with_data": panel_summary.get("symbols_with_data"),
            "symbols_total": panel_summary.get("symbols_total"),
            "total_factor_ts": panel_summary.get("total_factor_ts"),
        },
        "duplicate_keys": dup_keys + factor_dup,
        "monotonicity_status": "OK" if monotonic_ok else "VIOLATION",
        "pit_violation_count": len(panel_summary.get("pit_violations", [])),
        "universe_fingerprint": backfill_summary.get("fingerprint", ""),
        "coverage": f"{panel_summary.get('symbols_with_data')}/{panel_summary.get('symbols_total')}",
```

Replace `"exit_code": 0` with `"exit_code": EXIT_OK`.

- [ ] **Step 5: Run Tasks 1-2 tests to verify GREEN**

Run:
```powershell
python -m pytest tests/test_phase13_accumulate.py tests/test_phase13_write_boundary.py -q -p no:cacheprovider --basetemp "$env:TEMP\p13_t4"
```

Expected: all PASS (incl. the 20 pre-existing tests).

- [ ] **Step 6: Commit**

```bash
git add scripts/phase13_accumulate.py tests/test_phase13_accumulate.py tests/test_phase13_write_boundary.py
git commit -m "feat(phase13): heartbeat schema and write-path boundary hardening"
```

## Task 5: Implement the read-only watchdog `scripts/phase13_health.py`

**Files:**
- Create: `scripts/phase13_health.py`

- [ ] **Step 1: Write the full implementation**

```python
"""Read-only Phase 13 watchdog: detects anomalies, never repairs data.

Exit codes:
  0 = healthy
  2 = warning (retryable: consecutive network failures, stale status)
  3 = alert (integrity / canonical / security / task issues)

Writes only data/phase13_watchdog/ (health-<ts>.json reports + state.json).
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATUS_NAME = "phase13_accumulation_status.json"
LOG_NAME = "phase13_accumulation.ndjson"
UNIVERSE_REL = "universe/binance_spot_v1.json"
PHASE10_FILES = (
    ("phase10_r1/sigforge_evaluation.db", "156ab57db11cc415bcbc4f3a3e39a9de3a052324df535e5b6550d0507cc148d9"),
    ("phase10_r1/alpha_lifecycle.db", "1a376e9ca6da68a6dfd60df7ef77e949e563d4750f8eed39aa701c858a58be94"),
    ("factor_panel_phase10.db", "5b91f0d8d7cf6df85d3abf0f5720462c81be6d4ed8f90301619a3d2008718f53"),
)
CANONICAL_MTIME_NAMES = ("alpha_lifecycle.db", "sigforge_evaluation.db")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _last_ndjson_records(log: Path) -> list[dict]:
    if not log.exists():
        return []
    out = []
    for line in log.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def _task_status(task_name: str) -> dict:
    """Read-only Windows Task Scheduler query. Hermetic tests monkeypatch this."""
    try:
        proc = subprocess.run(
            ["schtasks", "/query", "/tn", task_name, "/xml"],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except Exception as exc:  # pragma: no cover - env dependent
        return {"present": False, "error": str(exc)}
    if proc.returncode != 0 or "TaskName" not in proc.stdout:
        return {"present": False}
    action = proc.stdout
    return {"present": True, "state": "Ready", "action": action}


def _phase10_hashes(phase10_root: Path) -> list[tuple[str, str]]:
    result = []
    for rel, expected in PHASE10_FILES:
        p = phase10_root / rel
        if not p.exists():
            result.append((rel, "MISSING"))
            continue
        import hashlib
        actual = hashlib.sha256(p.read_bytes()).hexdigest()
        result.append((rel, "MATCH" if actual == expected else "MISMATCH"))
    return result


def _universe_fingerprint(universe_file: Path) -> str:
    if not universe_file.exists():
        return ""
    return _load_json(universe_file).get("fingerprint", "")


def _panel_counts(panel_db: Path) -> dict:
    if not panel_db.exists():
        return {"duplicate_keys": -1, "monotonicity_ok": False}
    con = sqlite3.connect(f"file:{panel_db}?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    try:
        dup = con.execute(
            "SELECT COUNT(*) - COUNT(DISTINCT ts || '|' || exchange || '|' || "
            "symbol || '|' || factor_id) FROM factor_values"
        ).fetchone()[0]
        ts_rows = [r[0] for r in con.execute("SELECT DISTINCT ts FROM factor_values ORDER BY ts")]
        parsed = [_iso(t) for t in ts_rows]
        mono = all(parsed[i] < parsed[i + 1] for i in range(len(parsed) - 1))
        return {"duplicate_keys": int(dup), "monotonicity_ok": bool(mono)}
    finally:
        con.close()


def _canonical_mtimes(data_dir: Path) -> dict[str, int | None]:
    return {
        name: ((data_dir / name).stat().st_mtime_ns if (data_dir / name).exists() else None)
        for name in CANONICAL_MTIME_NAMES
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 13 read-only watchdog")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--phase10-root", default=None)
    parser.add_argument("--universe-file", default=None)
    parser.add_argument("--report-dir", default=None)
    parser.add_argument("--task-name", default="SigForge-Phase13-Accumulate")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--stale-heartbeat-hours", type=float, default=12.0)
    parser.add_argument("--bar-stall-hours", type=float, default=24.0)
    parser.add_argument("--exit2-warning", type=int, default=3)
    parser.add_argument("--exit2-alert", type=int, default=6)
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    data_dir = Path(args.data_dir) if args.data_dir else repo_root / "data"
    phase10_root = Path(args.phase10_root) if args.phase10_root else repo_root / "data"
    universe_file = Path(args.universe_file) if args.universe_file else repo_root / "data" / UNIVERSE_REL
    report_dir = Path(args.report_dir) if args.report_dir else data_dir / "phase13_watchdog"
    status = _load_json(data_dir / STATUS_NAME)
    records = _last_ndjson_records(data_dir / LOG_NAME)
    now = _now()
    state_path = report_dir / "state.json"
    prev_state = _load_json(state_path)

    checks: list[dict] = []

    def add(name: str, ok: bool, severity: str, detail: str) -> None:
        checks.append({"name": name, "ok": ok, "severity": severity, "detail": detail})

    last_ts = records[-1].get("run_timestamp") if records else status.get("run_timestamp", "")
    stale = not last_ts or (now - _iso(last_ts)) > timedelta(hours=args.stale_heartbeat_hours)
    add("heartbeat_stale", not stale, "alert" if stale else "ok",
        f"last_run={last_ts or 'none'}")

    tail_exit2 = 0
    for rec in reversed(records):
        if rec.get("exit_code") == 2:
            tail_exit2 += 1
        else:
            break
    sev2 = "ok" if tail_exit2 < args.exit2_warning else ("warning" if tail_exit2 < args.exit2_alert else "alert")
    add("consecutive_exit2", tail_exit2 < args.exit2_alert, sev2, f"count={tail_exit2}")

    latest_bar = status.get("latest_closed_bar", "")
    prev_bar = prev_state.get("latest_closed_bar", "")
    bar_stalled = bool(latest_bar and prev_bar and latest_bar == prev_bar
                       and (now - _iso(prev_state.get("observed_at", now.isoformat()))) > timedelta(hours=args.bar_stall_hours))
    add("bar_progression", not bar_stalled, "alert" if bar_stalled else "ok",
        f"latest={latest_bar or 'none'} prev={prev_bar or 'none'}")

    post = status.get("post_approval_ts_count")
    add("post_approval_count", post is not None, "ok", f"count={post}")

    status_mtime_ok = True
    status_path = data_dir / STATUS_NAME
    if status_path.exists():
        status_mtime_ok = (now - datetime.fromtimestamp(status_path.stat().st_mtime, tz=timezone.utc)) <= timedelta(hours=args.stale_heartbeat_hours)
    add("status_stale", status_mtime_ok, "warning" if not status_mtime_ok else "ok", "mtime check")

    hashes = _phase10_hashes(phase10_root)
    hash_ok = all(s == "MATCH" for _rel, s in hashes)
    add("phase10_hash", hash_ok, "alert" if not hash_ok else "ok", str(hashes))

    mtimes = _canonical_mtimes(data_dir)
    prev_mtimes = prev_state.get("canonical_mtimes", {})
    drift = bool(prev_mtimes) and mtimes != prev_mtimes
    add("canonical_mtime_drift", not drift, "alert" if drift else "ok",
        f"changed={[k for k in mtimes if prev_mtimes.get(k) != mtimes[k]]}")

    fp = _universe_fingerprint(universe_file)
    status_fp = (status.get("backfill_summary") or {}).get("fingerprint", "")
    add("universe_fingerprint", bool(fp) and (not status_fp or fp == status_fp),
        "alert", f"universe={fp} status={status_fp}")

    counts = _panel_counts(data_dir / "factor_panel_phase13.db")
    integrity_ok = counts["duplicate_keys"] == 0 and counts["monotonicity_ok"]
    add("panel_integrity", integrity_ok, "alert" if not integrity_ok else "ok", str(counts))

    task = _task_status(args.task_name)
    task_ok = bool(task.get("present"))
    action_tampered = task_ok and not (
        "phase13_accumulate.py" in task.get("action", "")
        and not any(k in task.get("action", "") for k in (" validate", " cycle", " claim", " approve", " assess", " alpha "))
    )
    add("task_state", task_ok, "alert" if not task_ok else "ok", str(task.get("error", "present")))
    add("task_action", not action_tampered, "alert" if action_tampered else "ok",
        f"tampered={action_tampered}")

    warnings = [c for c in checks if c["severity"] == "warning"]
    alerts = [c for c in checks if c["severity"] == "alert"]
    exit_code = 3 if alerts else (2 if warnings else 0)

    report_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "run_timestamp": now.isoformat(),
        "exit_code": exit_code,
        "checks": checks,
        "summary": {"ok": len(checks) - len(warnings) - len(alerts), "warning": len(warnings), "alert": len(alerts)},
    }
    (report_dir / f"health-{now.strftime('%Y%m%dT%H%M%SZ')}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    state = {
        "observed_at": now.isoformat(),
        "latest_closed_bar": latest_bar,
        "post_approval_ts_count": post,
        "canonical_mtimes": mtimes,
    }
    (report_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, default=str))
    else:
        for c in checks:
            print(f"{c['severity']:7s} {c['name']}: {c['detail']}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Run Task 3 tests to verify GREEN**

Run: `python -m pytest tests/test_phase13_health.py -q -p no:cacheprovider --basetemp "$env:TEMP\p13_t5"`

Expected: all PASS.

- [ ] **Step 3: Commit**

```bash
git add scripts/phase13_health.py tests/test_phase13_health.py
git commit -m "feat(phase13): add read-only watchdog (phase13_health.py)"
```

## Task 6: Harden Task Scheduler registration + add unregister

**Files:**
- Modify: `scripts/phase13_register_cron.ps1`
- Create: `scripts/phase13_unregister_cron.ps1`

- [ ] **Step 1: Harden settings in `phase13_register_cron.ps1`**

Replace the `New-ScheduledTaskSettingsSet` block with:

```powershell
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -WakeToRun `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 5) `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -MultipleInstances IgnoreNew `
    -Hidden
```

Everything else (task name, action, triggers, principal, idempotent re-register) stays.

- [ ] **Step 2: Create `scripts/phase13_unregister_cron.ps1`**

```powershell
# EP1 Phase 13: unregister ONLY the phase13 accumulation scheduled task.
# Other SigForge scheduled tasks are never touched.
$ErrorActionPreference = "Stop"
$TaskName = "SigForge-Phase13-Accumulate"

$Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Unregistered scheduled task: $TaskName"
} else {
    Write-Host "Scheduled task not present: $TaskName"
}
```

- [ ] **Step 3: Static verification + real scheduler verification (authorized)**

Run:
```powershell
powershell -ExecutionPolicy Bypass -File scripts/phase13_register_cron.ps1
$t = Get-ScheduledTask -TaskName SigForge-Phase13-Accumulate
$t.Settings | Select-Object StartWhenAvailable, WakeToRun, RestartCount, RestartInterval, ExecutionTimeLimit, MultipleInstances, Hidden
```

Expected: StartWhenAvailable=True, WakeToRun=True, RestartCount=3, RestartInterval=00:05:00, ExecutionTimeLimit=01:00:00, MultipleInstances=IgnoreNew, Hidden=True; Action still points to `phase13_accumulate.py`.

- [ ] **Step 4: Commit**

```bash
git add scripts/phase13_register_cron.ps1 scripts/phase13_unregister_cron.ps1
git commit -m "chore(phase13): harden task registration and add unregister"
```

## Task 7: systemd artifacts + ops docs

**Files:**
- Create: `deploy/systemd/sigforge-phase13-accumulate.service`
- Create: `deploy/systemd/sigforge-phase13-accumulate.timer`
- Create: `docs/ops/phase13-long-running-ops.md`

- [ ] **Step 1: Create the systemd service**

```ini
[Unit]
Description=SigForge Phase 13 OOS data accumulation (data-only, no research decisions)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=dedicated
WorkingDirectory=/opt/sigforge
ExecStart=/opt/sigforge/.venv/bin/python /opt/sigforge/scripts/phase13_accumulate.py
Restart=on-failure
RestartSec=60
ProtectSystem=strict
ReadWritePaths=/opt/sigforge/data

[Install]
WantedBy=multi-user.target
```

- [ ] **Step 2: Create the timer**

```ini
[Unit]
Description=Run SigForge Phase 13 accumulation every 4h + 15min

[Timer]
OnCalendar=*-*-* 00:15,04:15,08:15,12:15,16:15,20:15
Persistent=true

[Install]
WantedBy=timers.target
```

- [ ] **Step 3: Create `docs/ops/phase13-long-running-ops.md`** with sections: architecture; install/register; unregister; manual run; monitor; watchdog; failure matrix; retry semantics; permission boundary; rollback; troubleshooting; Windows Task Scheduler commands; Linux systemd usage (enable/disable, status, journalctl). Content mirrors design spec sections 3-10/15-16.

- [ ] **Step 4: Commit**

```bash
git add deploy/systemd docs/ops/phase13-long-running-ops.md
git commit -m "chore(phase13): systemd artifacts and ops docs"
```

## Task 8: Integration/security verification suite + final verification

**Files:** none (commands + report)

- [ ] **Step 1: Hermetic integration/security tests**

Run:
```powershell
python -m pytest tests/test_phase13_accumulate.py tests/test_phase13_write_boundary.py tests/test_phase13_health.py -q -p no:cacheprovider --basetemp "$env:TEMP\p13_verify"
```

Expected: all PASS (covers: network failure exit 2, integrity exit 3, canonical write blocked, phase10 hash mismatch, stale heartbeat, consecutive exit=2, task missing, task action tamper, no-repair/no-accumulate-call, duplicate/monotonicity, heartbeat schema).

- [ ] **Step 2: Static verification**

Run:
```powershell
git diff --check
git status --short --branch
git diff --stat master..HEAD
git diff --name-only master..HEAD | Select-String -Pattern 'src/sigforge|data/phase10|alpha_cycle|alpha_lifecycle|sigforge_evaluation|docs/adr/0514'
```

Expected: no whitespace errors; only planned files; **zero** matches on the forbidden surface.

- [ ] **Step 3: Phase 10 integrity + canonical DB check**

Run: recompute SHA256 of the three Phase 10 files vs `PHASE10_FILES`; confirm `data/alpha_lifecycle.db` / `data/sigforge_evaluation.db` mtimes unchanged vs baseline.

- [ ] **Step 4: Live run (honest)**

Run the NEW script from the worktree against the MAIN checkout data (authorized monitor behavior; writes only phase13 files + status/ndjson):

```powershell
cd D:\SigForge\.worktrees\phase13-long-running
python scripts/phase13_accumulate.py `
  --data-dir D:\SigForge\data `
  --phase10-root D:\SigForge\data `
  --universe-file D:\SigForge\data\universe\binance_spot_v1.json
```

Verify: heartbeat fields in `D:\SigForge\data\phase13_accumulation_status.json` (run_id/stage/C1-C3/duplicate_keys/monotonicity_status/pit_violation_count/universe_fingerprint/coverage), ndjson appended, Phase10 MATCH, canonical_touched=false, files_touched ⊆ allowed. If Binance unreachable -> record exit=2 honestly, do not fake data.

- [ ] **Step 5: Live watchdog run**

Run from the worktree against the main data:

```powershell
cd D:\SigForge\.worktrees\phase13-long-running
python scripts/phase13_health.py --json `
  --data-dir D:\SigForge\data `
  --phase10-root D:\SigForge\data `
  --report-dir D:\SigForge\data\phase13_watchdog
```

Confirm exit 0/2/3 consistent with actual state; confirm only `data/phase13_watchdog/` files written; confirm no repair action taken.

- [ ] **Step 6: Final commit (if any test/verification additions)**

```bash
git add tests/
git commit -m "test(phase13): integration and security verification"
```

- [ ] **Step 7: Produce the final delivery report** (files changed / unchanged, test counts, security boundary, scheduler, watchdog, heartbeat sample, exit codes, failure injection, Phase10 SHA256, canonical diff, working tree, commits, push/merge = NO, task registered, Alpha/Profitability/Trading = NOT CLAIMED). Stop on branch.
