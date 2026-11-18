"""TradingView-aligned market technical indicator catalog and compute API bridge.

Exposes ``sigforge.indicators`` as an inspectable, single-asset OHLCV indicator library
distinct from cross-sectional panel factors (``layer2_factor``).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir
from sigforge.indicators import OHLCVSeries, catalog_view, compute_bundle, resample_ohlcv
from sigforge.layer7_evolution.research.intraday_backtest import load_minute_klines_db, minute_klines_symbols

router = APIRouter(prefix="/api", tags=["frontend-bridge-indicators"])


def _data(request: Request) -> Path:
    return workspace_data_dir(request) or Path("data")


class IndicatorRequestItem(BaseModel):
    name: str
    params: dict[str, Any] = Field(default_factory=dict)
    alias: str | None = None


class IndicatorComputeBody(BaseModel):
    symbol: str | None = Field(default=None, description="Optional symbol from minute_klines.db when ohlcv is omitted")
    timeframe_minutes: int = Field(default=5, ge=1, le=1440)
    limit: int = Field(default=400, ge=20, le=5000)
    ohlcv: list[dict[str, Any]] | None = Field(default=None, description="Optional direct OHLCV bars")
    indicators: list[IndicatorRequestItem] = Field(min_length=1, max_length=12)


@router.get("/indicators")
async def bridge_indicator_catalog(request: Request) -> dict[str, Any]:
    """List all registered TradingView-aligned technical indicators (read-only)."""
    data_dir = _data(request)
    view = await run_in_threadpool(catalog_view)
    symbols = await run_in_threadpool(minute_klines_symbols, data_dir)
    return {**view, "minute_symbols": list(symbols.values())}


def _evaluate_indicators(data_dir: Path, body: IndicatorComputeBody) -> dict[str, Any]:
    if body.ohlcv:
        series = OHLCVSeries.from_rows(body.ohlcv, timeframe_minutes=body.timeframe_minutes)
        symbol = body.symbol or "INLINE"
    elif body.symbol:
        symbol = body.symbol.strip().upper()
        raw = load_minute_klines_db(data_dir, symbol)
        res = raw if body.timeframe_minutes == 1 else resample_ohlcv(raw, body.timeframe_minutes)
        start = max(0, len(res) - body.limit)
        series = res.slice(start, len(res))
    else:
        raise ValueError("either 'ohlcv' rows or 'symbol' must be provided")

    reqs = [item.model_dump() for item in body.indicators]
    evaluated = compute_bundle(series, reqs)
    return {
        "symbol": symbol,
        "timeframe_minutes": series.timeframe_minutes,
        "bars": len(series),
        "timestamps": [int(t) for t in series.ts],
        "indicators": evaluated,
        "scope": "single_asset_time_series",
    }


@router.post("/indicators/compute")
async def bridge_indicator_compute(request: Request, body: IndicatorComputeBody) -> dict[str, Any]:
    """Compute one or more TradingView-aligned technical indicators over OHLCV bars."""
    try:
        return await run_in_threadpool(_evaluate_indicators, _data(request), body)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"code": "DATA_NOT_FOUND", "message": str(exc)}) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail={"code": "UNKNOWN_INDICATOR", "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "INVALID_REQUEST", "message": str(exc)}) from exc
