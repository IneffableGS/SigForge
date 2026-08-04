"""Tests for OOS window splitting + research freeze (ADR-0514 / EP1 Phase 11 I3).

HG-2: OOS windows are re-derived from research-freeze data_cutoff + evidence
timestamps only; is_oos is NEVER read (static source guard + dynamic test).
"""

from __future__ import annotations

import datetime as dt
import pathlib

import sigforge.layer7_evolution.alpha.oos_split as oos_split_module
from sigforge.layer7_evolution.alpha.claim_evidence import (
    ClaimInsufficiency,
    ClaimSubmission,
)
from sigforge.layer7_evolution.alpha.oos_split import (
    OosPartition,
    check_freeze_conflict,
    complete_windows,
    partition_oos,
    record_submission,
    split_oos_windows,
)


def ts_series(start: str, days: int, per_day: int = 6) -> list[str]:
    base = dt.date.fromisoformat(start)
    out: list[str] = []
    for d in range(days):
        for h in range(per_day):
            out.append(f"{base + dt.timedelta(days=d)}T{4 * h:02d}:00:00+00:00")
    return out


def submission(**overrides) -> ClaimSubmission:
    kwargs = dict(
        hypothesis_id="H-T",
        claim_type="all",
        data_cutoff="2026-01-01",
        window_end="2026-05-01",
        universe_version="u",
        fingerprint="f",
        panel_db="p.db",
    )
    kwargs.update(overrides)
    return ClaimSubmission(**kwargs)


def test_windows_non_overlapping_contiguous() -> None:
    timestamps = ts_series("2026-01-02", days=120, per_day=6)
    result = partition_oos(timestamps, submission())
    assert isinstance(result, OosPartition)
    windows = result.windows
    assert len(windows) >= 3
    for window in windows:
        assert window.start >= "2026-01-02"
        assert window.end <= "2026-05-01"
    for a, b in zip(windows, windows[1:]):
        assert a.end < b.start
        assert dt.date.fromisoformat(b.start) == dt.date.fromisoformat(
            a.end
        ) + dt.timedelta(days=1)


def test_window_requires_200_samples() -> None:
    timestamps = ts_series("2026-01-02", days=30, per_day=1)
    windows = split_oos_windows(timestamps, "2026-01-01", "2026-03-01")
    assert all(len(w.timestamps) < 200 for w in windows)
    assert complete_windows(windows, min_samples=200) == ()


def test_insufficient_cycles_insufficient() -> None:
    timestamps = ts_series("2026-01-02", days=100, per_day=2)
    result = partition_oos(timestamps, submission(window_end="2026-04-11"))
    assert isinstance(result, ClaimInsufficiency)
    assert result.reason == "insufficient_oos_cycles"


def test_never_reads_is_oos() -> None:
    module_path = pathlib.Path(oos_split_module.__file__)
    source = module_path.read_text(encoding="utf-8")
    assert "is_oos" not in source
    timestamps = ts_series("2026-01-02", days=120, per_day=6)
    first = partition_oos(timestamps, submission())
    second = partition_oos(list(reversed(timestamps)), submission())
    assert isinstance(first, OosPartition)
    assert isinstance(second, OosPartition)
    assert [w.timestamps for w in first.windows] == [
        w.timestamps for w in second.windows
    ]


def test_freeze_conflict_not_claimed(tmp_path) -> None:
    prior = submission(data_cutoff="2026-01-01", window_end="2026-04-01")
    record_submission(prior, tmp_path)

    overlap = submission(data_cutoff="2026-03-01", window_end="2026-05-01")
    conflict = check_freeze_conflict(overlap, tmp_path)
    assert not conflict.ok
    assert conflict.conflicts

    disjoint = submission(data_cutoff="2026-04-02", window_end="2026-05-01")
    clear = check_freeze_conflict(disjoint, tmp_path)
    assert clear.ok
    assert not clear.conflicts


def test_submission_record_idempotent(tmp_path) -> None:
    claim = submission()
    first = record_submission(claim, tmp_path)
    second = record_submission(claim, tmp_path)
    assert first == second
    assert first.is_file()
    assert len(list(tmp_path.glob("*.json"))) == 1
