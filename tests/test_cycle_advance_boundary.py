"""Item 3: per-window cycle advance writes ADVANCED provenance with an
explicit boundary, consumable by resolve_cycle_boundaries (PERSIST-3)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sigforge.layer7_evolution.alpha.cycle import advance_cycle
from sigforge.layer7_evolution.alpha.cycle_boundary import resolve_cycle_boundaries
from sigforge.layer7_evolution.alpha.cycle_ledger import (
    CYCLE_STATUS_ADVANCED,
    CycleLedger,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger


def _advance(registry, cycle_db: CycleLedger, cycle_id: str, boundary: str):
    return advance_cycle(
        registry,
        cycle_ledger=cycle_db,
        cycle_id=cycle_id,
        boundary_override=boundary,
    )


def test_advance_with_boundary_override_and_resolution(tmp_path: Path, monkeypatch) -> None:
    from sigforge.layer7_evolution.alpha import cycle_ledger

    class WindowClock(datetime):
        dates = iter(("2026-09-15", "2026-10-20", "2026-11-25"))

        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(next(cls.dates) + "T01:00:00+00:00").astimezone(tz)

    # Pin only the synthetic append times, leaving the provenance checks intact.
    monkeypatch.setattr(cycle_ledger, "datetime", WindowClock)
    lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    cycle_db = CycleLedger(tmp_path / "alpha_cycle.db")

    b1 = _advance(registry, cycle_db, "B3C-1", "2026-09-15T00:00:00+00:00")
    b2 = _advance(registry, cycle_db, "B3C-2", "2026-10-20T00:00:00+00:00")
    b3 = _advance(registry, cycle_db, "B3C-3", "2026-11-25T00:00:00+00:00")

    assert (b1.status, b2.status, b3.status) == (
        CYCLE_STATUS_ADVANCED, CYCLE_STATUS_ADVANCED, CYCLE_STATUS_ADVANCED,
    )
    assert [b1.boundary, b2.boundary, b3.boundary] == [
        "2026-09-15T00:00:00+00:00",
        "2026-10-20T00:00:00+00:00",
        "2026-11-25T00:00:00+00:00",
    ]
    events = cycle_db.events()
    assert [e.boundary for e in events] == [
        "2026-09-15T00:00:00+00:00",
        "2026-10-20T00:00:00+00:00",
        "2026-11-25T00:00:00+00:00",
    ]

    resolution = resolve_cycle_boundaries(
        str(tmp_path / "alpha_cycle.db"),
        None,
        "H01",
        data_cutoff="2026-08-11",
        window_end="2026-11-30",
        evidence_timestamps=[
            "2026-08-20T00:00:00+00:00",
            "2026-09-25T00:00:00+00:00",
            "2026-10-30T00:00:00+00:00",
        ],
        sample_counts=[210, 210, 210],
    )
    assert resolution.ok is True
    assert resolution.counted == 3
    lifecycle.close()
    cycle_db.close()


def test_default_boundary_derivation_unchanged(tmp_path) -> None:
    lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    cycle_db = CycleLedger(tmp_path / "alpha_cycle.db")
    outcome = advance_cycle(registry, cycle_ledger=cycle_db, cycle_id="B3C-1")
    assert outcome.status == CYCLE_STATUS_ADVANCED
    assert outcome.boundary is None  # no terminal events -> unchanged derivation
    assert outcome.appended is True
    lifecycle.close()
    cycle_db.close()
