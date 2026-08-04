"""Tests for Registry <-> Lifecycle Ledger wiring (ADR-EP1 #6 / AD-5) — I3."""
from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger


class TestRegistryLedgerWiring:
    def test_update_status_requires_reason(self):
        reg = HypothesisRegistry()
        with pytest.raises(TypeError):
            reg.update_status("H01", "validating")  # missing reason_primary

    def test_update_status_rejects_unknown_reason(self):
        reg = HypothesisRegistry()
        with pytest.raises(ValueError):
            reg.update_status("H01", "validating", reason_primary="NOT_A_CODE")

    def test_update_status_appends_event_with_reason(self):
        reg = HypothesisRegistry()
        reg.update_status("H01", "validating", reason_primary="SAMPLE_INSUFFICIENT", evidence="n=20 < 200")
        events = reg.ledger.events("H01")
        assert events[-1].to_status == "validating"
        assert events[-1].reason.primary == "SAMPLE_INSUFFICIENT"
        assert events[-1].reason.evidence == "n=20 < 200"
        assert reg.get("H01").status == "validating"

    def test_registry_state_matches_ledger_replay(self):
        reg = HypothesisRegistry()
        reg.update_status("H01", "validating", reason_primary="SAMPLE_INSUFFICIENT")
        reg.update_status("H01", "passed", reason_primary="GATE_PASSED")
        reg.update_status("H02", "killed", reason_primary="IC_BELOW_RANGE")
        replay = reg.ledger.replay()
        assert replay == {"H01": "passed", "H02": "killed", "H03": "backlog", "H04": "backlog", "H05": "backlog"}
        for hid, status in replay.items():
            assert reg.get(hid).status == status

    def test_replay_restores_registry_state_on_reopen(self, tmp_path):
        db = tmp_path / "lifecycle.db"
        reg1 = HypothesisRegistry(ledger=LifecycleLedger(db))
        reg1.update_status("H01", "passed", reason_primary="GATE_PASSED")
        reg1.update_status("H02", "killed", reason_primary="IC_BELOW_RANGE")

        reg2 = HypothesisRegistry(ledger=LifecycleLedger(db))
        assert reg2.get("H01").status == "passed"
        assert reg2.get("H02").status == "killed"
        assert reg2.get("H05").status == "backlog"
        # restart must not duplicate creation events: H01 = creation + 1 update
        assert len(reg2.ledger.events("H01")) == 2

    def test_noop_status_update_skips_event(self):
        reg = HypothesisRegistry()
        reg.update_status("H01", "validating", reason_primary="SAMPLE_INSUFFICIENT")
        reg.update_status("H01", "validating", reason_primary="SAMPLE_INSUFFICIENT")
        # creation + 1 transition; the no-op does not append a second transition
        assert len(reg.ledger.events("H01")) == 2

    def test_update_unknown_hypothesis_returns_none(self):
        reg = HypothesisRegistry()
        assert reg.update_status("NOPE", "passed", reason_primary="GATE_PASSED") is None

    def test_register_custom_hypothesis_records_creation_event(self):
        from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis

        reg = HypothesisRegistry()
        reg.register(
            AlphaHypothesis(
                hypothesis_id="C01",
                name="Custom",
                source="x",
                expected_direction="long",
                effective_regime="all",
                falsifiable_ic_range=(-0.02, 0.02),
                invalidation_condition="IC negative for 200 samples",
            )
        )
        events = reg.ledger.events("C01")
        assert len(events) == 1
        assert events[0].from_status == ""
        assert events[0].to_status == "backlog"
