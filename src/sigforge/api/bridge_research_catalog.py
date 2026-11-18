"""Research-object bridge reads for the React frontend: the main line, factors, strategies, model experiments.

Routes (all GET, read-only, public like the other ``/api/research`` reads):

- ``/api/research/workflow``                  six stages, two exits, hypotheses in play (``research_workflow``);
- ``/api/research/factors``                   the factor library with definitions and latest screens;
- ``/api/research/factors/{entry_id}``        one entry: every screen, its diagnostics, where it leads;
- ``/api/research/exploration-ledger``        trials by batch, cumulative count, the noise benchmark;
- ``/api/research/strategies``                the incubation strategies: spec, evidence, decision, scope;
- ``/api/research/strategies/{strategy_id}``  one strategy with its weekly series and trials;
- ``/api/models/experiments``                 model experiments (dataset, trials, decision) and the volatility model.

Every route reads files the research jobs wrote under the workspace data dir (``api.workspace``) plus the
tracked specs and registries; nothing is computed from market data in the request, and a missing file gives
``null`` or an empty list with the reason. The figures are exploratory. Nothing here screens, preregisters,
qualifies, certifies or authorizes anything, and tiers and capital stay behind ``/api/experimental`` (API key).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir

router = APIRouter(prefix="/api", tags=["frontend-bridge-research-catalog"])


def _data(request: Request) -> Path:
    return workspace_data_dir(request) or Path("data")


def _factors(data_dir: Path) -> dict[str, Any]:
    from sigforge.application.factor_catalog import factor_catalog

    return factor_catalog(data_dir)


def _factor(data_dir: Path, entry_id: str) -> dict[str, Any] | None:
    from sigforge.application.factor_catalog import factor_detail
    from sigforge.application.strategy_research import factor_uses, strategy_table

    return factor_detail(data_dir, entry_id, uses=factor_uses(strategy_table(data_dir)["strategies"], data_dir=data_dir))


def _ledger(data_dir: Path) -> dict[str, Any]:
    from sigforge.application.factor_catalog import exploration_ledger_view

    return exploration_ledger_view(data_dir)


def _workflow(data_dir: Path) -> dict[str, Any]:
    from sigforge.application.research_workflow import research_workflow

    return research_workflow(data_dir)


def _strategies(data_dir: Path) -> dict[str, Any]:
    from sigforge.application.strategy_research import strategy_table

    return strategy_table(data_dir)


def _strategy(data_dir: Path, strategy_id: str) -> dict[str, Any] | None:
    from sigforge.application.strategy_research import strategy_detail

    return strategy_detail(data_dir, strategy_id)


def _experiments(data_dir: Path) -> dict[str, Any]:
    from sigforge.application.strategy_research import model_experiments

    return model_experiments(data_dir)


@router.get("/research/workflow")
async def bridge_research_workflow(request: Request) -> dict[str, Any]:
    """The research main line: stage counts, the two exits, the hypotheses in play (read-only)."""
    return await run_in_threadpool(_workflow, _data(request))


@router.get("/research/factors")
async def bridge_research_factors(request: Request) -> dict[str, Any]:
    """The factor library: every entry with its definition, latest screen and state (exploratory, read-only)."""
    return await run_in_threadpool(_factors, _data(request))


@router.get("/research/factors/{entry_id}")
async def bridge_research_factor(request: Request, entry_id: str) -> dict[str, Any]:
    """One library entry: all its screens, the diagnostics of the latest one and where it leads."""
    found = await run_in_threadpool(_factor, _data(request), entry_id)
    if found is None:
        raise HTTPException(status_code=404, detail="UNKNOWN_FACTOR_ENTRY")
    return found


@router.get("/research/exploration-ledger")
async def bridge_research_exploration_ledger(request: Request) -> dict[str, Any]:
    """Trials by batch in the order they were recorded, with the cumulative count (read-only)."""
    return await run_in_threadpool(_ledger, _data(request))


@router.get("/research/strategies")
async def bridge_research_strategies(request: Request) -> dict[str, Any]:
    """The incubation strategies: spec, evidence, recorded decision and scope membership (read-only)."""
    return await run_in_threadpool(_strategies, _data(request))


@router.get("/research/strategies/{strategy_id}")
async def bridge_research_strategy(request: Request, strategy_id: str) -> dict[str, Any]:
    """One strategy with its spec fields, weekly series and trial or variant results."""
    found = await run_in_threadpool(_strategy, _data(request), strategy_id)
    if found is None:
        raise HTTPException(status_code=404, detail="UNKNOWN_STRATEGY")
    return found


@router.get("/models/experiments")
async def bridge_models_experiments(request: Request) -> dict[str, Any]:
    """Model experiments (dataset, trials, decision) and the volatility model evaluation (read-only)."""
    return await run_in_threadpool(_experiments, _data(request))
