from __future__ import annotations

from typing import Any

from sigforge.application.decision_pipeline import prepare_snapshot
from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.app is None:
        raise RuntimeError("fetch_snapshot requires ctx.app")
    profile = params.get("profile") or ctx.extras.get("profile")
    snapshot, horizon, runtime = await prepare_snapshot(
        ctx.app,
        ctx.symbol,
        timeframe=ctx.timeframe,
        profile=profile,
        trace_id=ctx.trace_id or None,
        horizon=params.get("horizon"),
    )
    ctx.snapshot = snapshot
    ctx.extras["horizon"] = horizon
    ctx.extras["runtime"] = runtime
    bars = len(snapshot.ohlcv) if snapshot and snapshot.ohlcv else 0
    return {"bars": bars, "symbol": ctx.symbol, "horizon": horizon}
