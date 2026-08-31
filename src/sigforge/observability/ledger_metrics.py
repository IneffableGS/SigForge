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
        "ic": payload.get("ic", payload.get("ic_mean")),
        "ic_ir": payload.get("ic_ir"),
        "decay_halflife_days": payload.get(
            "decay_halflife_days", payload.get("decay")
        ),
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


def governance_ledger_counts(ledger: Any) -> dict[str, int]:
    """C3.4/C3.6: approval/override/learning governance events (real ledger kinds)."""
    return ledger_kind_counts(
        ledger,
        ("human_override", "extends_prior", "alpha_learning_trigger", "live_alpha"),
    )


def factor_panel_health(panel_store: Any) -> dict[str, Any]:
    """C3.3: read-only FactorPanelStore health (record count + latest panel age)."""
    try:
        timestamps = panel_store.list_timestamps(exchange="binance", limit=1)
        latest = timestamps[0] if timestamps else None
        return {"latest_timestamp": latest, "has_panel": latest is not None}
    except Exception:  # noqa: BLE001
        return {"latest_timestamp": None, "has_panel": False}
