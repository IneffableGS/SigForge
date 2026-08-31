"""C3 — EvaluationLedger read-only projection for telemetry.

All functions are read-only and fail-safe: a broken/missing ledger yields
zero/None metrics, never a raise (observability must not break /health).
"""
from __future__ import annotations

from typing import Any


def ledger_kind_counts(ledger: Any, kinds: tuple[str, ...]) -> dict[str, int]:
    out: dict[str, int] = {kind: 0 for kind in kinds}
    for kind in kinds:
        try:
            out[kind] = len(ledger.by_kind(kind) or [])
        except Exception:  # noqa: BLE001 - observability never raises
            out[kind] = 0
    return out


def latest_validation_stats(ledger: Any) -> dict[str, Any]:
    """Latest alpha_validation payload (IC / IR / decay), if present."""
    try:
        rows = ledger.by_kind("alpha_validation") or []
    except Exception:  # noqa: BLE001
        rows = []
    payload = rows[-1].get("payload") if rows else {}
    return {
        "ic": payload.get("ic"),
        "ic_ir": payload.get("ic_ir"),
        "decay_halflife_days": payload.get("decay_halflife_days"),
    }


def execution_quality_stats(ledger: Any) -> dict[str, Any]:
    """Execution-gap aggregation, reusing the existing execution_gap report."""
    try:
        from sigforge.layer7_evolution.alpha.execution_gap import (
            build_execution_gap_report,
        )

        report = build_execution_gap_report(ledger, limit=200)
        return {
            "count": report.count,
            "mean_gap_bps": report.mean_gap_bps,
            "p95_gap_bps": report.p95_gap_bps,
        }
    except Exception:  # noqa: BLE001
        return {"count": 0, "mean_gap_bps": None, "p95_gap_bps": None}
