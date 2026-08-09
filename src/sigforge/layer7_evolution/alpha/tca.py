"""Sprint 2B: transaction-cost analysis (TCA) summary — read-only."""

from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.alpha.execution_quality import (
    ExecutionQualityObserver,
)


def tca_summary(bridge_path: str | Path) -> dict:
    """Slippage TCA summary from recorded bridge fills (ADR-0306 read-only)."""
    obs = ExecutionQualityObserver(bridge_path).observe(symbol=None)
    return {
        "avg_slippage_bps": round(obs.avg_slippage_bps, 4),
        "p50_slippage_bps": round(obs.median_slippage_bps, 4),
        "p95_slippage_bps": round(obs.p95_slippage_bps, 4),
        "sample_count": obs.sample_count,
        "observation_only": True,
    }
