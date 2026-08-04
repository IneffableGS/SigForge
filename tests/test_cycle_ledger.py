# B4-I2: CycleLedger store (ADR-0504 BC-1 / S2).

"""Tests lock the append-only cycle governance store:
- lazy-load zero side effects: constructor holds a path; reads on a missing
  file return empty WITHOUT creating it; append is the only write.
- cursor = latest ADVANCED event, derived; BLOCKED never advances it.
- controlled vocabulary (ADVANCED / BLOCKED) + B3C-<n> cycle format are
  validated at write time.
- no UPDATE / DELETE channel (append-only audit).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from sigforge.layer7_evolution.alpha.cycle_ledger import (
    CYCLE_STATUS_ADVANCED,
    CYCLE_STATUS_BLOCKED,
    CycleEvent,
    CycleLedger,
)


class TestLazyLoadZeroSideEffects:
    """BC-1 + plan decision 5: reads never create the db file."""

    def test_constructor_creates_no_file(self, tmp_path) -> None:
        db = tmp_path / "alpha_cycle.db"
        ledger = CycleLedger(db)
        assert not db.exists()
        assert ledger.count() == 0
        assert ledger.cursor() is None
        assert ledger.events() == []
        assert ledger.latest_by_status(CYCLE_STATUS_ADVANCED) is None
        assert not db.exists()

    def test_append_creates_db_file(self, tmp_path) -> None:
        db = tmp_path / "alpha_cycle.db"
        ledger = CycleLedger(db)
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        assert db.exists()
        assert ledger.count() == 1


class TestAppendOnly:
    def test_no_update_or_delete_channel(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        assert not hasattr(ledger, "update")
        assert not hasattr(ledger, "delete")

    def test_append_only_grows_rows(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        ledger.append(CycleEvent(cycle_id="B3C-2", status=CYCLE_STATUS_BLOCKED))
        assert ledger.count() == 2
        assert len(ledger.events()) == 2


class TestVocabularyAndFormat:
    def test_invalid_status_rejected(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        with pytest.raises(ValueError):
            ledger.append(CycleEvent(cycle_id="B3C-1", status="CLOSED"))

    def test_invalid_cycle_id_rejected(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        for bad in ("B3C-0", "B3C-", "C1", "b3c-1", "B3C-x", ""):
            with pytest.raises(ValueError):
                ledger.append(CycleEvent(cycle_id=bad, status=CYCLE_STATUS_ADVANCED))

    def test_rejected_append_leaves_no_rows(self, tmp_path) -> None:
        db = tmp_path / "alpha_cycle.db"
        ledger = CycleLedger(db)
        with pytest.raises(ValueError):
            ledger.append(CycleEvent(cycle_id="B3C-x", status=CYCLE_STATUS_BLOCKED))
        assert ledger.count() == 0
        assert not db.exists()


class TestCursor:
    """BC-1: cursor = latest ADVANCED event, derived; BLOCKED never advances."""

    def test_cursor_none_when_no_advanced(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_BLOCKED))
        assert ledger.cursor() is None

    def test_cursor_tracks_latest_advanced(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        ledger.append(CycleEvent(cycle_id="B3C-2", status=CYCLE_STATUS_ADVANCED))
        assert ledger.cursor() == "B3C-2"

    def test_blocked_does_not_advance_cursor(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        ledger.append(CycleEvent(cycle_id="B3C-2", status=CYCLE_STATUS_BLOCKED))
        assert ledger.cursor() == "B3C-1"

    def test_rerun_blocked_keeps_cursor_stable(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        for _ in range(3):
            ledger.append(CycleEvent(cycle_id="B3C-2", status=CYCLE_STATUS_BLOCKED))
        assert ledger.cursor() == "B3C-1"
        assert ledger.count() == 4  # every rerun leaves an audit trace


class TestLatestByStatus:
    def test_latest_by_status_returns_most_recent(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        first = ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        second = ledger.append(CycleEvent(cycle_id="B3C-2", status=CYCLE_STATUS_BLOCKED))
        assert ledger.latest_by_status(CYCLE_STATUS_BLOCKED).id == second
        assert ledger.latest_by_status(CYCLE_STATUS_ADVANCED).id == first

    def test_latest_by_status_none_when_absent(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_BLOCKED))
        assert ledger.latest_by_status(CYCLE_STATUS_ADVANCED) is None


class TestRoundtrip:
    def test_event_fields_roundtrip(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        assertions = {
            "a": {"ok": True},
            "b": {"ok": True, "violations": ["H01"]},
            "c": {"ok": True},
            "d": {"ok": True},
        }
        rowid = ledger.append(
            CycleEvent(
                cycle_id="B3C-1",
                status=CYCLE_STATUS_ADVANCED,
                cycle_start=None,
                boundary="2026-01-01T00:00:00+00:00",
                assertions=assertions,
                advanced_at="2026-08-04T00:00:00+00:00",
            )
        )
        events = ledger.events()
        assert len(events) == 1
        ev = events[0]
        assert ev.id == rowid
        assert ev.cycle_id == "B3C-1"
        assert ev.status == CYCLE_STATUS_ADVANCED
        assert ev.cycle_start is None
        assert ev.boundary == "2026-01-01T00:00:00+00:00"
        assert ev.assertions == assertions
        assert ev.advanced_at == "2026-08-04T00:00:00+00:00"

    def test_assertions_serialized_as_json(self, tmp_path) -> None:
        db = tmp_path / "alpha_cycle.db"
        ledger = CycleLedger(db)
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        import sqlite3
        with sqlite3.connect(str(db)) as conn:
            row = conn.execute(
                "SELECT assertions FROM cycle_events WHERE cycle_id = ?", ("B3C-1",)
            ).fetchone()
        assert row is not None
        assert json.loads(row[0]) == {}  # raw column stores JSON text

    def test_advanced_at_defaults_to_iso(self, tmp_path) -> None:
        ledger = CycleLedger(tmp_path / "alpha_cycle.db")
        ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        ev = ledger.events()[0]
        assert ev.advanced_at
        datetime.fromisoformat(ev.advanced_at)  # must parse as ISO timestamp

    def test_persists_across_instances(self, tmp_path) -> None:
        db = tmp_path / "alpha_cycle.db"
        CycleLedger(db).append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        reopened = CycleLedger(db)
        assert reopened.cursor() == "B3C-1"
        assert reopened.count() == 1
        assert len(reopened.events()) == 1


class TestContextManager:
    def test_context_manager_closes(self, tmp_path) -> None:
        db = tmp_path / "alpha_cycle.db"
        with CycleLedger(db) as ledger:
            ledger.append(CycleEvent(cycle_id="B3C-1", status=CYCLE_STATUS_ADVANCED))
        reopened = CycleLedger(db)
        assert reopened.count() == 1
