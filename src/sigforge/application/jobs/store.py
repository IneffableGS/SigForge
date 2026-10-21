"""Persisted job store (SQLite, one connection per call)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

JOB_DB_NAME = "jobs.db"
INTERRUPTED_BY_RESTART = "INTERRUPTED_BY_RESTART"

JobStatus = Literal["queued", "running", "completed", "failed"]


class JobRecord(BaseModel):
    job_id: str
    kind: str
    status: JobStatus
    params: dict
    idempotency_key: str | None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    result: dict | None = None
    error: str | None = None


class JobEvent(BaseModel):
    seq: int
    at: datetime
    data: dict


def _dumps(value: Any, *, allow_nan: bool = True) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=allow_nan)


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    params TEXT NOT NULL,
    idempotency_key TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    result TEXT,
    error TEXT,
    UNIQUE(kind, idempotency_key)
);
CREATE TABLE IF NOT EXISTS job_events (
    job_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    at TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (job_id, seq)
);
"""


class JobStore:
    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as conn, conn:
            conn.executescript(_SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _record(row: sqlite3.Row) -> JobRecord:
        return JobRecord(
            job_id=row["job_id"],
            kind=row["kind"],
            status=row["status"],
            params=json.loads(row["params"]),
            idempotency_key=row["idempotency_key"],
            created_at=datetime.fromisoformat(row["created_at"]),
            started_at=_dt(row["started_at"]),
            finished_at=_dt(row["finished_at"]),
            result=json.loads(row["result"]) if row["result"] is not None else None,
            error=row["error"],
        )

    def create(
        self, kind: str, params: dict, idempotency_key: str | None, now: datetime
    ) -> JobRecord:
        with closing(self._conn()) as conn, conn:
            if idempotency_key is not None:
                row = conn.execute(
                    "SELECT * FROM jobs WHERE kind=? AND idempotency_key=?",
                    (kind, idempotency_key),
                ).fetchone()
                if row is not None:
                    return self._record(row)
            job_id = uuid.uuid4().hex
            conn.execute(
                "INSERT INTO jobs (job_id, kind, status, params, idempotency_key, created_at)"
                " VALUES (?, ?, 'queued', ?, ?, ?)",
                (job_id, kind, _dumps(params), idempotency_key, now.isoformat()),
            )
            row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            return self._record(row)

    def mark_running(self, job_id: str, now: datetime) -> None:
        with closing(self._conn()) as conn, conn:
            conn.execute(
                "UPDATE jobs SET status='running', started_at=? WHERE job_id=?",
                (now.isoformat(), job_id),
            )

    def append_event(self, job_id: str, data: dict, now: datetime) -> int:
        with closing(self._conn()) as conn, conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(seq), -1) + 1 AS n FROM job_events WHERE job_id=?",
                (job_id,),
            ).fetchone()
            seq = int(row["n"])
            conn.execute(
                "INSERT INTO job_events (job_id, seq, at, data) VALUES (?, ?, ?, ?)",
                (job_id, seq, now.isoformat(), _dumps(data)),
            )
            return seq

    def complete(self, job_id: str, result: dict, now: datetime) -> None:
        # NaN/Infinity would be stored as non-standard JSON that the jobs
        # endpoints cannot serve: raise ValueError here (JobService.run then
        # fails the job) instead of persisting it.
        payload = _dumps(result, allow_nan=False)
        with closing(self._conn()) as conn, conn:
            conn.execute(
                "UPDATE jobs SET status='completed', result=?, finished_at=? WHERE job_id=?",
                (payload, now.isoformat(), job_id),
            )

    def fail(self, job_id: str, error: str, now: datetime) -> None:
        with closing(self._conn()) as conn, conn:
            conn.execute(
                "UPDATE jobs SET status='failed', error=?, finished_at=? WHERE job_id=?",
                (error, now.isoformat(), job_id),
            )

    def get(self, job_id: str) -> JobRecord | None:
        with closing(self._conn()) as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return self._record(row) if row is not None else None

    def events(self, job_id: str, offset: int) -> list[JobEvent]:
        with closing(self._conn()) as conn:
            rows = conn.execute(
                "SELECT seq, at, data FROM job_events WHERE job_id=? AND seq>=? ORDER BY seq",
                (job_id, offset),
            ).fetchall()
        return [
            JobEvent(
                seq=r["seq"],
                at=datetime.fromisoformat(r["at"]),
                data=json.loads(r["data"]),
            )
            for r in rows
        ]

    def list_recent(self, limit: int = 20) -> list[JobRecord]:
        with closing(self._conn()) as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._record(r) for r in rows]

    def recover_interrupted(self, now: datetime) -> int:
        with closing(self._conn()) as conn, conn:
            cur = conn.execute(
                "UPDATE jobs SET status='failed', error=?, finished_at=?"
                " WHERE status IN ('queued', 'running')",
                (INTERRUPTED_BY_RESTART, now.isoformat()),
            )
            return cur.rowcount
