"""OOS window splitting + research freeze (ADR-0514 / EP1 Phase 11 I3).

OOS windows are RE-DERIVED from the claim's research-freeze data_cutoff and
the evidence timestamps only (HG-2). The legacy OOS label field is never
read by this module. Windows are contiguous, non-overlapping calendar-day chunks of
(data_cutoff, window_end]; each window must independently reach
min_samples (>= 200) to count as complete; a claim requires >= min_oos_cycles
complete windows (PERSIST-3). Claim submissions are claim-plane artifacts
(data/claim_submissions/), never Ledger writes.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer7_evolution.alpha.claim_evidence import (
    ClaimInsufficiency,
    ClaimSubmission,
)
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
from sigforge.layer7_evolution.alpha.cycle_boundary import CycleBoundary

OOS_WINDOW_DAYS = 35  # per-window calendar length (deterministic Issue Breakdown decision)


@dataclass(frozen=True)
class OosWindow:
    start: str
    end: str
    timestamps: tuple[str, ...] = ()


@dataclass(frozen=True)
class OosPartition:
    windows: tuple[OosWindow, ...]
    complete: tuple[OosWindow, ...]


@dataclass(frozen=True)
class FreezeCheck:
    ok: bool
    conflicts: tuple[str, ...] = ()


@dataclass(frozen=True)
class BoundaryCycle:
    """One real cycle (boundary identity) with its runs and independent sample_n."""

    cycle_id: str
    start: str
    end: str
    run_indices: tuple[int, ...]
    sample_n: int


@dataclass(frozen=True)
class BoundaryPartition:
    """Counted cycles only (each sample_n >= min_samples)."""

    cycles: tuple[BoundaryCycle, ...] = ()


def _date(value: str) -> dt.date:
    return dt.date.fromisoformat(str(value)[:10])


def split_oos_windows(
    evidence_timestamps: list[str],
    data_cutoff: str,
    window_end: str,
    *,
    window_days: int = OOS_WINDOW_DAYS,
) -> list[OosWindow]:
    """Partition evidence timestamps into contiguous non-overlapping calendar windows."""
    cutoff = _date(data_cutoff)
    end = _date(window_end)
    by_date: dict[dt.date, list[str]] = {}
    for ts in evidence_timestamps:
        by_date.setdefault(_date(ts), []).append(ts)

    windows: list[OosWindow] = []
    cursor = cutoff + dt.timedelta(days=1)
    while cursor <= end:
        win_end = min(cursor + dt.timedelta(days=window_days - 1), end)
        ts_in_window: list[str] = []
        day = cursor
        while day <= win_end:
            ts_in_window.extend(sorted(by_date.get(day, [])))
            day += dt.timedelta(days=1)
        windows.append(
            OosWindow(
                start=cursor.isoformat(),
                end=win_end.isoformat(),
                timestamps=tuple(ts_in_window),
            )
        )
        cursor = win_end + dt.timedelta(days=1)
    return windows


def complete_windows(
    windows: list[OosWindow],
    *,
    min_samples: int = 200,
) -> tuple[OosWindow, ...]:
    return tuple(w for w in windows if len(w.timestamps) >= min_samples)


def partition_oos(
    evidence_timestamps: list[str],
    submission: ClaimSubmission,
    *,
    policy: ClaimPolicy | None = None,
    sample_counts: Sequence[int] | None = None,
) -> OosPartition | ClaimInsufficiency:
    """Partition and require >= min_oos_cycles complete windows.

    Window completeness counts the IC points inside the window: when
    sample_counts is provided (one per evidence timestamp), the window sample
    size is the sum of its runs' IC-series lengths; otherwise it is the number
    of evidence timestamps in the window.
    """
    policy = policy or ClaimPolicy()
    windows = split_oos_windows(
        evidence_timestamps, submission.data_cutoff, submission.window_end
    )
    complete: list[OosWindow] = []
    for window in windows:
        count = len(window.timestamps)
        if sample_counts is not None:
            indices = [
                i
                for i, ts in enumerate(evidence_timestamps)
                if window.start <= str(ts)[:10] <= window.end
            ]
            count = sum(sample_counts[i] for i in indices)
        if count >= policy.sample_n_min:
            complete.append(window)
    if len(complete) < policy.min_oos_cycles:
        return ClaimInsufficiency(
            "insufficient_oos_cycles",
            detail=f"complete windows={len(complete)} < {policy.min_oos_cycles}",
        )
    return OosPartition(windows=tuple(windows), complete=complete)


def check_freeze_conflict(
    submission: ClaimSubmission,
    submissions_dir: str | Path,
) -> FreezeCheck:
    """Detect OOS-interval overlap with prior submissions for the same hypothesis."""
    directory = Path(submissions_dir)
    conflicts: list[str] = []
    if directory.is_dir():
        prefix = f"{submission.hypothesis_id}-"
        for path in sorted(directory.glob(f"{prefix}*.json")):
            try:
                with path.open(encoding="utf-8") as handle:
                    prior = json.load(handle)
            except (OSError, ValueError):
                continue
            prior_cutoff = _date(str(prior.get("data_cutoff", "")))
            prior_end = _date(str(prior.get("window_end", "")))
            current_cutoff = _date(submission.data_cutoff)
            current_end = _date(submission.window_end)
            if current_cutoff < prior_end and prior_cutoff < current_end:
                conflicts.append(path.name)
    return FreezeCheck(ok=not conflicts, conflicts=tuple(conflicts))


def record_submission(
    submission: ClaimSubmission,
    submissions_dir: str | Path,
    *,
    submitted_at: str | None = None,
) -> Path:
    """Write the claim submission record (claim-plane artifact). Idempotent."""
    directory = Path(submissions_dir)
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{submission.hypothesis_id}-{submission.data_cutoff}-{submission.window_end}.json"
    path = directory / name
    if path.exists():
        return path
    record = {
        "hypothesis_id": submission.hypothesis_id,
        "claim_type": submission.claim_type,
        "data_cutoff": submission.data_cutoff,
        "window_end": submission.window_end,
        "universe_version": submission.universe_version,
        "fingerprint": submission.fingerprint,
        "panel_db": submission.panel_db,
        "submitted_at": submitted_at or datetime.now(timezone.utc).isoformat(),
    }
    with path.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, sort_keys=True)
    return path


def partition_by_boundaries(
    evidence_timestamps: list[str],
    boundaries: tuple[CycleBoundary, ...],
    *,
    sample_counts: Sequence[int] | None = None,
    min_samples: int = 200,
) -> BoundaryPartition | ClaimInsufficiency:
    """Group evidence runs into explicit cycle boundaries (PERSIST-3).

    Ordered, non-overlapping, start < end, one run per cycle (unique
    ownership); per-cycle sample_n is computed independently (no cross-cycle
    pooling). Only cycles with sample_n >= min_samples are returned.
    """
    counts = (
        list(sample_counts)
        if sample_counts is not None
        else [1] * len(evidence_timestamps)
    )
    if len(counts) != len(evidence_timestamps):
        raise ValueError("sample_counts must align with evidence_timestamps")
    runs_by_cycle: list[list[int]] = [[] for _ in boundaries]
    for index, (timestamp, count) in enumerate(zip(evidence_timestamps, counts)):
        day = str(timestamp)[:10]
        matches = [
            cycle_index
            for cycle_index, boundary in enumerate(boundaries)
            if boundary.start <= day <= boundary.end
        ]
        if len(matches) != 1:
            return ClaimInsufficiency(
                "cycle_mapping_failed",
                detail=f"evidence {day} maps to {len(matches)} cycles",
            )
        runs_by_cycle[matches[0]].append(index)
    cycles: list[BoundaryCycle] = []
    for boundary, indices in zip(boundaries, runs_by_cycle):
        if not indices:
            continue
        sample_n = sum(counts[i] for i in indices)
        if sample_n < min_samples:
            continue
        cycles.append(
            BoundaryCycle(
                cycle_id=boundary.cycle_id,
                start=boundary.start,
                end=boundary.end,
                run_indices=tuple(indices),
                sample_n=sample_n,
            )
        )
    return BoundaryPartition(cycles=tuple(cycles))
