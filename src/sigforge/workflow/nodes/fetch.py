from __future__ import annotations

from typing import Any

from sigforge.layer1_data.models import SnapshotQuery
from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.app is None:
        raise RuntimeError("fetch_snapshot requires ctx.app")
    settings = getattr(ctx.app, "settings", None)
    limit = int(params.get("ohlcv_limit") or (settings.ohlcv_limit if settings else 100))
    market_type = str(
        params.get("market_type")
        or (settings.market_type if settings else "future")
    )
    snapshot = await ctx.app.hub.get_snapshot(
        SnapshotQuery(
            symbol=ctx.symbol,
            timeframe=ctx.timeframe,
            market_type=market_type,
            ohlcv_limit=limit,
        ),
        trace_id=ctx.trace_id or None,
    )
    ctx.snapshot = snapshot
    bars = len(snapshot.ohlcv) if snapshot and snapshot.ohlcv else 0
    return {"bars": bars, "symbol": ctx.symbol}
