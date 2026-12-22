"""Research runner: an approved run-once object is computed in a child process (HG-RESEARCH-AUTHORING-1111,
CHG-2026-11-071).

One directory per run, ``<data>/research/runs/<record_id>/``: ``status.json`` (QUEUED -> RUNNING -> DONE | FAILED),
``heartbeat`` (touched by the child while it works), ``log.txt`` (its output) and ``result.json`` (written last,
after the exploration ledger records). No numeric work happens in a request thread of the backend.

- **One at a time.** A second run is refused while one is queued or running.
- **Low priority and a time limit.** The child runs below normal priority and ends itself at its limit.
- **A run that died** (no heartbeat, or past its limit) reads as FAILED. A failed run that wrote no result looked
  at nothing and may be started again by the owner; a run with a result never runs twice.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.research_records import RecordError

REPO_ROOT = Path(__file__).resolve().parents[3]
RUNS_RELPATH = Path("research") / "runs"
RUN_SCRIPT = Path("scripts") / "research" / "research_run.py"
QUEUED, RUNNING, DONE, FAILED = "QUEUED", "RUNNING", "DONE", "FAILED"
TIME_LIMIT_SECONDS = {"strategy_spec": 300, "intraday_spec": 600, "model_experiment": 900, "deep_sequence": 1200,
                      "mining_run": 1800, "holdout_test": 900, "stat_arb_portfolio": 900,
                      "cs_mapt_pair": 2400, "cs_mapt_l1": 1800,
                      "cs_mapt_cs": 1800, "cs_mapt_intra": 1800, "cs_mapt_evt": 2400}
HEARTBEAT_SECONDS = 5.0
STALE_SECONDS = 60.0  # no heartbeat for this long: the child is gone
QUEUE_GRACE_SECONDS = 60.0  # a child that never reported RUNNING
CHILD_MATH_THREADS = "4"

Spawn = Callable[[list[str], Path, Path], int]


def run_dir(data_dir: Path | str, record_id: str) -> Path:
    return Path(data_dir) / RUNS_RELPATH / record_id


def _read(path: Path) -> dict[str, Any] | None:
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def write_status(directory: Path, **fields: Any) -> dict[str, Any]:
    """Merge ``fields`` into the run's status file and put it in place in one step."""
    directory.mkdir(parents=True, exist_ok=True)
    body = {**(_read(directory / "status.json") or {}), **fields}
    tmp = directory / "status.json.tmp"
    tmp.write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(directory / "status.json")
    return body


def _age(path: Path, now: float) -> float | None:
    try:
        return now - path.stat().st_mtime
    except OSError:
        return None


def status(data_dir: Path | str, record_id: str, *, now: float | None = None) -> dict[str, Any] | None:
    """The run's status, or ``None`` when it never started. A queued or running run whose child is gone, or
    that is past its limit, is reported (and recorded) as FAILED."""
    directory = run_dir(data_dir, record_id)
    body = _read(directory / "status.json")
    if body is None:
        return None
    now = time.time() if now is None else now
    state = body.get("state")
    if state in (QUEUED, RUNNING):
        limit = float(TIME_LIMIT_SECONDS.get(str(body.get("kind")), 300))
        beat = _age(directory / "heartbeat", now)
        queued_for = _age(directory / "status.json", now) if state == QUEUED else None
        reason = None
        if state == QUEUED and queued_for is not None and queued_for > QUEUE_GRACE_SECONDS:
            reason = "the run never started"
        elif state == RUNNING and (beat is None or beat > STALE_SECONDS):
            reason = "the run stopped without finishing (no heartbeat)"
        elif state == RUNNING and now - float(body.get("started_epoch") or now) > limit + STALE_SECONDS:
            reason = f"the run passed its limit of {limit:g} s"
        if reason:
            body = write_status(directory, state=FAILED, error=reason,
                                finished_at=datetime.now(timezone.utc).isoformat())
    return {**body, "has_result": (directory / "result.json").is_file()}


def result(data_dir: Path | str, record_id: str) -> dict[str, Any] | None:
    return _read(run_dir(data_dir, record_id) / "result.json")


def active(data_dir: Path | str) -> dict[str, Any] | None:
    """The run that is queued or running now, if any."""
    base = Path(data_dir) / RUNS_RELPATH
    if not base.is_dir():
        return None
    for directory in sorted(p for p in base.iterdir() if p.is_dir()):
        current = status(data_dir, directory.name)
        if current and current.get("state") in (QUEUED, RUNNING):
            return current
    return None


def _spawn(command: list[str], cwd: Path, log: Path) -> int:
    flags = 0
    if os.name == "nt":  # below normal priority, no console window, its own process group
        flags = (subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW
                 | subprocess.CREATE_NEW_PROCESS_GROUP)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(
        [str(cwd / "src"), *([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])])}
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        env.setdefault(name, CHILD_MATH_THREADS)  # a background job on the trading host: few threads, small buffers
    with log.open("ab") as out:
        child = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out,  # noqa: S603
                                 stderr=subprocess.STDOUT, creationflags=flags, env=env,
                                 preexec_fn=None if os.name == "nt" else lambda: os.nice(10))  # noqa: PLW1509
    return child.pid


def start(data_dir: Path | str, kind: str, record_id: str, *, root: Path | str | None = None,
          spawn: Spawn | None = None) -> dict[str, Any]:
    """Queue the run and start its child; ``RecordError`` 409 when another run is active or this one has a result."""
    data_dir, root = Path(data_dir).resolve(), Path(root) if root is not None else REPO_ROOT
    if kind not in TIME_LIMIT_SECONDS:
        raise RecordError(500, "RUN_KIND", f"unknown run kind {kind!r}")
    directory = run_dir(data_dir, record_id)
    if (directory / "result.json").exists():
        raise RecordError(409, "ALREADY_RUN", f"{record_id} already has a result; a run-once object never runs twice")
    busy = active(data_dir)
    if busy is not None:
        raise RecordError(409, "RUN_BUSY", f"{busy.get('record_id')} is {busy.get('state')}; one run at a time")
    (directory / "heartbeat").unlink(missing_ok=True)
    body = write_status(directory, state=QUEUED, kind=kind, record_id=record_id, error=None, started_at=None,
                        finished_at=None, started_epoch=None, queued_at=datetime.now(timezone.utc).isoformat(),
                        time_limit_seconds=TIME_LIMIT_SECONDS[kind])
    command = [sys.executable, str(root / RUN_SCRIPT), kind, "--record-id", record_id, "--data-dir", str(data_dir)]
    try:
        pid = (spawn or _spawn)(command, root, directory / "log.txt")
    except OSError as exc:
        write_status(directory, state=FAILED, error=f"the run could not start: {exc}",
                     finished_at=datetime.now(timezone.utc).isoformat())
        raise RecordError(500, "RUN_START", f"the run could not start: {exc}") from exc
    return write_status(directory, pid=pid) if body else body


def log_tail(data_dir: Path | str, record_id: str, lines: int = 40) -> list[str]:
    try:
        text = (run_dir(data_dir, record_id) / "log.txt").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return text.splitlines()[-lines:]
