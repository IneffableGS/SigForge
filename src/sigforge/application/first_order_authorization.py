from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


REQUIRED_KEYS: tuple[str, ...] = (
    "production_config_valid",
    "credentials_valid",
    "clock_heartbeat_valid",
    "data_isolation_valid",
    "universe_valid",
    "l1_data_valid",
    "l2_sol_evidence_valid",
    "l2_calibration_valid",
    "measured_edge_valid",
    "measured_edge_ge_min",
    "alpha_authority_enhance_active",
    "l4_decision_non_hold",
    "direction_consistent",
    "ops_gate_go",
    "venue_gate_pass",
    "truth_verified",
    "reconciliation_pass",
    "risk_trusted_allow",
    "kill_switch_normal",
    "flatten_inactive",
    "hitl_preflight_pass",
    "no_pending_approval_conflict",
    "ledger_provenance_complete",
    "force_open_false",
    "auto_confirm_false",
)


@dataclass(frozen=True)
class FirstOrderAuthorizationResult:
    verdict: Literal["READY", "NOT_READY"]
    reasons: tuple[str, ...]


def evaluate_first_order_authorization(
    checks: dict[str, Any] | None,
) -> FirstOrderAuthorizationResult:
    """Machine-judged first-order authorization.

    Every required key must be present and exactly True. Any missing, false,
    unknown, stale, or non-bool value returns NOT_READY.
    """

    if not isinstance(checks, dict):
        return FirstOrderAuthorizationResult(
            verdict="NOT_READY",
            reasons=("checks payload missing",),
        )

    failures: list[str] = []
    for key in REQUIRED_KEYS:
        value = checks.get(key)
        if value is not True:
            failures.append(f"{key}={value!r}")

    if failures:
        return FirstOrderAuthorizationResult(
            verdict="NOT_READY",
            reasons=tuple(failures),
        )

    return FirstOrderAuthorizationResult(
        verdict="READY",
        reasons=(),
    )

