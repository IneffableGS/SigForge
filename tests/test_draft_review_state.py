"""B1-I6: ReviewState + draft terminal states (ADR-0501 AD-1 / AD-9)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    DraftStore,
    ReviewState,
    approve_draft,
    mark_reviewed,
    reject_draft,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis, HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger


def _draft(**overrides) -> DraftHypothesis:
    values = {
        "draft_id": "DR-RS-0001",
        "source": "funding_zscore",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC consistently negative for 200+ samples in OOS",
        "author_of_record": "analyst-1",
        "symbol": "BTC/USDT",
    }
    values.update(overrides)
    return DraftHypothesis(**values)


class TestReviewState:
    def test_enum_values(self):
        assert [s.value for s in ReviewState] == ["pending", "approved", "rejected", "eliminated"]

    def test_default_is_pending_and_omitted(self):
        draft = _draft()
        assert draft.review_state is ReviewState.PENDING
        assert draft.review_reason == ""
        keys = set(draft.to_dict().keys())
        assert "review_state" not in keys
        assert "review_reason" not in keys

    def test_mark_reviewed_keeps_original_unchanged(self):
        original = _draft()
        marked = mark_reviewed(original, state=ReviewState.REJECTED, reason="duplicate")
        assert marked.draft_id == original.draft_id
        assert marked.review_state is ReviewState.REJECTED
        assert marked.review_reason == "duplicate"
        assert original.review_state is ReviewState.PENDING
        assert original.review_reason == ""
        with pytest.raises(Exception):
            marked.review_state = ReviewState.PENDING  # frozen

    def test_serialization_roundtrip_terminal(self):
        for state, reason in (
            (ReviewState.REJECTED, "not novel"),
            (ReviewState.ELIMINATED, "DEDUP_STRUCTURAL"),
        ):
            marked = mark_reviewed(_draft(), state=state, reason=reason)
            restored = DraftHypothesis.from_dict(marked.to_dict())
            assert restored == marked
            assert restored.review_state is state
            assert restored.review_reason == reason


class TestStoreTerminalStates:
    def test_rejected_and_eliminated_queryable_with_reason(self, tmp_path: Path):
        store = DraftStore(tmp_path / "drafts.json")
        store.save(mark_reviewed(_draft(), state=ReviewState.REJECTED, reason="not novel"))
        store.save(mark_reviewed(
            _draft(draft_id="DR-RS-0002"), state=ReviewState.ELIMINATED,
            reason="CONTRACT_INVALID",
        ))
        drafts = store.all()
        assert len(drafts) == 2
        by_id = {d.draft_id: d for d in drafts}
        assert by_id["DR-RS-0001"].review_state is ReviewState.REJECTED
        assert by_id["DR-RS-0001"].review_reason == "not novel"
        assert by_id["DR-RS-0002"].review_state is ReviewState.ELIMINATED
        assert by_id["DR-RS-0002"].review_reason == "CONTRACT_INVALID"

    def test_pending_remove_still_works(self, tmp_path: Path):
        store = DraftStore(tmp_path / "drafts.json")
        store.save(_draft())
        assert store.remove("DR-RS-0001")
        assert store.all() == []


class TestLayering:
    def test_review_state_not_in_alpha_hypothesis(self):
        # AD-1: ReviewState is draft-layer; AlphaHypothesis never carries it.
        assert "review_state" not in AlphaHypothesis.__dataclass_fields__
        assert "review_reason" not in AlphaHypothesis.__dataclass_fields__

    def test_approval_writes_no_review_state_to_ledger(self, tmp_path: Path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        decision = approve_draft(_draft(), registry)
        assert decision.action == "approved"
        events = lifecycle.events(decision.hypothesis_id or "")
        assert events and events[0].from_status == ""
        payload = json.loads(events[0].reason.evidence)
        assert "review_state" not in payload
        assert "review_reason" not in payload

    def test_reject_does_not_touch_ledger(self, tmp_path: Path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        HypothesisRegistry(ledger=lifecycle)
        before = len(lifecycle.replay())
        decision = reject_draft(_draft(), reason="withdrawn")
        assert decision.action == "rejected"
        assert len(lifecycle.replay()) == before
