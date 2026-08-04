"""B1-I7: DraftGateVerdict schema (ADR-0501 AD-6 / AD-7)."""
from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    DraftStore,
    DraftGateVerdict,
)


def _verdict(**overrides) -> DraftGateVerdict:
    values = {
        "gate": "falsifiability",
        "gate_version": "falsifiability_gate_v1",
        "passed": False,
        "reason_code": "NOT_FALSIFIABLE",
        "detail": "ic_range narrower than the floor",
        "memory_snapshot_ref": None,
        "created_at": "2026-08-03T00:00:00+00:00",
    }
    values.update(overrides)
    return DraftGateVerdict(**values)


class TestDraftGateVerdictSchema:
    def test_roundtrip(self):
        verdict = _verdict()
        assert DraftGateVerdict.from_dict(verdict.to_dict()) == verdict

    def test_roundtrip_with_snapshot_ref(self):
        verdict = _verdict(memory_snapshot_ref="CYCLE-2026-08-03")
        assert DraftGateVerdict.from_dict(verdict.to_dict()) == verdict

    def test_omit_default_fields(self):
        payload = _verdict(detail="", memory_snapshot_ref=None).to_dict()
        assert "detail" not in payload
        assert "memory_snapshot_ref" not in payload
        assert payload["gate_version"] == "falsifiability_gate_v1"
        assert payload["created_at"] == "2026-08-03T00:00:00+00:00"

    def test_gate_version_required(self):
        with pytest.raises(TypeError):
            DraftGateVerdict(
                gate="memory_collision",
                passed=False,
                reason_code="DEATH_COLLISION_UNEXPLAINED",
                created_at="2026-08-03T00:00:00+00:00",
            )

    def test_created_at_required(self):
        with pytest.raises(TypeError):
            DraftGateVerdict(
                gate="memory_collision",
                gate_version="memory_collision_gate_v1",
                passed=False,
                reason_code="DEATH_COLLISION_UNEXPLAINED",
            )

    def test_frozen(self):
        verdict = _verdict()
        with pytest.raises(Exception):
            verdict.passed = True


class TestVerdictsOnDraft:
    def _draft_with_verdicts(self) -> DraftHypothesis:
        return DraftHypothesis(
            draft_id="DR-V-0001",
            source="funding_zscore",
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="x",
            gate_verdicts=(
                _verdict(),
                _verdict(
                    gate="memory_collision",
                    gate_version="memory_collision_gate_v1",
                    reason_code="DEATH_COLLISION_UNEXPLAINED",
                    memory_snapshot_ref="CYCLE-2026-08-03",
                ),
            ),
        )

    def test_draft_serializes_verdicts(self):
        draft = self._draft_with_verdicts()
        payload = draft.to_dict()
        assert len(payload["gate_verdicts"]) == 2
        assert payload["gate_verdicts"][1]["memory_snapshot_ref"] == "CYCLE-2026-08-03"
        # A draft without verdicts keeps the P0 shape (no gate_verdicts key).
        plain = DraftHypothesis(
            draft_id="DR-V-0002",
            source="s",
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="x",
        )
        assert "gate_verdicts" not in plain.to_dict()

    def test_store_roundtrip_holds_verdicts(self, tmp_path: Path):
        store = DraftStore(tmp_path / "drafts.json")
        draft = self._draft_with_verdicts()
        store.save(draft)
        loaded = store.load("DR-V-0001")
        assert loaded is not None
        assert len(loaded.gate_verdicts) == 2
        assert loaded.gate_verdicts[0] == _verdict()
        assert loaded.gate_verdicts[1].memory_snapshot_ref == "CYCLE-2026-08-03"
