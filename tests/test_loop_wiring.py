"""Tests for M3 Research Loop Wiring (A2 v0.1 · blueprint M3 layering)."""
from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.loop import (
    BanditEligiblePool,
    ResearchStrategyCandidate,
    bandit_eligible_pool,
    build_strategy_candidates,
    feedback_eligible,
    run_research_loop,
)
from sigforge.layer7_evolution.alpha.memory import ValidationEvidence, record_validation_evidence
from sigforge.layer7_evolution.bandit.arms import ARM_IDS
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _evidence(
    hypothesis_id: str,
    *,
    ic_mean: float,
    verdict_status: str,
    judgment: str,
    sample_n: int = 250,
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=ic_mean,
        ic_ir=0.5,
        sample_n=sample_n,
        verdict_status=verdict_status,
        judgment=judgment,
        ic_method="cross_sectional_pearson",
        factor_id="funding_rate",
        normalized_ic_mean=ic_mean,
        normalized_ic_ir=0.5,
        falsifiable_ic_range=(-0.02, 0.02),
        timestamp="2026-08-03T00:00:00+00:00",
    )


def _seed(tmp_path: Path) -> tuple[HypothesisRegistry, LifecycleLedger, EvaluationLedger]:
    lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(tmp_path / "eval.db")

    # H01: passed + validated (evidence-backed)
    registry.update_status("H01", "validating", reason_primary="SAMPLE_INSUFFICIENT",
                           evidence="n=50 < 200")
    registry.update_status("H01", "passed", reason_primary="GATE_PASSED",
                           evidence="gate verdict=passed")
    record_validation_evidence(evaluation, _evidence("H01", ic_mean=0.1848,
                                                     verdict_status="passed", judgment="validated"),
                               trace_id="val-h01")
    # H02: killed (gate falsified)
    registry.update_status("H02", "killed", reason_primary="IC_BELOW_RANGE",
                           evidence="gate verdict=killed")
    record_validation_evidence(evaluation, _evidence("H02", ic_mean=0.0062,
                                                     verdict_status="killed", judgment="falsified"),
                               trace_id="val-h02")
    # H05: killed (regime mismatch)
    registry.update_status("H05", "killed", reason_primary="REGIME_MISMATCH",
                           evidence="wrong direction in event_risk")
    record_validation_evidence(evaluation, _evidence("H05", ic_mean=0.05,
                                                     verdict_status="killed", judgment="falsified"),
                               trace_id="val-h05")
    # H03/H04: remain backlog (no validation evidence)
    return registry, lifecycle, evaluation


class TestBuildStrategyCandidates:
    def test_only_passed_with_validated_evidence_are_candidates(self, tmp_path):
        registry, lifecycle, evaluation = _seed(tmp_path)
        memories, candidates, pool = run_research_loop(registry, evaluation_ledger=evaluation)

        assert [m.hypothesis_id for m in memories] == ["H01", "H02", "H03", "H04", "H05"]
        assert [c.hypothesis_id for c in candidates] == ["H01"]
        assert pool.count == 1
        assert pool.candidate_ids == ["CAND-H01"]

    def test_candidate_carries_provenance(self, tmp_path):
        registry, lifecycle, evaluation = _seed(tmp_path)
        _, candidates, _ = run_research_loop(registry, evaluation_ledger=evaluation)
        candidate = candidates[0]
        assert isinstance(candidate, ResearchStrategyCandidate)
        assert candidate.source == "funding_zscore"
        assert candidate.expected_direction == "long"
        assert candidate.effective_regime == "all"
        assert candidate.ic_mean == 0.1848
        assert candidate.sample_n == 250
        assert candidate.reason_primary == "GATE_PASSED"
        assert candidate.judgment == "validated"
        assert candidate.candidate_id == "CAND-H01"

    def test_passed_without_validation_evidence_is_not_a_candidate(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        evaluation = EvaluationLedger(tmp_path / "eval.db")
        # H01 marked passed but no validation evidence recorded -> excluded
        registry.update_status("H01", "passed", reason_primary="GATE_PASSED",
                               evidence="gate verdict=passed")
        _, candidates, pool = run_research_loop(registry, evaluation_ledger=evaluation)
        assert candidates == []
        assert pool.count == 0

    def test_backlog_hypotheses_never_enter_pool(self, tmp_path):
        registry, lifecycle, evaluation = _seed(tmp_path)
        _, _, pool = run_research_loop(registry, evaluation_ledger=evaluation)
        assert "H03" not in pool.candidate_ids
        assert "H04" not in pool.candidate_ids


    def test_attributed_arm_derived_from_creation_evidence(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "lifecycle.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        evaluation = EvaluationLedger(tmp_path / "eval.db")
        decision = approve_draft(
            DraftHypothesis(
                draft_id="DR-SCH-1",
                source="funding_zscore",
                expected_direction="long",
                effective_regime="all",
                falsifiable_ic_range=(-0.02, 0.02),
                invalidation_condition="IC negative for 200+ samples in OOS",
                name="School Tagged",
                school="school_macro",
            ),
            registry,
            author_of_record="analyst-1",
        )
        assert decision.action == "approved"
        hid = decision.hypothesis_id
        registry.update_status(hid, "validating", reason_primary="SAMPLE_INSUFFICIENT",
                               evidence="n=50 < 200")
        registry.update_status(hid, "passed", reason_primary="GATE_PASSED",
                               evidence="gate verdict=passed")
        record_validation_evidence(
            evaluation, _evidence(hid, ic_mean=0.15, verdict_status="passed",
                                  judgment="validated"), trace_id="val-sch"
        )
        _, candidates, _ = run_research_loop(registry, evaluation_ledger=evaluation)
        assert len(candidates) == 1
        assert candidates[0].attributed_arm == "school_macro"
        lifecycle.close()

    def test_attributed_arm_none_without_school(self, tmp_path):
        registry, lifecycle, evaluation = _seed(tmp_path)
        _, candidates, _ = run_research_loop(registry, evaluation_ledger=evaluation)
        assert len(candidates) == 1
        assert candidates[0].attributed_arm is None


class TestFeedbackEligible:
    def test_only_valid_arms_qualify(self):
        ok = ResearchStrategyCandidate(
            candidate_id="CAND-A", hypothesis_id="H01", source="s",
            effective_regime="all", expected_direction="long", ic_mean=0.1,
            normalized_ic_mean=0.1, ic_ir=0.5, sample_n=250,
            validation_timestamp="t", verdict_status="passed", judgment="validated",
            reason_primary="GATE_PASSED", attributed_arm="school_macro",
        )
        none_arm = ResearchStrategyCandidate(
            candidate_id="CAND-B", hypothesis_id="H02", source="s",
            effective_regime="all", expected_direction="long", ic_mean=0.1,
            normalized_ic_mean=0.1, ic_ir=0.5, sample_n=250,
            validation_timestamp="t", verdict_status="passed", judgment="validated",
            reason_primary="GATE_PASSED", attributed_arm=None,
        )
        unknown = ResearchStrategyCandidate(
            candidate_id="CAND-C", hypothesis_id="H03", source="s",
            effective_regime="all", expected_direction="long", ic_mean=0.1,
            normalized_ic_mean=0.1, ic_ir=0.5, sample_n=250,
            validation_timestamp="t", verdict_status="passed", judgment="validated",
            reason_primary="GATE_PASSED", attributed_arm="not_a_school",
        )
        eligible = feedback_eligible([ok, none_arm, unknown])
        assert [c.candidate_id for c in eligible] == ["CAND-A"]
        assert all(c.attributed_arm in ARM_IDS for c in eligible)

    def test_empty_input_returns_empty(self):
        assert feedback_eligible([]) == []


class TestEligiblePool:
    def test_pool_is_queryable(self, tmp_path):
        registry, lifecycle, evaluation = _seed(tmp_path)
        _, _, pool = run_research_loop(registry, evaluation_ledger=evaluation)
        assert isinstance(pool, BanditEligiblePool)
        assert pool.count == 1
        found = pool.by_hypothesis("H01")
        assert found is not None and found.candidate_id == "CAND-H01"
        assert pool.by_hypothesis("H02") is None
        d = pool.to_dict()
        assert d["is_arms"] is False
        assert d["count"] == 1
        assert d["candidates"][0]["hypothesis_id"] == "H01"

    def test_pool_never_collides_with_bandit_arms(self, tmp_path):
        registry, lifecycle, evaluation = _seed(tmp_path)
        _, candidates, pool = run_research_loop(registry, evaluation_ledger=evaluation)
        # layering guard: candidate/pool ids live in their own namespace
        assert set(pool.candidate_ids).isdisjoint(set(ARM_IDS))
        assert set(c.candidate_id for c in candidates).isdisjoint(set(ARM_IDS))
        # and hypothesis ids are not arms either
        assert "H01" not in ARM_IDS

    def test_guard_raises_on_arm_id_collision(self):
        bad = ResearchStrategyCandidate(
            candidate_id="school_livermore",  # collides with a real bandit arm
            hypothesis_id="H01",
            source="funding_zscore",
            effective_regime="all",
            expected_direction="long",
            ic_mean=0.1,
            normalized_ic_mean=0.1,
            ic_ir=0.5,
            sample_n=250,
            validation_timestamp="2026-08-03T00:00:00+00:00",
            verdict_status="passed",
            judgment="validated",
            reason_primary="GATE_PASSED",
        )
        with pytest.raises(AssertionError):
            bandit_eligible_pool([bad])