"""Orchestrator-facing Decision Flow Replay use-case (C-M5-2).

Distinct from:
- OHLCV ``replay-backtest`` / Simulation
- Analysis Trace ``trace replay``
"""

from __future__ import annotations

from typing import Any

from sigforge.persistence.replay.engine import ReplayEngine
from sigforge.persistence.replay.types import ReplayNarrative, ReplayRequest


async def run_decision_replay(
    engine: ReplayEngine,
    *,
    correlation_id: str,
    include_ledger_view: bool = False,
    model_refs: list[dict[str, Any]] | None = None,
) -> ReplayNarrative:
    """Validate inputs → ReplayEngine.replay → Narrative (no CommandBus)."""
    if not (correlation_id or "").strip():
        raise ValueError("correlation_id required")
    request = ReplayRequest(
        correlation_id=correlation_id.strip(),
        include_ledger_view=include_ledger_view,
        model_refs=model_refs or [],
        include_commands=False,
    )
    return await engine.replay(request)
