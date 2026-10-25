from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.observability.analysis_trace.models import (
    AnalysisTraceRecord,
    ArtifactRecord,
    SpanRecord,
    TierPolicy,
    _new_id,
    _utc_now_iso,
)
from sigforge.persistence.sqlite import connect

_SCHEMA = """
CREATE TABLE IF NOT EXISTS analysis_traces (
  trace_id TEXT PRIMARY KEY,
  symbol TEXT NOT NULL,
  profile TEXT NOT NULL DEFAULT '',
  started_at TEXT NOT NULL,
  ended_at TEXT,
  status TEXT NOT NULL DEFAULT 'running',
  config_fingerprint TEXT NOT NULL DEFAULT '',
  decision_summary TEXT NOT NULL DEFAULT '{}',
  storage_tier TEXT NOT NULL DEFAULT 'hot',
  archive_path TEXT
);
CREATE TABLE IF NOT EXISTS spans (
  span_id TEXT PRIMARY KEY,
  trace_id TEXT NOT NULL,
  parent_span_id TEXT,
  kind TEXT NOT NULL,
  name TEXT NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  attrs TEXT NOT NULL DEFAULT '{}',
  artifact_refs TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_spans_trace ON spans(trace_id);
CREATE TABLE IF NOT EXISTS artifacts (
  artifact_id TEXT PRIMARY KEY,
  trace_id TEXT NOT NULL,
  media_type TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  size INTEGER NOT NULL,
  rel_path TEXT NOT NULL,
  tier_policy TEXT NOT NULL,
  truncated INTEGER NOT NULL DEFAULT 0
);
"""

_MEDIA_EXT: dict[str, str] = {
    "application/json": ".json",
    "text/plain": ".txt",
}

_DEFAULT_MAX_BYTES = 2_000_000


def _artifact_extension(media_type: str) -> str:
    return _MEDIA_EXT.get(media_type, ".bin")


TRACE_ROOT_ENV = "SIGFORGE_ANALYSIS_TRACE_ROOT"


def trace_root(configured: str | Path) -> Path:
    """Trace store root: the configured ``observability.analysis_trace.data_root``,
    except that a *relative* root (the default ``data`` resolves against the CWD)
    is replaced by ``$SIGFORGE_ANALYSIS_TRACE_ROOT`` when that is set.

    An explicitly configured absolute root always wins. The override keeps test
    runs (and any isolated runtime) out of the repo's ``data/``.
    """
    root = Path(configured)
    override = os.getenv(TRACE_ROOT_ENV, "").strip()
    return Path(override) if override and not root.is_absolute() else root


class AnalysisTraceStore:
    """SQLite index + filesystem artifacts for Analysis Trace."""

    def __init__(self, root: Path) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)
        self._db_path = self._root / "analysis_traces.db"
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = connect(self._db_path)
        return conn

    def _trace_dir(self, trace_id: str) -> Path:
        return self._root / "traces" / trace_id

    def start_trace(self, trace_id: str, *, symbol: str, profile: str = "") -> None:
        trace_dir = self._trace_dir(trace_id)
        trace_dir.mkdir(parents=True, exist_ok=True)
        started_at = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO analysis_traces "
                "(trace_id, symbol, profile, started_at, status, storage_tier) "
                "VALUES (?, ?, ?, ?, 'running', 'hot')",
                (trace_id, symbol, profile, started_at),
            )

    def upsert_span(self, span: SpanRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO spans "
                "(span_id, trace_id, parent_span_id, kind, name, status, "
                "started_at, ended_at, attrs, artifact_refs) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    span.span_id,
                    span.trace_id,
                    span.parent_span_id,
                    str(span.kind),
                    span.name,
                    span.status,
                    span.started_at,
                    span.ended_at,
                    json.dumps(span.attrs),
                    json.dumps(span.artifact_refs),
                ),
            )

    def put_artifact(
        self,
        trace_id: str,
        *,
        media_type: str,
        data: bytes,
        tier_policy: TierPolicy,
        span_id: str | None = None,
        max_bytes: int = _DEFAULT_MAX_BYTES,
    ) -> ArtifactRecord:
        truncated = len(data) > max_bytes
        payload = data[:max_bytes] if truncated else data
        artifact_id = _new_id()
        ext = _artifact_extension(media_type)
        rel_path = f"traces/{trace_id}/{artifact_id}{ext}"
        abs_path = self._root / rel_path
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_bytes(payload)
        sha256 = hashlib.sha256(payload).hexdigest()
        record = ArtifactRecord(
            artifact_id=artifact_id,
            trace_id=trace_id,
            media_type=media_type,
            sha256=sha256,
            size=len(payload),
            rel_path=rel_path,
            tier_policy=tier_policy,
            truncated=truncated,
        )
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO artifacts "
                "(artifact_id, trace_id, media_type, sha256, size, rel_path, "
                "tier_policy, truncated) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.artifact_id,
                    record.trace_id,
                    record.media_type,
                    record.sha256,
                    record.size,
                    record.rel_path,
                    str(record.tier_policy),
                    int(record.truncated),
                ),
            )
        if span_id is not None:
            self.attach_artifact_ref(span_id, artifact_id)
        return record

    def finalize_trace(
        self,
        trace_id: str,
        *,
        status: str,
        decision_summary: dict,
    ) -> None:
        ended_at = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                "UPDATE analysis_traces "
                "SET ended_at = ?, status = ?, decision_summary = ? "
                "WHERE trace_id = ?",
                (ended_at, status, json.dumps(decision_summary), trace_id),
            )

    def abandon_stale_running(self, *, older_than: timedelta) -> list[str]:
        """Close traces whose process died before finalize (killed, crashed).

        Such traces stay ``running`` forever and GC skips them (no ended_at).
        Mark them ``abandoned`` — outcome unknown, never ``ok`` — with
        ``ended_at`` set to the reconciliation time so GC can archive them.
        """
        cutoff = (datetime.now(timezone.utc) - older_than).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT trace_id FROM analysis_traces "
                "WHERE status = 'running' AND started_at < ? ORDER BY started_at",
                (cutoff,),
            ).fetchall()
            ids = [row["trace_id"] for row in rows]
            if ids:
                conn.executemany(
                    "UPDATE analysis_traces SET status = 'abandoned', ended_at = ? "
                    "WHERE trace_id = ? AND status = 'running'",
                    [(_utc_now_iso(), trace_id) for trace_id in ids],
                )
        return ids

    def get_trace(self, trace_id: str) -> AnalysisTraceRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM analysis_traces WHERE trace_id = ?",
                (trace_id,),
            ).fetchone()
        if row is None:
            return None
        return AnalysisTraceRecord(
            trace_id=row["trace_id"],
            symbol=row["symbol"],
            profile=row["profile"],
            started_at=row["started_at"],
            ended_at=row["ended_at"],
            status=row["status"],
            config_fingerprint=row["config_fingerprint"],
            decision_summary=json.loads(row["decision_summary"]),
            storage_tier=row["storage_tier"],
            archive_path=row["archive_path"],
        )

    def list_traces(
        self,
        *,
        symbol: str | None = None,
        tier: str | None = None,
        limit: int = 50,
    ) -> list[AnalysisTraceRecord]:
        clauses: list[str] = []
        params: list[object] = []
        if symbol is not None:
            clauses.append("symbol = ?")
            params.append(symbol)
        if tier is not None:
            clauses.append("storage_tier = ?")
            params.append(tier)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM analysis_traces {where} "
                "ORDER BY started_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [
            AnalysisTraceRecord(
                trace_id=row["trace_id"],
                symbol=row["symbol"],
                profile=row["profile"],
                started_at=row["started_at"],
                ended_at=row["ended_at"],
                status=row["status"],
                config_fingerprint=row["config_fingerprint"],
                decision_summary=json.loads(row["decision_summary"]),
                storage_tier=row["storage_tier"],
                archive_path=row["archive_path"],
            )
            for row in rows
        ]

    def list_spans(self, trace_id: str) -> list[SpanRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM spans WHERE trace_id = ? ORDER BY started_at, span_id",
                (trace_id,),
            ).fetchall()
        return [
            SpanRecord(
                span_id=row["span_id"],
                trace_id=row["trace_id"],
                parent_span_id=row["parent_span_id"],
                kind=row["kind"],
                name=row["name"],
                status=row["status"],
                started_at=row["started_at"],
                ended_at=row["ended_at"],
                attrs=json.loads(row["attrs"]),
                artifact_refs=json.loads(row["artifact_refs"]),
            )
            for row in rows
        ]

    def read_artifact(self, artifact_id: str) -> bytes:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT rel_path FROM artifacts WHERE artifact_id = ?",
                (artifact_id,),
            ).fetchone()
        if row is None:
            raise FileNotFoundError(f"artifact not found: {artifact_id}")
        return (self._root / row["rel_path"]).read_bytes()

    def attach_artifact_ref(self, span_id: str, artifact_id: str) -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT artifact_refs FROM spans WHERE span_id = ?",
                (span_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"span not found: {span_id}")
            refs: list[str] = json.loads(row["artifact_refs"])
            if artifact_id not in refs:
                refs.append(artifact_id)
                conn.execute(
                    "UPDATE spans SET artifact_refs = ? WHERE span_id = ?",
                    (json.dumps(refs), span_id),
                )

    def set_tier(
        self,
        trace_id: str,
        tier: str,
        *,
        archive_path: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE analysis_traces "
                "SET storage_tier = ?, archive_path = ? "
                "WHERE trace_id = ?",
                (tier, archive_path, trace_id),
            )

    def delete_hot_files(
        self,
        trace_id: str,
        *,
        keep_artifact_ids: set[str] | None = None,
    ) -> None:
        trace_dir = self._trace_dir(trace_id)
        if not trace_dir.is_dir():
            return
        keep = keep_artifact_ids or set()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT artifact_id, rel_path FROM artifacts WHERE trace_id = ?",
                (trace_id,),
            ).fetchall()
        for row in rows:
            if row["artifact_id"] in keep:
                continue
            path = self._root / row["rel_path"]
            if path.is_file():
                path.unlink()
