"""Read-only Phase 13 watchdog: detects anomalies, never repairs data.

Exit codes:
  0 = healthy
  2 = warning (retryable: consecutive network failures, stale status)
  3 = alert (integrity / canonical / security / task issues)

Writes only data/phase13_watchdog/ (health-<ts>.json reports + state.json).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.subproc import no_window_creation_flags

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
            creationflags=no_window_creation_flags(),
        )
    except Exception as exc:  # pragma: no cover - env dependent
        return {"present": False, "error": str(exc)}
    if proc.returncode != 0 or "<Task" not in proc.stdout:
        return {"present": False}
    return {"present": True, "state": "Ready", "action": proc.stdout}


def _phase10_hashes(phase10_root: Path) -> list[tuple[str, str]]:
    result = []
    for rel, expected in PHASE10_FILES:
        p = phase10_root / rel
        if not p.exists():
            result.append((rel, "MISSING"))
            continue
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
    universe_file = Path(args.universe_file) if args.universe_file else data_dir / UNIVERSE_REL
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
    add("heartbeat_stale", not stale, "alert" if stale else "ok", f"last_run={last_ts or 'none'}")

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
    prev_observed = prev_state.get("observed_at", "")
    bar_stalled = bool(
        latest_bar and prev_bar and latest_bar == prev_bar
        and prev_observed
        and (now - _iso(prev_observed)) > timedelta(hours=args.bar_stall_hours)
    )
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
    fp_ok = bool(fp) and (not status_fp or fp == status_fp)
    add("universe_fingerprint", fp_ok, "alert" if not fp_ok else "ok",
        f"universe={fp} status={status_fp}")

    counts = _panel_counts(data_dir / "factor_panel_phase13.db")
    integrity_ok = counts["duplicate_keys"] == 0 and counts["monotonicity_ok"]
    add("panel_integrity", integrity_ok, "alert" if not integrity_ok else "ok", str(counts))

    task = _task_status(args.task_name)
    task_ok = bool(task.get("present"))
    action = task.get("action", "")
    action_tampered = task_ok and not (
        "phase13_accumulate.py" in action
        and not any(k in action for k in (" validate", " cycle", " claim", " approve", " assess", " alpha "))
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
        "summary": {
            "ok": len(checks) - len(warnings) - len(alerts),
            "warning": len(warnings),
            "alert": len(alerts),
        },
    }
    (report_dir / f"health-{now.strftime('%Y%m%dT%H%M%SZ')}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    state = {
        "observed_at": now.isoformat(),
        "latest_closed_bar": latest_bar,
        "post_approval_ts_count": post,
        "canonical_mtimes": mtimes,
    }
    (state_path).write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, default=str))
    else:
        for c in checks:
            print(f"{c['severity']:7s} {c['name']}: {c['detail']}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
