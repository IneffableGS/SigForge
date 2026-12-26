"""Read-only FastAPI bridge routes for PIT Data Observatory, Research Evidence Lineage, and Portfolio Risk.

All endpoints are strictly read-only GET queries with zero write side effects, zero strategy re-execution,
zero trial consumption, and strict Holdout (< 2026-12-01 UTC) isolation.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir
from sigforge.application import pit_observatory_service as svc
from sigforge.application import research_authoring as ra

router = APIRouter(prefix="/api", tags=["frontend-bridge-observatory"])

_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
_STATUS_PATTERN = r"^[A-Z0-9_]{1,48}$"


def _data(request: Request) -> Path:
    return workspace_data_dir(request) or Path("data")


def _root() -> Path:
    return ra.REPO_ROOT


@router.get("/research/pit/summary")
async def bridge_pit_summary(request: Request) -> dict[str, Any]:
    return await run_in_threadpool(svc.get_pit_summary, _data(request), _root())


@router.get("/research/pit/evolution")
async def bridge_pit_evolution(
    request: Request,
    top_n: int = Query(default=20, ge=5, le=50),
    asset_class: Literal["CRYPTO_PERPETUAL", "ALL", "TRADFI_EQUITY_PERP", "CRYPTO_INDEX_PERP"] = Query(
        default="CRYPTO_PERPETUAL"
    ),
    view_mode: Literal["AS_OF", "RETROSPECTIVE"] = Query(default="AS_OF"),
    start_utc: str | None = Query(default=None, pattern=_DATE_PATTERN),
    end_utc: str | None = Query(default=None, pattern=_DATE_PATTERN),
    offset: int = Query(default=0, ge=0, le=2000),
    limit: int = Query(default=320, ge=1, le=320),
) -> dict[str, Any]:
    if start_utc and end_utc and start_utc > end_utc:
        raise HTTPException(status_code=422, detail="INVALID_DATE_RANGE: start_utc must be <= end_utc")
    try:
        return await run_in_threadpool(
            svc.get_pit_evolution,
            _data(request),
            _root(),
            top_n=top_n,
            asset_class=asset_class,
            view_mode=view_mode,
            start_utc=start_utc,
            end_utc=end_utc,
            offset=offset,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"INVALID_QUERY_PARAMETER: {exc}") from exc


@router.get("/research/pit/lifecycle")
async def bridge_pit_lifecycle(
    request: Request,
    status: str | None = Query(default=None, pattern=_STATUS_PATTERN),
    asset_class: str | None = Query(default=None, pattern=_STATUS_PATTERN),
    limit: int = Query(default=120, ge=1, le=500),
) -> dict[str, Any]:
    return await run_in_threadpool(
        svc.get_pit_lifecycle,
        _data(request),
        _root(),
        status_filter=status,
        asset_class_filter=asset_class,
        limit=limit,
    )


@router.get("/research/pit/quality-matrix")
async def bridge_pit_quality_matrix(request: Request) -> dict[str, Any]:
    return await run_in_threadpool(svc.get_pit_quality_matrix, _data(request), _root())


@router.get("/research/observatory/evidence")
async def bridge_research_evidence_observatory(request: Request) -> dict[str, Any]:
    return await run_in_threadpool(svc.get_research_evidence_observatory, _data(request), _root())


@router.get("/research/observatory/risk")
async def bridge_portfolio_risk_observatory(request: Request) -> dict[str, Any]:
    return await run_in_threadpool(svc.get_portfolio_risk_observatory, _data(request), _root())


@router.get("/research/observatory/home-summary")
async def bridge_home_observatory_summary(request: Request) -> dict[str, Any]:
    return await run_in_threadpool(svc.get_home_observatory_summary, _data(request), _root())
