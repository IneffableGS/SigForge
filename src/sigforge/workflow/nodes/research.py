from __future__ import annotations

from typing import Any

from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.app is None:
        raise RuntimeError("research requires ctx.app")
    if ctx.snapshot is None:
        raise RuntimeError("research requires ctx.snapshot")
    research = await ctx.app.research_engine.research(
        ctx.symbol,
        ctx.snapshot,
        trace_id=ctx.trace_id or None,
    )
    ctx.research = research
    return {
        "sentiment_score": getattr(research, "sentiment_score", None),
        "confidence": getattr(research, "confidence", None),
    }
