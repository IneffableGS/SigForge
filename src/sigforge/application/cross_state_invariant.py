"""Cross-State Invariant Contract — machine-verifiable (truth invariant T2, ADR-0515).

Invariants bind LIVE mode only:

    I1  LIVE => safety_state == normal
    I2  LIVE => no UNKNOWN/SUBMITTING execution state (reconciliation-only;
                missing data is fail-closed — no age/grace heuristic)
    I3  LIVE => position_sync == synced and not opens_blocked
    I4  LIVE => readiness ready (R7 consumer)
    I5  promote -> LIVE requires I1 ^ I2 ^ I3 ^ I4
    I6  violation => reject new intent + opens_blocked + alert (fail-closed);
        recovery requires explicit reconciliation convergence

This is a non-Frozen contract/enforcement layer: the evaluator is pure and
testable; production consumers are the CLI promote path and the application
publish gate. Frozen pipeline-level enforcement is Wave E (NOT authorized).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CrossStateSnapshot:
    mode: str
    safety_state: str | None = None
    submission_states: list[str] | None = None
    position_sync: str | None = None
    opens_blocked: bool | None = None
    readiness_ready: bool | None = None


@dataclass(frozen=True)
class InvariantVerdict:
    ok: bool
    violated: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class IntentInvariantRejection:
    """I6 fail-closed outcome: reject intent, block opens, alert."""

    reason: str
    intent_id: str
    violated: list[str]
    opens_blocked: bool = True
    alert: bool = True


_NON_CONVERGED = {"unknown", "submitting"}


def reconciliation_converged(submission_states: list[str] | None) -> bool:
    """Reconciliation-only convergence: UNKNOWN/SUBMITTING never auto-pass."""
    if submission_states is None:
        return False
    return not any(str(s).strip().lower() in _NON_CONVERGED for s in submission_states)


def evaluate_cross_state_invariants(snapshot: CrossStateSnapshot) -> InvariantVerdict:
    mode = str(snapshot.mode or "").strip().lower()
    if mode != "live":
        return InvariantVerdict(ok=True)

    violated: list[str] = []
    reasons: list[str] = []

    safety = str(snapshot.safety_state or "").strip().lower()
    if safety != "normal":
        violated.append("I1")
        reasons.append(f"safety_state={safety or 'unknown'} (required normal)")

    if not reconciliation_converged(snapshot.submission_states):
        violated.append("I2")
        reasons.append("non-converged submission state (UNKNOWN/SUBMITTING; reconciliation-only)")

    sync = str(snapshot.position_sync or "").strip().lower()
    if sync != "synced" or snapshot.opens_blocked:
        violated.append("I3")
        reasons.append(f"position_sync={sync or 'unknown'} opens_blocked={snapshot.opens_blocked}")

    if snapshot.readiness_ready is not True:
        violated.append("I4")
        reasons.append("readiness not READY (R7 consumer)")

    return InvariantVerdict(ok=not violated, violated=violated, reasons=reasons)


def evaluate_live_promotion(snapshot: CrossStateSnapshot) -> InvariantVerdict:
    """I5: promote->LIVE requires I1 ^ I2 ^ I3 ^ I4."""
    return evaluate_cross_state_invariants(snapshot)


def invariant_rejection_for(verdict: InvariantVerdict, *, intent_id: str) -> IntentInvariantRejection:
    """I6: materialize the fail-closed rejection for a violated verdict."""
    return IntentInvariantRejection(
        reason="cross_state_invariant_violation",
        intent_id=intent_id,
        violated=list(verdict.violated),
    )


def snapshot_from_app(app: Any) -> CrossStateSnapshot:
    """Read-only snapshot from a runtime app (non-Frozen gatherer).

    Submission/position-sync data is not exposed here, so those inputs stay
    None and fail closed for LIVE (no fabricated convergence). Readiness is
    wired to the existing R7 consumer (``current_readiness_verdict``).
    """
    mode_runtime = getattr(app, "mode_runtime", None)
    context = getattr(mode_runtime, "context", None) if mode_runtime is not None else None
    mode = str(getattr(context, "mode", None) or getattr(app, "mode", "") or "")
    trading_state = (
        str(getattr(context, "trading_state", None) or "")
        if context is not None
        else ""
    )
    from sigforge.application.readiness.small_live_readiness import (
        current_readiness_verdict,
    )

    ready = current_readiness_verdict().eligible
    return CrossStateSnapshot(
        mode=mode,
        safety_state=trading_state or None,
        readiness_ready=bool(ready),
    )


def evaluate_startup_invariants(app: Any) -> InvariantVerdict:
    """Startup check: live startup with incomplete convergence fails closed."""
    return evaluate_cross_state_invariants(snapshot_from_app(app))


def evaluate_periodic_invariants(app: Any) -> InvariantVerdict:
    """Periodic check (same fail-closed contract as startup)."""
    return evaluate_cross_state_invariants(snapshot_from_app(app))


def snapshot_from_pipeline(pipeline: Any) -> CrossStateSnapshot:
    """Read-only snapshot from a real ExecutionPipeline (Wave E).

    Consumes the existing authorities only (no second truth):
    - submission states: ``pipeline.submission_ledger.states()``
    - position sync: ``pipeline.position_sync.recovery_state`` / ``opens_blocked``
    - safety state: ``pipeline.trading_context.trading_state``
    - readiness: existing R7 consumer
    Missing authority objects degrade to None => fail-closed for LIVE.
    """
    mode = str(getattr(pipeline, "mode", "") or "")
    ctx = getattr(pipeline, "trading_context", None)
    trading_state = (
        str(getattr(ctx, "trading_state", None) or "")
        if ctx is not None
        else ""
    )

    submission_states = None
    ledger = getattr(pipeline, "submission_ledger", None)
    if ledger is not None:
        try:
            submission_states = [
                str(getattr(entry, "state", "")) for entry in ledger.states()
            ]
        except Exception:  # noqa: BLE001 - read failure is fail-closed, not a guess
            submission_states = None

    position_sync: str | None = None
    opens_blocked: bool | None = None
    pos_sync = getattr(pipeline, "position_sync", None)
    if pos_sync is not None:
        try:
            position_sync = str(getattr(pos_sync, "recovery_state", "") or "")
            opens_blocked = bool(getattr(pos_sync, "opens_blocked", None))
        except Exception:  # noqa: BLE001 - read failure is fail-closed
            position_sync = None

    from sigforge.application.readiness.small_live_readiness import (
        current_readiness_verdict,
    )

    ready = current_readiness_verdict().eligible
    return CrossStateSnapshot(
        mode=mode,
        safety_state=trading_state or None,
        submission_states=submission_states,
        position_sync=position_sync,
        opens_blocked=opens_blocked,
        readiness_ready=bool(ready),
    )


def evaluate_live_execution_invariants(pipeline: Any) -> InvariantVerdict:
    """I6 runtime gate: evaluate a real pipeline's LIVE cross-state invariants."""
    return evaluate_cross_state_invariants(snapshot_from_pipeline(pipeline))


def evaluate_runtime_invariants_for(sf: Any) -> InvariantVerdict:
    """Centralized runtime wiring helper (startup/periodic consumers).

    Real ``ExecutionPipeline`` instances are enforced fail-closed; non-execution
    harnesses (mocks/backtest drivers) are not enforceable here and return ok
    (their pipelines are never LIVE production execution paths).
    """
    from sigforge.layer5_execution.pipeline import ExecutionPipeline

    pipeline = getattr(sf, "pipeline", None)
    if isinstance(pipeline, ExecutionPipeline):
        return evaluate_live_execution_invariants(pipeline)
    return InvariantVerdict(ok=True)
