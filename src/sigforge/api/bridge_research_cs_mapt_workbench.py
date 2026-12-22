"""FastAPI bridge for the three CS-MAPT strategy research workbenches.

Routes (read endpoints are public observation; mutations require API key via ``api/auth``):
  - GET  /api/research/cs-mapt/workbench/catalog
  - GET  /api/research/cs-mapt/workbench/schema/{strategy_id}
  - POST /api/research/cs-mapt/workbench/validate
  - GET  /api/research/cs-mapt/workbench/drafts
  - POST /api/research/cs-mapt/workbench/drafts
  - GET  /api/research/cs-mapt/workbench/drafts/{draft_id}/diff
  - POST /api/research/cs-mapt/runs/propose
  - POST /api/research/cs-mapt/runs/{kind}/{record_id}/approve
  - GET  /api/research/cs-mapt/runs
  - GET  /api/research/cs-mapt/runs/{kind}/{record_id}
  - GET  /api/research/cs-mapt/runs/{kind}/{record_id}/trades
  - GET  /api/research/cs-mapt/runs/{kind}/{record_id}/log
  - POST /api/research/cs-mapt/runs/compare

All backtest execution delegates strictly to canonical Python ``research_authoring`` +
``research_runs`` + ``scripts/research/research_run.py`` (zero parallel engine, zero Node backtest).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir
from sigforge.application import cs_mapt_workbench_service as svc
from sigforge.application import research_authoring as ra
from sigforge.application.research_records import RecordError
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import STRATEGY_KIND_MAP

router = APIRouter(prefix="/api", tags=["frontend-bridge-cs-mapt-workbench"])


def _data(request: Request) -> Path:
    return workspace_data_dir(request) or Path("data")


def _root() -> Path:
    return ra.REPO_ROOT


def _refused(exc: RecordError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail={"code": exc.code, "message": str(exc), "report": exc.report})


class ValidateBody(BaseModel):
    strategy_id: str
    mode: str
    params: dict[str, Any] = Field(default_factory=dict)
    sensitivity_grid: dict[str, Any] | None = None


class DraftSaveBody(BaseModel):
    strategy_id: str
    name: str
    mode: str
    params: dict[str, Any] = Field(default_factory=dict)
    note: str = ""
    draft_id: str | None = None
    sensitivity_grid: dict[str, Any] | None = None


class ProposeRunBody(BaseModel):
    strategy_id: str
    name: str
    mode: str
    params: dict[str, Any] = Field(default_factory=dict)
    sensitivity_grid: dict[str, Any] | None = None
    submitted_by: str = "owner"
    hypothesis_id: str | None = None
    dry_run: bool = False


class ApproveRunBody(BaseModel):
    confirm: str = Field(description="exact record_id typed by owner")
    approved_by: str = Field(description="owner identity matching signed grant")
    confirm_spec_sha256: str = Field(description="full 64-character canonical spec_sha256")
    risk_disclosure_ack: bool = Field(description="explicit acknowledgment of L1/L2 research-only disclosures")
    note: str = ""


class CompareRunsBody(BaseModel):
    run_refs: list[dict[str, str]] = Field(min_length=2, max_length=4)


@router.get("/research/cs-mapt/workbench/catalog")
async def bridge_cs_mapt_workbench_catalog(request: Request) -> dict[str, Any]:
    return await run_in_threadpool(svc.workbench_catalog, _data(request), _root())


@router.get("/research/cs-mapt/workbench/schema/{strategy_id}")
async def bridge_cs_mapt_workbench_schema(request: Request, strategy_id: str) -> dict[str, Any]:
    try:
        return await run_in_threadpool(svc.strategy_schema_view, _data(request), strategy_id, _root())
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/cs-mapt/workbench/validate")
async def bridge_cs_mapt_workbench_validate(request: Request, body: ValidateBody) -> dict[str, Any]:
    try:
        return await run_in_threadpool(
            svc.validate_workbench_payload,
            _data(request),
            strategy_id=body.strategy_id,
            mode=body.mode,
            params=body.params,
            sensitivity_grid=body.sensitivity_grid,
            root=_root(),
        )
    except RecordError as exc:
        raise _refused(exc) from exc


@router.get("/research/cs-mapt/workbench/drafts")
async def bridge_cs_mapt_workbench_drafts_list(
    request: Request,
    strategy_id: str = Query(..., description="CS-MAPT-CS | CS-MAPT-INTRA | CS-MAPT-EVT"),
) -> dict[str, Any]:
    try:
        drafts = await run_in_threadpool(svc.list_drafts, _data(request), strategy_id)
        return {"strategy_id": strategy_id, "drafts": drafts}
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/cs-mapt/workbench/drafts")
async def bridge_cs_mapt_workbench_drafts_save(request: Request, body: DraftSaveBody) -> dict[str, Any]:
    try:
        return await run_in_threadpool(
            svc.save_draft,
            _data(request),
            strategy_id=body.strategy_id,
            name=body.name,
            mode=body.mode,
            params=body.params,
            note=body.note,
            draft_id=body.draft_id,
            sensitivity_grid=body.sensitivity_grid,
        )
    except RecordError as exc:
        raise _refused(exc) from exc


@router.get("/research/cs-mapt/workbench/drafts/{draft_id}/diff")
async def bridge_cs_mapt_workbench_draft_diff(
    request: Request,
    draft_id: str,
    strategy_id: str = Query(...),
    base_ref: str = Query(default="default"),
    target_ref: str = Query(default="v1"),
) -> dict[str, Any]:
    try:
        return await run_in_threadpool(
            svc.diff_drafts,
            _data(request),
            strategy_id=strategy_id,
            draft_id=draft_id,
            base_ref=base_ref,
            target_ref=target_ref,
        )
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/cs-mapt/runs/propose")
async def bridge_cs_mapt_runs_propose(request: Request, body: ProposeRunBody) -> dict[str, Any]:
    if body.strategy_id not in STRATEGY_KIND_MAP:
        raise HTTPException(status_code=404, detail={"code": "UNKNOWN_STRATEGY_ID", "message": body.strategy_id})
    kind = STRATEGY_KIND_MAP[body.strategy_id]
    payload = {
        "name": body.name,
        "mode": body.mode,
        "params": body.params,
        "sensitivity_grid": body.sensitivity_grid,
        "submitted_by": body.submitted_by,
        "hypothesis_id": body.hypothesis_id,
    }
    try:
        if body.dry_run:
            rep = await run_in_threadpool(ra.check, kind, _data(request), payload, root=_root())
            return {"dry_run": True, "kind": kind, "report": rep}
        rec = await run_in_threadpool(ra.submit, kind, _data(request), payload, root=_root())
        return {"dry_run": False, "kind": kind, "record": rec}
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/cs-mapt/runs/{kind}/{record_id}/approve")
async def bridge_cs_mapt_runs_approve(
    request: Request,
    kind: str,
    record_id: str,
    body: ApproveRunBody,
) -> dict[str, Any]:
    if not body.risk_disclosure_ack:
        raise HTTPException(
            status_code=422,
            detail={"code": "DISCLOSURE_ACK_REQUIRED", "message": "explicit risk_disclosure_ack is required"},
        )
    try:
        return await run_in_threadpool(
            ra.approve,
            kind,
            _data(request),
            record_id,
            confirm=body.confirm,
            approved_by=body.approved_by,
            note=body.note,
            root=_root(),
            spec_confirmation=body.confirm_spec_sha256,
        )
    except RecordError as exc:
        raise _refused(exc) from exc


@router.get("/research/cs-mapt/runs")
async def bridge_cs_mapt_runs_list(
    request: Request,
    strategy_id: str | None = Query(default=None),
    mode: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    items = await run_in_threadpool(
        svc.list_workbench_runs,
        _data(request),
        strategy_id=strategy_id,
        mode=mode,
        status=status,
        limit=limit,
    )
    return {"items": items, "count": len(items), "authorizes_orders": False, "live_eligible": False}


@router.get("/research/cs-mapt/runs/{kind}/{record_id}")
async def bridge_cs_mapt_run_detail(request: Request, kind: str, record_id: str) -> dict[str, Any]:
    try:
        return await run_in_threadpool(svc.get_workbench_run_detail, _data(request), kind, record_id)
    except RecordError as exc:
        raise _refused(exc) from exc


@router.get("/research/cs-mapt/runs/{kind}/{record_id}/trades")
async def bridge_cs_mapt_run_trades(
    request: Request,
    kind: str,
    record_id: str,
    symbol: str | None = Query(default=None),
    side: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    try:
        return await run_in_threadpool(
            svc.get_workbench_run_trades,
            _data(request),
            kind,
            record_id,
            symbol=symbol,
            side=side,
            page=page,
            page_size=page_size,
        )
    except RecordError as exc:
        raise _refused(exc) from exc


@router.get("/research/cs-mapt/runs/{kind}/{record_id}/log")
async def bridge_cs_mapt_run_log(
    request: Request,
    kind: str,
    record_id: str,
    tail: int = Query(default=200, ge=10, le=1000),
) -> dict[str, Any]:
    try:
        return await run_in_threadpool(svc.get_workbench_run_log, _data(request), kind, record_id, tail=tail)
    except RecordError as exc:
        raise _refused(exc) from exc


@router.post("/research/cs-mapt/runs/compare")
async def bridge_cs_mapt_runs_compare(request: Request, body: CompareRunsBody) -> dict[str, Any]:
    try:
        return await run_in_threadpool(svc.compare_workbench_runs, _data(request), body.run_refs)
    except RecordError as exc:
        raise _refused(exc) from exc
