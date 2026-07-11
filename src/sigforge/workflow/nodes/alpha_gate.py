from __future__ import annotations

from typing import Any

from sigforge.layer7_evolution.alpha.gate import compute_expected_edge_bps
from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    on_reject = str(params.get("on_reject", "stop")).lower()
    if on_reject not in {"stop", "continue"}:
        raise ValueError(f"alpha_gate on_reject must be stop|continue, got {on_reject!r}")

    gate = getattr(ctx.app, "alpha_gate", None) if ctx.app is not None else None
    forecast = ctx.forecast
    expected_edge_bps = compute_expected_edge_bps(
        getattr(forecast, "direction_prob", None) if forecast else None,
        confidence=getattr(forecast, "confidence", None) if forecast else None,
    )
    regime = ""
    if isinstance(ctx.decision_state, dict):
        regime = str(ctx.decision_state.get("regime") or "")

    if gate is None:
        # Soft pass when no gate configured
        from sigforge.layer7_evolution.alpha.gate import AlphaGateResult

        result = AlphaGateResult(allowed=True, reason="no_alpha_gate", expected_edge_bps=expected_edge_bps)
    else:
        result = gate.allow(
            expected_edge_bps=expected_edge_bps,
            regime=regime,
            symbol=ctx.symbol,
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
