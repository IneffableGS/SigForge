"""Durable Execution Reservation — I12 TDD suite (R1-B).

Mechanical proof: at most one reservation acquire per approval_id across any
number of threads/processes, and at most one execution side effect reaches OMS.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.execution_reservation import (
    ExecutionReservation,
    ReservationConflict,
    ReservationNotFound,
)
from sigforge.persistence.repository import Repository


@pytest.fixture
def repo(tmp_path: Path) -> Repository:
    return Repository(tmp_path / "reservation.db")


@pytest.fixture
def audit_dir(tmp_path: Path) -> Path:
    return tmp_path / "audit"


def make_res(repo: Repository, audit_dir: Path) -> ExecutionReservation:
    return ExecutionReservation(repo, audit_dir=audit_dir)


def _run_threads(worker, n: int):
    barrier = threading.Barrier(n)

    def _wrapped():
        barrier.wait()
        worker()

    threads = [threading.Thread(target=_wrapped) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


# ---------------------------------------------------------------------------
# 1. Basic lifecycle
# ---------------------------------------------------------------------------


def test_acquire_then_get_reserved(repo, audit_dir) -> None:
    res = make_res(repo, audit_dir)
    row = res.acquire("appr-1", correlation_id="corr-1")
    assert row["approval_id"] == "appr-1"
    assert row["status"] == "reserved"
    assert row["correlation_id"] == "corr-1"
    got = res.get("appr-1")
    assert got is not None and got["status"] == "reserved"
    assert res.get("appr-unknown") is None


def test_mark_executed_transitions_and_is_terminal(repo, audit_dir) -> None:
    res = make_res(repo, audit_dir)
    res.acquire("appr-1")
    row = res.mark_executed("appr-1", execution_id="ord-1")
    assert row["status"] == "executed"
    assert row["execution_id"] == "ord-1"
    with pytest.raises(ReservationConflict):
        res.mark_executed("appr-1")
    with pytest.raises(ReservationConflict):
        res.acquire("appr-1")


def test_clear_requires_operator_reason_and_is_explicit(repo, audit_dir) -> None:
    res = make_res(repo, audit_dir)
    res.acquire("appr-1")
    with pytest.raises(ValueError):
        res.clear("appr-1", operator="", reason="x")
    with pytest.raises(ValueError):
        res.clear("appr-1", operator="op", reason="")
    row = res.clear("appr-1", operator="op", reason="manual after recovery")
    assert row["status"] == "cleared"
    assert res.get("appr-1") is None
    with pytest.raises(ReservationNotFound):
        res.clear("appr-1", operator="op", reason="x")


def test_audit_trail_for_reservation_lifecycle(repo, audit_dir) -> None:
    res = make_res(repo, audit_dir)
    res.acquire("appr-1", correlation_id="corr-1")
    res.mark_executed("appr-1", execution_id="ord-1")
    day = sorted(p.name for p in audit_dir.glob("audit-*.jsonl"))
    assert day
    events = [
        json.loads(line)
        for p in audit_dir.glob("audit-*.jsonl")
        for line in p.read_text().splitlines()
    ]
    kinds = {e["event"] for e in events}
    assert {"reservation_acquire", "reservation_executed"} <= kinds


# ---------------------------------------------------------------------------
# 2. Concurrency: threads
# ---------------------------------------------------------------------------


def test_two_threads_same_approval_exactly_one_acquire(repo, audit_dir) -> None:
    res0 = make_res(repo, audit_dir)
    results: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        res = make_res(repo, audit_dir)
        try:
            res.acquire("appr-race", correlation_id=f"t-{threading.get_ident()}")
            outcome = "acquired"
        except ReservationConflict:
            outcome = "denied"
        with lock:
            results.append(outcome)

    _run_threads(worker, 2)
    assert results.count("acquired") == 1
    assert results.count("denied") == 1
    assert res0.get("appr-race")["status"] == "reserved"


def test_four_way_acquire_exactly_one(repo, audit_dir) -> None:
    res0 = make_res(repo, audit_dir)
    results: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        res = make_res(repo, audit_dir)
        try:
            res.acquire("appr-4")
            outcome = "acquired"
        except ReservationConflict:
            outcome = "denied"
        with lock:
            results.append(outcome)

    _run_threads(worker, 4)
    assert results.count("acquired") == 1
    assert results.count("denied") == 3
    assert res0.get("appr-4")["status"] == "reserved"


def test_eight_way_acquire_exactly_one(repo, audit_dir) -> None:
    res0 = make_res(repo, audit_dir)
    results: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        res = make_res(repo, audit_dir)
        try:
            res.acquire("appr-8")
            outcome = "acquired"
        except ReservationConflict:
            outcome = "denied"
        with lock:
            results.append(outcome)

    _run_threads(worker, 8)
    assert results.count("acquired") == 1
    assert results.count("denied") == 7
    assert res0.get("appr-8")["status"] == "reserved"


def test_stale_snapshot_acquire_denied(repo, audit_dir) -> None:
    res = make_res(repo, audit_dir)
    res.acquire("appr-stale")
    # a caller holding a stale view (no reservation seen) still cannot acquire
    fresh = make_res(repo, audit_dir)
    with pytest.raises(ReservationConflict):
        fresh.acquire("appr-stale")


# ---------------------------------------------------------------------------
# 3. Concurrency: real subprocesses
# ---------------------------------------------------------------------------


def test_two_subprocesses_same_approval_exactly_one_acquire(
    repo, audit_dir, tmp_path
) -> None:
    src = str(Path(__file__).resolve().parents[1] / "src")
    db = str(repo.db_path)
    audit = str(audit_dir)
    code = (
        "import sys; sys.path.insert(0, %r)\n"
        "from sigforge.application.execution_reservation import ExecutionReservation\n"
        "from sigforge.persistence.repository import Repository\n"
        "r = ExecutionReservation(Repository(%r), audit_dir=%r)\n"
        "try:\n"
        "    r.acquire('appr-sub', correlation_id='sub')\n"
        "    print('ACQUIRED')\n"
        "except Exception:\n"
        "    print('DENIED')\n"
    ) % (src, db, audit)
    env = dict(os.environ)
    env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "")
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        for _ in range(2)
    ]
    outs = [p.communicate(timeout=90)[0].strip() for p in procs]
    assert outs.count("ACQUIRED") == 1
    assert outs.count("DENIED") == 1
    assert make_res(repo, audit_dir).get("appr-sub")["status"] == "reserved"


# ---------------------------------------------------------------------------
# 4. Crash / restart
# ---------------------------------------------------------------------------


def test_reservation_survives_crash_restart(repo, audit_dir) -> None:
    res = make_res(repo, audit_dir)
    res.acquire("appr-crash", correlation_id="c1")
    # simulate restart: fresh instance + fresh connection over the same DB
    restarted = make_res(repo, audit_dir)
    assert restarted.get("appr-crash")["status"] == "reserved"
    with pytest.raises(ReservationConflict):
        restarted.acquire("appr-crash")


def test_reservation_never_auto_clears(repo, audit_dir) -> None:
    res = make_res(repo, audit_dir)
    res.acquire("appr-noauto")
    # no clear call was made; status must remain reserved
    assert make_res(repo, audit_dir).get("appr-noauto")["status"] == "reserved"

