"""PERSIST-3 Cycle Boundary Provider tests (ADR-0514 / EP1 Phase 11).

RED-first suite: cycle identity MUST come from CycleLedger ADVANCED boundaries
or hypothesis terminal-event fallback — never from 35-day calendar windows.
Provider is pure / read-only / deterministic (no Ledger / Registry writes).
"""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.cycle_boundary import (
    CycleBoundary,
    CycleResolution,
    resolve_cycle_boundaries,
)
from sigforge.layer7_evolution.alpha.cycle_ledger import (
    CYCLE_STATUS_ADVANCED,
    CycleEvent,
    CycleLedger,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

DATA_CUTOFF = "2026-01-01"
WINDOW_END = "2026-04-01"


def make_cycle_db(
    tmp_path,
    events: list[tuple[str, str | None, str]],
    *,
    name: str = "alpha_cycle.db",
) -> str:
    """Create a CycleLedger with ADVANCED events (cycle_id, cycle_start, boundary)."""
    ledger = CycleLedger(tmp_path / name)
    for index, (cycle_id, cycle_start, boundary) in enumerate(events, start=1):
        ledger.append(
            CycleEvent(
                cycle_id=cycle_id,
                status=CYCLE_STATUS_ADVANCED,
                cycle_start=cycle_start,
                boundary=boundary,
                advanced_at=f"2026-01-01T00:{index:02d}:00+00:00",
            )
        )
    ledger.close()
    return str(tmp_path / name)


def make_lifecycle(
    tmp_path,
    *,
    hypothesis_id: str = "H-T",
    terminal_reason: str | None = "IC_BELOW_RANGE",
    terminal_timestamp: str | None = None,
    name: str = "life.db",
) -> str:
    ledger = LifecycleLedger(tmp_path / name)
    registry = HypothesisRegistry([], ledger=ledger)
    registry.register(
        AlphaHypothesis(
            hypothesis_id=hypothesis_id,
            name="t",
            source="ret_4h",
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="x",
        )
    )
    if terminal_reason is not None:
        if terminal_timestamp is None:
            registry.update_status(
                hypothesis_id,
                "killed",
                reason_primary=terminal_reason,
                evidence="gate verdict=killed",
            )
        else:
            from sigforge.layer7_evolution.alpha.lifecycle import (
                HypothesisTransitionEvent,
                TransitionReason,
            )

            ledger.append(
                HypothesisTransitionEvent(
                    hypothesis_id=hypothesis_id,
                    from_status="backlog",
                    to_status="killed",
                    reason=TransitionReason(
                        primary=terminal_reason, evidence="gate verdict=killed"
                    ),
                    timestamp=terminal_timestamp,
                )
            )
    ledger.close()
    return str(tmp_path / name)


def three_advanced_events() -> list[tuple[str, str | None, str]]:
    return [
        ("B3C-1", None, "2026-02-01"),
        ("B3C-2", "2026-02-01", "2026-03-01"),
        ("B3C-3", "2026-03-01", "2026-04-01"),
    ]


def three_evidence() -> list[str]:
    return [
        "2026-01-15T12:00:00+00:00",
        "2026-02-15T12:00:00+00:00",
        "2026-03-15T12:00:00+00:00",
    ]


def test_advanced_boundaries_parsed(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    resolution = resolve_cycle_boundaries(
        cycle_db,
        None,
        "H-T",
        DATA_CUTOFF,
        WINDOW_END,
        three_evidence(),
        sample_counts=[210, 210, 210],
    )
    assert isinstance(resolution, CycleResolution)
    assert resolution.ok is True
    assert resolution.counted == 3
    assert [b.cycle_id for b in resolution.boundaries] == ["B3C-1", "B3C-2", "B3C-3"]
    assert all(b.boundary_source == "ADVANCED" for b in resolution.boundaries)


def test_advanced_boundaries_ordered(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    starts = [b.start for b in resolution.boundaries]
    assert starts == sorted(starts)


def test_advanced_boundaries_non_overlapping(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    for prev, nxt in zip(resolution.boundaries, resolution.boundaries[1:]):
        assert prev.end < nxt.start or prev.end == nxt.start
        # Design (approved): intervals are contiguous (end_i == start_{i+1});
        # a next start may touch the previous end but never fall strictly
        # inside the previous interval.
        assert not (prev.start < nxt.start < prev.end)


def test_start_lt_end(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    for boundary in resolution.boundaries:
        assert boundary.start < boundary.end


def test_first_cycle_start_none_uses_data_cutoff_plus_1d(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert resolution.boundaries[0].start == "2026-01-02"


def test_evidence_unique_cycle_mapping(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert resolution.ok is True
    assert resolution.counted == 3


def test_evidence_outside_boundaries_mapping_failed(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    evidence = ["2026-05-01T12:00:00+00:00"]
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        evidence, sample_counts=[210],
    )
    assert resolution.ok is False
    assert resolution.reason == "cycle_mapping_failed"


def test_single_cycle_over_35_days_not_split(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, [("B3C-1", None, "2026-03-15")])
    evidence = ["2026-01-15T12:00:00+00:00", "2026-03-10T12:00:00+00:00"]
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, "2026-03-15",
        evidence, sample_counts=[210, 210],
    )
    assert len(resolution.boundaries) == 1
    assert resolution.counted == 1
    assert resolution.ok is False
    assert resolution.reason == "insufficient_oos_cycles"


def test_two_cycles_under_35_days_not_merged(tmp_path) -> None:
    cycle_db = make_cycle_db(
        tmp_path,
        [("B3C-1", None, "2026-01-20"), ("B3C-2", "2026-01-20", "2026-02-10")],
    )
    evidence = ["2026-01-10T12:00:00+00:00", "2026-01-25T12:00:00+00:00"]
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, "2026-02-10",
        evidence, sample_counts=[210, 210],
    )
    assert [b.cycle_id for b in resolution.boundaries] == ["B3C-1", "B3C-2"]
    assert resolution.counted == 2
    assert resolution.ok is False
    assert resolution.reason == "insufficient_oos_cycles"


def test_duplicate_run_does_not_add_cycle(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, [("B3C-1", None, "2026-02-01")])
    evidence = ["2026-01-10T12:00:00+00:00", "2026-01-10T12:00:00+00:00"]
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, "2026-02-01",
        evidence, sample_counts=[210, 210],
    )
    assert len(resolution.boundaries) == 1
    assert resolution.counted == 1


def test_no_cross_cycle_pooling(tmp_path) -> None:
    """Per-cycle sample_n must be independent: a 150-sample cycle is never
    padded by another cycle's samples to reach 200."""
    cycle_db = make_cycle_db(
        tmp_path,
        [("B3C-1", None, "2026-01-20"), ("B3C-2", "2026-01-20", "2026-02-10")],
    )
    evidence = ["2026-01-10T12:00:00+00:00", "2026-01-25T12:00:00+00:00"]
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, "2026-02-10",
        evidence, sample_counts=[210, 150],
    )
    assert resolution.counted == 1


def test_terminal_fallback_when_no_advanced(tmp_path) -> None:
    lifecycle_db = make_lifecycle(
        tmp_path,
        terminal_reason="IC_BELOW_RANGE",
        terminal_timestamp="2026-08-04T15:00:00+00:00",
    )
    evidence = ["2026-08-01T12:00:00+00:00"]
    resolution = resolve_cycle_boundaries(
        None,
        lifecycle_db,
        "H-T",
        "2026-07-01",
        "2026-08-05",
        evidence,
        sample_counts=[210],
    )
    assert resolution.boundaries
    assert resolution.boundaries[0].boundary_source == "TERMINAL_FALLBACK"
    assert resolution.counted <= 1


def test_single_terminal_fallback_insufficient(tmp_path) -> None:
    lifecycle_db = make_lifecycle(
        tmp_path,
        terminal_reason="IC_BELOW_RANGE",
        terminal_timestamp="2026-08-04T15:00:00+00:00",
    )
    evidence = ["2026-08-01T12:00:00+00:00"]
    resolution = resolve_cycle_boundaries(
        None,
        lifecycle_db,
        "H-T",
        "2026-07-01",
        "2026-08-05",
        evidence,
        sample_counts=[210],
    )
    assert resolution.ok is False
    assert resolution.reason == "insufficient_oos_cycles"


def test_no_provenance_missing(tmp_path) -> None:
    resolution = resolve_cycle_boundaries(
        None, None, "H-T", DATA_CUTOFF, WINDOW_END, three_evidence(),
        sample_counts=[210, 210, 210],
    )
    assert resolution.ok is False
    assert resolution.reason == "missing_cycle_provenance"


def test_overlapping_advanced_boundaries_mapping_failed(tmp_path) -> None:
    cycle_db = make_cycle_db(
        tmp_path,
        [("B3C-1", None, "2026-02-20"), ("B3C-2", "2026-02-01", "2026-03-01")],
    )
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert resolution.ok is False
    assert resolution.reason == "cycle_mapping_failed"


def test_degenerate_boundary_start_not_lt_end_mapping_failed(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, [("B3C-1", None, "2026-01-01")])
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        ["2026-01-10T12:00:00+00:00"], sample_counts=[210],
    )
    assert resolution.ok is False
    assert resolution.reason == "cycle_mapping_failed"


def test_boundary_source_event_provenance_auditable(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    for boundary in resolution.boundaries:
        assert boundary.cycle_id
        assert boundary.start
        assert boundary.end
        assert boundary.boundary_source
        assert boundary.source_event_id
        assert boundary.source_timestamp


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _phase10_artifacts_present() -> bool:
    return Path("data/phase10_r1/sigforge_evaluation.db").is_file()


def test_readonly_cycle_db_no_write_on_arbitrary_sqlite(tmp_path) -> None:
    if not _phase10_artifacts_present():
        pytest.skip("real Phase 10 artifacts absent (CI)")
    target = tmp_path / "arb.db"
    shutil.copy2("data/phase10_r1/sigforge_evaluation.db", target)
    before = _sha256(target)
    resolution = resolve_cycle_boundaries(
        str(target), None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert _sha256(target) == before
    assert resolution.ok is False
    assert resolution.reason == "missing_cycle_provenance"


def test_readonly_lifecycle_db_no_write_on_arbitrary_sqlite(tmp_path) -> None:
    if not _phase10_artifacts_present():
        pytest.skip("real Phase 10 artifacts absent (CI)")
    target = tmp_path / "arb_life.db"
    shutil.copy2("data/phase10_r1/sigforge_evaluation.db", target)
    before = _sha256(target)
    resolution = resolve_cycle_boundaries(
        None, str(target), "H-T", "2026-07-01", "2026-08-05",
        ["2026-08-01T12:00:00+00:00"], sample_counts=[210],
    )
    assert _sha256(target) == before
    assert resolution.reason == "missing_cycle_provenance"


def test_missing_schema_untouched(tmp_path) -> None:
    db = tmp_path / "dummy.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE foo (x TEXT)")
    conn.commit()
    conn.close()
    before = _sha256(db)
    resolution = resolve_cycle_boundaries(
        str(db), None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert _sha256(db) == before
    assert resolution.reason == "missing_cycle_provenance"


def test_future_boundary_rejected(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, [("B3C-1", None, "2026-12-31")])
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert resolution.ok is False
    assert resolution.reason == "cycle_mapping_failed"


def test_boundary_gt_window_end_rejected(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, [("B3C-1", None, "2026-05-01")])
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert resolution.reason == "cycle_mapping_failed"


def test_shared_boundary_timestamp_unique_owner(tmp_path) -> None:
    """[start, end): evidence on the shared boundary day (end_i == start_{i+1})
    must belong to exactly one (the next) cycle."""
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    evidence = [
        "2026-01-15T12:00:00+00:00",
        "2026-02-01T12:00:00+00:00",
        "2026-03-15T12:00:00+00:00",
    ]
    resolution = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        evidence, sample_counts=[210, 210, 210],
    )
    assert resolution.ok is True
    assert resolution.counted == 3


def test_malformed_date_mapping_failed(tmp_path) -> None:
    from sigforge.layer7_evolution.alpha.cycle_ledger import (
        CYCLE_STATUS_ADVANCED,
        CycleEvent,
        CycleLedger,
    )

    db = tmp_path / "bad.db"
    ledger = CycleLedger(db)
    ledger.append(
        CycleEvent(
            cycle_id="B3C-1",
            status=CYCLE_STATUS_ADVANCED,
            cycle_start=None,
            boundary="not-a-date",
            advanced_at="2026-01-01T00:01:00+00:00",
        )
    )
    ledger.close()
    resolution = resolve_cycle_boundaries(
        str(db), None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert resolution.ok is False
    assert resolution.reason == "cycle_mapping_failed"


def test_provenance_fingerprint_deterministic(tmp_path) -> None:
    cycle_db = make_cycle_db(tmp_path, three_advanced_events())
    first = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    second = resolve_cycle_boundaries(
        cycle_db, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert first.fingerprint
    assert first.fingerprint == second.fingerprint
    other = make_cycle_db(tmp_path, [("B3C-1", None, "2026-02-01")], name="alpha_cycle2.db")
    third = resolve_cycle_boundaries(
        other, None, "H-T", DATA_CUTOFF, WINDOW_END,
        three_evidence(), sample_counts=[210, 210, 210],
    )
    assert third.fingerprint != first.fingerprint
