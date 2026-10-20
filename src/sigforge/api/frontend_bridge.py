"""Frontend API compatibility bridge.

Maps React frontend API calls to existing SigForge services.
Returns structured empty responses for not-yet-wired endpoints
(fail-safe: never fabricates data). Serves frontend/dist as SPA.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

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


# --- BINANCE PUBLIC MARKET DATA (master BinanceService / BinanceMetadataRegistry contracts) ---
#
# Field names follow origin/master so the ported React UI reads them as-is;
# pre-master bridge fields are kept where they do not collide. Values Binance
# did not return are null (master's seeded fallbacks are not reproduced). See
# sigforge.api.binance_market_contracts for the shaping rules.

_SYMBOL_REGISTRY_CACHE: dict[str, Any] = {"rows": None, "at": 0.0, "updated_ms": None}
_SYMBOL_REGISTRY_TTL_SEC = 300.0
_FUNDING_INFO_CACHE: dict[str, Any] = {"payload": None, "at": 0.0}
_FUNDING_INFO_TTL_SEC = 300.0


async def _fapi_get(path: str, params: dict | None = None) -> Any:
    from sigforge.layer1_data.http_client import market_data_http_client

    async with market_data_http_client(timeout=15.0) as client:
        resp = await client.get(f"{FAPI_BASE}{path}", params=params)
        resp.raise_for_status()
        return resp.json()


async def _exchange_info() -> dict[str, Any]:
    now = time.monotonic()
    if _EXCHANGE_INFO_CACHE["payload"] is None or now - _EXCHANGE_INFO_CACHE["at"] > _EXCHANGE_INFO_TTL_SEC:
        _EXCHANGE_INFO_CACHE["payload"] = await _fapi_get("/fapi/v1/exchangeInfo")
        _EXCHANGE_INFO_CACHE["at"] = now
    return _EXCHANGE_INFO_CACHE["payload"]


async def _symbol_registry() -> tuple[list[dict[str, Any]], int | None, str]:
    """exchangeInfo + 24hr ticker -> master EnrichedSymbolMeta rows (cached)."""
    from sigforge.api import binance_market_contracts as mc

    now = time.monotonic()
    cache = _SYMBOL_REGISTRY_CACHE
    cfg = mc.load_universe_tiers()
    if cache["rows"] is None or now - cache["at"] > _SYMBOL_REGISTRY_TTL_SEC:
        info, tickers = await asyncio.gather(_exchange_info(), _fapi_get("/fapi/v1/ticker/24hr"))
        cache["rows"] = mc.build_symbol_registry(info, tickers if isinstance(tickers, list) else [], cfg)
        cache["at"] = now
        cache["updated_ms"] = int(time.time() * 1000)
    return cache["rows"], cache["updated_ms"], cfg.source


def _market_error(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"


@router.get("/binance/symbols")
async def bridge_binance_symbols(
    search: str = "",
    limit: int | None = None,
    offset: int = 0,
    minTier: str | None = None,
    sortBy: str | None = None,
) -> dict[str, Any]:
    """master GET /binance/symbols: ``{success, total, count, symbols: EnrichedSymbolMeta[]}``."""
    from sigforge.api import binance_market_contracts as mc

    if minTier and minTier not in mc.TIER_LEVEL:
        raise HTTPException(status_code=422, detail=f"UNKNOWN_TIER: {minTier} (expected one of {list(mc.TIER_ORDER)})")
    try:
        registry, updated_ms, tier_source = await _symbol_registry()
    except Exception as exc:
        logging.getLogger(__name__).warning("bridge symbols error: %s", exc)
        return {
            "success": False,
            "error": _market_error(exc),
            "total": 0,
            "count": 0,
            "symbols": [],
            "source": "binance-fapi:error",
        }
    rows = mc.query_symbols(registry, min_tier=minTier, search=search, sort_by=sortBy)
    start = max(offset, 0)
    page = rows[start : start + limit] if limit and limit > 0 else rows[start:]
    return {
        "success": True,
        "total": len(rows),
        "count": len(page),
        "symbols": page,
        "limit": limit,
        "offset": start,
        "lastUpdatedUtc": mc.ms_to_iso(updated_ms),
        "tierConfigSource": tier_source,
        "source": "binance-fapi-public",
    }


@router.get("/binance/symbols/stats")
async def bridge_binance_symbols_stats(request: Request) -> dict[str, Any]:
    """master GET /binance/symbols/stats: ``{success, stats: {totalSymbols, tierCounts, lastUpdatedUtc}}``.

    The local UniverseService stats (exchange, mode, after_filters, ...) stay
    under ``universe`` when that service is readable.
    """
    from sigforge.api import binance_market_contracts as mc

    universe: dict[str, Any] | None = None
    try:
        result = _universe_service(request).stats()
        universe = result.model_dump() if hasattr(result, "model_dump") else dict(result)
    except Exception:
        universe = None
    try:
        registry, updated_ms, tier_source = await _symbol_registry()
    except Exception as exc:
        return {
            "success": False,
            "error": _market_error(exc),
            "stats": None,
            "universe": universe,
            "source": "binance-fapi:error",
        }
    return {
        "success": True,
        "stats": mc.pool_statistics(registry, updated_ms),
        "universe": universe,
        "tierConfigSource": tier_source,
        "source": "binance-fapi-public",
    }


@router.get("/binance/tickers")
async def bridge_binance_tickers(symbols: str | None = None) -> dict[str, Any]:
    """master GET /binance/tickers: ``{tickers: {SYMBOL: {...}}}`` from public 24hr + premiumIndex."""
    from sigforge.api import binance_market_contracts as mc

    requested = mc.split_symbols(symbols) or list(mc.load_universe_tiers().default_ticker_symbols)
    ticker_res, premium_res = await asyncio.gather(
        _fapi_get("/fapi/v1/ticker/24hr"),
        _fapi_get("/fapi/v1/premiumIndex"),
        return_exceptions=True,
    )
    if isinstance(ticker_res, BaseException) or not isinstance(ticker_res, list):
        detail = _market_error(ticker_res) if isinstance(ticker_res, Exception) else "ticker payload is not a list"
        return {"tickers": {}, "error": detail, "source": "binance-fapi:error"}
    premium_ok = isinstance(premium_res, list)
    tickers = {str(t.get("symbol")): t for t in ticker_res if isinstance(t, dict)}
    premiums = {str(p.get("symbol")): p for p in premium_res if isinstance(p, dict)} if premium_ok else {}
    out = {sym: mc.ticker_item(sym, tickers[sym], premiums.get(sym)) for sym in requested if sym in tickers}
    payload: dict[str, Any] = {
        "tickers": out,
        "missingSymbols": [sym for sym in requested if sym not in tickers],
        "source": "binance-fapi-public",
    }
    if not premium_ok:
        payload["premiumIndexError"] = (
            _market_error(premium_res) if isinstance(premium_res, Exception) else "premiumIndex payload is not a list"
        )
    return payload


@router.get("/binance/account")
async def bridge_binance_account() -> dict[str, Any]:
    """master GET /binance/account: ``{account: BinanceAccountInfo}`` (signed READ-ONLY, API key required).

    Only FuturesReadOnlyAccountClient GET endpoints are used; missing
    credentials or any failure -> ``authenticated: false`` + ``reason``.
    """
    from sigforge.api.binance_account_readonly import read_account

    credentials = _resolve_account_credentials()
    account = await run_in_threadpool(read_account, credentials, client_factory=_account_client)
    return {"account": account}


def _resolve_account_credentials() -> Any:
    """Mainnet read-only pair (BINANCE_API_KEY / BINANCE_API_SECRET) or None."""
    from sigforge.application.binance_funding_income import resolve_binance_credentials

    try:
        return resolve_binance_credentials()
    except Exception:
        return None


def _account_client(credentials: Any, transport: Any) -> Any:
    from sigforge.api.binance_account_readonly import build_account_client

    return build_account_client(credentials, transport)


@router.get("/binance/klines")
async def bridge_binance_klines(
    symbol: str = "BTCUSDT",
    interval: str = "1h",
    limit: int = 100,
) -> Any:
    """master GET /binance/klines: public fapi klines with ``timestamp`` (+ legacy ``time``).

    Native fapi intervals pass through; master's ``6M``/``12M`` are aggregated
    from real ``1M`` bars. ``1s`` exists only on Binance *spot*, so it is
    refused (422) rather than silently served from another venue or interval.
    ``ma20``/``ma50``/``rsi`` are computed from the returned bars only.
    """
    from sigforge.api import binance_market_contracts as mc

    clean = mc.clean_symbol(symbol)
    tf = mc.normalize_interval(interval)
    months = mc.AGGREGATED_MONTH_INTERVALS.get(tf)
    if tf not in mc.FAPI_KLINE_INTERVALS and months is None:
        return JSONResponse(
            status_code=422,
            content={
                "symbol": clean,
                "interval": interval,
                "klines": [],
                "error": f"INTERVAL_UNSUPPORTED: {interval!r} is not a Binance USD-M futures kline interval",
                "supportedIntervals": [*mc.FAPI_KLINE_INTERVALS, *mc.AGGREGATED_MONTH_INTERVALS],
                "source": "frontend-bridge:unsupported-interval",
            },
        )
    bars = min(max(limit, 1), 1500)
    fetch_interval, fetch_limit = ("1M", min(bars * months, 1500)) if months else (tf, bars)
    try:
        raw = await _fapi_get(
            "/fapi/v1/klines",
            {"symbol": clean, "interval": fetch_interval, "limit": fetch_limit},
        )
        rows = mc.kline_rows(raw)
    except Exception as exc:
        return {
            "symbol": clean,
            "interval": interval,
            "klines": [],
            "error": _market_error(exc),
            "source": "binance-fapi:error",
            "detail": str(exc),
        }
    if months:
        rows = mc.aggregate_months(rows, months)[-bars:]
    payload: dict[str, Any] = {
        "symbol": clean,
        "interval": tf,
        "klines": mc.add_indicators(rows),
        "indicators": {"ma20": "SMA(close,20)", "ma50": "SMA(close,50)", "rsi": "Wilder RSI(14)"},
        "source": "binance-fapi-public",
    }
    if months:
        payload["aggregatedFrom"] = "1M"
    return payload


async def _funding_intervals() -> dict[str, int] | None:
    """Per-symbol funding interval hours from public /fapi/v1/fundingInfo (cached)."""
    from sigforge.api.binance_market_contracts import to_int

    now = time.monotonic()
    if _FUNDING_INFO_CACHE["payload"] is None or now - _FUNDING_INFO_CACHE["at"] > _FUNDING_INFO_TTL_SEC:
        try:
            raw = await _fapi_get("/fapi/v1/fundingInfo")
        except Exception:
            return None
        intervals: dict[str, int] = {}
        for row in raw if isinstance(raw, list) else []:
            hours = to_int(row.get("fundingIntervalHours")) if isinstance(row, dict) else None
            if hours and hours > 0:
                intervals[str(row.get("symbol"))] = hours
        _FUNDING_INFO_CACHE["payload"] = intervals
        _FUNDING_INFO_CACHE["at"] = now
    return _FUNDING_INFO_CACHE["payload"]


@router.get("/binance/funding-rates")
async def bridge_binance_funding_rates(symbol: str | None = None, symbols: str | None = None) -> dict[str, Any]:
    """master GET /binance/funding-rates ``{fundingRates: [...]}`` + legacy ``rates`` (public premiumIndex)."""
    from sigforge.api import binance_market_contracts as mc

    legacy_single = mc.clean_symbol(symbol) if symbol else None
    try:
        raw = await _fapi_get("/fapi/v1/premiumIndex", {"symbol": legacy_single} if legacy_single else None)
    except Exception as exc:
        return {"fundingRates": [], "rates": [], "error": _market_error(exc), "source": "binance-fapi:error", "detail": str(exc)}
    rows = [r for r in (raw if isinstance(raw, list) else [raw]) if isinstance(r, dict)]
    by_symbol = {str(r.get("symbol")): r for r in rows}
    requested = mc.split_symbols(symbols) or (
        [legacy_single] if legacy_single else list(mc.load_universe_tiers().default_funding_symbols)
    )
    intervals = await _funding_intervals()
    now_ms = int(time.time() * 1000)
    funding = [
        mc.funding_item(by_symbol[sym], now_ms=now_ms, interval_hours=(intervals or {}).get(sym))
        for sym in requested
        if sym in by_symbol
    ]
    return {
        "fundingRates": funding,
        "missingSymbols": [sym for sym in requested if sym not in by_symbol],
        "rates": [mc.legacy_funding_rate(r) for r in rows],
        "fundingIntervalsAvailable": intervals is not None,
        "source": "binance-fapi-public",
    }


@router.get("/binance/exchange-info")
async def bridge_binance_exchange_info() -> dict[str, Any]:
    """master GET /binance/exchange-info: ``{success, count, specs: ContractFilterSpec[]}`` (+ raw ``exchangeInfo``)."""
    from sigforge.api.binance_market_contracts import contract_filter_spec

    try:
        info = await _exchange_info()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"BINANCE_EXCHANGE_INFO_ERROR: {exc}") from exc
    specs = [
        contract_filter_spec(entry)
        for entry in info.get("symbols", [])
        if isinstance(entry, dict) and entry.get("contractType") == "PERPETUAL" and entry.get("quoteAsset") == "USDT"
    ]
    return {"success": True, "count": len(specs), "specs": specs, "source": "binance-fapi-public", "exchangeInfo": info}


@router.get("/binance/spec/{symbol}")
async def bridge_binance_symbol_spec(symbol: str) -> dict[str, Any]:
    """master GET /binance/spec/:symbol ``{success, spec}`` + legacy raw filter fields; 404 if unlisted."""
    from sigforge.api.binance_market_contracts import clean_symbol, contract_filter_spec

    try:
        info = await _exchange_info()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"BINANCE_EXCHANGE_INFO_ERROR: {exc}") from exc
    target = clean_symbol(symbol)
    for entry in info.get("symbols", []):
        if entry.get("symbol") == target:
            return {
                "success": True,
                "spec": contract_filter_spec(entry),
                "symbol": target,
                "filters": entry.get("filters", []),
                "contractType": entry.get("contractType"),
                "status": entry.get("status"),
                "source": "binance-fapi-public",
            }
    raise HTTPException(status_code=404, detail=f"SYMBOL_NOT_FOUND: {target}")


async def _detect_outbound_ip() -> str | None:
    """Optional public-IP lookup (master uses api.ipify.org); None on any failure."""
    from sigforge.layer1_data.http_client import market_data_http_client

    try:
        async with market_data_http_client(timeout=3.0) as client:
            resp = await client.get("https://api.ipify.org", params={"format": "json"})
            resp.raise_for_status()
            ip = resp.json().get("ip")
            return str(ip) if ip else None
    except Exception:
        return None


@router.get("/binance/test-connection")
async def bridge_binance_test_connection(detectIp: bool = True) -> dict[str, Any]:
    """master GET /binance/test-connection (API key required).

    Public fapi ping + optional public-IP lookup + the same signed READ-ONLY
    ``/fapi/v2/account`` probe as /binance/account. Spot is not probed: the
    read-only client's allowlist is USD-M futures only.
    """
    from sigforge.api.binance_account_readonly import probe_futures_account

    started = time.monotonic()
    ping_detail = None
    try:
        await _fapi_get("/fapi/v1/ping")
        ping, latency = True, int((time.monotonic() - started) * 1000)
    except Exception as exc:
        ping, latency, ping_detail = False, None, str(exc)
    detected_ip = await _detect_outbound_ip() if detectIp else None
    credentials = _resolve_account_credentials()
    futures_status, rejected_ip = await run_in_threadpool(
        probe_futures_account, credentials, client_factory=_account_client
    )
    if credentials is None:
        diagnosis = "未配置 API Key 与 Secret"
    elif futures_status.get("ok"):
        diagnosis = "币安合约只读连接正常（签名账户查询成功）。"
    elif futures_status.get("code") == -2015:
        diagnosis = (
            f"币安拒绝访问 (错误码 -2015)。请求出口 IP 为 {rejected_ip or detected_ip or 'unknown'}。"
            "请将该 IP 添加至币安白名单，并确保开启「允许读取」与「允许合约」权限。"
        )
    else:
        diagnosis = f"币安返回状态: {futures_status.get('message') or '未知错误'}"
    payload: dict[str, Any] = {
        "ping": ping,
        "pingLatencyMs": latency,
        "detectedIp": detected_ip,
        "rejectedIp": rejected_ip,
        "spotStatus": {
            "ok": False,
            "code": None,
            "message": "NOT_PROBED: spot account is outside the read-only USD-M futures allowlist",
            "probed": False,
        },
        "futuresStatus": futures_status,
        "diagnosis": diagnosis,
        "hasApiKey": credentials is not None,
        "connected": ping,
        "latencyMs": latency,
        "source": "binance-fapi-public+signed-read-only",
    }
    if ping_detail:
        payload["detail"] = ping_detail
    return payload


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
async def bridge_binance_leverage_brackets(symbol: str = "SOLUSDT") -> dict[str, Any]:
    """master GET /binance/leverage-brackets ``{symbol, maxLeverage}`` from the static
    official table (master BINANCE_OFFICIAL_MAX_LEVERAGE); no signed leverageBracket call."""
    from sigforge.api.binance_market_contracts import BINANCE_OFFICIAL_MAX_LEVERAGE, clean_symbol, max_leverage

    clean = clean_symbol(symbol)
    value, listed = max_leverage(clean)
    return {
        "symbol": clean,
        "maxLeverage": value,
        "listed": listed,
        "table": dict(BINANCE_OFFICIAL_MAX_LEVERAGE),
        "source": "static-official-table",
    }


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
