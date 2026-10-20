"""Frontend API compatibility bridge.

Maps React frontend API calls to existing SigForge services.
Returns structured empty responses for not-yet-wired endpoints
(fail-safe: never fabricates data). Serves frontend/dist as SPA.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sigforge.layer1_data.models import SnapshotQuery
from sigforge.application.execution_admin import KillConfirmError, KillSwitch


FAPI_BASE = "https://fapi.binance.com"
_EXCHANGE_INFO_CACHE: dict[str, Any] = {"payload": None, "at": 0.0}
_EXCHANGE_INFO_TTL_SEC = 300.0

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
        sf.mode
    except Exception:
        pass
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


async def _fapi_get(path: str, params: dict | None = None) -> Any:
    from sigforge.layer1_data.http_client import market_data_http_client

    async with market_data_http_client(timeout=15.0) as client:
        resp = await client.get(f"{FAPI_BASE}{path}", params=params)
        resp.raise_for_status()
        return resp.json()


@router.get("/binance/klines")
async def bridge_binance_klines(
    symbol: str = "BTCUSDT",
    interval: str = "1h",
    limit: int = 100,
) -> dict[str, Any]:
    """Public Binance fapi klines (read-only, no credentials)."""
    try:
        raw = await _fapi_get(
            "/fapi/v1/klines",
            {"symbol": symbol.upper(), "interval": interval, "limit": min(max(limit, 1), 1000)},
        )
    except Exception as exc:
        return {"symbol": symbol, "interval": interval, "klines": [], "source": "binance-fapi:error", "detail": str(exc)}
    klines = [
        {
            "time": r[0],
            "open": float(r[1]),
            "high": float(r[2]),
            "low": float(r[3]),
            "close": float(r[4]),
            "volume": float(r[5]),
        }
        for r in raw
    ]
    return {"symbol": symbol.upper(), "interval": interval, "klines": klines, "source": "binance-fapi-public"}


@router.get("/binance/funding-rates")
async def bridge_binance_funding_rates(symbol: str | None = None) -> dict[str, Any]:
    """Public premiumIndex → funding/mark/index (read-only)."""
    try:
        raw = await _fapi_get("/fapi/v1/premiumIndex", {"symbol": symbol.upper()} if symbol else None)
    except Exception as exc:
        return {"rates": [], "source": "binance-fapi:error", "detail": str(exc)}
    rows = raw if isinstance(raw, list) else [raw]
    rates = [
        {
            "symbol": r.get("symbol"),
            "markPrice": float(r.get("markPrice") or 0),
            "indexPrice": float(r.get("indexPrice") or 0),
            "fundingRate": float(r.get("lastFundingRate") or 0),
            "nextFundingTime": r.get("nextFundingTime"),
        }
        for r in rows
    ]
    return {"rates": rates, "source": "binance-fapi-public"}


async def _exchange_info() -> dict[str, Any]:
    now = time.monotonic()
    if _EXCHANGE_INFO_CACHE["payload"] is None or now - _EXCHANGE_INFO_CACHE["at"] > _EXCHANGE_INFO_TTL_SEC:
        _EXCHANGE_INFO_CACHE["payload"] = await _fapi_get("/fapi/v1/exchangeInfo")
        _EXCHANGE_INFO_CACHE["at"] = now
    return _EXCHANGE_INFO_CACHE["payload"]


@router.get("/binance/exchange-info")
async def bridge_binance_exchange_info() -> dict[str, Any]:
    try:
        info = await _exchange_info()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"BINANCE_EXCHANGE_INFO_ERROR: {exc}") from exc
    return {"source": "binance-fapi-public", "exchangeInfo": info}


@router.get("/binance/spec/{symbol}")
async def bridge_binance_symbol_spec(symbol: str) -> dict[str, Any]:
    """Per-symbol contract spec from public exchangeInfo filters."""
    try:
        info = await _exchange_info()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"BINANCE_EXCHANGE_INFO_ERROR: {exc}") from exc
    target = symbol.upper().replace("/", "")
    for entry in info.get("symbols", []):
        if entry.get("symbol") == target:
            return {"symbol": target, "filters": entry.get("filters", []), "contractType": entry.get("contractType"), "status": entry.get("status"), "source": "binance-fapi-public"}
    raise HTTPException(status_code=404, detail=f"SYMBOL_NOT_FOUND: {target}")


@router.get("/binance/test-connection")
async def bridge_binance_test_connection() -> dict[str, Any]:
    """Public connectivity probe against fapi ping."""
    started = time.monotonic()
    try:
        await _fapi_get("/fapi/v1/ping")
    except Exception as exc:
        return {"connected": False, "detail": str(exc), "source": "binance-fapi-public"}
    return {"connected": True, "latencyMs": int((time.monotonic() - started) * 1000), "source": "binance-fapi-public"}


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
async def bridge_governance_status(request: Request) -> dict[str, Any]:
    """Kill-switch state from the real SafetyStateMachine (same source as
    /governance/kill-switch/status). If it cannot be read the flag is None
    (UNKNOWN), never a fail-open False. Authorizations/attempt ledger are not
    aggregated here yet."""
    try:
        kill_switch: dict[str, Any] | None = _kill_switch(request).status()
        active: bool | None = bool(kill_switch["kill_switch"])
        source = "safety-state-machine"
    except Exception as exc:
        import logging

        logging.getLogger(__name__).warning("bridge governance status error: %s", exc)
        kill_switch, active, source = None, None, "frontend-bridge:error"
    return {
        "kill_switch_active": active,
        "kill_switch": kill_switch,
        "authorizations": _empty_list(),
        "attempt_ledger": _empty_list(),
        "source": source,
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


@router.get("/observability/logs")
async def bridge_observability_logs(request: Request, limit: int = 50) -> dict[str, Any]:
    """Delegate to the real AlertStateStore audit history."""
    try:
        from sigforge.application.alerts.engine import AlertStateStore

        sf = request.app.state.sf
        store = AlertStateStore(Path(getattr(sf, "data_dir", "data")) / "alert_state.json")
        return {"logs": store.list_history(limit=min(max(limit, 1), 500)), "source": "alert-state-store"}
    except Exception as exc:
        return {"logs": [], "source": "alert-state-store:error", "detail": str(exc)}


@router.get("/research/cost-model")
async def bridge_research_cost_model() -> dict[str, Any]:
    """Production economic constants (single source of truth in Python)."""
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS

    return {
        "production_min_edge_bps": float(PRODUCTION_MIN_EDGE_BPS),
        "source": "layer7_evolution.alpha.production_contract",
    }


@router.get("/research/p1/pre-registered")
async def bridge_p1_pre_registered(request: Request) -> dict[str, Any]:
    """List pre-registered hypotheses from the real HypothesisRegistry (if wired)."""
    registry = getattr(request.app.state.sf, "hypothesis_registry", None)
    if registry is None:
        raise HTTPException(status_code=501, detail="HYPOTHESIS_REGISTRY_NOT_WIRED: server runtime has no hypothesis_registry")
    items = [h.to_dict() if hasattr(h, "to_dict") else str(h) for h in registry.all()]
    return {"hypotheses": items, "count": len(items), "source": "hypothesis-registry"}


@router.get("/research/p1/evidence-chain/{hypothesis_id}")
async def bridge_p1_evidence_chain(request: Request, hypothesis_id: str) -> dict[str, Any]:
    registry = getattr(request.app.state.sf, "hypothesis_registry", None)
    if registry is None or getattr(registry, "ledger", None) is None:
        raise HTTPException(status_code=501, detail="HYPOTHESIS_REGISTRY_NOT_WIRED: server runtime has no hypothesis_registry ledger")
    events = [e.to_dict() if hasattr(e, "to_dict") else str(e) for e in registry.ledger.events(hypothesis_id)]
    return {"hypothesis_id": hypothesis_id, "events": events, "count": len(events), "source": "hypothesis-ledger"}


@router.get("/lifecycle/p3/decay")
async def bridge_p3_decay(request: Request, symbol: str = "BTC/USDT", regime: str = "") -> dict[str, Any]:
    monitor = getattr(request.app.state.sf, "alpha_decay_monitor", None)
    if monitor is None or not hasattr(monitor, "snapshot"):
        raise HTTPException(status_code=501, detail="DECAY_MONITOR_NOT_WIRED: server runtime has no alpha_decay_monitor")
    return {"symbol": symbol, "snapshot": monitor.snapshot(symbol, regime), "source": "alpha-decay-monitor"}


# --- EXPLICITLY NOT WIRED: 501 with machine-readable reason (never fabricate) ---


@router.post("/binance/order")
async def bridge_binance_order_rejected() -> dict[str, Any]:
    """Deliberately fail-closed: the authorized execution surface is POST /trade
    (API-key + governance). A second unauthenticated order endpoint would bypass
    that boundary, so this route stays a refusal even with approval to wire."""
    raise HTTPException(
        status_code=403,
        detail="TRADING_REQUIRES_AUTH: use POST /trade (API key + governance authorization)",
    )


class EvaluateD8Body(BaseModel):
    authorization_valid: bool = False
    canonical_production_provenance_valid: bool = False
    trade_intent_valid: bool = False
    risk_valid: bool = False
    hitl_valid: bool = False
    venue_valid: bool = False


@router.post("/governance/evaluate-d8")
async def bridge_evaluate_d8(request: Request, body: EvaluateD8Body) -> dict[str, Any]:
    """Delegate to the canonical D8 eligibility predicate (fail-closed, read-only)."""
    from sigforge.application.production_execution_eligibility import (
        current_production_execution_eligibility,
    )

    verdict = current_production_execution_eligibility(
        authorization_valid=body.authorization_valid,
        canonical_production_provenance_valid=body.canonical_production_provenance_valid,
        trade_intent_valid=body.trade_intent_valid,
        risk_valid=body.risk_valid,
        hitl_valid=body.hitl_valid,
        venue_valid=body.venue_valid,
        app=request.app,
    )
    payload = verdict.to_payload() if hasattr(verdict, "to_payload") else {"verdict": str(verdict)}
    return {"verdict": payload, "source": "c06-d8-predicate"}


@router.get("/binance/leverage-brackets")
async def bridge_binance_leverage_brackets_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: /fapi/v1/leverageBracket requires signed auth; frontend uses static official table")


@router.get("/notifications/config")
@router.post("/notifications/config")
async def bridge_notifications_config_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: no persistent notification-config service in local runtime")


@router.post("/notifications/test")
@router.post("/notifications/dispatch")
async def bridge_notifications_dispatch_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: notification dispatch not wired (use /brief + feishu callback)")


@router.get("/baseline/manifest")
@router.get("/baseline/verify")
async def bridge_baseline_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: P0 baseline verification runs via scripts/b1_p0_baseline.py, no REST task runner")


@router.get("/simulation/four-truths")
@router.get("/simulation/p2/ledger-state")
@router.get("/simulation/p2/wal-records")
@router.get("/simulation/p2/research-feedback")
async def bridge_simulation_state_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: no local simulation truth-store service exposed for aggregation")


@router.post("/simulation/recover")
@router.post("/simulation/reconcile")
@router.post("/simulation/execute")
async def bridge_simulation_mutations_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: simulation mutation endpoints require a local reconciliation service (deliberately fail-closed)")


@router.post("/research/p1/deflated-sharpe")
async def bridge_p1_deflated_sharpe(body: dict[str, Any]) -> dict[str, Any]:
    """Pure DSR computation on supplied returns/moments (read-only, no authority)."""
    from sigforge.layer7_evolution.research.deflated_sharpe import (
        DeflatedSharpeError,
        evaluate_deflated_sharpe,
        evaluate_deflated_sharpe_from_stats,
    )

    try:
        if isinstance(body.get("returns"), list):
            result = evaluate_deflated_sharpe(
                body["returns"],
                number_of_trials=int(body.get("number_of_trials", 1)),
                benchmark_sharpe=float(body.get("benchmark_sharpe", 0.0)),
                alpha=float(body.get("alpha", 0.05)),
            )
        else:
            result = evaluate_deflated_sharpe_from_stats(
                observed_sharpe=float(body["observed_sharpe"]),
                skewness_value=float(body["skewness"]),
                kurtosis_value=float(body["kurtosis"]),
                sample_length=int(body["sample_length"]),
                number_of_trials=int(body.get("number_of_trials", 1)),
                benchmark_sharpe=float(body.get("benchmark_sharpe", 0.0)),
                alpha=float(body.get("alpha", 0.05)),
            )
    except (DeflatedSharpeError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"DSR_INPUT_INVALID: {exc}") from exc
    return {"deflated_sharpe": result.to_dict(), "source": "layer7_evolution.research.deflated_sharpe"}


@router.post("/research/p1/walk-forward")
async def bridge_p1_walk_forward_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: heavy validation jobs must not run inside HTTP request lifecycle")


@router.post("/research/assess-economic-edge")
@router.post("/research/certify-candidate")
async def bridge_economic_writes_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: economic-edge assessment / certification are governed CLI flows (scripts + candidate CLI), no unauthenticated REST")


@router.get("/lifecycle/p3/drift")
@router.get("/lifecycle/p3/knowledge-base")
@router.get("/lifecycle/p3/recommendations")
@router.post("/lifecycle/p3/decay-record")
@router.post("/lifecycle/p3/recommendations/approve")
async def bridge_p3_rest_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: P3 lifecycle endpoints not wired to local registry machinery")


@router.get("/infra/p4/artifacts")
@router.get("/infra/p4/workers/status")
@router.get("/infra/p4/jobs")
@router.post("/infra/p4/jobs/submit")
@router.post("/infra/p4/unified/infer")
@router.post("/infra/p4/unified/evaluate")
@router.post("/infra/p4/unified/train")
async def bridge_infra_p4_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: P4 compute-infra job runner not wired to local runtime")


@router.get("/decision/pipeline/analyze")
async def bridge_decision_pipeline_analyze_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: L1-L4 analysis runs via POST /analyze (API key) or `sf analyze`; no frontend-shaped adapter yet")


@router.get("/models/benchmark/results")
@router.post("/models/benchmark/run")
async def bridge_models_benchmark_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: foundation-model benchmark runner not exposed over REST")


def mount_frontend(app: Any) -> None:
    """Mount the frontend bridge routes and static SPA files."""
    app.include_router(router)
    if _DIST.is_dir():
        app.mount("/ui/react", StaticFiles(directory=str(_DIST), html=True), name="frontend")


# --- GOVERNANCE: delegate to the authorized Python control-plane seam ---


def _kill_switch(request: Request) -> Any:
    from sigforge.persistence.repository import Repository

    sf = request.app.state.sf
    data_dir = getattr(sf, "data_dir", None)
    if data_dir is None:
        raise HTTPException(status_code=501, detail="KILL_SWITCH_DATA_DIR_MISSING: server runtime has no data_dir")
    return KillSwitch(Repository(Path(data_dir) / "sigforge.db"))


class KillSwitchBody(BaseModel):
    reason: str
    operator: str = ""
    confirm: str


@router.get("/governance/kill-switch/status")
async def bridge_kill_switch_status(request: Request) -> dict[str, Any]:
    try:
        return _kill_switch(request).status()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"KILL_SWITCH_STATUS_ERROR: {exc}") from exc


@router.post("/governance/kill-switch")
async def bridge_kill_switch_trigger(request: Request, body: KillSwitchBody) -> dict[str, Any]:
    """HALT trading. Manual sources require confirm=KILL_HALT (real SafetyStateMachine)."""
    try:
        ks = _kill_switch(request)
        result = ks.trigger(reason=body.reason, source="rest", operator=body.operator, confirm=body.confirm)
    except HTTPException:
        raise
    except KillConfirmError as exc:
        raise HTTPException(status_code=422, detail=f"KILL_SWITCH_REJECTED: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"KILL_SWITCH_ERROR: {exc}") from exc
    return {"ok": result.ok, "status": ks.status(), "event": getattr(result, "event", None), "message": result.message}


@router.post("/governance/kill-switch/reset")
async def bridge_kill_switch_reset(request: Request, body: KillSwitchBody) -> dict[str, Any]:
    """Resume from HALTED. Requires confirm=RESUME_TRADING (real SafetyStateMachine)."""
    try:
        ks = _kill_switch(request)
        result = ks.resume(confirm=body.confirm, operator=body.operator, reason=body.reason)
    except HTTPException:
        raise
    except KillConfirmError as exc:
        raise HTTPException(status_code=422, detail=f"KILL_SWITCH_RESUME_REJECTED: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"KILL_SWITCH_RESUME_ERROR: {exc}") from exc
    return {"ok": result.ok, "status": ks.status(), "event": getattr(result, "event", None), "message": result.message}


class IssueD7Body(BaseModel):
    strategy_decision_id: str
    approved_by: str
    approval_provenance: str
    symbol: str
    account_scope: str
    maximum_notional: float
    maximum_capital: float
    risk_scope: str = "single_symbol"
    valid_from: str
    valid_until: str
    attempt_cap: int = 1


def _d7_stores(request: Request) -> tuple[Any, Any, Any]:
    """Resolve (authorization_store, decision_store, canonical_adapter) via the
    cold-start provenance assembly — the same composition root as the CLI."""
    sf = request.app.state.sf
    store = getattr(sf, "production_authorization_store", None)
    decision_store = getattr(sf, "strategy_decision_store", None)
    adapter = getattr(sf, "canonical_adapter", None)
    if store is not None and decision_store is not None and adapter is not None:
        return store, decision_store, adapter
    from sigforge.application.production_provenance_assembly import (
        build_production_provenance_assembly,
    )

    assembly = build_production_provenance_assembly(
        data_dir=str(getattr(sf, "data_dir", "data"))
    )
    return assembly.authorization_store, assembly.strategy_decision_store, assembly.strategy_decision_adapter


@router.post("/governance/issue-d7")
async def bridge_issue_d7(request: Request, body: IssueD7Body) -> dict[str, Any]:
    """Delegate to the authorized D7 producer (whole-graph revalidation, fail-closed)."""
    from datetime import datetime
    from decimal import Decimal

    from sigforge.application.production_execution_authorization_producer import (
        ProductionExecutionAuthorizationProducerError,
        produce_production_execution_authorization,
    )

    try:
        store, decision_store, canonical_adapter = _d7_stores(request)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=501, detail=f"AUTHORIZATION_ASSEMBLY_FAILED: {exc}") from exc
    try:
        record = produce_production_execution_authorization(
            strategy_decision_id=body.strategy_decision_id,
            approved_by=body.approved_by,
            approval_provenance=body.approval_provenance,
            symbol=body.symbol,
            account_scope=body.account_scope,
            maximum_notional=Decimal(str(body.maximum_notional)),
            maximum_capital=Decimal(str(body.maximum_capital)),
            risk_scope=body.risk_scope,
            valid_from=datetime.fromisoformat(body.valid_from),
            valid_until=datetime.fromisoformat(body.valid_until),
            store=store,
            strategy_decision_store=decision_store,
            canonical_adapter=canonical_adapter,
            attempt_cap=body.attempt_cap,
        )
    except ProductionExecutionAuthorizationProducerError as exc:
        raise HTTPException(status_code=422, detail=f"D7_REJECTED: {exc}") from exc
    return {"ok": True, "authorization": record.model_dump(mode="json")}


class RevokeD7Body(BaseModel):
    authorization_id: str
    revoked_by: str
    reason: str


@router.post("/governance/revoke-d7")
async def bridge_revoke_d7(request: Request, body: RevokeD7Body) -> dict[str, Any]:
    """Delegate to the authorized D7 producer (append-only revocation)."""
    from sigforge.application.production_execution_authorization_producer import (
        ProductionExecutionAuthorizationProducerError,
        revoke_production_execution_authorization,
    )

    try:
        store, _, _ = _d7_stores(request)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=501, detail=f"AUTHORIZATION_ASSEMBLY_FAILED: {exc}") from exc
    try:
        record = revoke_production_execution_authorization(
            authorization_id=body.authorization_id,
            revoked_by=body.revoked_by,
            reason=body.reason,
            store=store,
        )
    except ProductionExecutionAuthorizationProducerError as exc:
        raise HTTPException(status_code=422, detail=f"D7_REVOKE_REJECTED: {exc}") from exc
    return {"ok": True, "authorization": record.model_dump(mode="json")}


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
