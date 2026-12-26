"""Frontend API compatibility bridge.

Maps React frontend API calls to existing SigForge services.
Returns structured empty responses for not-yet-wired endpoints
(fail-safe: never fabricates data). Serves frontend/dist as SPA.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from sigforge.layer1_data.models import SnapshotQuery
from sigforge.application.execution_admin import KillConfirmError, KillSwitch
from sigforge.api.binance_rate_guard import GUARD as RATE_GUARD
from sigforge.api.binance_rate_guard import TtlCache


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


@router.get("/health")
async def bridge_health(request: Request) -> dict[str, Any]:
    """Liveness plus governance facts read from their sources (never hard-coded):

    - ``certified_candidate``: the candidate of a CERTIFIED canonical decision in the workspace
      (the same store as ``/api/research/certification``); null when none exists or the store
      cannot be read (``certified_candidate_source`` then ends in ``:error``).
    - ``real_trading_eligible``: always false here. Eligibility is evaluated per intent by
      ``POST /api/governance/production-execution-eligibility/evaluate``; a status view fails closed.
    - ``production_min_edge_bps``: ``PRODUCTION_MIN_EDGE_BPS``, the per-trade gross fallback
      (conservative cost + buffer) when no measured cost exists; certification is cert-v2.
    """
    from sigforge.api.bridge_research import certification_decisions, certification_record
    from sigforge.api.workspace import workspace_data_dir
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS

    def _certified() -> str | None:
        data_dir = workspace_data_dir(request)
        record = certification_record(certification_decisions(data_dir)) if data_dir is not None else None
        return record["candidate_id"] if record and record["status"] == "CERTIFIED" else None

    source = "certification-decision-store"
    try:
        certified = await run_in_threadpool(_certified)
    except Exception:  # noqa: BLE001 - an unreadable store reports no candidate, never a pass
        certified, source = None, "certification-decision-store:error"
    return {
        "status": "OK",
        "timestamp_utc": _utc_now(),
        "version": "1.0.0",
        "governance": {
            "certified_candidate": certified,
            "certified_candidate_source": source,
            "real_trading_eligible": False,
            "real_trading_eligibility": "evaluated per intent (POST /api/governance/production-execution-eligibility/evaluate)",
            "production_min_edge_bps": float(PRODUCTION_MIN_EDGE_BPS),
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


# Public endpoints every open tab polls every few seconds: one upstream request per TTL for all
# tabs (sigforge.api.binance_rate_guard; the 2026-11-09 IP ban). Weights: 24hr ticker 40,
# premiumIndex 10, klines 1-10.
_FAPI_TTL_SEC = {
    "/fapi/v1/ticker/24hr": 5.0,
    "/fapi/v1/premiumIndex": 5.0,
    "/fapi/v1/klines": 5.0,
    "/futures/data/openInterestHist": 60.0,
    "/fapi/v1/openInterest": 60.0,
}
_FAPI_CACHE = TtlCache()
# A kline page asked with ``endTime`` whose newest possible bar has closed never changes: one upstream
# request per hour for it, however far back the charts scroll.
HISTORY_TTL_SEC = 3600.0
_KLINE_INTERVAL_MS = {
    "1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000,
    "1h": 3_600_000, "2h": 7_200_000, "4h": 14_400_000, "6h": 21_600_000, "8h": 28_800_000,
    "12h": 43_200_000, "1d": 86_400_000, "3d": 259_200_000, "1w": 604_800_000,
    "1M": 31 * 86_400_000,  # the longest month
}
# Public data, so a dropped connection is retried once (the TLS handshake through the local proxy failed
# about one time in eight on 2026-11-10); an HTTP status (418 / 429 included) is never retried.
FAPI_RETRY_DELAYS_S = (0.5,)


def _cache_ttl(path: str, params: dict | None) -> float | None:
    ttl = _FAPI_TTL_SEC.get(path)
    if path != "/fapi/v1/klines" or not params:
        return ttl
    end, span = params.get("endTime"), _KLINE_INTERVAL_MS.get(str(params.get("interval")))
    if isinstance(end, int) and span and end + span <= time.time() * 1000:
        return HISTORY_TTL_SEC
    return ttl


async def _fapi_get(path: str, params: dict | None = None) -> Any:
    ttl = _cache_ttl(path, params)
    if ttl is None:
        return await _fapi_fetch(path, params)
    key = (path, tuple(sorted((params or {}).items())))
    return await _FAPI_CACHE.get(key, ttl, lambda: _fapi_fetch(path, params))


async def _fapi_fetch(path: str, params: dict | None = None) -> Any:
    """One public fapi GET; refused without a request while Binance limits this IP."""
    import httpx

    from sigforge.layer1_data.http_client import market_data_http_client

    for delay in (*FAPI_RETRY_DELAYS_S, None):
        RATE_GUARD.check()
        try:
            async with market_data_http_client(timeout=15.0) as client:
                resp = await client.get(f"{FAPI_BASE}{path}", params=params)
        except (httpx.NetworkError, httpx.RemoteProtocolError):
            if delay is None:
                raise
            await asyncio.sleep(delay)
            continue
        RATE_GUARD.note(resp.status_code, resp.text, resp.headers.get("Retry-After"))
        resp.raise_for_status()
        return resp.json()
    raise AssertionError("unreachable")


async def _exchange_info() -> dict[str, Any]:
    now = time.monotonic()
    if _EXCHANGE_INFO_CACHE["payload"] is None or now - _EXCHANGE_INFO_CACHE["at"] > _EXCHANGE_INFO_TTL_SEC:
        _EXCHANGE_INFO_CACHE["payload"] = await _fapi_get("/fapi/v1/exchangeInfo")
        _EXCHANGE_INFO_CACHE["at"] = now
    return _EXCHANGE_INFO_CACHE["payload"]


async def _symbol_registry(data_dir: Path | None = None) -> tuple[list[dict[str, Any]], int | None, str]:
    """exchangeInfo + 24hr ticker -> master EnrichedSymbolMeta rows (cached)."""
    from sigforge.api import binance_market_contracts as mc

    now = time.monotonic()
    cache = _SYMBOL_REGISTRY_CACHE
    cfg = mc.load_universe_tiers(data_dir=data_dir)
    if (
        cache["rows"] is None
        or cache.get("tier_source") != cfg.source
        or now - cache["at"] > _SYMBOL_REGISTRY_TTL_SEC
    ):
        info, tickers = await asyncio.gather(_exchange_info(), _fapi_get("/fapi/v1/ticker/24hr"))
        cache["rows"] = mc.build_symbol_registry(info, tickers if isinstance(tickers, list) else [], cfg)
        cache["at"] = now
        cache["updated_ms"] = int(time.time() * 1000)
        cache["tier_source"] = cfg.source
    return cache["rows"], cache["updated_ms"], cfg.source


def _market_error(exc: Exception) -> str:
    # httpx raises ConnectError("") for a failed TLS handshake: name the exception, never "ConnectError: ".
    return f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__


@router.get("/binance/symbols")
async def bridge_binance_symbols(
    request: Request,
    search: str = "",
    limit: int | None = None,
    offset: int = 0,
    minTier: str | None = None,
    sortBy: str | None = None,
) -> dict[str, Any]:
    """master GET /binance/symbols: ``{success, total, count, symbols: EnrichedSymbolMeta[]}``."""
    from sigforge.api import binance_market_contracts as mc
    from sigforge.api.workspace import workspace_data_dir

    if minTier and minTier not in mc.TIER_LEVEL:
        raise HTTPException(status_code=422, detail=f"UNKNOWN_TIER: {minTier} (expected one of {list(mc.TIER_ORDER)})")
    try:
        registry, updated_ms, tier_source = await _symbol_registry(workspace_data_dir(request))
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
        from sigforge.api.workspace import workspace_data_dir

        registry, updated_ms, tier_source = await _symbol_registry(workspace_data_dir(request))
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
async def bridge_binance_tickers(request: Request, symbols: str | None = None) -> dict[str, Any]:
    """master GET /binance/tickers: ``{tickers: {SYMBOL: {...}}}`` from public 24hr + premiumIndex."""
    from sigforge.api import binance_market_contracts as mc
    from sigforge.api.workspace import workspace_data_dir

    requested = mc.split_symbols(symbols) or list(
        mc.load_universe_tiers(data_dir=workspace_data_dir(request)).default_ticker_symbols
    )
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


_OI_HIST_PERIODS = frozenset({"5m", "15m", "30m", "1h", "2h", "4h", "6h", "12h", "1d"})


@router.get("/binance/open-interest")
async def bridge_binance_open_interest(
    symbol: str = "BTCUSDT",
    period: str = "1h",
    limit: int = Query(25, ge=1, le=500),
    include_history: bool = False,
) -> dict[str, Any]:
    """Current USD-M perpetual open interest in USD and 24h delta from Binance public endpoints.

    Optional ``include_history=true`` also returns the hist series used for the chart OI pane
    (``history``: ``[{t, oiUsd}]``, ``t`` is unix seconds). ``period`` must be a Binance
    openInterestHist period; unknown values fall back to ``1h``.
    """
    from sigforge.api import binance_market_contracts as mc

    clean = mc.clean_symbol(symbol) or "BTCUSDT"
    hist_period = period if period in _OI_HIST_PERIODS else "1h"
    hist_limit = 25 if not include_history else limit
    oi_usd: float | None = None
    oi_contracts: float | None = None
    delta_24h: float | None = None
    history: list[dict[str, float | int]] = []
    hist_error: str | None = None
    try:
        hist = await _fapi_get(
            "/futures/data/openInterestHist",
            {"symbol": clean, "period": hist_period, "limit": hist_limit},
        )
        if isinstance(hist, list) and hist:
            rows = sorted(
                (r for r in hist if isinstance(r, dict)),
                key=lambda r: int(r.get("timestamp") or 0),
            )
            if rows:
                latest = rows[-1]
                oi_usd = mc.to_float(latest.get("sumOpenInterestValue"))
                oi_contracts = mc.to_float(latest.get("sumOpenInterest"))
                if len(rows) >= 2 and oi_usd is not None:
                    first_usd = mc.to_float(rows[0].get("sumOpenInterestValue"))
                    if first_usd is not None and first_usd > 0:
                        delta_24h = (oi_usd - first_usd) / first_usd
                if include_history:
                    for r in rows:
                        ts_ms = int(r.get("timestamp") or 0)
                        val = mc.to_float(r.get("sumOpenInterestValue"))
                        if ts_ms > 0 and val is not None:
                            history.append({"t": ts_ms // 1000, "oiUsd": val})
    except Exception as exc:
        hist_error = _market_error(exc)

    if oi_usd is None:
        try:
            cur, prem = await asyncio.gather(
                _fapi_get("/fapi/v1/openInterest", {"symbol": clean}),
                _fapi_get("/fapi/v1/premiumIndex", {"symbol": clean}),
                return_exceptions=True,
            )
            contracts = mc.to_float(cur.get("openInterest")) if isinstance(cur, dict) else None
            mark = mc.to_float(prem.get("markPrice")) if isinstance(prem, dict) else None
            if contracts is not None:
                oi_contracts = contracts
                if mark is not None and mark > 0:
                    oi_usd = contracts * mark
        except Exception as exc:
            if hist_error is None:
                hist_error = _market_error(exc)

    if oi_usd is None and hist_error:
        body: dict[str, Any] = {
            "symbol": clean,
            "openInterestUsd": None,
            "openInterestContracts": None,
            "openInterestDelta24h": None,
            "error": hist_error,
            "source": "binance-fapi:error",
        }
        if include_history:
            body["history"] = []
            body["period"] = hist_period
        return body
    body = {
        "symbol": clean,
        "openInterestUsd": oi_usd,
        "openInterestContracts": oi_contracts,
        "openInterestDelta24h": delta_24h,
        "source": "binance-fapi-public",
    }
    if include_history:
        body["history"] = history
        body["period"] = hist_period
    return body


@router.get("/binance/account")
async def bridge_binance_account() -> dict[str, Any]:
    """master GET /binance/account: ``{account: BinanceAccountInfo}`` (signed READ-ONLY, API key required).

    Only FuturesReadOnlyAccountClient GET endpoints are used; missing
    credentials or any failure -> ``authenticated: false`` + ``reason``.
    """
    from sigforge.api.binance_account_readonly import rate_limited_account, read_account

    credentials = _resolve_account_credentials()
    if credentials is not None and RATE_GUARD.blocked():
        return {"account": rate_limited_account(credentials, RATE_GUARD.blocked_until, RATE_GUARD.reason)}

    async def fetch() -> dict[str, Any]:
        account = await run_in_threadpool(read_account, credentials, client_factory=_account_client)
        _note_account_limit(account)
        return account

    # every tab polls every 4 s and one read weighs ~40: one read per TTL for all of them
    key = getattr(credentials, "fingerprint", None)
    return {"account": await _ACCOUNT_CACHE.get(key, _ACCOUNT_TTL_SEC, fetch)}


_ACCOUNT_TTL_SEC = 10.0
_ACCOUNT_CACHE = TtlCache()
_HTTP_STATUS_RE = re.compile(r"http_(\d{3})")


def _note_account_limit(account: dict[str, Any]) -> None:
    """A signed read Binance answered with 418/429 holds every bridge request (the same IP)."""
    match = _HTTP_STATUS_RE.search(str(account.get("reason") or ""))
    if match:
        RATE_GUARD.note(int(match.group(1)), str((account.get("authError") or {}).get("message") or ""))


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
    endTime: int | None = None,
) -> Any:
    """master GET /binance/klines: public fapi klines with ``timestamp`` (+ legacy ``time``).

    Native fapi intervals pass through; master's ``6M``/``12M`` are aggregated
    from real ``1M`` bars. ``1s`` exists only on Binance *spot*, so it is
    refused (422) rather than silently served from another venue or interval.
    ``ma20``/``ma50``/``rsi`` are computed from the returned bars only.
    ``endTime`` (ms) pages back through the history: the ``limit`` bars opened at or before it, so a
    chart reaches the listing day page by page (fewer bars than asked: nothing older exists).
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
    params: dict[str, Any] = {"symbol": clean, "interval": fetch_interval, "limit": fetch_limit}
    if endTime is not None:
        params["endTime"] = endTime
    try:
        raw = await _fapi_get("/fapi/v1/klines", params)
        rows = mc.kline_rows(raw)
    except Exception as exc:
        return {
            "symbol": clean,
            "interval": interval,
            "klines": [],
            "error": _market_error(exc),
            "source": "binance-fapi:error",
            "detail": str(exc) or type(exc).__name__,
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
async def bridge_binance_funding_rates(
    request: Request, symbol: str | None = None, symbols: str | None = None
) -> dict[str, Any]:
    """master GET /binance/funding-rates ``{fundingRates: [...]}`` + legacy ``rates`` (public premiumIndex)."""
    from sigforge.api import binance_market_contracts as mc
    from sigforge.api.workspace import workspace_data_dir

    legacy_single = mc.clean_symbol(symbol) if symbol else None
    try:
        raw = await _fapi_get("/fapi/v1/premiumIndex", {"symbol": legacy_single} if legacy_single else None)
    except Exception as exc:
        return {"fundingRates": [], "rates": [], "error": _market_error(exc), "source": "binance-fapi:error", "detail": str(exc)}
    rows = [r for r in (raw if isinstance(raw, list) else [raw]) if isinstance(r, dict)]
    by_symbol = {str(r.get("symbol")): r for r in rows}
    requested = mc.split_symbols(symbols) or (
        [legacy_single]
        if legacy_single
        else list(mc.load_universe_tiers(data_dir=workspace_data_dir(request)).default_funding_symbols)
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
    if credentials is not None and RATE_GUARD.blocked():  # a probe now would only extend the ban
        futures_status, rejected_ip = {"ok": False, "code": -1003, "message": str(ping_detail or RATE_GUARD.reason),
                                       "kind": "RATE_LIMIT", "probed": False}, None
    else:
        futures_status, rejected_ip = await run_in_threadpool(
            probe_futures_account, credentials, client_factory=_account_client
        )
        if futures_status.get("kind") == "RATE_LIMIT" or futures_status.get("code") in (418, 429, -1003):
            RATE_GUARD.note(418 if "banned" in str(futures_status.get("message")) else 429,
                            str(futures_status.get("message") or ""))
    if credentials is None:
        diagnosis = "未配置 API Key 与 Secret"
    elif RATE_GUARD.blocked():
        until = datetime.fromtimestamp(RATE_GUARD.blocked_until).strftime("%H:%M:%S")
        diagnosis = f"币安对本机出口 IP 限频或封禁，至 {until}（本地时间）解除；期间后端不再请求币安。"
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
    """Snapshot subset for the data-layers view (read-only)."""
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


@router.get("/data-sources/health")
async def bridge_data_sources_health(request: Request) -> dict[str, Any]:
    """External source health matrix from stored probes (read-only, no probing).

    Samples come from ``scripts/ops/probe_source_health.py``, which writes the workspace
    (``data/source_health/probes.db``); under ``serve-trading`` the runtime's own ``--data-dir``
    (``data/soak_demo``) holds no probes, so the matrix reads the workspace like the research pages.
    A source without a recent probe is UNKNOWN, a keyed source NOT_PROBED. Observation only.
    """
    from sigforge.api.workspace import workspace_data_dir
    from sigforge.layer1_data.source_health import configured_targets, default_targets, health_report

    sf = request.app.state.sf
    settings = getattr(sf, "settings", None)
    feeds = list(getattr(settings, "news_feeds", None) or [])
    targets = default_targets(feeds)
    if settings is not None and hasattr(settings, "data_providers") and hasattr(settings, "social"):
        targets = configured_targets(targets, settings)
    data_dir = workspace_data_dir(request) or Path(getattr(sf, "data_dir", "data"))
    report = await run_in_threadpool(health_report, Path(data_dir), targets)
    return {**report, "source": "source-health-probes"}


# /governance/status lives in sigforge.api.bridge_governance; research
# datasets/runs/evidence/certification and pre-registration / evidence-chain reads in bridge_research.


@router.get("/observability/metrics")
async def bridge_observability_metrics() -> dict[str, Any]:
    return {
        "metrics": {"apiRequests": None, "activeSymbols": None, "lastAnalysisMs": None},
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
    """Production economic constants and the layered certification standard (single source of
    truth in Python; CHG-2026-11-012). The frontend renders these values, never its own copy.

    ``production_min_edge_bps`` is the per-trade gross fallback (conservative cost + buffer) used
    when no measured cost exists; certification itself is the layered ``cert-v2`` judgement.
    ``dsr_trials`` is null when the confirmatory registry cannot be trusted (fail-closed: the
    certification standard then reports the DSR criterion as UNKNOWN).
    """
    from sigforge.application import certification_standard as standard
    from sigforge.contracts.production_costs import (
        PRODUCTION_CONSERVATIVE_TCA_BPS,
        PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT,
    )
    from sigforge.layer7_evolution.alpha.production_contract import (
        PRODUCTION_EDGE_BUFFER_BPS,
        PRODUCTION_MIN_EDGE_BPS,
    )
    from sigforge.layer7_evolution.research.confirmatory_registry import (
        ConfirmatoryRegistryError,
        confirmatory_test_count,
    )

    from dataclasses import asdict

    from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy

    try:
        dsr_trials: int | None = confirmatory_test_count()
    except ConfirmatoryRegistryError:
        dsr_trials = None
    return {
        # Alpha validity claim gate thresholds (ADR-0514, claim_policy_v1), rendered by the research page.
        "claim_policy": asdict(ClaimPolicy()),
        "production_min_edge_bps": float(PRODUCTION_MIN_EDGE_BPS),
        "conservative_cost_bps": float(PRODUCTION_CONSERVATIVE_TCA_BPS),
        "edge_buffer_bps": float(PRODUCTION_EDGE_BUFFER_BPS),
        "validated_order_notional_usdt": float(PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT),
        "certification_standard": {
            "rules_version": standard.RULES_VERSION,
            "criteria": list(standard.CRITERIA),
            "min_samples": standard.MIN_SAMPLES,
            "dsr_min": standard.DSR_MIN,
            "dsr_trials": dsr_trials,
            "sharpe_annualized_min": float(standard.SHARPE_ANNUALIZED_MIN),
            "cost_stress_multiplier": standard.COST_STRESS_MULTIPLIER,
        },
        "source": "layer7_evolution.alpha.production_contract+application.certification_standard",
    }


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


class EvaluateProductionEligibilityBody(BaseModel):
    authorization_valid: bool = False
    canonical_production_provenance_valid: bool = False
    trade_intent_valid: bool = False
    risk_valid: bool = False
    hitl_valid: bool = False
    venue_valid: bool = False


@router.post("/governance/production-execution-eligibility/evaluate")
async def bridge_evaluate_production_eligibility(request: Request, body: EvaluateProductionEligibilityBody) -> dict[str, Any]:
    """Delegate to the canonical production-execution eligibility predicate (fail-closed, read-only)."""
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
    return {"verdict": payload, "source": "production_execution_eligibility"}


@router.get("/binance/leverage-brackets")
async def bridge_binance_leverage_brackets(symbol: str = "SOLUSDT") -> dict[str, Any]:
    """master GET /binance/leverage-brackets ``{symbol, maxLeverage}``, synced from Binance when possible.

    With the mainnet read-only pair configured, ``brackets`` are the account's own notional
    tiers from the signed READ-ONLY ``GET /fapi/v1/leverageBracket`` (cached an hour; a failed
    read is not cached) and ``maxLeverage`` is the first tier's ``initialLeverage``
    (``synced: true``). Without credentials, while the rate guard holds, or when the read
    fails, ``brackets`` is null, ``synced`` false with ``syncError``, and ``maxLeverage``
    falls back to the static official table (``source: static-official-table``).
    """
    from sigforge.api.binance_market_contracts import BINANCE_OFFICIAL_MAX_LEVERAGE, clean_symbol, max_leverage

    clean = clean_symbol(symbol)
    value, listed = max_leverage(clean)
    payload: dict[str, Any] = {
        "symbol": clean,
        "maxLeverage": value,
        "listed": listed,
        "table": dict(BINANCE_OFFICIAL_MAX_LEVERAGE),
        "source": "static-official-table",
        "synced": False,
        "brackets": None,
        "syncError": None,
        "fetchedAt": None,
    }
    credentials = _resolve_account_credentials()
    if credentials is None:
        payload["syncError"] = "NO_CREDENTIALS: BINANCE_API_KEY / BINANCE_API_SECRET not configured"
        return payload
    if RATE_GUARD.blocked():
        payload["syncError"] = f"RATE_GUARDED: {RATE_GUARD.reason or 'Binance rate limit'}"
        return payload

    from sigforge.api.binance_account_readonly import LEVERAGE_BRACKET_SOURCE, LeverageBracketError

    async def fetch() -> dict[str, Any]:
        tiers = await run_in_threadpool(_read_brackets, credentials, clean)
        return {"brackets": tiers, "fetchedAt": datetime.now(timezone.utc).isoformat()}

    try:
        synced = await _BRACKET_CACHE.get(
            (getattr(credentials, "fingerprint", None), clean), _BRACKET_TTL_SEC, fetch
        )
    except LeverageBracketError as exc:
        payload["syncError"] = str(exc)
        return payload
    payload.update(
        maxLeverage=max(t["initialLeverage"] for t in synced["brackets"]),
        listed=True,
        source=LEVERAGE_BRACKET_SOURCE,
        synced=True,
        brackets=synced["brackets"],
        fetchedAt=synced["fetchedAt"],
    )
    return payload


_BRACKET_TTL_SEC = 3600.0
_BRACKET_CACHE = TtlCache()


def _read_brackets(credentials: Any, symbol: str) -> list[dict[str, Any]]:
    from sigforge.api.binance_account_readonly import read_leverage_brackets

    return read_leverage_brackets(credentials, symbol)


@router.get("/execution/risk-limits")
async def bridge_execution_risk_limits(request: Request) -> dict[str, Any]:
    """Risk limits of the live order chain, read from ``<config_dir>/sigforge_risk.yaml``.

    The values are the ones the execution risk rules enforce on ``POST /trade``
    (``RiskRuleConfig.from_mapping``, its defaults included) plus the approval timeout.
    The paper account applies none of them (``paperAccountEnforced: false``), so the UI
    can show what the live chain would refuse without claiming a gate ran. Read-only.
    """
    from sigforge.core.config.center import ConfigCenter
    from sigforge.layer5_execution.risk.risk_rules import RiskRuleConfig

    config_dir = Path(getattr(request.app.state.sf, "config_dir", "config"))
    base: dict[str, Any] = {
        "appliesTo": "live_order_chain",
        "paperAccountEnforced": False,
        "configFile": f"{config_dir.name}/sigforge_risk.yaml",
    }
    try:
        raw = await run_in_threadpool(lambda: ConfigCenter(str(config_dir)).load("sigforge_risk") or {})
        rules = RiskRuleConfig.from_mapping(raw)
    except Exception as exc:  # noqa: BLE001 - an unreadable config is reported, never defaulted
        return {**base, "limits": None, "error": f"{type(exc).__name__}: {exc}", "source": "sigforge_risk:error"}

    def _num(value: Any) -> float | None:
        return None if value is None else float(value)

    timeout = raw.get("approval_timeout_sec")
    return {
        **base,
        "limits": {
            "maxOpenPositions": rules.max_open_positions,
            "maxPositionPct": float(rules.max_position_pct),
            "maxLeverage": float(rules.max_leverage),
            "maxNotionalHardCapUsdt": _num(rules.max_notional_hard_cap_usdt),
            "maxDailyLossPct": float(rules.max_daily_loss_pct),
            "maxDrawdownPct": float(rules.max_drawdown_pct),
            "approvalTimeoutSec": int(timeout) if timeout is not None else None,
        },
        "source": "sigforge_risk",
    }


@router.get("/baseline/manifest")
@router.get("/baseline/verify")
async def bridge_baseline_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: baseline verification runs via scripts/validation_zero_change_baseline.py, no REST task runner")


@router.post("/research/deflated-sharpe")
async def bridge_research_deflated_sharpe(body: dict[str, Any]) -> dict[str, Any]:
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


@router.post("/research/walk-forward")
async def bridge_research_walk_forward_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: heavy validation jobs must not run inside HTTP request lifecycle")


@router.post("/research/assess-economic-edge")
@router.post("/research/certify-candidate")
async def bridge_economic_writes_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: economic-edge assessment / certification are governed CLI flows (scripts + candidate CLI), no unauthenticated REST")


@router.get("/infra/artifacts")
@router.get("/infra/workers/status")
@router.get("/infra/jobs")
@router.post("/infra/jobs/submit")
@router.post("/infra/unified/infer")
@router.post("/infra/unified/evaluate")
@router.post("/infra/unified/train")
async def bridge_infra_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: compute-infra job runner not wired to local runtime")


@router.get("/models/benchmark/results")
@router.post("/models/benchmark/run")
async def bridge_models_benchmark_not_wired() -> dict[str, Any]:
    raise HTTPException(status_code=501, detail="NOT_WIRED: foundation-model benchmark runner not exposed over REST")


def mount_frontend(app: Any) -> None:
    """Mount the frontend bridge routes and static SPA files."""
    from sigforge.api.bridge_attribution import router as attribution_router
    from sigforge.api.bridge_audit import router as audit_router
    from sigforge.api.bridge_copilot import router as copilot_router
    from sigforge.api.bridge_experimental import router as experimental_router
    from sigforge.api.bridge_experimental_actions import router as experimental_actions_router
    from sigforge.api.bridge_factor_proposals import router as factor_proposals_router
    from sigforge.api.bridge_governance import router as governance_router
    from sigforge.api.bridge_indicators import router as indicators_router
    from sigforge.api.bridge_lifecycle import router as lifecycle_router
    from sigforge.api.bridge_market import router as market_router
    from sigforge.api.bridge_models import router as models_router
    from sigforge.api.bridge_notifications import router as notifications_router
    from sigforge.api.bridge_pipeline import router as pipeline_router
    from sigforge.api.bridge_research import router as research_router
    from sigforge.api.bridge_research_authoring import router as research_authoring_router
    from sigforge.api.bridge_research_catalog import router as research_catalog_router
    from sigforge.api.bridge_research_cs_mapt_workbench import router as cs_mapt_workbench_router
    from sigforge.api.bridge_target_council import router as target_council_router

    from sigforge.api.bridge_observation import router as observation_router
    from sigforge.api.bridge_pit_observatory import router as pit_observatory_router

    app.include_router(router)
    app.include_router(observation_router)
    app.include_router(pipeline_router)
    app.include_router(experimental_router)
    app.include_router(experimental_actions_router)
    app.include_router(governance_router)
    app.include_router(audit_router)
    app.include_router(lifecycle_router)
    app.include_router(models_router)
    app.include_router(market_router)
    app.include_router(research_router)
    app.include_router(research_catalog_router)
    app.include_router(factor_proposals_router)
    app.include_router(research_authoring_router)
    app.include_router(cs_mapt_workbench_router)
    app.include_router(pit_observatory_router)
    app.include_router(target_council_router)
    app.include_router(indicators_router)
    app.include_router(attribution_router)
    app.include_router(notifications_router)
    # Includes the copilot router's startup recovery (merged lifespan).
    app.include_router(copilot_router)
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


class RiskScopeBody(BaseModel):
    """Human-entered production-authorization risk bounds (contracts.production_execution_authorization.RiskScope).

    The three bounds are REQUIRED: the server never invents a position,
    leverage or loss limit on the approver's behalf.
    """

    model_config = ConfigDict(extra="forbid")

    maximum_position: Decimal = Field(gt=Decimal("0"))
    maximum_leverage: int = Field(ge=1, strict=True)
    maximum_loss_usdt: Decimal = Field(gt=Decimal("0"))
    protection_required: bool = True


class IssueProductionAuthorizationBody(BaseModel):
    strategy_decision_id: str
    approved_by: str
    approval_provenance: str
    symbol: str
    account_scope: str
    maximum_notional: float
    maximum_capital: float
    risk_scope: RiskScopeBody
    valid_from: str
    valid_until: str
    attempt_cap: int = 1

    @field_validator("risk_scope", mode="before")
    @classmethod
    def _structured_risk_scope(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            raise ValueError(
                "risk_scope must be an object {maximum_position, maximum_leverage, "
                "maximum_loss_usdt[, protection_required]} entered by the human approver; "
                f"a {type(value).__name__} such as 'single_symbol' is not a production-authorization risk scope"
            )
        return value


def _authorization_stores(request: Request) -> tuple[Any, Any, Any]:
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


@router.post("/governance/production-execution-authorization/issue")
async def bridge_issue_production_authorization(request: Request, body: IssueProductionAuthorizationBody) -> dict[str, Any]:
    """Delegate to the authorized production-authorization producer (whole-graph revalidation, fail-closed)."""
    from datetime import datetime

    from sigforge.application.production_execution_authorization_producer import (
        ProductionExecutionAuthorizationProducerError,
        produce_production_execution_authorization,
    )
    from sigforge.contracts.production_execution_authorization import RiskScope

    try:
        store, decision_store, canonical_adapter = _authorization_stores(request)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=501, detail=f"AUTHORIZATION_ASSEMBLY_FAILED: {exc}") from exc
    try:
        risk_scope = RiskScope(**body.risk_scope.model_dump())
        record = produce_production_execution_authorization(
            strategy_decision_id=body.strategy_decision_id,
            approved_by=body.approved_by,
            approval_provenance=body.approval_provenance,
            symbol=body.symbol,
            account_scope=body.account_scope,
            maximum_notional=Decimal(str(body.maximum_notional)),
            maximum_capital=Decimal(str(body.maximum_capital)),
            risk_scope=risk_scope,
            valid_from=datetime.fromisoformat(body.valid_from),
            valid_until=datetime.fromisoformat(body.valid_until),
            store=store,
            strategy_decision_store=decision_store,
            canonical_adapter=canonical_adapter,
            attempt_cap=body.attempt_cap,
        )
    except ProductionExecutionAuthorizationProducerError as exc:
        raise HTTPException(status_code=422, detail=f"AUTHORIZATION_REJECTED: {exc}") from exc
    except ValueError as exc:  # contract validation (window, naive timestamps, bounds)
        raise HTTPException(status_code=422, detail=f"AUTHORIZATION_REJECTED: {exc}") from exc
    return {"ok": True, "authorization": record.model_dump(mode="json")}


class RevokeProductionAuthorizationBody(BaseModel):
    authorization_id: str
    revoked_by: str
    reason: str


@router.post("/governance/production-execution-authorization/revoke")
async def bridge_revoke_production_authorization(request: Request, body: RevokeProductionAuthorizationBody) -> dict[str, Any]:
    """Delegate to the authorized production-authorization producer (append-only revocation)."""
    from sigforge.application.production_execution_authorization_producer import (
        ProductionExecutionAuthorizationProducerError,
        revoke_production_execution_authorization,
    )

    try:
        store, _, _ = _authorization_stores(request)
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
        raise HTTPException(status_code=422, detail=f"AUTHORIZATION_REVOKE_REJECTED: {exc}") from exc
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
