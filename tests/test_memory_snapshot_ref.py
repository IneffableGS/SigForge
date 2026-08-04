"""B1-I7: cycle-level Memory snapshot reference (ADR-0501 AD-6)."""
from __future__ import annotations

from sigforge.layer7_evolution.alpha.draft import (
    DEATH_COLLISION_UNEXPLAINED,
    MEMORY_COLLISION_GATE,
    MEMORY_COLLISION_GATE_VERSION,
    memory_collision_verdict,
)


class TestMemorySnapshotRef:
    def test_collision_verdict_pins_cycle(self):
        verdict = memory_collision_verdict(
            reference_cycle="CYCLE-2026-08-03",
            created_at="2026-08-03T00:00:00+00:00",
        )
        assert verdict.gate == MEMORY_COLLISION_GATE
        assert verdict.gate_version == MEMORY_COLLISION_GATE_VERSION
        assert verdict.passed is False
        assert verdict.reason_code == DEATH_COLLISION_UNEXPLAINED
        assert verdict.memory_snapshot_ref == "CYCLE-2026-08-03"

    def test_replay_same_cycle_identical(self):
        kwargs = {"reference_cycle": "CYCLE-2026-08-03", "detail": "H02 collision"}
        first = memory_collision_verdict(created_at="2026-08-03T00:00:00+00:00", **kwargs)
        second = memory_collision_verdict(created_at="2026-08-03T00:00:00+00:00", **kwargs)
        assert first.to_dict() == second.to_dict()

    def test_replay_judgment_stable_without_explicit_timestamp(self):
        # Same cycle -> identical judgment fields; created_at is stamped at
        # call time and excluded from the replay comparison.
        first = memory_collision_verdict(reference_cycle="CYCLE-2026-08-03")
        second = memory_collision_verdict(reference_cycle="CYCLE-2026-08-03")
        judgment = lambda v: (
            v.gate, v.gate_version, v.passed, v.reason_code, v.memory_snapshot_ref,
        )
        assert judgment(first) == judgment(second)

    def test_no_snapshot_subsystem(self):
        # The ref is a bare cycle id; B1 builds no point-in-time snapshot store.
        verdict = memory_collision_verdict(reference_cycle="CYCLE-2026-08-03")
        assert isinstance(verdict.memory_snapshot_ref, str)
        assert "memory_blob" not in verdict.to_dict()
        assert "snapshot_payload" not in verdict.to_dict()
