"""B1-I2/I3 tests: DraftHypothesis lineage/context serialization + death exemption."""
from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer7_evolution.alpha.draft import (
    DraftHypothesis,
    approve_draft,
    check_draft_against_memory,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage
from sigforge.layer7_evolution.alpha.memory import build_memory_view

_A2_DRAFT_KEYS = {
    "draft_id", "source", "source_type", "expected_direction", "effective_regime",
    "falsifiable_ic_range", "invalidation_condition", "description", "name",
    "rationale", "author_of_record", "symbol", "provenance",
    "extends_prior", "human_override",
    "machine_generated_provenance", "human_approved_provenance",
}


def _draft(**overrides) -> DraftHypothesis:
    values = {
        "draft_id": "DR-LIN-000001",
        "source": "ob_imbalance",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC negative for 200+ OOS samples",
        "author_of_record": "analyst-1",
        "symbol": "BTC/USDT",
    }
    values.update(overrides)
    return DraftHypothesis(**values)


class TestSerialization:
    def test_to_dict_omits_none_lineage_and_empty_context(self):
        payload = _draft().to_dict()
        assert "lineage" not in payload
        assert "context" not in payload
        assert set(payload.keys()) == _A2_DRAFT_KEYS

    def test_roundtrip_with_lineage_and_context(self):
        d = _draft(
            lineage=ResearchLineage(
                basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02"
            ),
            context="volatility=high",
        )
        r = DraftHypothesis.from_dict(d.to_dict())
        assert r.lineage == d.lineage
        assert r.context == "volatility=high"

    def test_legacy_roundtrip_preserves_none(self):
        d = _draft()
        r = DraftHypothesis.from_dict(d.to_dict())
        assert r.lineage is None
        assert r.context == ""


def _killed_registry(tmp_path: Path):
    lifecycle = LifecycleLedger(tmp_path / "l.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    registry.update_status("H02", "killed", reason_primary="IC_BELOW_RANGE", evidence="x")
    registry.update_status("H05", "killed", reason_primary="REGIME_MISMATCH", evidence="x")
    return registry, lifecycle


class TestDeathCauseExemption:
    def test_counter_hypothesis_challenging_killed_is_allowed(self, tmp_path: Path):
        registry, _ = _killed_registry(tmp_path)
        memories = build_memory_view(registry)
        draft = _draft(
            source="ob_imbalance",
            lineage=ResearchLineage(
                basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H02"
            ),
        )
        check = check_draft_against_memory(draft, memories)
        assert check.collides
        assert check.allowed
        assert check.reason_primary == "COUNTER_HYPOTHESIS"

    def test_counter_wrong_ref_still_blocked(self, tmp_path: Path):
        registry, _ = _killed_registry(tmp_path)
        memories = build_memory_view(registry)
        draft = _draft(
            source="ob_imbalance",
            lineage=ResearchLineage(
                basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H01"
            ),
        )
        check = check_draft_against_memory(draft, memories)
        assert not check.allowed

    def test_legacy_none_lineage_still_blocked(self, tmp_path: Path):
        registry, _ = _killed_registry(tmp_path)
        memories = build_memory_view(registry)
        check = check_draft_against_memory(_draft(source="ob_imbalance"), memories)
        assert not check.allowed

    def test_override_prior_with_evidence_allowed(self, tmp_path: Path):
        registry, _ = _killed_registry(tmp_path)
        memories = build_memory_view(registry)
        draft = _draft(
            source="ob_imbalance",
            lineage=ResearchLineage(
                basis=LineageBasis.OVERRIDE_PRIOR, evidence="approval-ref"
            ),
        )
        check = check_draft_against_memory(draft, memories)
        assert check.allowed
        assert check.reason_primary == "OVERRIDE_PRIOR"


class TestApprovalEvidence:
    def test_approval_evidence_carries_lineage(self, tmp_path: Path):
        registry, lifecycle = _killed_registry(tmp_path)
        draft = _draft(
            source="ob_imbalance",
            lineage=ResearchLineage(
                basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H02"
            ),
        )
        decision = approve_draft(draft, registry, author_of_record="analyst-1")
        assert decision.action == "approved"
        assert decision.hypothesis_id is not None
        events = lifecycle.events(decision.hypothesis_id)
        evidence = json.loads(events[0].reason.evidence)
        assert evidence["lineage"]["basis"] == "COUNTER_HYPOTHESIS"
        assert evidence["reason_primary"] == "COUNTER_HYPOTHESIS"

    def test_approval_evidence_has_null_lineage_when_absent(self, tmp_path: Path):
        registry, lifecycle = _killed_registry(tmp_path)
        draft = _draft(source="funding_zscore")
        decision = approve_draft(draft, registry, author_of_record="analyst-1")
        assert decision.action == "approved"
        evidence = json.loads(lifecycle.events(decision.hypothesis_id)[0].reason.evidence)
        assert evidence["lineage"] is None
