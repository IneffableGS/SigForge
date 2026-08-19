"""Sprint 4 Commit 1: Small-Live HITL Gate (read-only, fail-closed).

Answers ONLY the pre-first-order question READY / BLOCKED using:
  1. production preflight (live_preflight.run_live_preflight)
  2. operational readiness (operational_readiness.build_operational_readiness)
  3. safety state / execution truth / pending approvals (read-only repository)

The gate NEVER executes ``trade --live`` / ``trade-confirm --live``, never
bypasses approval, and never contains first-order evidence in its verdict
(evidence responsibility is separated to ``alpha.first_order_evidence``).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any, Callable

from sigforge.layer7_evolution.alpha.operational_readiness import (
    build_operational_readiness,
)

PreflightRunner = Callable[[Any, str, str], Any]


def _default_preflight(app: Any, symbol: str, profile: str) -> Any:
    from sigforge.application.live_preflight import run_live_preflight

    return run_live_preflight(
        config_dir=getattr(app, "config_dir", "config"),
        data_dir=getattr(app, "data_dir", "data"),
    )


def _pending_approval_count(repository: Any) -> int:
    with sqlite3.connect(f"file:{repository.db_path}?mode=ro", uri=True) as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM pending_approvals WHERE status = 'pending'"
        ).fetchone()
    return int(row[0]) if row else 0


def _read_safety_state(app: Any) -> tuple[bool, str]:
    repository = getattr(app, "repository", None)
    if repository is None:
        return False, "safety: repository unavailable (build with execution)"
    try:
        from sigforge.layer5_execution.safety.state import SafetyState
        from sigforge.layer5_execution.safety.store import load_safety_snapshot

        snapshot = load_safety_snapshot(repository)
        if snapshot is None:
            return False, "safety: state not persisted"
        if snapshot.state != SafetyState.NORMAL:
            return False, f"safety: state={snapshot.state} (require NORMAL)"
        truth = repository.load_execution_truth_state() or {}
        if not bool(truth.get("truth_verified")):
            return False, "safety: execution truth not verified"
        pending = _pending_approval_count(repository)
        if pending > 0:
            return False, f"safety: {pending} pending approval(s) must be resolved first"
        return True, ""
    except Exception as exc:  # noqa: BLE001 - fail closed on any read error
        return False, f"safety: read error: {exc}"


@dataclass(frozen=True)
class HitlGateVerdict:
    verdict: str
    preflight_ok: bool
    readiness_ok: bool
    safety_ok: bool
    reasons: tuple[str, ...]
    human_approval_boundary: str = (
        "Step 8A: sig-forge trade BTC/USDT --live ... -> PendingApproval (no order). "
        "Step 8B: human approval -> sig-forge trade-confirm <approval_id> --live ... "
        "(only real order entry). This gate never executes either."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "preflight_ok": self.preflight_ok,
            "readiness_ok": self.readiness_ok,
            "safety_ok": self.safety_ok,
            "reasons": list(self.reasons),
            "human_approval_boundary": self.human_approval_boundary,
        }


def run_hitl_gate(
    app: Any,
    *,
    symbol: str = "BTC/USDT",
    heartbeat_path: str | None = None,
    preflight_runner: PreflightRunner | None = None,
) -> HitlGateVerdict:
    """Read-only HITL readiness gate (fail-closed)."""
    reasons: list[str] = []
    runner = preflight_runner or _default_preflight
    try:
        result = runner(app, symbol, "live_credible")
        preflight_ok = bool(getattr(result, "ok", False))
    except Exception as exc:  # noqa: BLE001 - fail closed
        preflight_ok = False
        reasons.append(f"preflight_error: {exc}")
    if not preflight_ok:
        reasons.append("preflight: BLOCKED")

    try:
        readiness = build_operational_readiness(
            app.settings, heartbeat_path=heartbeat_path
        )
        readiness_ok = readiness.ok
        if not readiness_ok:
            failed = [item.name for item in readiness.items if not item.ok]
            reasons.append(f"readiness: BLOCKED ({', '.join(failed)})")
    except Exception as exc:  # noqa: BLE001 - fail closed
        readiness_ok = False
        reasons.append(f"readiness_error: {exc}")

    safety_ok, safety_reason = _read_safety_state(app)
    if not safety_ok:
        reasons.append(safety_reason)

    return HitlGateVerdict(
        verdict="READY" if not reasons else "BLOCKED",
        preflight_ok=preflight_ok,
        readiness_ok=readiness_ok,
        safety_ok=safety_ok,
        reasons=tuple(reasons),
    )
