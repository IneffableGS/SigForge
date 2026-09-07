"""Experiment-scoped sanctioned live readiness gate (EXPERIMENTAL only).

Independent of Production R7. Never writes CertificationDecision, never
creates Candidates, never grants Production authority, and never modifies R7.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sigforge.experiments.contracts import (
    ExperimentalStrategyDefinition,
    canonical_fingerprint,
)

EXPERIMENT_LIVE_READY = "EXPERIMENT_LIVE_READY"
EXPERIMENT_LIVE_BLOCKED = "EXPERIMENT_LIVE_BLOCKED"
EXPERIMENT_LIVE_INVALID = "EXPERIMENT_LIVE_INVALID"

EXPECTED_SYMBOL = "SOLUSDT"
EXPECTED_MARGIN_CAP_USDT = "10"
EXPECTED_NOTIONAL_CAP_USDT = "50"
EXPECTED_LEVERAGE = 5


@dataclass(frozen=True)
class LiveReadinessVerdict:
    verdict: str
    reasons: tuple[str, ...]
    fingerprint: str
    created_at_utc: str


def _bool_label(value: bool | None) -> str:
    if value is None:
        return "UNKNOWN"
    return "PASS" if value else "FAIL"


def evaluate_experiment_live_readiness(
    *,
    definition: ExperimentalStrategyDefinition,
    admission: dict[str, Any] | None,
    runtime_truth_ok: bool | None,
    venue_readiness_ok: bool | None,
    i1: bool | None,
    i2: bool | None,
    i3: bool | None,
    hitl_ok: bool | None,
    protector_enabled: bool | None,
    open_position: bool | None,
    conflicting_experiment: bool | None,
    recovery_ready: bool | None,
    kill_switch_ok: bool | None,
    now: datetime | None = None,
    admission_max_age_seconds: int = 7 * 24 * 3600,
) -> LiveReadinessVerdict:
    """Fail-closed readiness verdict; READY only when every condition is true."""
    now = now or datetime.now(timezone.utc)
    reasons: list[str] = []

    if (
        definition.symbol != EXPECTED_SYMBOL
        or definition.timeframe != "5m"
        or str(definition.margin_cap_usdt) != EXPECTED_MARGIN_CAP_USDT
        or str(definition.notional_cap_usdt) != EXPECTED_NOTIONAL_CAP_USDT
        or definition.leverage != EXPECTED_LEVERAGE
    ):
        return LiveReadinessVerdict(
            verdict=EXPERIMENT_LIVE_INVALID,
            reasons=("definition does not match frozen Experiment 0 contract",),
            fingerprint=canonical_fingerprint(
                {"verdict": EXPERIMENT_LIVE_INVALID, "definition_fp": definition.fingerprint()}
            ),
            created_at_utc=now.isoformat(),
        )

    if admission is None:
        reasons.append("admission missing")
    else:
        fp = admission.get("strategy_fingerprint")
        if fp != definition.fingerprint():
            return LiveReadinessVerdict(
                verdict=EXPERIMENT_LIVE_INVALID,
                reasons=("admission definition fingerprint mismatch",),
                fingerprint=canonical_fingerprint(
                    {
                        "verdict": EXPERIMENT_LIVE_INVALID,
                        "definition_fp": definition.fingerprint(),
                        "admission_fp": fp,
                    }
                ),
                created_at_utc=now.isoformat(),
            )
        approved_at = admission.get("approved_at_utc")
        if approved_at:
            try:
                parsed = datetime.fromisoformat(approved_at)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                if (now - parsed).total_seconds() > admission_max_age_seconds:
                    reasons.append("admission expired")
            except ValueError:
                reasons.append("admission timestamp invalid")

    checks: dict[str, bool | None] = {
        "runtime_truth_ok": runtime_truth_ok,
        "venue_readiness_ok": venue_readiness_ok,
        "i1_safety": i1,
        "i2_convergence": i2,
        "i3_position_sync": i3,
        "hitl_ok": hitl_ok,
        "protector_enabled": protector_enabled,
        "no_open_position": None if open_position is None else not open_position,
        "no_conflicting_experiment": (
            None if conflicting_experiment is None else not conflicting_experiment
        ),
        "recovery_ready": recovery_ready,
        "kill_switch_ok": kill_switch_ok,
    }
    labels = {key: _bool_label(value) for key, value in checks.items()}
    for key, ok in checks.items():
        if ok is not True:
            reasons.append(f"{key}={labels[key]}")

    verdict = EXPERIMENT_LIVE_READY if not reasons else EXPERIMENT_LIVE_BLOCKED
    fingerprint = canonical_fingerprint(
        {
            "verdict": verdict,
            "experiment_id": definition.experiment_id,
            "definition_fingerprint": definition.fingerprint(),
            "checks": labels,
            "reasons": reasons,
        }
    )
    return LiveReadinessVerdict(
        verdict=verdict,
        reasons=tuple(reasons),
        fingerprint=fingerprint,
        created_at_utc=now.isoformat(),
    )
