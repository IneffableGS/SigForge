from __future__ import annotations

from typing import Any

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.workflow.context import WorkflowContext


def _check_research_trust(ctx: WorkflowContext, params: dict) -> list[str]:
    if not params.get("research_trust_v0", False):
        return []
    research = getattr(ctx, "research", None)
    if research is None:
        return []
    reasons: list[str] = []
    if not getattr(research, "assumptions", None):
        reasons.append("[RESEARCH_TRUST] assumptions missing")
    if not getattr(research, "live_gap", None):
        reasons.append("[RESEARCH_TRUST] live_gap missing")
    if not getattr(research, "data_period", None):
        reasons.append("[RESEARCH_TRUST] data_period missing")
    return reasons

async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    on_reject = str(params.get("on_reject", "stop")).lower()
    if on_reject not in {"stop", "continue"}:
        raise ValueError(f"alpha_gate on_reject must be stop|continue, got {on_reject!r}")

    if ctx.app is None:
        raise RuntimeError("alpha_gate requires ctx.app")
    trust_reasons = _check_research_trust(ctx, params)
    if trust_reasons:
        _aud = getattr(getattr(ctx, "app", None), "audit", None)
        if _aud is not None:
            try:
                _aud.log_alert("research_trust_gate", {"reasons": trust_reasons, "symbol": ctx.symbol})
            except Exception:
                pass
        _on_rej = str(params.get("on_reject", "stop")).lower()
        if _on_rej == "stop":
            ctx.stop_requested = True
        return {
            "allowed": False,
            "reason": "; ".join(trust_reasons),
            "expected_edge_bps": 0.0,
            "on_reject": _on_rej,
            "stop_requested": ctx.stop_requested,
        }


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
