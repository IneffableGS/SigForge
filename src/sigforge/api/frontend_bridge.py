"""Frontend API compatibility bridge.

Maps React frontend API calls to existing SigForge services.
Returns structured empty responses for not-yet-wired endpoints
(fail-safe: never fabricates data). Serves frontend/dist as SPA.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sigforge.layer1_data.models import SnapshotQuery

router = APIRouter(prefix="/api", tags=["frontend-bridge"])

_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _universe_service(request: Request) -> Any:
    from sigforge.application.universe_helpers import universe_service_for

    return universe_service_for(request.app.state.sf)


def _empty_list() -> list[dict[str, Any]]:
    return []


@router.get("/health")
async def bridge_health(request: Request) -> dict[str, Any]:
    try:
        sf = request.app.state.sf
        mode = sf.mode
    except Exception:
        mode = "unknown"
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
async def bridge_binance_symbols(request: Request, search: str = "", limit: int = 50, offset: int = 0) -> dict[str, Any]:
    try:
        svc = _universe_service(request)
        result = svc.list_symbols(search=search, limit=limit, offset=offset)
        data = result.model_dump() if hasattr(result, "model_dump") else dict(result)
        data["source"] = "python-universe-service"
        return data
    except Exception as exc:
        import logging; logging.getLogger(__name__).warning("bridge symbols error: %s", exc)
        return {"symbols": _empty_list(), "count": 0, "source": "frontend-bridge:error", "detail": str(exc)}


@router.get("/binance/symbols/stats")
async def bridge_binance_symbols_stats(request: Request) -> dict[str, Any]:
    try:
        svc = _universe_service(request)
        result = svc.stats()
        data = result.model_dump() if hasattr(result, "model_dump") else dict(result)
        data["source"] = "python-universe-service"
        return data
    except Exception:
        return {"tierCounts": {}, "totalSymbols": 0, "source": "frontend-bridge:error"}


@router.get("/binance/tickers")
async def bridge_binance_tickers() -> dict[str, Any]:
    return {"tickers": _empty_list(), "source": "frontend-bridge:not-wired"}


@router.get("/binance/account")
async def bridge_binance_account() -> dict[str, Any]:
    return {"connected": False, "authenticated": False, "source": "frontend-bridge:not-wired"}


@router.get("/data-layers")
async def bridge_data_layers(
    request: Request,
    symbol: str = "BTC/USDT",
    timeframe: str = "1h",
) -> dict[str, Any]:
    """Snapshot subset for the L1-L5 data-layers view (read-only)."""
    try:
        sf = request.app.state.sf
        snap = await sf.hub.get_snapshot(
            SnapshotQuery(symbol=symbol, timeframe=timeframe),
            publish=False,
        )
    except Exception as exc:
        import logging

        logging.getLogger(__name__).warning("bridge data-layers error: %s", exc)
        return {"available": False, "source": "frontend-bridge:error", "detail": str(exc)}
    bars = [b.model_dump(mode="json") for b in snap.ohlcv]
    news = [n.model_dump(mode="json") for n in snap.news[-10:]]
    return {
        "available": True,
        "symbol": snap.symbol,
        "timeframe": snap.timeframe,
        "analysis_venue": snap.analysis_venue,
        "bar_count": len(bars),
        "ohlcv_tail": bars[-10:],
        "funding_rate": snap.funding_rate,
        "open_interest": snap.open_interest,
        "mark_price": snap.mark_price,
        "orderflow": snap.orderflow if isinstance(snap.orderflow, dict) else None,
        "fear_greed_index": snap.fear_greed_index,
        "onchain": snap.onchain,
        "news": news,
        "news_count": len(snap.news),
        "source": "market-data-hub",
    }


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


# --- HIGH RISK: fail-closed, explicit refusal (never fabricate success) ---


@router.post("/binance/order")
async def bridge_binance_order_rejected() -> dict[str, Any]:
    """FAIL-CLOSED: trading requires authenticated session + governance gates."""
    raise HTTPException(status_code=403, detail="TRADING_REQUIRES_AUTH: use /trade endpoint with API key and governance authorization")


@router.post("/governance/issue-d7")
async def bridge_issue_d7_rejected() -> dict[str, Any]:
    """FAIL-CLOSED: D7 authorization requires human governance decision."""
    raise HTTPException(status_code=403, detail="GOVERNANCE_REQUIRES_AUTH: D7 authorization requires human decision + authenticated session")


@router.post("/governance/revoke-d7")
async def bridge_revoke_d7_rejected() -> dict[str, Any]:
    """FAIL-CLOSED: D7 revocation requires authenticated governance session."""
    raise HTTPException(status_code=403, detail="GOVERNANCE_REQUIRES_AUTH: D7 revocation requires authenticated session")


# --- NOT YET WIRED: explicit 501, not fabricating data ---


@router.post("/models/ai-assist")
async def bridge_ai_assist_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_IMPLEMENTED: AI assistant bridge not yet wired to Python llm_client")


@router.post("/models/compare")
async def bridge_model_compare_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_IMPLEMENTED: model comparison bridge not yet wired")


@router.post("/models/experiments")
async def bridge_model_experiments_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_IMPLEMENTED: experiment creation bridge not yet wired")


@router.post("/research/claim-evaluate")
async def bridge_claim_evaluate_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_IMPLEMENTED: claim evaluation bridge not yet wired to AlphaGate")


@router.post("/simulation/run")
async def bridge_simulation_run_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_IMPLEMENTED: simulation bridge not yet wired to execution pipeline")
