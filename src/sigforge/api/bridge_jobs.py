"""Persisted async jobs bridge (P2): the universe scan as a job with progress.

Routes (all need the API key, GET included -- ``/api/jobs`` is a sensitive read
prefix in ``api/auth.py``):

* ``POST /api/jobs/universe-scan`` -- body ``{timeframe?, targetAccountBalance?,
  limit?, timeBudgetSec?, idempotency_key?}``, validated with the same parsers
  as ``GET /api/decision/pipeline/analyze-all`` (``422`` on bad input). Returns
  ``202 {"job": JobRecord}`` and runs the scan in the background. A repeated
  ``idempotency_key`` returns the existing job instead of starting another.
* ``GET /api/jobs/{job_id}?offset=0`` -- ``{"job", "events", "next_offset"}``:
  progress events with ``seq >= offset``; poll again with ``next_offset``.
  ``404 JOB_NOT_FOUND`` for an unknown id.
* ``GET /api/jobs?limit=20`` -- ``{"jobs": [JobRecord]}``, newest first.

No ``data_dir`` on the runtime -> ``501 JOB_STORE_DATA_DIR_MISSING``.

A job's result is the analyze-all response dict; a scan already running (the
same per-process single flight as analyze-all) ends the job ``failed`` with
``ScanInProgress: ...``. The scan is read-only advisory analysis: it never
publishes a TradeIntent or places an order.

Process model: the job service is built on first use and cached on
``app.state`` per data dir. On startup (this router's lifespan, merged into the
app's by ``include_router``) jobs left ``queued``/``running`` by a previous
process are marked ``failed`` / ``INTERRUPTED_BY_RESTART`` -- so run exactly one
``serve`` process against a data dir.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from sigforge.api.bridge_pipeline import BridgeInputError, parse_scan_params, run_universe_scan
from sigforge.application.jobs import JOB_DB_NAME, JobHandler, JobService, JobStore

logger = logging.getLogger(__name__)

JOB_NOT_FOUND = "JOB_NOT_FOUND"
UNIVERSE_SCAN = "universe-scan"
_SERVICE_STATE_ATTR = "job_service"
_TASKS_STATE_ATTR = "job_tasks"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _data_dir(app: Any) -> Path | None:
    sf = getattr(app.state, "sf", None)
    data_dir = getattr(sf, "data_dir", None)
    return Path(data_dir) if data_dir is not None else None


def universe_scan_handler(app: Any) -> JobHandler:
    """Job handler running the analyze-all scan with parsed params.

    Reads ``app.state.sf`` when the job runs, not when the handler is built:
    ``api/app.py`` rebuilds the runtime in-process and the job service is cached.
    """

    async def handler(params: dict, emit: Callable[[dict], None]) -> dict:
        return await run_universe_scan(
            app.state.sf,
            timeframe=params["timeframe"],
            balance=params["targetAccountBalance"],
            limit=params["limit"],
            budget=params["timeBudgetSec"],
            on_progress=emit,
        )

    return handler


def get_job_service(request: Request) -> JobService:
    """Job service factory (a dependency, so tests can override it)."""
    data_dir = _data_dir(request.app)
    if data_dir is None:
        raise HTTPException(
            status_code=501, detail="JOB_STORE_DATA_DIR_MISSING: server runtime has no data_dir"
        )
    cached = getattr(request.app.state, _SERVICE_STATE_ATTR, None)
    if cached is not None and cached[0] == data_dir:
        return cached[1]
    service = JobService(
        JobStore(data_dir / JOB_DB_NAME),
        {UNIVERSE_SCAN: universe_scan_handler(request.app)},
        clock=_utc_now,
    )
    setattr(request.app.state, _SERVICE_STATE_ATTR, (data_dir, service))
    return service


def _log_task_failure(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        logger.error("job runner crashed", exc_info=task.exception())


def _schedule(app: Any, service: JobService, job_id: str) -> None:
    tasks: set[asyncio.Task] | None = getattr(app.state, _TASKS_STATE_ATTR, None)
    if tasks is None:
        tasks = set()
        setattr(app.state, _TASKS_STATE_ATTR, tasks)
    task = asyncio.create_task(service.run(job_id))
    # Keep a strong reference until the job finishes (the loop holds only a weak one).
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    task.add_done_callback(_log_task_failure)


@asynccontextmanager
async def _lifespan(app: Any) -> AsyncIterator[None]:
    data_dir = _data_dir(app)
    # Only recover an existing store: startup never creates jobs.db.
    if data_dir is not None and (data_dir / JOB_DB_NAME).is_file():
        try:
            recovered = JobStore(data_dir / JOB_DB_NAME).recover_interrupted(_utc_now())
        except Exception:  # noqa: BLE001 - a recovery failure must not stop the API
            logger.exception("jobs: startup recovery of interrupted jobs failed")
        else:
            if recovered:
                logger.warning("jobs: marked %s interrupted job(s) as failed", recovered)
    yield


router = APIRouter(prefix="/api/jobs", tags=["frontend-bridge-jobs"], lifespan=_lifespan)

_IdempotencyKey = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class UniverseScanBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timeframe: str | None = None
    targetAccountBalance: float | None = None
    limit: int | None = None
    timeBudgetSec: float | None = None
    idempotency_key: _IdempotencyKey | None = None


@router.post("/universe-scan", status_code=202)
async def jobs_submit_universe_scan(
    request: Request,
    body: UniverseScanBody,
    service: JobService = Depends(get_job_service),
) -> dict[str, Any]:
    try:
        parsed = parse_scan_params(body.model_dump(exclude={"idempotency_key"}))
    except BridgeInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    params = {
        "timeframe": parsed["timeframe"],
        "targetAccountBalance": parsed["balance"],
        "limit": parsed["limit"],
        "timeBudgetSec": parsed["budget"],
    }
    job = service.submit(UNIVERSE_SCAN, params, body.idempotency_key)
    if job.status == "queued":
        _schedule(request.app, service, job.job_id)
    return {"job": job.model_dump(mode="json")}


@router.get("/{job_id}")
async def jobs_get(
    job_id: str,
    offset: Annotated[int, Query(ge=0)] = 0,
    service: JobService = Depends(get_job_service),
) -> dict[str, Any]:
    job = service.store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=JOB_NOT_FOUND)
    events = service.store.events(job_id, offset)
    return {
        "job": job.model_dump(mode="json"),
        "events": [event.model_dump(mode="json") for event in events],
        "next_offset": events[-1].seq + 1 if events else offset,
    }


@router.get("")
async def jobs_list(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    service: JobService = Depends(get_job_service),
) -> dict[str, Any]:
    return {"jobs": [job.model_dump(mode="json") for job in service.store.list_recent(limit)]}
