"""PERSIST-3 Cycle Boundary Provider (ADR-0514 / EP1 Phase 11).

Resolves deterministic, auditable, non-overlapping real OOS cycle boundaries:
- primary: CycleLedger ADVANCED events (global research cycles, B4);
- fallback: the hypothesis's canonical killed terminal-event timestamp
  (TERMINAL_FALLBACK), only when no ADVANCED event exists.

ZERO-WRITE: provenance is read ONLY through read-only SQLite access (URI
mode=ro + PRAGMA query_only + sqlite_master probe). No CREATE TABLE /
executescript / INSERT / UPDATE / DELETE is ever issued against any input
database, including arbitrary existing SQLite files. Cycle intervals use the
half-open convention [start, end): an evidence timestamp on a shared boundary
day belongs to exactly one (the next) cycle. 35-day calendar windows are never
used as cycle identity.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

ADVANCED_SOURCE = "ADVANCED"
TERMINAL_FALLBACK_SOURCE = "TERMINAL_FALLBACK"


@dataclass(frozen=True)
class CycleBoundary:
    """One auditable real-cycle interval (cycle identity from boundary source)."""

    cycle_id: str
    start: str
    end: str
    boundary_source: str
    source_event_id: str
    source_timestamp: str


@dataclass(frozen=True)
class CycleResolution:
    """Provider outcome: ok only when boundaries resolve and >= min_oos_cycles
    counted; boundaries and fingerprint are always retained for audit."""

    ok: bool
    boundaries: tuple[CycleBoundary, ...] = ()
    counted: int = 0
    reason: str = ""
    detail: str = ""
    fingerprint: str = ""


def resolve_cycle_boundaries(
    cycle_db: str | Path | None,
    lifecycle_db: str | Path | None,
    hypothesis_id: str,
    data_cutoff: str,
    window_end: str,
    evidence_timestamps: Sequence[str],
    *,
    sample_counts: Sequence[int] | None = None,
    min_samples: int = 200,
    min_oos_cycles: int = 3,
) -> CycleResolution:
    """Resolve real cycle boundaries for a hypothesis claim (read-only)."""
    counts = (
        list(sample_counts)
        if sample_counts is not None
        else [1] * len(evidence_timestamps)
    )
    if len(counts) != len(evidence_timestamps):
        raise ValueError("sample_counts must align with evidence_timestamps")
    if not evidence_timestamps:
        return CycleResolution(
            ok=False, reason="cycle_mapping_failed", detail="no evidence timestamps"
        )
    start0 = _safe_start0(data_cutoff)
    if start0 is None:
        return CycleResolution(
            ok=False,
            reason="cycle_mapping_failed",
            detail=f"invalid data_cutoff {data_cutoff!r}",
        )

    advanced = read_cycle_events_readonly(cycle_db)
    if advanced is not None:
        boundaries = _build_advanced_boundaries(advanced, start0)
        return _evaluate_intervals(
            boundaries,
            evidence_timestamps,
            counts,
            min_samples=min_samples,
            min_oos_cycles=min_oos_cycles,
            window_end=window_end,
        )
    return _terminal_fallback(
        lifecycle_db,
        hypothesis_id,
        start0,
        evidence_timestamps,
        counts,
        min_samples=min_samples,
        min_oos_cycles=min_oos_cycles,
        window_end=window_end,
    )


def read_cycle_events_readonly(
    cycle_db: str | Path | None,
) -> list[dict] | None:
    """Read-only ADVANCED cycle rows, or None when no cycle ledger exists.

    Never writes: URI mode=ro + PRAGMA query_only; missing file or missing
    cycle_events table is treated as absent provenance (no schema creation).
    """
    if cycle_db is None:
        return None
    path = Path(cycle_db)
    if not path.is_file():
        return None
    try:
        conn = _open_readonly(path)
        try:
            if not _table_exists(conn, "cycle_events"):
                return None
            rows = conn.execute(
                "SELECT id, cycle_id, cycle_start, boundary, advanced_at"
                " FROM cycle_events WHERE status = ? ORDER BY id",
                (ADVANCED_SOURCE,),
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return None
    return [
        {
            "id": row[0],
            "cycle_id": row[1],
            "cycle_start": row[2],
            "boundary": row[3],
            "advanced_at": row[4],
        }
        for row in rows
    ]


def read_lifecycle_events_readonly(
    lifecycle_db: str | Path | None,
    hypothesis_id: str,
) -> list[dict] | None:
    """Read-only lifecycle events for one hypothesis (ZERO-WRITE)."""
    if lifecycle_db is None:
        return None
    path = Path(lifecycle_db)
    if not path.is_file():
        return None
    try:
        conn = _open_readonly(path)
        try:
            if not _table_exists(conn, "lifecycle_events"):
                return None
            rows = conn.execute(
                "SELECT hypothesis_id, from_status, to_status, reason_primary, timestamp"
                " FROM lifecycle_events WHERE hypothesis_id = ? ORDER BY id",
                (hypothesis_id,),
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return None
    return [
        {
            "hypothesis_id": row[0],
            "from_status": row[1],
            "to_status": row[2],
            "reason_primary": row[3],
            "timestamp": row[4],
        }
        for row in rows
    ]


def _open_readonly(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path.resolve().as_uri(), uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def _safe_date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _safe_start0(data_cutoff: str) -> str | None:
    cutoff = _safe_date(data_cutoff)
    if cutoff is None:
        return None
    return (cutoff + dt.timedelta(days=1)).isoformat()


def _build_advanced_boundaries(
    rows: list[dict],
    start0: str,
) -> list[CycleBoundary]:
    """Build boundary objects; malformed dates become empty strings that the
    interval validator rejects conservatively (cycle_mapping_failed)."""
    boundaries: list[CycleBoundary] = []
    for row in rows:
        raw_start = row["cycle_start"]
        start = _safe_date(raw_start) if raw_start else None
        start_iso = start.isoformat() if start else (start0 if not raw_start else "")
        end = _safe_date(row["boundary"])
        source_ts = _safe_date(row["advanced_at"])
        boundaries.append(
            CycleBoundary(
                cycle_id=row["cycle_id"],
                start=start_iso,
                end=end.isoformat() if end else "",
                boundary_source=ADVANCED_SOURCE,
                source_event_id=str(row["id"]) if row["id"] is not None else row["cycle_id"],
                source_timestamp=row["advanced_at"] if source_ts else "",
            )
        )
    return boundaries


def _terminal_fallback(
    lifecycle_db: str | Path | None,
    hypothesis_id: str,
    start0: str,
    evidence_timestamps: Sequence[str],
    counts: list[int],
    *,
    min_samples: int,
    min_oos_cycles: int,
    window_end: str,
) -> CycleResolution:
    events = read_lifecycle_events_readonly(lifecycle_db, hypothesis_id)
    if events is None:
        return CycleResolution(
            ok=False,
            reason="missing_cycle_provenance",
            detail="no cycle_db and no lifecycle terminal provenance",
        )
    terminal = [event for event in events if event["to_status"] == "killed"]
    if not terminal:
        return CycleResolution(
            ok=False,
            reason="missing_cycle_provenance",
            detail=f"no killed terminal event for {hypothesis_id}",
        )
    latest = terminal[-1]
    end_day = _safe_date(latest["timestamp"])
    if end_day is None:
        return CycleResolution(
            ok=False,
            reason="cycle_mapping_failed",
            detail=f"invalid terminal timestamp {latest['timestamp']!r}",
        )
    # Half-open [start, end): the cycle closes at the end of the terminal day,
    # so same-day evidence (measurement + kill) stays inside this cycle.
    end = (end_day + dt.timedelta(days=1)).isoformat()
    boundary = CycleBoundary(
        cycle_id=f"TERM-{hypothesis_id}-1",
        start=start0,
        end=end,
        boundary_source=TERMINAL_FALLBACK_SOURCE,
        source_event_id=f"term-{hypothesis_id}",
        source_timestamp=latest["timestamp"],
    )
    return _evaluate_intervals(
        [boundary],
        evidence_timestamps,
        counts,
        min_samples=min_samples,
        min_oos_cycles=min_oos_cycles,
        window_end=window_end,
    )


def _evaluate_intervals(
    boundaries: list[CycleBoundary],
    evidence_timestamps: Sequence[str],
    counts: list[int],
    *,
    min_samples: int,
    min_oos_cycles: int,
    window_end: str,
) -> CycleResolution:
    """Validate interval well-formedness + time validity and map evidence into
    exactly one cycle under the half-open [start, end) convention."""
    fingerprint = _provenance_fingerprint(boundaries)
    window_end_date = _safe_date(window_end)
    if window_end_date is None:
        return CycleResolution(
            ok=False,
            reason="cycle_mapping_failed",
            detail=f"invalid window_end {window_end!r}",
            boundaries=tuple(boundaries),
            fingerprint=fingerprint,
        )

    previous_end: dt.date | None = None
    for boundary in boundaries:
        start = _safe_date(boundary.start)
        end = _safe_date(boundary.end)
        source_ts = _safe_date(boundary.source_timestamp)
        if start is None or end is None or not (start < end):
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=(
                    f"degenerate boundary {boundary.cycle_id}: "
                    f"start={boundary.start!r} end={boundary.end!r}"
                ),
                boundaries=tuple(boundaries),
                fingerprint=fingerprint,
            )
        if end > window_end_date:
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=(
                    f"boundary {boundary.cycle_id} end {boundary.end} "
                    f"> window_end {window_end}"
                ),
                boundaries=tuple(boundaries),
                fingerprint=fingerprint,
            )
        if source_ts is None or source_ts > window_end_date:
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=(
                    f"source timestamp {boundary.source_timestamp!r} invalid "
                    f"or after window_end {window_end}"
                ),
                boundaries=tuple(boundaries),
                fingerprint=fingerprint,
            )
        if previous_end is not None and not (previous_end <= start):
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=(
                    f"overlapping/unsorted boundaries around {boundary.cycle_id}: "
                    f"prev_end={previous_end.isoformat()} start={boundary.start}"
                ),
                boundaries=tuple(boundaries),
                fingerprint=fingerprint,
            )
        previous_end = end

    sample_by_cycle = [0] * len(boundaries)
    for timestamp, count in zip(evidence_timestamps, counts):
        day = _safe_date(timestamp)
        if day is None:
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=f"invalid evidence timestamp {timestamp!r}",
                boundaries=tuple(boundaries),
                fingerprint=fingerprint,
            )
        matches = [
            index
            for index, boundary in enumerate(boundaries)
            if _safe_date(boundary.start) <= day < _safe_date(boundary.end)
        ]
        if len(matches) != 1:
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=f"evidence {timestamp} maps to {len(matches)} cycles",
                boundaries=tuple(boundaries),
                fingerprint=fingerprint,
            )
        sample_by_cycle[matches[0]] += count

    counted = sum(1 for sample_n in sample_by_cycle if sample_n >= min_samples)
    ok = counted >= min_oos_cycles
    return CycleResolution(
        ok=ok,
        boundaries=tuple(boundaries),
        counted=counted,
        reason="" if ok else "insufficient_oos_cycles",
        detail=f"counted={counted} / min={min_oos_cycles}",
        fingerprint=fingerprint,
    )


def _provenance_fingerprint(boundaries: list[CycleBoundary]) -> str:
    """Deterministic audit fingerprint computed from read-only inputs only."""
    payload = [
        asdict(boundary)
        for boundary in sorted(boundaries, key=lambda boundary: boundary.cycle_id)
    ]
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
