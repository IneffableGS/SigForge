"""Research Target Council REST bridge (/api/research/target-council*).

Exposes multi-source perpetual discovery, domain-isolated blind multi-seat selection,
on-demand 1-minute Binance Data Vision hydration, and validated intraday strategy handoff.
All outputs carry ``research_only=True`` and ``authorizes_orders=False``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir
from sigforge.application.research_records import RecordError
from sigforge.application.target_discovery import service as td
from sigforge.application.target_discovery.models import (
    DEFAULT_FINALIST_LIMIT,
    DEFAULT_MAX_SPREAD_BPS,
    DEFAULT_MIN_QUOTE_VOL_24H,
    DEFAULT_MIN_TOP10_DEPTH_USDT,
    DEFAULT_SCAN_LIMIT,
    MAX_FINALIST_LIMIT,
    MAX_SCAN_LIMIT,
)

router = APIRouter(prefix="/api", tags=["frontend-bridge-target-council"])


def _data(request: Request) -> Path:
    return workspace_data_dir(request) or Path("data")


def _config_dir(request: Request) -> Path | None:
    sf = getattr(request.app.state, "sf", None)
    cfg = getattr(sf, "config_dir", None)
    return Path(cfg) if cfg else None


def _refused(exc: RecordError) -> HTTPException:
    return HTTPException(
        status_code=exc.status,
        detail={"code": exc.code, "message": str(exc), "report": exc.report},
    )


class DiscoverTargetsBody(BaseModel):
    mode: str = Field(default="deterministic", description="deterministic | dual_llm")
    scan_limit: int = Field(default=DEFAULT_SCAN_LIMIT, ge=5, le=MAX_SCAN_LIMIT)
    finalist_limit: int = Field(default=DEFAULT_FINALIST_LIMIT, ge=1, le=MAX_FINALIST_LIMIT)
    min_quote_vol_24h: float = Field(default=DEFAULT_MIN_QUOTE_VOL_24H, ge=0.0)
    max_spread_bps: float = Field(default=DEFAULT_MAX_SPREAD_BPS, gt=0.0, le=500.0)
    min_top10_depth_usdt: float = Field(default=DEFAULT_MIN_TOP10_DEPTH_USDT, ge=0.0)


class PrepareBacktestBody(BaseModel):
    symbol: str | None = Field(default=None, description="Optional runner-up finalist symbol; defaults to winner")
    hydrate: bool = Field(default=True, description="Auto-download 1m Data Vision history if missing/stale")
    create_hypothesis: bool = Field(default=False, description="Persist an HY-* hypothesis record alongside prefill")
    author: str = Field(default="", description="Required if create_hypothesis is True")


@router.get("/research/target-council")
async def bridge_target_council_overview(
    request: Request,
    limit: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    """Offline-safe overview of past target council runs and local source readiness."""
    return await run_in_threadpool(
        td.council_overview,
        _data(request),
        config_dir=_config_dir(request),
        limit=limit,
    )


@router.get("/research/target-council/{selection_id}")
async def bridge_target_council_detail(request: Request, selection_id: str) -> dict[str, Any]:
    """Return one immutable Research Target Council snapshot."""
    try:
        return await run_in_threadpool(td.get_target_selection, _data(request), selection_id)
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/target-council/discover")
async def bridge_target_council_discover(request: Request, body: DiscoverTargetsBody) -> dict[str, Any]:
    """Run live multi-source discovery, deterministic gates, and blind 6-seat council selection."""
    try:
        return await td.discover_targets(
            _data(request),
            mode=body.mode,
            scan_limit=body.scan_limit,
            finalist_limit=body.finalist_limit,
            min_quote_vol_24h=body.min_quote_vol_24h,
            max_spread_bps=body.max_spread_bps,
            min_top10_depth_usdt=body.min_top10_depth_usdt,
            config_dir=_config_dir(request),
        )
    except RecordError as exc:
        raise _refused(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=502,
            detail={"code": "DISCOVERY_FAILED", "message": str(exc)},
        ) from exc


@router.post("/research/target-council/{selection_id}/prepare-backtest")
async def bridge_target_council_prepare_backtest(
    request: Request,
    selection_id: str,
    body: PrepareBacktestBody,
) -> dict[str, Any]:
    """Hydrate 1m Data Vision history for the chosen finalist and generate backtest/hypothesis prefills."""
    try:
        return await run_in_threadpool(
            td.prepare_backtest_handoff,
            _data(request),
            selection_id,
            symbol=body.symbol,
            hydrate=body.hydrate,
            create_hypothesis=body.create_hypothesis,
            author=body.author,
            config_dir=_config_dir(request),
        )
    except RecordError as exc:
        raise _refused(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=502,
            detail={"code": "HYDRATION_FAILED", "message": str(exc)},
        ) from exc
