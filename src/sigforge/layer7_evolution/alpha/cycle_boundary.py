"""PERSIST-3 Cycle Boundary Provider (ADR-0514 / EP1 Phase 11).

Resolves deterministic, auditable, non-overlapping real OOS cycle boundaries:
- primary: CycleLedger ADVANCED events (global research cycles, B4);
- fallback: the hypothesis's canonical killed terminal-event timestamp
  (TERMINAL_FALLBACK), only when no ADVANCED event exists.

Pure / read-only / ZERO-WRITE: never writes CycleLedger, LifecycleLedger,
HypothesisRegistry or any canonical state. 35-day calendar windows are never
used as cycle identity; cycle identity comes solely from boundary semantics.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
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
    counted; boundaries are always retained for audit."""

    ok: bool
    boundaries: tuple[CycleBoundary, ...] = ()
    counted: int = 0
    reason: str = ""
    detail: str = ""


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
    start0 = (_date(data_cutoff) + dt.timedelta(days=1)).isoformat()

    advanced = _advanced_boundaries(cycle_db, start0)
    if advanced is not None:
        return _evaluate_intervals(
            advanced,
            evidence_timestamps,
            counts,
            min_samples=min_samples,
            min_oos_cycles=min_oos_cycles,
        )
    return _terminal_fallback(
        lifecycle_db,
        hypothesis_id,
        start0,
        evidence_timestamps,
        counts,
        min_samples=min_samples,
        min_oos_cycles=min_oos_cycles,
    )


def _date(value: str) -> dt.date:
    return dt.date.fromisoformat(str(value)[:10])


def _advanced_boundaries(
    cycle_db: str | Path | None,
    start0: str,
) -> list[CycleBoundary] | None:
    """ADVANCED intervals, or None when no ADVANCED data exists (fallback)."""
    if cycle_db is None:
        return None
    from sigforge.layer7_evolution.alpha.cycle_ledger import (
        CYCLE_STATUS_ADVANCED,
        CycleLedger,
    )

    ledger = CycleLedger(str(cycle_db))
    try:
        events = ledger.events()
    finally:
        ledger.close()
    advanced = [event for event in events if event.status == CYCLE_STATUS_ADVANCED]
    if not advanced:
        return None
    boundaries: list[CycleBoundary] = []
    for event in advanced:
        start = _date(event.cycle_start).isoformat() if event.cycle_start else start0
        end = _date(event.boundary).isoformat() if event.boundary else ""
        boundaries.append(
            CycleBoundary(
                cycle_id=event.cycle_id,
                start=start,
                end=end,
                boundary_source=ADVANCED_SOURCE,
                source_event_id=str(event.id) if event.id is not None else event.cycle_id,
                source_timestamp=event.advanced_at,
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
) -> CycleResolution:
    if lifecycle_db is None:
        return CycleResolution(
            ok=False,
            reason="missing_cycle_provenance",
            detail="no cycle_db and no lifecycle terminal provenance",
        )
    path = Path(lifecycle_db)
    if not path.is_file():
        return CycleResolution(
            ok=False,
            reason="missing_cycle_provenance",
            detail="lifecycle db unavailable",
        )
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

    ledger = LifecycleLedger(str(path))
    try:
        events = ledger.events(hypothesis_id)
    finally:
        ledger.close()
    terminal = [event for event in events if event.to_status == "killed"]
    if not terminal:
        return CycleResolution(
            ok=False,
            reason="missing_cycle_provenance",
            detail=f"no killed terminal event for {hypothesis_id}",
        )
    latest = terminal[-1]
    boundary = CycleBoundary(
        cycle_id=f"TERM-{hypothesis_id}-1",
        start=start0,
        end=_date(latest.timestamp).isoformat(),
        boundary_source=TERMINAL_FALLBACK_SOURCE,
        source_event_id=f"term-{hypothesis_id}",
        source_timestamp=latest.timestamp,
    )
    return _evaluate_intervals(
        [boundary],
        evidence_timestamps,
        counts,
        min_samples=min_samples,
        min_oos_cycles=min_oos_cycles,
    )


def _evaluate_intervals(
    boundaries: list[CycleBoundary],
    evidence_timestamps: Sequence[str],
    counts: list[int],
    *,
    min_samples: int,
    min_oos_cycles: int,
) -> CycleResolution:
    """Validate interval well-formedness and map evidence to unique cycles."""
    previous_end: str | None = None
    for boundary in boundaries:
        if not boundary.start or not boundary.end or not (boundary.start < boundary.end):
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=(
                    f"degenerate boundary {boundary.cycle_id}: "
                    f"start={boundary.start} end={boundary.end}"
                ),
                boundaries=tuple(boundaries),
            )
        if previous_end is not None and not (previous_end <= boundary.start):
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=(
                    f"overlapping/unsorted boundaries around {boundary.cycle_id}: "
                    f"prev_end={previous_end} start={boundary.start}"
                ),
                boundaries=tuple(boundaries),
            )
        previous_end = boundary.end

    sample_by_cycle = [0] * len(boundaries)
    for timestamp, count in zip(evidence_timestamps, counts):
        day = str(timestamp)[:10]
        matches = [
            index
            for index, boundary in enumerate(boundaries)
            if boundary.start <= day <= boundary.end
        ]
        if len(matches) != 1:
            return CycleResolution(
                ok=False,
                reason="cycle_mapping_failed",
                detail=f"evidence {day} maps to {len(matches)} cycles",
                boundaries=tuple(boundaries),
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
    )
