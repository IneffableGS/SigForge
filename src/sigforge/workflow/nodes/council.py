from __future__ import annotations

from typing import Any

from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.app is None:
        raise RuntimeError("council requires ctx.app")
    if ctx.snapshot is None:
        raise RuntimeError("council requires ctx.snapshot")
    decision = getattr(ctx.app, "decision", None)
    if decision is None:
        raise RuntimeError("council requires app.decision")
    state, intent = await decision.analyze(
        ctx.symbol,
        ctx.snapshot,
        ctx.forecast,
        ctx.research,
        ctx.scenario,
        trace_id=ctx.trace_id or None,
        publish=False,
        publish_intent=False,
    )
    ctx.decision_state = state
    ctx.intent = intent
    decision_obj = state.get("decision") if isinstance(state, dict) else None
    action = getattr(decision_obj, "action", None) if decision_obj is not None else None
    return {
        "action": action,
        "has_intent": intent is not None,
        "regime": state.get("regime") if isinstance(state, dict) else None,
    }
