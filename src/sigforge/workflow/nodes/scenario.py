from __future__ import annotations

from typing import Any

from sigforge.layer3_scenario.engine import ScenarioEngine
from sigforge.workflow.context import WorkflowContext


async def run(ctx: WorkflowContext, params: dict[str, Any]) -> dict[str, Any]:
    if ctx.snapshot is None:
        raise RuntimeError("scenario requires ctx.snapshot")
    settings = getattr(ctx.app, "settings", None) if ctx.app is not None else None
    sc = getattr(settings, "scenario", None) if settings is not None else None
    engine = ScenarioEngine(
        max_agents=int(params.get("max_agents") or (sc.max_agents if sc else 24)),
        simulation_rounds=int(
            params.get("simulation_rounds") or (sc.simulation_rounds if sc else 3)
        ),
        run_only_when_news=bool(
            params.get(
                "run_only_when_news",
                sc.run_only_when_news if sc else True,
            )
        ),
        llm_model=str(params.get("llm_model") or (sc.llm_model if sc else "gpt-4o-mini")),
        extract_entities=bool(
            params.get("extract_entities", sc.extract_entities if sc else True)
        ),
    )
    scenario = await engine.simulate(ctx.symbol, ctx.snapshot)
    ctx.scenario = scenario
    if scenario is None:
        return {"scenario": None}
    return {
        "composite_sentiment": getattr(scenario, "composite_sentiment", None),
        "confidence": getattr(scenario, "confidence", None),
    }
