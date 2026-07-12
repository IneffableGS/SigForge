from __future__ import annotations

from typing import Any

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    on_reject = str(params.get("on_reject", "stop")).lower()
    if on_reject not in {"stop", "continue"}:
        raise ValueError(f"alpha_gate on_reject must be stop|continue, got {on_reject!r}")

    if ctx.app is None:
        raise RuntimeError("alpha_gate requires ctx.app")

    profile = params.get("profile") or ctx.extras.get("profile")
    decision_state = ctx.decision_state if isinstance(ctx.decision_state, dict) else None
    result = run_alpha_gate(
        ctx.app,
        ctx.symbol,
        ctx.forecast,
        decision_state,
        profile=profile,
    )

    ctx.gate_result = result
    if not result.allowed and on_reject == "stop":
        ctx.stop_requested = True

    return {
        "allowed": result.allowed,
        "reason": result.reason,
        "expected_edge_bps": result.expected_edge_bps,
        "on_reject": on_reject,
        "stop_requested": ctx.stop_requested,
    }
