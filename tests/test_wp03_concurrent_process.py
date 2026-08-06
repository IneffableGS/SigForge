"""WP-03: true process-level concurrency (separate Python processes)."""

from __future__ import annotations

import subprocess
import sys

from tests.test_wp03_approval_atomicity import _intent, _manager


def test_two_os_processes_concurrent_confirm_exactly_one_winner(tmp_path):
    """Two independent OS processes confirm the same approval_id -> 1 winner."""
    db = tmp_path / "proc.db"
    mgr, _store, _repo = _manager(db)
    approval = mgr.create_pending(_intent("sig-proc1"))
    assert approval is not None

    code = """
import sys
from sigforge.persistence.repository import Repository
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.layer5_execution.approval import ApprovalManager

repo = Repository(sys.argv[1])
store = ExecutionStore(repo)
mgr = ApprovalManager(store)
try:
    got = mgr.confirm(sys.argv[2])
    print("WINNER" if got is not None else "LOSER")
except Exception as exc:
    print("ERROR", type(exc).__name__)
"""

    procs = [
        subprocess.Popen(
            [sys.executable, "-c", code, str(db), approval.approval_id],
            stdout=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    outs = [p.communicate(timeout=60)[0].strip() for p in procs]
    winners = sum(1 for o in outs if "WINNER" in o)
    assert winners == 1, f"expected exactly 1 winner, got {outs}"


def test_two_os_processes_n8_concurrent_confirm_exactly_one_winner(tmp_path):
    """N=8 concurrent OS processes -> exactly 1 winner (8 losers)."""
    db = tmp_path / "proc8.db"
    mgr, _store, _repo = _manager(db)
    approval = mgr.create_pending(_intent("sig-proc8"))
    assert approval is not None

    code = """
import sys
from sigforge.persistence.repository import Repository
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.layer5_execution.approval import ApprovalManager

repo = Repository(sys.argv[1])
store = ExecutionStore(repo)
mgr = ApprovalManager(store)
try:
    got = mgr.confirm(sys.argv[2])
    print("WINNER" if got is not None else "LOSER")
except Exception as exc:
    print("ERROR", type(exc).__name__)
"""

    procs = [
        subprocess.Popen(
            [sys.executable, "-c", code, str(db), approval.approval_id],
            stdout=subprocess.PIPE,
            text=True,
        )
        for _ in range(8)
    ]
    outs = [p.communicate(timeout=90)[0].strip() for p in procs]
    winners = sum(1 for o in outs if "WINNER" in o)
    assert winners == 1, f"expected exactly 1 winner, got {outs}"
