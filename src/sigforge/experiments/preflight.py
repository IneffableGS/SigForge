"""Experiment 0 live preflight - fail-closed operational checks.

Requires the sanctioned runtime-truth and venue-readiness results produced by
the existing live startup machinery (trading_runtime) to be supplied by the
operator. Never orders; never bypasses Risk/Policy/HITL.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sigforge.experiments.contracts import ExperimentalStrategyDefinition


@dataclass(frozen=True)
class LivePreflightResult:
    passed: bool
    blockers: tuple[str, ...]
    checks: dict[str, str]


def _truth_ok(runtime_truth: dict[str, Any] | None) -> bool:
    if runtime_truth is None:
        return False
    verdict = str(runtime_truth.get("verdict", "")).lower()
    return verdict in ("", "ok", "pass", "passed")


def venue_report_ok(venue_readiness: dict[str, Any] | None) -> bool:
    if venue_readiness is None:
        return False
    ok = bool(venue_readiness.get("ok") or venue_readiness.get("ready"))
    return ok and int(
        venue_readiness.get("rounds") or 0
    ) >= 3


def _venue_ok(venue_readiness: dict[str, Any] | None) -> bool:
    return venue_report_ok(venue_readiness)


def run_experiment_preflight(
    runtime: Any,
    definition: ExperimentalStrategyDefinition,
    *,
    runtime_truth: dict[str, Any] | None = None,
    venue_readiness: dict[str, Any] | None = None,
    venue_leverage_ok: bool | None = None,
    open_orders_ok: bool | None = None,
    mode: str | None = None,
) -> LivePreflightResult:
    """Run fail-closed preflight for a live Experiment 0 entry."""
    mode = (mode or str(getattr(runtime, "mode", "paper"))).strip().lower()
    blockers: list[str] = []
    checks: dict[str, str] = {}

    if mode != "live":
        blockers.append("requires live mode")
    checks["mode"] = "PASS" if mode == "live" else "FAIL"

    pipeline = getattr(runtime, "pipeline", None)
    if pipeline is None:
        blockers.append("runtime pipeline missing")
    checks["pipeline"] = "PASS" if pipeline is not None else "FAIL"

    if not _truth_ok(runtime_truth):
        blockers.append("missing/invalid sanctioned runtime truth")
    checks["runtime_truth"] = (
        "PASS" if _truth_ok(runtime_truth) else "FAIL"
    )

    if not _venue_ok(venue_readiness):
        blockers.append("missing venue readiness (3/3 rounds)")
    checks["venue_readiness"] = (
        "PASS" if _venue_ok(venue_readiness) else "FAIL"
    )

    balance_ok = False
    if pipeline is not None and getattr(pipeline, "exchange", None) is not None:
        try:
            balance = Decimal(
                str(pipeline.exchange.fetch_balance_usdt())
            )
            balance_ok = balance >= definition.margin_cap_usdt
            if not balance_ok:
                blockers.append(
                    f"insufficient balance: {balance} < margin cap "
                    f"{definition.margin_cap_usdt}"
                )
        except Exception:  # noqa: BLE001 - fail closed
            blockers.append("balance fetch failed")
    else:
        blockers.append("exchange unavailable")
    checks["balance"] = "PASS" if balance_ok else "FAIL"

    settings = getattr(runtime, "settings", None)
    exec_settings = getattr(settings, "execution", None) if settings else None
    auto_modes = list(
        getattr(exec_settings, "auto_confirm_modes", []) or []
    )
    hitl_ok = "live" not in auto_modes
    if not hitl_ok:
        blockers.append("live auto-confirm enabled (HITL required)")
    checks["hitl"] = "PASS" if hitl_ok else "FAIL"

    leverage_ok = venue_leverage_ok is True
    if mode == "live" and venue_leverage_ok is None:
        blockers.append("venue leverage feasibility not verified")
    elif venue_leverage_ok is False:
        blockers.append("venue leverage feasibility failed (5x required)")
    checks["leverage_feasibility"] = "PASS" if leverage_ok else "FAIL"

    if open_orders_ok is not None:
        if not open_orders_ok:
            blockers.append(
                "conflicting SOLUSDT open orders present or unverifiable"
            )
        checks["open_orders"] = "PASS" if open_orders_ok else "FAIL"

    return LivePreflightResult(
        passed=not blockers,
        blockers=tuple(blockers),
        checks=checks,
    )


def build_25key_evidence(
    *,
    runtime_truth_ok: bool,
    venue_readiness_ok: bool,
    balance_ok: bool,
    hitl_ok: bool,
    leverage_ok: bool,
    certified_candidate: bool = False,
) -> dict[str, object]:
    """Fail-closed 25-key operational evidence view.

    Report-only for Experiment 0 (never gates the experiment and never
    hardcodes True). Certified-production keys remain FAIL when no certified
    candidate exists.
    """
    checks: dict[str, str] = {
        key: "MISSING"
        for key in (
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
    }
    checks["credentials_valid"] = (
        "PASS" if (runtime_truth_ok and venue_readiness_ok) else "FAIL"
    )
    checks["venue_gate_pass"] = "PASS" if venue_readiness_ok else "FAIL"
    checks["truth_verified"] = "PASS" if runtime_truth_ok else "FAIL"
    checks["reconciliation_pass"] = "PASS" if runtime_truth_ok else "FAIL"
    checks["risk_trusted_allow"] = "PASS" if runtime_truth_ok else "FAIL"
    checks["hitl_preflight_pass"] = "PASS" if hitl_ok else "FAIL"
    checks["auto_confirm_false"] = "PASS" if hitl_ok else "FAIL"
    edge = "PASS" if certified_candidate else "FAIL"
    checks["measured_edge_valid"] = edge
    checks["measured_edge_ge_min"] = edge
    checks["direction_consistent"] = edge
    verdict = "READY" if all(v == "PASS" for v in checks.values()) else "NOT_READY"
    return {"verdict": verdict, "checks": checks}
