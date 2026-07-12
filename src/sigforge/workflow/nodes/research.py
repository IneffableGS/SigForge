from __future__ import annotations

from typing import Any

from sigforge.application.decision_pipeline import run_research
from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.app is None:
        raise RuntimeError("research requires ctx.app")
    if ctx.snapshot is None:
        raise RuntimeError("research requires ctx.snapshot")

    runtime_ctx = ctx.extras.get("runtime")
    lh_cfg = getattr(runtime_ctx, "lh_cfg", None) if runtime_ctx is not None else None
    layer_checks = (
        getattr(runtime_ctx, "layer_checks", None) if runtime_ctx is not None else None
    )

    research = await run_research(
        ctx.app,
        ctx.symbol,
        ctx.snapshot,
        trace_id=ctx.trace_id or "",
        lh_cfg=lh_cfg,
        layer_checks=layer_checks,
    )
    ctx.research = research
    return {
        "sentiment_score": getattr(research, "sentiment_score", None),
        "confidence": getattr(research, "confidence", None),
    }
