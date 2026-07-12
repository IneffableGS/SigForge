from __future__ import annotations

from typing import Any

from sigforge.application.decision_pipeline import run_forecast
from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.app is None:
        raise RuntimeError("forecast requires ctx.app")
    if ctx.snapshot is None:
        raise RuntimeError("forecast requires ctx.snapshot")

    horizon = int(params.get("horizon") or ctx.extras.get("horizon") or 12)
    settings = getattr(ctx.app, "settings", None)
    if settings is not None and params.get("horizon") is None and "horizon" not in ctx.extras:
        horizon = int(settings.forecast.default_horizon)

    runtime_ctx = ctx.extras.get("runtime")
    runtime = getattr(runtime_ctx, "flags", None) if runtime_ctx is not None else None
    lh_cfg = getattr(runtime_ctx, "lh_cfg", None) if runtime_ctx is not None else None
    layer_checks = (
        getattr(runtime_ctx, "layer_checks", None) if runtime_ctx is not None else None
    )
    profile = params.get("profile") or ctx.extras.get("profile")

    forecast, _ = await run_forecast(
        ctx.app,
        ctx.symbol,
        ctx.snapshot,
        horizon=horizon,
        trace_id=ctx.trace_id or "",
        profile=profile,
        runtime=runtime,
        lh_cfg=lh_cfg,
        layer_checks=layer_checks,
    )
    ctx.forecast = forecast
    if forecast is None:
        return {"trend": None, "confidence": None}
    return {
        "trend": forecast.trend,
        "confidence": forecast.confidence,
        "horizon": forecast.horizon,
    }
