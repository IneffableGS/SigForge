"""T3-B — task lifecycle observability / R2 gate independence / shutdown order."""

from __future__ import annotations

import inspect
from datetime import datetime
from types import SimpleNamespace

from sigforge.application.task_registry import TaskRegistry


def _sf(*, submission_v0: bool, recovery_v0: bool) -> SimpleNamespace:
    return SimpleNamespace(
        settings=SimpleNamespace(
            profile_role="trading",
            execution=SimpleNamespace(
                submission_ledger_v0=submission_v0,
                ledger_reconcile_interval_sec=300,
                risk_check_interval_sec=300,
            ),
        ),
        pipeline=SimpleNamespace(
            submission_ledger=object() if submission_v0 else None,
            recovery_v0=recovery_v0,
            fill_recovery=object() if recovery_v0 else None,
        ),
    )


# ---------------- R1: registry ----------------


def test_registry_records_lifecycle_and_errors() -> None:
    reg = TaskRegistry()
    reg.register("periodic_risk_halting", owner="trading_runtime", cadence_sec=300)
    snap = {s["name"]: s for s in reg.snapshot()}
    assert snap["periodic_risk_halting"]["status"] == "running"
    assert snap["periodic_risk_halting"]["exception_count"] == 0

    reg.tick("periodic_risk_halting")
    assert {s["name"]: s for s in reg.snapshot()}["periodic_risk_halting"]["last_tick"] is not None

    reg.exception("periodic_risk_halting", RuntimeError("boom"))
    snap2 = {s["name"]: s for s in reg.snapshot()}
    assert snap2["periodic_risk_halting"]["exception_count"] == 1
    assert "boom" in snap2["periodic_risk_halting"]["last_error"]

    reg.fail_start("periodic_risk_halting", RuntimeError("start boom"))
    assert {s["name"]: s for s in reg.snapshot()}["periodic_risk_halting"]["status"] == "failed_at_start"

    reg.register("heartbeat", owner="runtime_health", cadence_sec=10)
    reg.stop("heartbeat")
    assert reg.snapshot()[-1]["status"] == "stopped"


def test_registry_fail_marks_task_failed() -> None:
    reg = TaskRegistry()
    reg.register("periodic_truth_healing", owner="trading_runtime", cadence_sec=300)
    reg.fail("periodic_truth_healing", RuntimeError("died"))
    snap = {s["name"]: s for s in reg.snapshot()}
    assert snap["periodic_truth_healing"]["status"] == "failed"


# ---------------- R2: fill recovery interval independence ----------------


def test_gate_combinations_independent() -> None:
    from sigforge.application.trading_runtime import (
        should_run_fill_recovery,
        should_run_ledger_reconciliation,
    )

    cases = [
        (True, True, True, True),
        (False, True, False, True),   # ledger OFF / fill ON
        (True, False, True, False),   # ledger ON / fill OFF
        (False, False, False, False),  # both OFF
    ]
    for sub, rec, exp_ledger, exp_fill in cases:
        sf = _sf(submission_v0=sub, recovery_v0=rec)
        assert should_run_ledger_reconciliation(sf) is exp_ledger
        assert should_run_fill_recovery(sf) is exp_fill  # no shared-scope NameError


def test_fill_recovery_interval_not_scoped_to_ledger_interval() -> None:
    from sigforge.api.app import create_app

    src = inspect.getsource(create_app)
    assert "fill_interval = max(60, 300)" in src  # independent resolution
    assert "run_periodic_fill_recovery(sf, interval_sec=interval)" not in src


# ---------------- Shutdown ordering guard ----------------


def test_lifespan_writes_stopping_heartbeat_before_cancel() -> None:
    from sigforge.api.app import create_app

    src = inspect.getsource(create_app)
    stop_idx = src.find('process_status="stopping"')
    cancel_idx = src.find("task.cancel()")
    assert stop_idx != -1
    assert cancel_idx != -1
    assert stop_idx < cancel_idx  # stopping evidence precedes cancellation
