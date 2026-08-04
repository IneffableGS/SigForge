"""Tests for Hypothesis Lifecycle Ledger (ADR-EP1 #5 / AD-5) — I1 + I2."""
from __future__ import annotations

from typing import get_args

import pytest

from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisStatus
from sigforge.layer7_evolution.alpha.lifecycle import (
    REASON_PRIMARY_CODES,
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
    _STATUS_VALUES,
)

VALID = {
    "hypothesis_id": "H01",
    "from_status": "validating",
    "to_status": "killed",
    "reason": TransitionReason(primary="REGIME_MISMATCH", evidence="IC negative 240 samples"),
    "timestamp": "2026-08-03T12:00:00+00:00",
}


def _event(**overrides) -> HypothesisTransitionEvent:
    data = dict(VALID)
    data.update(overrides)
    return HypothesisTransitionEvent(**data)


class TestLifecycleLedgerAppend:
    def test_append_and_read_back(self):
        ledger = LifecycleLedger()
        event_id = ledger.append(_event())
        assert event_id > 0
        events = ledger.events("H01")
        assert len(events) == 1
        got = events[0]
        assert got.hypothesis_id == "H01"
        assert got.from_status == "validating"
        assert got.to_status == "killed"
        assert got.reason.primary == "REGIME_MISMATCH"
        assert got.reason.evidence == "IC negative 240 samples"
        assert got.timestamp == "2026-08-03T12:00:00+00:00"

    def test_append_order_preserved(self):
        ledger = LifecycleLedger()
        for i, st in enumerate(["validating", "passed", "production"]):
            ledger.append(_event(from_status=st, to_status=st, timestamp=f"2026-08-03T12:00:{i:02d}+00:00"))
        statuses = [e.to_status for e in ledger.events("H01")]
        assert statuses == ["validating", "passed", "production"]

    def test_events_filtered_by_hypothesis(self):
        ledger = LifecycleLedger()
        ledger.append(_event(hypothesis_id="H01", to_status="passed"))
        ledger.append(_event(hypothesis_id="H02", to_status="killed"))
        assert [e.hypothesis_id for e in ledger.events("H01")] == ["H01"]
        assert ledger.count() == 2

    def test_unknown_reason_primary_rejected(self):
        ledger = LifecycleLedger()
        with pytest.raises(ValueError):
            ledger.append(_event(reason=TransitionReason(primary="MADE_UP", evidence="x")))

    def test_known_reason_accepted(self):
        ledger = LifecycleLedger()
        for code in REASON_PRIMARY_CODES:
            ledger.append(_event(reason=TransitionReason(primary=code, evidence="e")))
        assert ledger.count() == len(REASON_PRIMARY_CODES)

    def test_creation_event_with_empty_reason_accepted(self):
        ledger = LifecycleLedger()
        event_id = ledger.append(_event(from_status="", to_status="backlog", reason=TransitionReason(primary="")))
        assert event_id > 0

    def test_transition_with_empty_reason_rejected(self):
        ledger = LifecycleLedger()
        with pytest.raises(ValueError):
            ledger.append(_event(reason=TransitionReason(primary="")))

    def test_invalid_to_status_rejected(self):
        ledger = LifecycleLedger()
        with pytest.raises(ValueError):
            ledger.append(_event(to_status="nonsense"))

    def test_invalid_from_status_rejected(self):
        ledger = LifecycleLedger()
        with pytest.raises(ValueError):
            ledger.append(_event(from_status="nonsense"))

    def test_empty_hypothesis_id_rejected(self):
        ledger = LifecycleLedger()
        with pytest.raises(ValueError):
            ledger.append(_event(hypothesis_id=""))

    def test_missing_evidence_allowed(self):
        ledger = LifecycleLedger()
        event_id = ledger.append(_event(reason=TransitionReason(primary="DECAY")))
        assert event_id > 0


class TestLifecycleLedgerReplay:
    def test_replay_rebuilds_latest_state(self):
        ledger = LifecycleLedger()
        for st in ["validating", "passed", "production", "killed"]:
            ledger.append(_event(from_status="backlog", to_status=st))
        assert ledger.replay() == {"H01": "killed"}

    def test_replay_multiple_hypotheses(self):
        ledger = LifecycleLedger()
        ledger.append(_event(hypothesis_id="H01", to_status="passed"))
        ledger.append(_event(hypothesis_id="H02", to_status="killed"))
        assert ledger.replay() == {"H01": "passed", "H02": "killed"}

    def test_latest_status(self):
        ledger = LifecycleLedger()
        assert ledger.latest_status("H01") is None
        ledger.append(_event(to_status="validating"))
        assert ledger.latest_status("H01") == "validating"


class TestLifecycleLedgerPersistence:
    def test_persists_across_reopen(self, tmp_path):
        db = tmp_path / "lifecycle.db"
        ledger = LifecycleLedger(db)
        ledger.append(_event(to_status="killed"))
        ledger2 = LifecycleLedger(db)
        events = ledger2.events("H01")
        assert len(events) == 1
        assert events[0].to_status == "killed"
        assert ledger2.replay() == {"H01": "killed"}

    def test_append_only_no_update_or_delete_api(self, tmp_path):
        ledger = LifecycleLedger(tmp_path / "lifecycle.db")
        ledger.append(_event(to_status="passed"))
        assert not hasattr(ledger, "update")
        assert not hasattr(ledger, "delete")
        assert not hasattr(ledger, "remove")


class TestReasonVocabulary:
    def test_single_source_of_truth(self):
        assert REASON_PRIMARY_CODES == frozenset({
            "IC_BELOW_RANGE",
            "KILL_RATIO",
            "SAMPLE_INSUFFICIENT",
            "REGIME_MISMATCH",
            "DECAY",
            "DATA_UNAVAILABLE",
            "HUMAN_OVERRIDE",
            "EXTENDS_PRIOR",
            "GATE_PASSED",
        })

    def test_status_values_drift_guard(self):
        # lifecycle status set must mirror HypothesisStatus in hypothesis_registry
        assert _STATUS_VALUES == set(get_args(HypothesisStatus))

