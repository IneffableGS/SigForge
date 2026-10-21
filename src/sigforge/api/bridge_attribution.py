"""Read-only trade attribution bridge (P2 Task 6).

``GET /api/attribution/{by-symbol|by-regime|by-alpha|by-factor}?kind=``

Needs the API key, GET included (``/api/attribution`` is a sensitive read
prefix in ``api/auth.py``): the rows carry realized live PnL.

Truth separation: ``live_alpha`` (execution truth) and ``paper_alpha`` (paper
truth) are never merged; every response names its truth. No ledger / no
records -> ``rows: null`` with a reason, never zero-filled. Records without a
numeric ``pnl_pct`` are counted in ``skipped``, never as 0.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from sigforge.layer7_evolution.alpha.attribution import (
    build_alpha_attribution,
    build_dimension_attribution,
    has_numeric_pnl,
)

router = APIRouter(prefix="/api", tags=["frontend-bridge-attribution"])

LEDGER_DB_NAME = "sigforge_evaluation.db"
_TRUTH = {"live_alpha": "execution", "paper_alpha": "paper"}


def _read_only_records(path: Path, kind: str) -> list[dict[str, Any]]:
    uri = f"{path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        rows = conn.execute(
            "SELECT id, trace_id, symbol, kind, regime, payload, created_at "
            "FROM evaluation_entries WHERE kind = ? ORDER BY id",
            (kind,),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "id": i,
            "trace_id": t,
            "symbol": s,
            "kind": k,
            "regime": r,
            "payload": json.loads(p),
            "created_at": c,
        }
        for i, t, s, k, r, p, c in rows
    ]


def _load_records(sf: Any, kind: str) -> tuple[list[dict[str, Any]] | None, str]:
    ledger = getattr(sf, "evaluation_ledger", None)
    if ledger is not None:
        return list(ledger.by_kind(kind)), "evaluation_ledger"
    data_dir = getattr(sf, "data_dir", None)
    if data_dir is not None:
        path = Path(data_dir) / LEDGER_DB_NAME
        if path.is_file():
            try:
                return _read_only_records(path, kind), "evaluation_ledger_readonly"
            except (sqlite3.Error, ValueError):
                return None, "evaluation_ledger_readonly"
    return None, "none"


def _response(dimension: str, kind: str, **over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "dimension": dimension,
        "kind": kind,
        "truth": _TRUTH[kind],
        "rows": None,
        "total_records": 0,
        "skipped": 0,
        "source": "none",
        "available": False,
        "reason": None,
    }
    body.update(over)
    return body


def _build(sf: Any, dimension: str, kind: str) -> dict[str, Any]:
    if dimension == "by-factor":
        return _response(dimension, kind, reason="NO_FACTOR_TAG_ON_FILLS")
    records, source = _load_records(sf, kind)
    if records is None:
        return _response(dimension, kind, source=source, reason="NO_EVALUATION_LEDGER")
    if not records:
        return _response(dimension, kind, source=source, reason="NO_RECORDS")
    if dimension == "by-alpha":
        # build_alpha_attribution is a shared gate input and raises on pnl-less
        # records without alpha_refs; hand it numeric-pnl records only.
        numeric = [r for r in records if has_numeric_pnl(r)]
        report = build_alpha_attribution(numeric) if numeric else None
        rows = [a.to_dict() for _, a in sorted(report.per_alpha.items())] if report else []
        skipped = len(records) - len(numeric) + (report.unmatched_trades if report else 0)
        # Real fills (fill_ingest, native_projection) carry pnl but no
        # payload.alpha_ref: say so instead of claiming there is no pnl.
        empty_reason = "NO_ALPHA_REF_ON_FILLS" if numeric else "NO_NUMERIC_PNL"
    else:
        key: Literal["symbol", "regime"] = "symbol" if dimension == "by-symbol" else "regime"
        rows = [r.to_dict() for r in build_dimension_attribution(records, dimension=key)]
        skipped = len(records) - sum(r["trades"] for r in rows)
        empty_reason = "NO_NUMERIC_PNL"
    return _response(
        dimension,
        kind,
        rows=rows or None,
        total_records=len(records),
        skipped=skipped,
        source=source,
        available=bool(rows),
        reason=None if rows else empty_reason,
    )


@router.get("/attribution/{dimension}")
async def bridge_attribution(
    request: Request,
    dimension: Literal["by-symbol", "by-regime", "by-alpha", "by-factor"],
    kind: Literal["live_alpha", "paper_alpha"] = "live_alpha",
) -> dict[str, Any]:
    return await run_in_threadpool(_build, request.app.state.sf, dimension, kind)
