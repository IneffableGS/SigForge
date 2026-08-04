"""B1-I10: DraftBatch (no status field) + DraftQueue projection."""
from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.batch import (
    DraftBatch,
    batch_state,
    process_batch,
    queue_by_batch,
    queue_projection,
)
from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    DraftStore,
    ReviewState,
    mark_reviewed,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import build_memory_view
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

TS = "2026-08-03T00:00:00+00:00"


def _directive(**overrides) -> ResearchDirective:
    values = {"symbols": ["BTC/USDT"], "reference_cycle": "CYCLE-T1"}
    values.update(overrides)
    return ResearchDirective(**values)


def _draft(draft_id: str, **overrides) -> DraftHypothesis:
    values = {
        "source": "brand_new_source_x",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC outside range for 200+ samples in OOS",
        "lineage": ResearchLineage(basis=LineageBasis.NEW_SOURCE),
    }
    values.update(overrides)
    return DraftHypothesis(draft_id=draft_id, **values)


def _killed_memories():
    lifecycle = LifecycleLedger(":memory:")
    registry = HypothesisRegistry(ledger=lifecycle)
    registry.update_status(
        "H02", "killed", reason_primary="IC_BELOW_RANGE", evidence="gate verdict=killed"
    )
    return build_memory_view(registry)


class TestDraftBatch:
    def test_frozen_no_status_field(self):
        assert "status" not in DraftBatch.__dataclass_fields__
        batch = DraftBatch(batch_id="B-1", directive_hash="h", generated_at=TS, items=("a",))
        assert batch.items == ("a",)
        with pytest.raises(Exception):
            batch.items = ("b",)  # frozen

    def test_to_dict_has_no_status(self):
        batch = DraftBatch(batch_id="B-1", directive_hash="h", generated_at=TS, items=("a",))
        assert "status" not in batch.to_dict()
        assert batch.to_dict()["items"] == ["a"]

    def test_derived_state_open_and_closed(self):
        batch = DraftBatch(batch_id="B-1", directive_hash="h", generated_at=TS,
                           items=("d1", "d2"))
        pending = _draft("d1")
        closed = mark_reviewed(_draft("d2"), state=ReviewState.REJECTED, reason="x")
        assert batch_state(batch, [pending, closed]) == "OPEN"
        assert batch_state(batch, [closed, closed]) == "CLOSED"

    def test_missing_item_contributes_closed(self):
        batch = DraftBatch(batch_id="B-1", directive_hash="h", generated_at=TS, items=("gone",))
        assert batch_state(batch, []) == "CLOSED"


class TestDraftQueueProjection:
    def _run_batch(self, drafts: list[DraftHypothesis], batch_id: str):
        return process_batch(
            drafts, directive=_directive(), memories=_killed_memories(),
            batch_id=batch_id, created_at=TS,
        )

    def test_queue_only_pass_and_pending(self):
        result = self._run_batch(
            [
                _draft("d-valid"),
                _draft("d-g1", source=""),
                _draft(
                    "d-g4", source="ob_imbalance", effective_regime="all",
                    context="high_volatility",
                    lineage=ResearchLineage(basis=LineageBasis.CONDITIONING),
                ),
            ],
            batch_id="B-1",
        )
        assert [d.draft_id for d in result.survivors] == ["d-valid"]
        assert {d.draft_id for d in result.eliminated} == {"d-g1", "d-g4"}
        for eliminated in result.eliminated:
            assert eliminated.review_state is ReviewState.ELIMINATED
            assert eliminated.review_reason
        # queue invariant: only PENDING + all-pass
        queue = queue_projection(list(result.survivors) + list(result.eliminated))
        assert [d.draft_id for d in queue] == ["d-valid"]
        assert all(v.passed for d in queue for v in d.gate_verdicts)

    def test_queue_groups_by_batch(self):
        first = self._run_batch([_draft("a1")], batch_id="B-1")
        second = self._run_batch([_draft("b1")], batch_id="B-2")
        grouped = queue_by_batch(list(first.survivors) + list(second.survivors))
        assert set(grouped) == {"B-1", "B-2"}
        assert [d.draft_id for d in grouped["B-1"]] == ["a1"]
        assert [d.draft_id for d in grouped["B-2"]] == ["b1"]

    def test_queue_is_projection_no_new_storage(self, tmp_path: Path):
        result = self._run_batch(
            [_draft("d-valid"), _draft("d-g1", source="")], batch_id="B-1"
        )
        store = DraftStore(tmp_path / "alpha_drafts.json")
        for draft in list(result.survivors) + list(result.eliminated):
            store.save(draft)
        queue = queue_projection(store.all())
        assert [d.draft_id for d in queue] == ["d-valid"]
        # projection adds no storage: only the draft store file exists.
        assert [p.name for p in tmp_path.iterdir()] == ["alpha_drafts.json"]

    def test_ungated_drafts_not_in_queue(self, tmp_path: Path):
        store = DraftStore(tmp_path / "alpha_drafts.json")
        store.save(_draft("d-ungated"))  # PENDING, no gate verdicts
        assert queue_projection(store.all()) == []
