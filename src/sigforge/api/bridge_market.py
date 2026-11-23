"""Market overview bridge reads for the "市场数据总览" page (public, read-only, display only).

Routes (each block loads on its own, so one failing venue never blanks the page):

* ``GET /api/market/heatmap``      -- the most-traded live Binance USDT perpetuals (24h change, quote volume);
* ``GET /api/market/funding``      -- current funding of every live Binance USDT perpetual (premiumIndex);
* ``GET /api/market/liquidations`` -- long / short liquidations from Coinalyze (Crypto 20 members, 4 venues);
* ``GET /api/market/long-short``   -- BTC / ETH long-short ratios (Binance ``/futures/data``);
* ``GET /api/market/options``      -- Deribit options OI by expiry and strike, max pain, put/call, and the
  options / futures OI ratio over the futures venues that answered;
* ``GET /api/market/fear-greed``   -- the alternative.me Fear & Greed index history.

Binance requests go through the bridge's ``_fapi_get`` (shared rate guard: nothing is sent while
Binance limits this IP); other venues through ``_public_get``. Both are TTL-cached so every open tab
shares one upstream request; a cached value is served only inside its TTL. Payload semantics and
coverage live in ``layer1_data.market_overview``; failures surface as ``error`` with ``source``, and
missing values stay null.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from starlette.concurrency import run_in_threadpool

from sigforge.api.binance_rate_guard import TtlCache
from sigforge.layer1_data import market_overview as mo

router = APIRouter(prefix="/api", tags=["frontend-bridge-market"])

DERIBIT_API = "https://www.deribit.com/api/v2/public"
BINANCE_DAPI = "https://dapi.binance.com"
BYBIT_API = "https://api.bybit.com"
OKX_API = "https://www.okx.com"
FEAR_GREED_API = "https://api.alternative.me/fng/"

_CACHE = TtlCache()
FAST_TTL_S = 30.0  # heatmap / funding (the bridge's own 5 s fapi cache sits under it)
RATIO_TTL_S = 300.0  # /futures/data ratios refresh every period (>= 5 min)
OPTIONS_TTL_S = 300.0
LIQUIDATION_TTL_S = 1800.0  # Coinalyze hourly buckets; 30-min cache stays well below ~40 symbols/min key budget
COINALYZE_MAX_BASES = 18  # 18 * 2 venues = 36 symbols/refresh (< 40 symbols/min Coinalyze free limit)
FEAR_GREED_TTL_S = 3600.0  # the index updates once a day


def _now_ms() -> int:
    return int(time.time() * 1000)


def _error(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__


async def _fapi(path: str, params: dict | None = None) -> Any:
    from sigforge.api.frontend_bridge import _fapi_get

    return await _fapi_get(path, params)


async def _public_get(url: str, params: dict | None = None) -> Any:
    """One public GET to a non-Binance-fapi venue (Deribit, Binance COIN-M, Bybit, OKX, alternative.me)."""
    from sigforge.layer1_data.http_client import market_data_http_client

    async with market_data_http_client(timeout=15.0) as client:
        resp = await client.get(url, params=params)
    resp.raise_for_status()
    return resp.json()


async def _cached(key: Any, ttl: float, fetch) -> Any:
    return await _CACHE.get(key, ttl, fetch)


# --- heatmap & funding -------------------------------------------------------------------------------


@router.get("/market/heatmap")
async def bridge_market_heatmap(limit: int = Query(60, ge=10, le=200)) -> dict[str, Any]:
    try:
        tickers = await _cached(("heatmap",), FAST_TTL_S, lambda: _fapi("/fapi/v1/ticker/24hr"))
    except Exception as exc:  # noqa: BLE001
        return {"tiles": [], "error": _error(exc), "source": "binance-fapi:error"}
    tiles = mo.heatmap_tiles(tickers, limit=limit, now_ms=_now_ms())
    return {
        "tiles": tiles,
        "count": len(tiles),
        "size_by": "quote_volume_24h_usdt",
        "color_by": "change_24h_pct",
        "source": "binance-fapi:/fapi/v1/ticker/24hr",
    }


@router.get("/market/funding")
async def bridge_market_funding() -> dict[str, Any]:
    from sigforge.api import binance_market_contracts as mc
    from sigforge.api.frontend_bridge import _funding_intervals

    try:
        raw = await _cached(("funding",), FAST_TTL_S, lambda: _fapi("/fapi/v1/premiumIndex"))
    except Exception as exc:  # noqa: BLE001
        return {"rates": [], "error": _error(exc), "source": "binance-fapi:error"}
    intervals = await _funding_intervals()
    now = _now_ms()
    rates = []
    for row in raw if isinstance(raw, list) else []:
        symbol = str(row.get("symbol", "")) if isinstance(row, dict) else ""
        if not symbol.endswith("USDT") or "_" in symbol:
            continue
        item = mc.funding_item(row, now_ms=now, interval_hours=(intervals or {}).get(symbol))
        # A settled / delisted contract has no next funding time: it is not a live rate.
        if item["fundingRate8h"] is None or item["nextFundingTime"] is None:
            continue
        rates.append(item)
    return {
        "rates": rates,
        "count": len(rates),
        "fundingIntervalsAvailable": intervals is not None,
        "source": "binance-fapi:/fapi/v1/premiumIndex",
    }


# --- liquidations ----------------------------------------------------------------------------------


COINALYZE_MARKETS_TTL_S = 86400.0  # the market list changes rarely
COINALYZE_RETRY_DELAYS_S = (1.0, 2.0)  # the TLS handshake through the local proxy fails now and then
# Coinalyze answers 429 with Retry-After (seconds) once the key's per-minute symbol budget is spent:
# nothing is sent to it until then.
_COINALYZE_HOLD: dict[str, float] = {"until": 0.0}
_LIQ_CACHE: dict[Any, tuple[float, dict[str, Any]]] = {}
_LIQ_LOCK = asyncio.Lock()


class CoinalyzeRateLimited(Exception):
    pass


def _coinalyze_key() -> str:
    from sigforge.core.config.settings import load_provider_env_settings

    return load_provider_env_settings().coinalyze_api_key.strip()


async def _coinalyze_get(path: str, params: dict | None = None) -> Any:
    """One Coinalyze GET (API key from the provider env), retried on a dropped connection only."""
    import httpx

    from sigforge.layer1_data.sources.coinalyze.client import CoinalyzeClient

    client = CoinalyzeClient(_coinalyze_key())
    for delay in (*COINALYZE_RETRY_DELAYS_S, None):
        wait = _COINALYZE_HOLD["until"] - time.monotonic()
        if wait > 0:
            raise CoinalyzeRateLimited(f"Coinalyze rate limit: held for {wait:.0f} s more")
        try:
            return await client.get(path, params)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                try:
                    retry_after = float(exc.response.headers.get("Retry-After") or 60.0)
                except ValueError:
                    retry_after = 60.0
                _COINALYZE_HOLD["until"] = time.monotonic() + retry_after
                raise CoinalyzeRateLimited(f"Coinalyze 429: retry after {retry_after:.0f} s") from exc
            raise
        except (httpx.NetworkError, httpx.RemoteProtocolError, httpx.TimeoutException):
            if delay is None:
                raise
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")


def _crypto20_bases(data_dir: Any) -> list[str]:
    """The Crypto 20 index members in force (fails closed: no hand-written fallback list)."""
    from sigforge.layer0_universe.crypto_index import current_symbols

    return [s[: -len("USDT")] if s.endswith("USDT") else s
            for s in current_symbols(data_dir, part="members", perp=True)]


def _empty_liquidations(**extra: Any) -> dict[str, Any]:
    return {"venues": [], "hourly": [], "gap_hours": [], "top_symbols": [], "long_usd": None, "short_usd": None,
            **extra}


@router.get("/market/liquidations")
async def bridge_market_liquidations(request: Request, hours: int = Query(24, ge=1, le=24)) -> dict[str, Any]:
    """Coinalyze hourly liquidations (USD) of the Crypto 20 members' USDT perpetuals on Binance and Bybit.

    Each venue's last 25 hours are fetched in one request and cached for 15 minutes on their own: the
    key's symbol budget (~40 a minute) is shared with the analysis stack, so a venue Coinalyze refuses
    (429) is simply fetched on a later refresh, after Retry-After, without refetching the others.
    ``hours`` slices the cached hours.
    """
    from sigforge.api.workspace import workspace_data_dir

    if not _coinalyze_key():
        return _empty_liquidations(error="COINALYZE_API_KEY is not configured", source="coinalyze:no-key")
    data_dir = workspace_data_dir(request)
    try:
        bases = (await run_in_threadpool(_crypto20_bases, data_dir))[:COINALYZE_MAX_BASES]
    except Exception as exc:  # noqa: BLE001 - IndexContractError and an unreadable contract alike
        return _empty_liquidations(error=f"Crypto 20 index contract unavailable: {exc}", source="coinalyze:no-universe")

    try:
        raw_markets = await _cached(("coinalyze-markets",), COINALYZE_MARKETS_TTL_S,
                                    lambda: _coinalyze_get("/future-markets"))
    except Exception as exc:  # noqa: BLE001
        return _empty_liquidations(error=_error(exc), source="coinalyze:error")
    markets = mo.coinalyze_liquidation_markets(raw_markets, bases)

    blocks: list[Any] = []
    errors: list[str] = []
    fetched: dict[str, int] = {}
    async with _LIQ_LOCK:  # one refresh at a time: concurrent tabs would spend the symbol budget twice
        for venue in mo.COINALYZE_VENUES.values():
            symbols = sorted(s for s, m in markets.items() if m["venue"] == venue)
            if not symbols:
                continue
            key = (venue, tuple(symbols))
            hit = _LIQ_CACHE.get(key)
            if hit is None or hit[0] <= time.monotonic():
                try:
                    venue_blocks: list[Any] = []
                    now_s = int(time.time())
                    for i in range(0, len(symbols), mo.COINALYZE_BATCH):
                        answer = await _coinalyze_get("/liquidation-history", {
                            "symbols": ",".join(symbols[i:i + mo.COINALYZE_BATCH]), "interval": "1hour",
                            "from": now_s - 25 * 3600, "to": now_s, "convert_to_usd": "true",
                        })
                        venue_blocks.extend(answer if isinstance(answer, list) else [])
                    hit = (time.monotonic() + LIQUIDATION_TTL_S, {"blocks": venue_blocks, "at": _now_ms()})
                    _LIQ_CACHE[key] = hit
                except Exception as exc:  # noqa: BLE001 - serve stale cache on 429/transient failure when available
                    if hit is None:
                        errors.append(f"{venue}: {_error(exc)}")
                        continue
            blocks.extend(hit[1]["blocks"])
            fetched[venue] = hit[1]["at"]

    if errors and not fetched:
        return _empty_liquidations(error="; ".join(errors), source="coinalyze:error")
    body = mo.summarize_coinalyze_liquidations(blocks, markets, hours=hours, now_ms=_now_ms())
    for row in body["venues"]:
        row["fetched_at_ms"] = fetched.get(row["venue"])
    return {**body, "markets_covered": len(markets), "error": "; ".join(errors) or None,
            "source": "coinalyze:liquidation-history"}


# --- long / short ----------------------------------------------------------------------------------

RATIO_ENDPOINTS = {
    # key: (path, value field)
    "global_account": ("/futures/data/globalLongShortAccountRatio", "longShortRatio"),
    "top_account": ("/futures/data/topLongShortAccountRatio", "longShortRatio"),
    "top_position": ("/futures/data/topLongShortPositionRatio", "longShortRatio"),
    "taker_volume": ("/futures/data/takerlongshortRatio", "buySellRatio"),
}
LONG_SHORT_SYMBOLS = ("BTCUSDT", "ETHUSDT")


@router.get("/market/long-short")
async def bridge_market_long_short(
    period: Literal["5m", "15m", "30m", "1h", "4h", "1d"] = "1h",
    limit: int = Query(48, ge=2, le=200),
) -> dict[str, Any]:
    async def one(symbol: str, key: str) -> tuple[str, str, list[dict[str, Any]] | None, str | None]:
        path, field = RATIO_ENDPOINTS[key]
        params = {"symbol": symbol, "period": period, "limit": limit}
        try:
            rows = await _cached(("ratio", path, symbol, period, limit), RATIO_TTL_S, lambda: _fapi(path, params))
        except Exception as exc:  # noqa: BLE001
            return symbol, key, None, _error(exc)
        return symbol, key, mo.ratio_series(rows, field=field), None

    results = await asyncio.gather(*(one(s, k) for s in LONG_SHORT_SYMBOLS for k in RATIO_ENDPOINTS))
    symbols: dict[str, dict[str, Any]] = {s: {"series": {}, "errors": {}} for s in LONG_SHORT_SYMBOLS}
    for symbol, key, series, err in results:
        symbols[symbol]["series"][key] = series or []
        if err:
            symbols[symbol]["errors"][key] = err
    return {
        "period": period,
        "limit": limit,
        "symbols": symbols,
        "source": "binance-fapi:/futures/data",
    }


# --- options & options / futures ratio ------------------------------------------------------------


async def _futures_venues(currency: str) -> list[dict[str, Any]]:
    """Futures OI in USD per venue; a venue that fails is kept with ``oi_usd: null`` and its error."""

    async def venue(name: str, contract: str, fetch, parse) -> dict[str, Any]:
        try:
            payload = await _cached(("futures-oi", name, currency), OPTIONS_TTL_S, fetch)
            value = parse(payload)
            return {"venue": name, "contract": contract, "oi_usd": value,
                    "error": None if value is not None else "no open interest in the answer"}
        except Exception as exc:  # noqa: BLE001
            return {"venue": name, "contract": contract, "oi_usd": None, "error": _error(exc)}

    usdt = f"{currency}USDT"
    return list(await asyncio.gather(
        venue("binance_usdt_m", f"{usdt} perpetual",
              lambda: _fapi("/futures/data/openInterestHist", {"symbol": usdt, "period": "5m", "limit": 1}),
              mo.binance_um_oi_usd),
        venue("binance_coin_m", f"{currency}USD_PERP",
              lambda: _public_get(f"{BINANCE_DAPI}/dapi/v1/openInterest", {"symbol": f"{currency}USD_PERP"}),
              lambda p: mo.binance_cm_oi_usd(p, currency=currency)),
        venue("bybit_linear", f"{usdt} perpetual",
              lambda: _public_get(f"{BYBIT_API}/v5/market/tickers", {"category": "linear", "symbol": usdt}),
              mo.bybit_oi_usd),
        venue("okx_swap", f"{currency}-USDT-SWAP",
              lambda: _public_get(f"{OKX_API}/api/v5/public/open-interest",
                                  {"instType": "SWAP", "instFamily": f"{currency}-USDT"}),
              mo.okx_oi_usd),
        venue("deribit_futures", f"{currency} inverse futures",
              lambda: _public_get(f"{DERIBIT_API}/get_book_summary_by_currency",
                                  {"currency": currency, "kind": "future"}),
              lambda p: mo.deribit_futures_oi_usd(p.get("result") if isinstance(p, dict) else None)),
    ))


@router.get("/market/options")
async def bridge_market_options(currency: Literal["BTC", "ETH"] = "BTC") -> dict[str, Any]:
    async def options_rows() -> Any:
        body = await _public_get(f"{DERIBIT_API}/get_book_summary_by_currency",
                                 {"currency": currency, "kind": "option"})
        return body.get("result") if isinstance(body, dict) else None

    options_task = _cached(("options", currency), OPTIONS_TTL_S, options_rows)
    rows, venues = await asyncio.gather(options_task, _futures_venues(currency), return_exceptions=True)
    if isinstance(venues, BaseException):
        venues = []
    if isinstance(rows, BaseException) or not isinstance(rows, list):
        detail = _error(rows) if isinstance(rows, BaseException) else "Deribit answer has no result list"
        return {"currency": currency, "summary": None, "ratio": mo.options_futures_ratio(None, venues),
                "error": detail, "source": "deribit:error"}
    summary = mo.summarize_options(rows, currency=currency, now_ms=_now_ms())
    return {
        "currency": currency,
        "summary": summary,
        "ratio": mo.options_futures_ratio(summary["oi_usd"] or None, venues),
        "source": "deribit:get_book_summary_by_currency",
    }


# --- fear & greed ------------------------------------------------------------------------------------


@router.get("/market/fear-greed")
async def bridge_market_fear_greed(limit: int = Query(30, ge=1, le=365)) -> dict[str, Any]:
    try:
        payload = await _cached(("fear-greed", limit), FEAR_GREED_TTL_S,
                                lambda: _public_get(FEAR_GREED_API, {"limit": limit}))
    except Exception as exc:  # noqa: BLE001
        return {"series": [], "latest": None, "error": _error(exc), "source": "alternative.me:error"}
    series = mo.fear_greed_series(payload)
    return {"series": series, "latest": series[-1] if series else None, "source": "api.alternative.me/fng"}
