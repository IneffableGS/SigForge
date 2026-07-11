from __future__ import annotations

from typing import Any

from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.app is None:
        raise RuntimeError("forecast requires ctx.app")
    if ctx.snapshot is None:
        raise RuntimeError("forecast requires ctx.snapshot")
    horizon = int(params.get("horizon") or 12)
    settings = getattr(ctx.app, "settings", None)
    if settings is not None:
        horizon = int(params.get("horizon") or settings.forecast.default_horizon)
    forecast = await ctx.app.forecast_engine.forecast(
        ctx.symbol,
        ctx.snapshot,
        horizon=horizon,
        trace_id=ctx.trace_id or None,
    )
    ctx.forecast = forecast
    if forecast is None:
        return {"trend": None, "confidence": None}
    return {
        "trend": forecast.trend,
        "confidence": forecast.confidence,
        "horizon": forecast.horizon,
    }
