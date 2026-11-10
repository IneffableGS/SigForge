"""Audit-log bridge read for the React frontend (read-only).

``GET /api/audit/log`` pages through two persisted, append-only stores:

* ``stream=events``    -- the event bus store (``sigforge_events.db``, table ``event_store``):
  every bus event the process persisted (market data topics, forecasts, research, analyst
  reports, decisions, outcomes ...), newest first.
* ``stream=decisions`` -- the Decision Ledger (``sigforge_decision_ledger.db``, table
  ``decision_ledger``): the decision-to-execution projection (alpha gate verdicts, created
  decisions, trade intents, predictions, order results, outcomes), newest first.

``scope=runtime`` reads the serving process's own ``data_dir``; ``scope=workspace`` the research
workspace (``api.workspace.workspace_data_dir``: under ``serve-trading`` the analysis runs write
there). Files are opened ``?mode=ro``: a missing store reads as empty, nothing is created.

Neither store is hash-chained or signed: rows are append-only by convention, and the response
says so (``integrity``) instead of implying a cryptographic chain. Payloads are returned as a
preview (first ``PAYLOAD_PREVIEW_CHARS`` characters) with their full length.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/api", tags=["frontend-bridge-audit"])

EVENT_DB_NAME = "sigforge_events.db"  # SQLiteEventStore (application/factory.py)
DECISION_LEDGER_DB_NAME = "sigforge_decision_ledger.db"  # persistence/decision_ledger.py
PAYLOAD_PREVIEW_CHARS = 2000
INTEGRITY_NOTE = "append-only by convention; rows are not hash-chained or signed"

# stream -> (file, table, kind column, time column, selected columns). Constants only: no
# caller text ever reaches the SQL identifiers.
_STREAMS: dict[str, tuple[str, str, str, str, tuple[str, ...]]] = {
    "events": (
        EVENT_DB_NAME,
        "event_store",
        "event_type",
        "timestamp",
        ("event_id", "event_type", "source", "timestamp", "correlation_id", "trace_id", "plane", "payload"),
    ),
    "decisions": (
        DECISION_LEDGER_DB_NAME,
        "decision_ledger",
        "stage",
        "created_at",
        ("id", "stage", "ref_id", "created_at", "correlation_id", "event_id", "payload"),
    ),
}


def _item(stream: str, row: sqlite3.Row) -> dict[str, Any]:
    payload = row["payload"] or ""
    common = {
        "correlation_id": row["correlation_id"],
        "payload_preview": payload[:PAYLOAD_PREVIEW_CHARS],
        "payload_chars": len(payload),
    }
    if stream == "events":
        return {
            "id": row["event_id"],
            "kind": row["event_type"],
            "origin": row["source"],
            "time": row["timestamp"],
            "trace_id": row["trace_id"],
            "plane": row["plane"],
            "ref_id": None,
            **common,
        }
    return {
        "id": str(row["id"]),
        "kind": row["stage"],
        "origin": "decision-ledger",
        "time": row["created_at"],
        "trace_id": row["event_id"],
        "plane": None,
        "ref_id": row["ref_id"],
        **common,
    }


def read_audit_log(
    data_dir: Path | None,
    *,
    stream: str,
    limit: int,
    offset: int,
    kind: str | None = None,
) -> dict[str, Any]:
    file_name, table, kind_col, time_col, columns = _STREAMS[stream]
    empty: dict[str, Any] = {"items": [], "total": 0, "kinds": {}, "store": file_name}
    if data_dir is None:
        return {**empty, "source": f"{file_name}:no-data-dir"}
    path = Path(data_dir) / file_name
    if not path.is_file():
        return {**empty, "source": f"{file_name}:absent"}
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        kinds = {
            str(k): int(n)
            for k, n in conn.execute(
                f"SELECT {kind_col}, COUNT(*) FROM {table} GROUP BY {kind_col} ORDER BY COUNT(*) DESC"
            ).fetchall()
        }
        where, params = (f"WHERE {kind_col} = ?", [kind]) if kind else ("", [])
        total = int(conn.execute(f"SELECT COUNT(*) FROM {table} {where}", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT {', '.join(columns)} FROM {table} {where} "
            f"ORDER BY {time_col} DESC, rowid DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        first_last = conn.execute(f"SELECT MIN({time_col}), MAX({time_col}) FROM {table}").fetchone()
    except sqlite3.OperationalError as exc:
        return {**empty, "source": f"{file_name}:error", "detail": str(exc)}
    finally:
        conn.close()
    return {
        "items": [_item(stream, r) for r in rows],
        "total": total,
        "kinds": kinds,
        "store": file_name,
        "first_time": first_last[0],
        "last_time": first_last[1],
        "source": f"{file_name}:{table}",
    }


@router.get("/audit/log")
async def bridge_audit_log(
    request: Request,
    stream: Literal["events", "decisions"] = "events",
    scope: Literal["runtime", "workspace"] = "runtime",
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    kind: str | None = Query(None, max_length=80),
) -> dict[str, Any]:
    from sigforge.api.workspace import workspace_data_dir

    data_dir = getattr(request.app.state.sf, "data_dir", None) if scope == "runtime" else workspace_data_dir(request)
    body = await run_in_threadpool(
        read_audit_log,
        Path(data_dir) if data_dir is not None else None,
        stream=stream,
        limit=limit,
        offset=offset,
        kind=kind or None,
    )
    return {
        **body,
        "stream": stream,
        "scope": scope,
        "limit": limit,
        "offset": offset,
        "kind": kind or None,
        "integrity": INTEGRITY_NOTE,
    }
