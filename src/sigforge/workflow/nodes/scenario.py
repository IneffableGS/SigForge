from __future__ import annotations

from typing import Any

from sigforge.application.decision_pipeline import run_scenario
from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.snapshot is None:
        raise RuntimeError("scenario requires ctx.snapshot")

    runtime_ctx = ctx.extras.get("runtime")
    lh_cfg = getattr(runtime_ctx, "lh_cfg", None) if runtime_ctx is not None else None
    layer_checks = (
        getattr(runtime_ctx, "layer_checks", None) if runtime_ctx is not None else None
    )
    profile = params.get("profile") or ctx.extras.get("profile")

    scenario = await run_scenario(
        ctx.app,
        ctx.symbol,
        ctx.snapshot,
        profile=profile,
        lh_cfg=lh_cfg,
        layer_checks=layer_checks,
        scenario_overrides=params,
    )
    ctx.scenario = scenario
    if scenario is None:
        return {"scenario": None}
    return {
        "composite_sentiment": getattr(scenario, "composite_sentiment", None),
        "confidence": getattr(scenario, "confidence", None),
    }
