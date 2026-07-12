from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel

from sigforge.application.decision_pipeline import (
    prepare_snapshot,
    run_alpha_gate,
    run_council,
    run_forecast,
    run_research,
    run_scenario,
)
from sigforge.application.schema import AnalyzeResult
from sigforge.layer7_evolution.alpha.gate import AlphaGateResult
from sigforge.workflow.context import WorkflowContext
from sigforge.workflow.nodes import alpha_gate as alpha_gate_node
from sigforge.workflow.nodes import council as council_node
from sigforge.workflow.nodes import forecast as forecast_node
from sigforge.workflow.nodes import research as research_node
from sigforge.workflow.nodes import scenario as scenario_node

_CONFIDENCE_FIELDS = (
    "forecast_confidence",
    "research_sentiment",
    "research_confidence",
    "decision_confidence",
)

_EXACT_FIELDS = (
    "forecast_trend",
    "forecast_horizon",
    "decision_action",
    "regime",
    "gate_allowed",
    "gate_reason",
)


class CompareSnapshot(BaseModel):
    symbol: str
    timeframe: str
    forecast_trend: str | None = None
    forecast_confidence: float | None = None
    forecast_horizon: int | None = None
    research_sentiment: float | None = None
    research_confidence: float | None = None
    decision_action: str | None = None
    decision_confidence: float | None = None
    regime: str | None = None
    gate_allowed: bool | None = None
    gate_reason: str | None = None


def _decision_from_state(state: Any) -> Any | None:
    if not isinstance(state, dict):
        return None
    return state.get("decision")


def _regime_from_state(state: Any, *, fallback: str = "") -> str | None:
    if isinstance(state, dict):
        regime = state.get("regime")
        if regime is not None:
            return str(regime)
    return fallback or None


def build_compare_snapshot(
    *,
    symbol: str,
    timeframe: str,
    forecast: Any | None = None,
    research: Any | None = None,
    decision_state: Any | None = None,
    gate: AlphaGateResult | None = None,
    regime: str | None = None,
) -> CompareSnapshot:
    decision = _decision_from_state(decision_state)
    resolved_regime = regime if regime is not None else _regime_from_state(decision_state)
    return CompareSnapshot(
        symbol=symbol,
        timeframe=timeframe,
        forecast_trend=getattr(forecast, "trend", None) if forecast is not None else None,
        forecast_confidence=getattr(forecast, "confidence", None) if forecast is not None else None,
        forecast_horizon=getattr(forecast, "horizon", None) if forecast is not None else None,
        research_sentiment=getattr(research, "sentiment_score", None) if research is not None else None,
        research_confidence=getattr(research, "confidence", None) if research is not None else None,
        decision_action=getattr(decision, "action", None) if decision is not None else None,
        decision_confidence=getattr(decision, "confidence", None) if decision is not None else None,
        regime=resolved_regime,
        gate_allowed=gate.allowed if gate is not None else None,
        gate_reason=gate.reason if gate is not None else None,
    )


def snapshot_from_analyze_result(
    result: AnalyzeResult,
    *,
    gate: AlphaGateResult | None = None,
    timeframe: str | None = None,
) -> CompareSnapshot:
    tf = timeframe or getattr(result.snapshot, "timeframe", None) or "1h"
    return build_compare_snapshot(
        symbol=result.symbol,
        timeframe=tf,
        forecast=result.forecast,
        research=result.research,
        decision_state={"decision": result.decision, "regime": result.regime},
        gate=gate,
        regime=result.regime or None,
    )


def snapshot_from_workflow_context(
    ctx: WorkflowContext,
    *,
    timeframe: str | None = None,
) -> CompareSnapshot:
    return build_compare_snapshot(
        symbol=ctx.symbol,
        timeframe=timeframe or ctx.timeframe,
        forecast=ctx.forecast,
        research=ctx.research,
        decision_state=ctx.decision_state,
        gate=ctx.gate_result,
    )


def _values_equal(field: str, left: Any, right: Any, *, tol_confidence: float) -> bool:
    if left is None and right is None:
        return True
    if left is None or right is None:
        return False
    if field in _CONFIDENCE_FIELDS:
        return abs(float(left) - float(right)) <= tol_confidence
    return left == right


def diff_compare(
    a: CompareSnapshot,
    b: CompareSnapshot,
    *,
    tol_confidence: float = 0.05,
) -> list[dict]:
    diffs: list[dict] = []
    for field in _CONFIDENCE_FIELDS + _EXACT_FIELDS:
        left = getattr(a, field)
        right = getattr(b, field)
        if _values_equal(field, left, right, tol_confidence=tol_confidence):
            continue
        kind = "confidence" if field in _CONFIDENCE_FIELDS else "exact"
        diffs.append(
            {
                "field": field,
                "analyze": left,
                "workflow": right,
                "kind": kind,
            }
        )
    return diffs


def snapshots_match(
    a: CompareSnapshot,
    b: CompareSnapshot,
    *,
    tol_confidence: float = 0.05,
) -> bool:
    return not diff_compare(a, b, tol_confidence=tol_confidence)


async def collect_pipeline_compare_snapshot(
    app: Any,
    *,
    symbol: str,
    timeframe: str,
    snapshot: Any,
    horizon: int,
    runtime_ctx: Any,
    profile: str | None,
    trace_id: str,
) -> CompareSnapshot:
    runtime = runtime_ctx.flags
    lh_cfg = runtime_ctx.lh_cfg
    layer_checks = list(runtime_ctx.layer_checks)

    forecast, regime_hint = await run_forecast(
        app,
        symbol,
        snapshot,
        horizon=horizon,
        trace_id=trace_id,
        profile=profile,
        runtime=runtime,
        lh_cfg=lh_cfg,
        layer_checks=layer_checks,
    )
    scenario = await run_scenario(
        app,
        symbol,
        snapshot,
        profile=profile,
        lh_cfg=lh_cfg,
        layer_checks=layer_checks,
    )
    research = await run_research(
        app,
        symbol,
        snapshot,
        trace_id=trace_id,
        lh_cfg=lh_cfg,
        layer_checks=layer_checks,
    )
    state, _ = await run_council(
        app,
        symbol,
        snapshot,
        forecast,
        research,
        scenario,
        trace_id=trace_id,
        publish=False,
        publish_intent=False,
        runtime=runtime,
    )
    gate = run_alpha_gate(app, symbol, forecast, state, profile=profile)
    return build_compare_snapshot(
        symbol=symbol,
        timeframe=timeframe,
        forecast=forecast,
        research=research,
        decision_state=state,
        gate=gate,
        regime=_regime_from_state(state, fallback=regime_hint),
    )


async def collect_workflow_compare_snapshot(
    app: Any,
    *,
    symbol: str,
    timeframe: str,
    snapshot: Any,
    horizon: int,
    runtime_ctx: Any,
    profile: str | None,
    trace_id: str,
) -> CompareSnapshot:
    ctx = WorkflowContext(
        symbol=symbol,
        timeframe=timeframe,
        trace_id=trace_id,
        app=app,
        snapshot=snapshot,
    )
    ctx.extras["horizon"] = horizon
    ctx.extras["runtime"] = runtime_ctx
    if profile is not None:
        ctx.extras["profile"] = profile

    await forecast_node.run(ctx, {})
    await scenario_node.run(ctx, {})
    await research_node.run(ctx, {})
    await council_node.run(ctx, {})
    await alpha_gate_node.run(ctx, {"on_reject": "continue"})
    return snapshot_from_workflow_context(ctx, timeframe=timeframe)


async def compare_analyze_workflow(
    app: Any,
    symbol: str,
    *,
    timeframe: str | None = None,
    profile: str | None = None,
    tol_confidence: float = 0.05,
) -> dict[str, Any]:
    trace_id = uuid.uuid4().hex[:12]
    snapshot, horizon, runtime_ctx = await prepare_snapshot(
        app,
        symbol,
        timeframe=timeframe,
        profile=profile,
        trace_id=trace_id,
    )
    tf = getattr(snapshot, "timeframe", None) or timeframe or "1h"

    shared = {
        "symbol": symbol,
        "timeframe": tf,
        "snapshot": snapshot,
        "horizon": horizon,
        "runtime_ctx": runtime_ctx,
        "profile": profile,
        "trace_id": trace_id,
    }
    analyze_snap = await collect_pipeline_compare_snapshot(app, **shared)
    workflow_snap = await collect_workflow_compare_snapshot(app, **shared)
    diffs = diff_compare(analyze_snap, workflow_snap, tol_confidence=tol_confidence)
    return {
        "matches": not diffs,
        "symbol": symbol,
        "timeframe": tf,
        "profile": profile,
        "tol_confidence": tol_confidence,
        "analyze": analyze_snap.model_dump(),
        "workflow": workflow_snap.model_dump(),
        "diffs": diffs,
    }
