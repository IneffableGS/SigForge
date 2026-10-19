"""Frontend API compatibility bridge.

Maps React frontend API calls to existing SigForge services.
Returns structured empty responses for not-yet-wired endpoints
(fail-safe: never fabricates data). Serves frontend/dist as SPA.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

router = APIRouter(prefix="/api", tags=["frontend-bridge"])

_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _empty_list() -> list[dict[str, Any]]:
    return []


@router.get("/health")
async def bridge_health() -> dict[str, Any]:
    return {
        "status": "OK",
        "timestamp_utc": _utc_now(),
        "version": "1.0.0",
        "governance": {
            "certified_candidate": "NONE",
            "real_trading_eligible": False,
            "production_min_edge_bps": 22.0,
        },
    }


@router.get("/binance/symbols")
async def bridge_binance_symbols(limit: int = 100) -> dict[str, Any]:
    return {"symbols": _empty_list(), "count": 0, "source": "frontend-bridge:not-wired"}


@router.get("/binance/symbols/stats")
async def bridge_binance_symbols_stats() -> dict[str, Any]:
    return {"tierCounts": {}, "totalSymbols": 0, "source": "frontend-bridge:not-wired"}


@router.get("/binance/tickers")
async def bridge_binance_tickers() -> dict[str, Any]:
    return {"tickers": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/binance/account")
async def bridge_binance_account() -> dict[str, Any]:
    return {"connected": False, "authenticated": False, "source": "frontend-bridge:not-wired"}


@router.get("/governance/status")
async def bridge_governance_status() -> dict[str, Any]:
    return {
        "kill_switch_active": False,
        "authorizations": _empty_list(),
        "attempt_ledger": _empty_list(),
        "source": "frontend-bridge:not-wired",
    }


@router.get("/research/datasets")
async def bridge_research_datasets() -> dict[str, Any]:
    return {"datasets": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/research/runs")
async def bridge_research_runs() -> dict[str, Any]:
    return {"runs": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/research/evidence")
async def bridge_research_evidence() -> dict[str, Any]:
    return {"evidence": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/research/certification")
async def bridge_research_certification() -> dict[str, Any]:
    return {"certified_candidate": None, "source": "frontend-bridge:not-wired"}


@router.get("/simulation/execution-truths")
async def bridge_simulation_execution_truths() -> dict[str, Any]:
    return {"execution_truths": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/simulation/economic-samples")
async def bridge_simulation_economic_samples() -> dict[str, Any]:
    return {"economic_samples": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/simulation/research-intents")
async def bridge_simulation_research_intents() -> dict[str, Any]:
    return {"research_intents": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/models")
async def bridge_models() -> dict[str, Any]:
    return {"models": _empty_list(), "experiments": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/observability/metrics")
async def bridge_observability_metrics() -> dict[str, Any]:
    return {
        "metrics": {"apiRequests": 0, "activeSymbols": 0, "lastAnalysisMs": 0},
        "source": "frontend-bridge:not-wired",
    }


def mount_frontend(app: Any) -> None:
    """Mount the frontend bridge routes and static SPA files."""
    app.include_router(router)
    if _DIST.is_dir():
        app.mount("/ui/react", StaticFiles(directory=str(_DIST), html=True), name="frontend")

