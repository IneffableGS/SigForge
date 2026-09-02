"""T3-A — Storage lifecycle registry + capacity observability (ADR-0515/T3).

Non-Frozen SQLite store governance:
  - classify stores (UNBOUNDED_APPEND / BOUNDED_CACHE / EXECUTION_TRUTH /
    HISTORICAL_EVIDENCE / REPLAY_SOURCE);
  - snapshot capacity (db / wal / shm bytes + row counts) for observability;
  - archive-and-trim per-store policy with fail-safe semantics: an exception
    rolls back the store transaction and never deletes data that was not
    durably archived first.

NOT governed this wave (recorded reasons): execution-truth store
``sigforge.db`` (repository fills/orders/positions — archive requires
reconciliation-converged semantics = Frozen/Human Gate), ``submission_ledger.db``
(layer5), ``sigforge_events.db`` (event replay reads live store; trim would
break long-range replay), forecast/regime-label stores (schema/consumer
semantics not yet mapped / historical evidence immutable).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class StoreSpec:
    name: str
    db_file: str
    kind: str
    table: str
    ts_column: str
    retention_days: int | None = None  # None = no age-based trim
    trim: bool = False
    vacuum_after_trim: bool = False
    governed: bool = False
    reason: str = ""


STORAGE_REGISTRY: tuple[StoreSpec, ...] = (
    StoreSpec(
        name="decision_ledger",
        db_file="sigforge_decision_ledger.db",
        kind="UNBOUNDED_APPEND",
        table="decision_ledger",
        ts_column="created_at",
        retention_days=365,
        trim=True,
        vacuum_after_trim=True,
        governed=True,
        reason="decision provenance projection; archived copy preserves evidence",
    ),
    StoreSpec(
        name="evaluation",
        db_file="sigforge_evaluation.db",
        kind="UNBOUNDED_APPEND",
        table="evaluation_entries",
        ts_column="created_at",
        retention_days=365,
        trim=True,
        vacuum_after_trim=True,
        governed=True,
        reason="evaluation ledger; C3 metrics read recent windows",
    ),
    StoreSpec(
        name="market_cache",
        db_file="sigforge_market_cache.db",
        kind="BOUNDED_CACHE",
        table="market_data_cache",
        ts_column="expires_at",
        retention_days=None,
        trim=True,
        governed=True,
        reason="TTL cache: only expired rows are removed (cache semantics)",
    ),
    StoreSpec(
        name="execution_truth",
        db_file="sigforge.db",
        kind="EXECUTION_TRUTH",
        table="",
        ts_column="",
        governed=False,
        reason="execution truth (fills/orders/positions); archive requires reconciliation-converged semantics (Frozen/Human Gate)",
    ),
    StoreSpec(
        name="submission_ledger",
        db_file="submission_ledger.db",
        kind="EXECUTION_TRUTH",
        table="intent_submissions",
        ts_column="created_at",
        governed=False,
        reason="layer5 submission ledger (Frozen); UNKNOWN rows must survive until reconciliation",
    ),
    StoreSpec(
        name="event_store",
        db_file="sigforge_events.db",
        kind="REPLAY_SOURCE",
        table="event_store",
        ts_column="timestamp",
        governed=False,
        reason="event replay reads the live store; trim would break long-range replay (needs replay-archive support)",
    ),
    StoreSpec(
        name="forecasts",
        db_file="sigforge_forecasts.db",
        kind="UNBOUNDED_APPEND",
        table="",
        ts_column="",
        governed=False,
        reason="ForecastStore schema/consumers not yet mapped (EVIDENCE MISSING)",
    ),
    StoreSpec(
        name="regime_labels",
        db_file="regime_labels.db",
        kind="HISTORICAL_EVIDENCE",
        table="regime_label",
        ts_column="ts",
        governed=False,
        reason="historical research evidence is immutable (AR-01 OQ2); archive-only later",
    ),
)


def _resolve(data_dir: Path) -> Path:
    return Path(data_dir).resolve()


def store_path(store: StoreSpec, data_dir: Path) -> Path:
    return _resolve(data_dir) / store.db_file


def _row_count(db_path: Path, table: str) -> int | None:
    if not table:
        return None
    try:
        with sqlite3.connect(db_path) as conn:
            row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        return int(row[0]) if row else 0
    except sqlite3.Error:
        return None


def snapshot_store(store: StoreSpec, data_dir: Path) -> dict[str, Any]:
    path = store_path(store, data_dir)
    size = wal = shm = 0
    if path.is_file():
        size = path.stat().st_size
    if Path(str(path) + "-wal").is_file():
        wal = Path(str(path) + "-wal").stat().st_size
    if Path(str(path) + "-shm").is_file():
        shm = Path(str(path) + "-shm").stat().st_size
    return {
        "name": store.name,
        "db_file": store.db_file,
        "kind": store.kind,
        "governed": store.governed,
        "reason": store.reason,
        "exists": path.is_file(),
        "size_bytes": size,
        "wal_bytes": wal,
        "shm_bytes": shm,
        "row_count": _row_count(path, store.table) if path.is_file() else None,
    }


def storage_snapshot(data_dir: Path) -> list[dict[str, Any]]:
    """Capacity observability: db/wal/shm bytes + row counts for registered stores."""
    return [snapshot_store(s, data_dir) for s in STORAGE_REGISTRY]


def _copy_rows_generic(
    src: sqlite3.Connection,
    dst: sqlite3.Connection,
    table: str,
    ts_column: str,
    cutoff: str,
) -> int:
    """Copy rows with ts < cutoff into an identically-schema'd archive table."""
    cur = src.execute(f"SELECT * FROM {table} WHERE {ts_column} < ?", (cutoff,))
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    if not rows:
        return 0
    placeholders = ", ".join("?" for _ in cols)
    quoted = ['"' + c + '"' for c in cols]
    colsql = ", ".join(quoted)
    dst.execute(
        f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(quoted)})"
    )
    dst.executemany(
        f"INSERT INTO {table} ({colsql}) VALUES ({placeholders})", rows
    )
    return len(rows)


def archive_and_trim(
    store: StoreSpec,
    data_dir: Path,
    archive_root: Path,
    *,
    cutoff: datetime,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Archive rows older than cutoff to archive_root, then trim them live.

    Fail-safe: archive write and live delete happen in one transaction; any
    error rolls back and raises — expired data is never removed without a
    durable archived copy first.
    """
    if not store.governed or not store.trim:
        return {"store": store.name, "skipped": True, "reason": "not governed/trim"}
    now = now or datetime.now(timezone.utc)
    path = store_path(store, data_dir)
    if not path.is_file():
        return {"store": store.name, "skipped": True, "reason": "db missing"}
    archive_dir = Path(archive_root) / store.name
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_path = archive_dir / f"{store.name}-{cutoff.date().isoformat()}.db"
    cutoff_str = cutoff.isoformat()

    with sqlite3.connect(path) as src, sqlite3.connect(archive_path) as dst:
        src.execute("BEGIN")
        dst.execute("BEGIN")
        try:
            archived = _copy_rows_generic(
                src, dst, store.table, store.ts_column, cutoff_str
            )
            cur = src.execute(
                f"DELETE FROM {store.table} WHERE {store.ts_column} < ?", (cutoff_str,)
            )
            deleted = cur.rowcount
            dst.commit()
            src.commit()
        except Exception:
            dst.rollback()
            src.rollback()
            raise

    if store.vacuum_after_trim:
        try:
            with sqlite3.connect(path) as conn:
                conn.execute("VACUUM")
        except sqlite3.Error:
            # Space reclamation is best-effort; failure never deletes data.
            pass
    return {
        "store": store.name,
        "archived": archived,
        "deleted": deleted,
        "archive_path": str(archive_path),
    }


def trim_market_cache_expired(data_dir: Path, now: datetime | None = None) -> dict[str, Any]:
    """Remove only expired market-cache rows (cache semantics; no archive)."""
    store = next(s for s in STORAGE_REGISTRY if s.name == "market_cache")
    path = store_path(store, data_dir)
    if not path.is_file():
        return {"store": store.name, "skipped": True}
    now = now or datetime.now(timezone.utc)
    cutoff_epoch = now.timestamp()
    with sqlite3.connect(path) as conn:
        conn.execute("BEGIN")
        try:
            cur = conn.execute(
                "DELETE FROM market_data_cache WHERE expires_at < ?", (cutoff_epoch,)
            )
            deleted = cur.rowcount
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {"store": store.name, "deleted_expired": deleted}


def run_storage_maintenance(
    data_dir: Path,
    archive_root: Path,
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Run governed trim policies; report skipped/non-governed stores."""
    now = now or datetime.now(timezone.utc)
    report: list[dict[str, Any]] = []
    for store in STORAGE_REGISTRY:
        if not store.governed:
            report.append(
                {"store": store.name, "skipped": True, "reason": store.reason}
            )
            continue
        try:
            if store.name == "market_cache":
                report.append(trim_market_cache_expired(data_dir, now=now))
            else:
                cutoff = now - timedelta(days=store.retention_days or 365)
                report.append(
                    archive_and_trim(
                        store, data_dir, archive_root, cutoff=cutoff, now=now
                    )
                )
        except Exception as exc:  # noqa: BLE001 - per-store isolation
            report.append(
                {"store": store.name, "error": f"{type(exc).__name__}: {exc}"}
            )
    return report
