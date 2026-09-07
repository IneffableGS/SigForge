"""Experiment-scoped runtime truth gatherer (no R7 / no Certification)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from sigforge.application.cross_state_invariant import (
    reconciliation_converged,
    snapshot_from_pipeline,
)
from sigforge.application.trading_runtime import (
    run_risk_halting_check,
    run_trading_startup_recovery,
)
from sigforge.experiments.contracts import canonical_fingerprint


@dataclass(frozen=True)
class ExperimentRuntimeTruth:
    ok: bool
    account_truth: bool | None
    risk_truth: bool | None
    i1: bool | None
    i2: bool | None
    i3: bool | None
    reasons: tuple[str, ...]
    fingerprint: str


def evaluate_runtime_truth(
    *,
    account_truth: bool | None,
    risk_truth: bool | None,
    i1: bool | None,
    i2: bool | None,
    i3: bool | None,
) -> ExperimentRuntimeTruth:
    checks = {
        "account_truth": account_truth,
        "risk_truth": risk_truth,
        "i1_safety": i1,
        "i2_convergence": i2,
        "i3_position_sync": i3,
    }
    reasons = [key for key, value in checks.items() if value is not True]
    fingerprint = canonical_fingerprint(checks)
    return ExperimentRuntimeTruth(
        ok=not reasons,
        account_truth=account_truth,
        risk_truth=risk_truth,
        i1=i1,
        i2=i2,
        i3=i3,
        reasons=tuple(reasons),
        fingerprint=fingerprint,
    )


async def gather_experiment_runtime_truth(
    app: Any,
    *,
    recovery_fn: Callable[[Any], dict[str, Any]] | None = None,
    risk_fn: Callable[[Any], Awaitable[dict[str, Any]]] | None = None,
) -> ExperimentRuntimeTruth:
    """Gather real account/risk/recovery + I1-I3 evidence (read-only).

    Uses the sanctioned run_trading_startup_recovery / run_risk_halting_check
    and cross_state_invariant.snapshot_from_pipeline. Missing evidence stays
    UNKNOWN -> fail-closed. R7 is never consulted.
    """
    recovery_fn = recovery_fn or run_trading_startup_recovery
    risk_fn = risk_fn or run_risk_halting_check

    recovery: dict[str, Any] | None = None
    try:
        try:
            recovery = recovery_fn(app, venue_connected=True)
        except TypeError:
            recovery = recovery_fn(app)
    except Exception:  # noqa: BLE001
        recovery = None
    account_truth: bool | None = None
    if recovery is not None:
        account_truth = bool(
            recovery.get("phase") == "ready"
            and recovery.get("truth_verified") is True
        )

    risk: dict[str, Any] | None = None
    try:
        risk = await asyncio.wait_for(risk_fn(app), timeout=30)
    except Exception:  # noqa: BLE001
        risk = None
    risk_truth: bool | None = None
    if risk is not None:
        risk_truth = bool(risk.get("kind") == "noop")

    snapshot = None
    try:
        snapshot = snapshot_from_pipeline(app.pipeline)
    except Exception:  # noqa: BLE001
        snapshot = None
    i1: bool | None = None
    i2: bool | None = None
    i3: bool | None = None
    if snapshot is not None:
        if snapshot.safety_state is not None:
            i1 = snapshot.safety_state == "normal"
        if snapshot.submission_states is not None:
            i2 = reconciliation_converged(snapshot.submission_states)
        if snapshot.position_sync is not None:
            i3 = (
                snapshot.position_sync == "synced"
                and not bool(snapshot.opens_blocked)
            )
    return evaluate_runtime_truth(
        account_truth=account_truth,
        risk_truth=risk_truth,
        i1=i1,
        i2=i2,
        i3=i3,
    )
