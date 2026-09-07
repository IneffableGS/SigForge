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


def _venue_ok(venue_readiness: dict[str, Any] | None) -> bool:
    if venue_readiness is None:
        return False
    return bool(venue_readiness.get("ok")) and int(
        venue_readiness.get("rounds") or 0
    ) >= 3


def run_experiment_preflight(
    runtime: Any,
    definition: ExperimentalStrategyDefinition,
    *,
    runtime_truth: dict[str, Any] | None = None,
    venue_readiness: dict[str, Any] | None = None,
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

    return LivePreflightResult(
        passed=not blockers,
        blockers=tuple(blockers),
        checks=checks,
    )
