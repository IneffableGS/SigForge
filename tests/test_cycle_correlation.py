"""Tests for M5 Cycle Validation (A2 v0.1 · exit standards A-D)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from sigforge.layer7_evolution.alpha.cycle import (
    CycleValidationReport,
    ExitCheck,
    check_exit_a,
    check_exit_b,
    check_exit_c,
    check_exit_d,
    run_cycle_validation,
    split_cycles,
)
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)
from sigforge.layer7_evolution.alpha.loop import BanditEligiblePool
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    build_memory_view,
    record_validation_evidence,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

CYCLE_START = "2026-08-02T12:00:00+00:00"


def _ev(
    hypothesis_id: str,
    from_status: str,
    to_status: str,
    primary: str,
    evidence: str = "",
    timestamp: str = "2026-08-01T00:00:00+00:00",
) -> HypothesisTransitionEvent:
    return HypothesisTransitionEvent(
        hypothesis_id=hypothesis_id,
        from_status=from_status,
        to_status=to_status,
        reason=TransitionReason(primary=primary, evidence=evidence),
        timestamp=timestamp,
    )


def _evidence(
    hypothesis_id: str,
    *,
    ic_mean: float,
    verdict_status: str,
    judgment: str | None,
    timestamp: str = "2026-08-02T10:00:00+00:00",
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=ic_mean,
        ic_ir=0.5,
        sample_n=210,
        verdict_status=verdict_status,
        judgment=judgment,
        ic_method="cross_sectional_pearson",
        factor_id="probe",
        normalized_ic_mean=ic_mean,
        normalized_ic_ir=0.5,
        falsifiable_ic_range=(-0.02, 0.02),
        timestamp=timestamp,
    )


def _draft(**overrides) -> DraftHypothesis:
    values = {
        "draft_id": "DR-TEST",
        "source": "funding_zscore",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC consistently negative for 200+ samples in OOS",
        "description": "cycle-2 draft",
        "name": "cycle-2 draft",
        "rationale": "responds to cycle-1 memory",
        "author_of_record": "analyst-1",
        "symbol": "BTC/USDT",
        "provenance": (),
        "extends_prior": None,
        "human_override": None,
    }
    values.update(overrides)
    return DraftHypothesis(**values)


def _seed_cycle1(
    tmp_path: Path,
    *,
    validate_h05: bool = True,
) -> tuple[HypothesisRegistry, LifecycleLedger, EvaluationLedger]:
    """Deterministic cycle-1 ledger pre-seed (explicit timestamps, all < CYCLE_START)."""
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    # H01: passed + validated
    lifecycle.append(_ev("H01", "", "backlog", "", "initial registration"))
    lifecycle.append(_ev("H01", "backlog", "validating", "SAMPLE_INSUFFICIENT",
                         "n=50 < 200", "2026-08-02T08:00:00+00:00"))
    lifecycle.append(_ev("H01", "validating", "passed", "GATE_PASSED",
                         "gate verdict=passed", "2026-08-02T09:00:00+00:00"))
    # H02: killed (falsified)
    lifecycle.append(_ev("H02", "", "backlog", "", "initial registration"))
    lifecycle.append(_ev("H02", "backlog", "validating", "SAMPLE_INSUFFICIENT",
                         "n=100 < 200", "2026-08-02T08:00:00+00:00"))
    lifecycle.append(_ev("H02", "validating", "killed", "IC_BELOW_RANGE",
                         "gate verdict=killed", "2026-08-02T09:00:00+00:00"))
    # H05: killed (regime mismatch)
    lifecycle.append(_ev("H05", "", "backlog", "", "initial registration"))
    lifecycle.append(_ev("H05", "backlog", "killed", "REGIME_MISMATCH",
                         "wrong direction in event_risk", "2026-08-02T09:30:00+00:00"))
    # H03/H04: untouched scaffolding (creation only)
    lifecycle.append(_ev("H03", "", "backlog", "", "initial registration"))
    lifecycle.append(_ev("H04", "", "backlog", "", "initial registration"))

    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    record_validation_evidence(evaluation, _evidence("H01", ic_mean=0.18,
                                                     verdict_status="passed", judgment="validated"),
                               trace_id="c1-h01")
    record_validation_evidence(evaluation, _evidence("H02", ic_mean=0.006,
                                                     verdict_status="killed", judgment="falsified"),
                               trace_id="c1-h02")
    if validate_h05:
        record_validation_evidence(evaluation, _evidence("H05", ic_mean=0.05,
                                                         verdict_status="killed", judgment="falsified"),
                                   trace_id="c1-h05")
    record_validation_evidence(evaluation, _evidence("H03", ic_mean=0.01,
                                                     verdict_status="backlog",
                                                     judgment="insufficient_evidence"),
                               trace_id="c1-h03")
    record_validation_evidence(evaluation, _evidence("H04", ic_mean=-0.005,
                                                     verdict_status="backlog",
                                                     judgment="insufficient_evidence"),
                               trace_id="c1-h04")
    return registry, lifecycle, evaluation


def _seed_two_cycles(tmp_path: Path) -> tuple[HypothesisRegistry, LifecycleLedger, EvaluationLedger]:
    """Cycle-1 pre-seed + cycle-2 draft approvals (H06 extends H02, H07 references H01)."""
    registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
    # cycle-2: H06 extends the killed ob_imbalance hypothesis (volatility filter)
    first = approve_draft(
        _draft(draft_id="DR-C2-1", source="ob_imbalance", extends_prior="H02",
               provenance=("H02",), description="ob imbalance with volatility filter"),
        registry,
        author_of_record="analyst-1",
    )
    # cycle-2: H07 new direction referencing the cycle-1 passed verdict
    second = approve_draft(
        _draft(draft_id="DR-C2-2", source="ma_crossover", provenance=("H01",),
               description="ma crossover with regime filter"),
        registry,
        author_of_record="analyst-1",
    )
    assert (first.hypothesis_id, second.hypothesis_id) == ("H06", "H07")
    # validate cycle-2 hypotheses (now() events land after CYCLE_START)
    for hyp_id in ("H06", "H07"):
        registry.update_status(hyp_id, "validating", reason_primary="SAMPLE_INSUFFICIENT",
                               evidence="n=120 < 200")
        registry.update_status(hyp_id, "passed", reason_primary="GATE_PASSED",
                               evidence="gate verdict=passed")
        record_validation_evidence(
            evaluation,
            _evidence(hyp_id, ic_mean=0.11, verdict_status="passed", judgment="validated",
                      timestamp="2026-08-03T00:00:00+00:00"),
            trace_id=f"c2-{hyp_id}",
        )
    return registry, lifecycle, evaluation


class TestSplitCycles:
    def test_without_boundary_everything_is_cycle2(self, tmp_path):
        registry, _, _ = _seed_two_cycles(tmp_path)
        cycle1, cycle2 = split_cycles(build_memory_view(registry), None)
        assert cycle1 == []
        assert sorted(m.hypothesis_id for m in cycle2) == ["H01", "H02", "H03", "H04", "H05", "H06", "H07"]

    def test_boundary_splits_by_terminal_timestamp(self, tmp_path):
        registry, _, _ = _seed_two_cycles(tmp_path)
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        assert sorted(m.hypothesis_id for m in cycle1) == ["H01", "H02", "H03", "H04", "H05"]
        assert sorted(m.hypothesis_id for m in cycle2) == ["H06", "H07"]


class TestExitA:
    def test_justified_collision_passes(self, tmp_path):
        registry, _, _ = _seed_two_cycles(tmp_path)
        memories = build_memory_view(registry)
        cycle1, cycle2 = split_cycles(memories, CYCLE_START)
        check = check_exit_a(cycle1, cycle2)
        assert check.ok
        collisions = check.detail["collisions"]
        assert [c["hypothesis_id"] for c in collisions] == ["H06"]
        assert collisions[0]["justification"] == "extends_prior"
        assert collisions[0]["killed_hypothesis_ids"] == ["H02"]

    def test_unexplained_repeat_is_violation(self, tmp_path):
        registry, lifecycle, _ = _seed_two_cycles(tmp_path)
        # a cycle-2 hypothesis repeating a dead (source, regime) without justification
        registry.register(
            AlphaHypothesis(
                hypothesis_id="H08",
                name="unexplained ob repeat",
                source="ob_imbalance",
                expected_direction="long",
                effective_regime="all",
                falsifiable_ic_range=(-0.01, 0.01),
                invalidation_condition="IC below 0.01 for 200+ samples",
                status="backlog",
                description="repeat without extends or override",
            )
        )
        memories = build_memory_view(registry)
        cycle1, cycle2 = split_cycles(memories, CYCLE_START)
        check = check_exit_a(cycle1, cycle2)
        assert not check.ok
        assert "H08" in check.violations
        assert check.detail["collisions"][-1]["justification"] is None
        lifecycle.close()

    def test_human_override_justifies_collision(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        decision = approve_draft(
            _draft(draft_id="DR-C2-3", source="news_sentiment", effective_regime="event_risk",
                   human_override="regime-labelled data fixes prior label noise",
                   provenance=("H05",)),
            registry,
            author_of_record="analyst-1",
        )
        assert decision.hypothesis_id == "H06"
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_a(cycle1, cycle2)
        assert check.ok
        assert check.detail["collisions"][0]["justification"] == "human_override"
        lifecycle.close()

    def test_lineage_extends_justifies_collision(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        decision = approve_draft(
            _draft(
                draft_id="DR-C2-L1",
                source="ob_imbalance",
                lineage=ResearchLineage(
                    basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02"
                ),
            ),
            registry,
            author_of_record="analyst-1",
        )
        assert decision.hypothesis_id == "H06"
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_a(cycle1, cycle2)
        assert check.ok
        assert check.detail["collisions"][0]["justification"] == "extends_prior"
        lifecycle.close()

    def test_lineage_counter_hypothesis_justifies_collision(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        decision = approve_draft(
            _draft(
                draft_id="DR-C2-L2",
                source="ob_imbalance",
                lineage=ResearchLineage(
                    basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H02"
                ),
            ),
            registry,
            author_of_record="analyst-1",
        )
        assert decision.hypothesis_id == "H06"
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_a(cycle1, cycle2)
        assert check.ok
        assert check.detail["collisions"][0]["justification"] == "counter_hypothesis"
        lifecycle.close()

    def test_lineage_override_justifies_collision(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        decision = approve_draft(
            _draft(
                draft_id="DR-C2-L3",
                source="news_sentiment",
                effective_regime="event_risk",
                lineage=ResearchLineage(
                    basis=LineageBasis.OVERRIDE_PRIOR,
                    evidence="regime-labelled data fixes prior label noise",
                ),
            ),
            registry,
            author_of_record="analyst-1",
        )
        assert decision.hypothesis_id == "H06"
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_a(cycle1, cycle2)
        assert check.ok
        assert check.detail["collisions"][0]["justification"] == "human_override"
        lifecycle.close()

    def test_lineage_without_justification_is_violation(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        # NEW_SOURCE lineage on a killed (source, regime) is not a justification
        registry.register(
            AlphaHypothesis(
                hypothesis_id="H08",
                name="repeat with irrelevant lineage",
                source="ob_imbalance",
                expected_direction="long",
                effective_regime="all",
                falsifiable_ic_range=(-0.01, 0.01),
                invalidation_condition="IC below 0.01 for 200+ samples",
                status="backlog",
                description="lineage declared but does not justify the repeat",
            ),
            creation_evidence=json.dumps({"lineage": {"basis": "NEW_SOURCE"}}),
        )
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_a(cycle1, cycle2)
        assert not check.ok
        assert "H08" in check.violations
        lifecycle.close()


class TestExitB:
    def test_all_cycle2_drafts_reference_cycle1_verdicts(self, tmp_path):
        registry, _, _ = _seed_two_cycles(tmp_path)
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_b(cycle1, cycle2)
        assert check.ok
        assert check.detail["cycle1_verdict_ids"] == ["H01", "H02", "H05"]

    def test_draft_without_provenance_is_violation(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        decision = approve_draft(
            _draft(draft_id="DR-C2-4", source="volatility_breakout", description="no references"),
            registry,
            author_of_record="analyst-1",
        )
        assert decision.hypothesis_id == "H06"
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_b(cycle1, cycle2)
        assert not check.ok
        assert "H06" in check.violations
        lifecycle.close()

    def test_builtin_scaffolding_in_cycle2_no_reference_obligation(self, tmp_path):
        """A2 exit audit: builtins registered after cycle_start land in cycle 2
        but are not drafts - M5's reference duty applies to 'cycle-2 drafts'
        only, so scaffolding must not trigger a B violation."""
        lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
        for hid, final, reason in (
            ("H01", "passed", "GATE_PASSED"),
            ("H02", "killed", "IC_BELOW_RANGE"),
        ):
            lifecycle.append(_ev(hid, "", "backlog", "", "initial registration"))
            lifecycle.append(_ev(hid, "backlog", "validating", "SAMPLE_INSUFFICIENT",
                                 "n=210", "2026-08-01T09:00:00+00:00"))
            lifecycle.append(_ev(hid, "validating", final, reason,
                                 "gate verdict", "2026-08-01T10:00:00+00:00"))
        # builtins H03/H04/H05 register NOW (creation timestamp > CYCLE_START)
        registry = HypothesisRegistry(ledger=lifecycle)
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        assert any(m.hypothesis_id in ("H03", "H04", "H05") for m in cycle2)
        check = check_exit_b(cycle1, cycle2)
        assert check.ok
        lifecycle.close()

    def test_extends_prior_counts_as_reference(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        approve_draft(
            _draft(draft_id="DR-C2-5", source="ob_imbalance", extends_prior="H02",
                   provenance=()),  # no explicit provenance, extends_prior only
            registry,
            author_of_record="analyst-1",
        )
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_b(cycle1, cycle2)
        assert check.ok
        lifecycle.close()

    def test_lineage_extends_ref_counts_as_reference(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        approve_draft(
            _draft(
                draft_id="DR-C2-LB1",
                source="ob_imbalance",
                lineage=ResearchLineage(
                    basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02"
                ),
            ),
            registry,
            author_of_record="analyst-1",
        )
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_b(cycle1, cycle2)
        assert check.ok
        lifecycle.close()

    def test_lineage_counter_ref_counts_as_reference(self, tmp_path):
        registry, lifecycle, _ = _seed_cycle1(tmp_path)
        approve_draft(
            _draft(
                draft_id="DR-C2-LB2",
                source="news_sentiment",
                effective_regime="event_risk",
                lineage=ResearchLineage(
                    basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H05"
                ),
            ),
            registry,
            author_of_record="analyst-1",
        )
        cycle1, cycle2 = split_cycles(build_memory_view(registry), CYCLE_START)
        check = check_exit_b(cycle1, cycle2)
        assert check.ok
        lifecycle.close()


class TestExitC:
    def test_complete_chains_pass(self, tmp_path):
        registry, lifecycle, evaluation = _seed_two_cycles(tmp_path)
        cycle1, cycle2 = split_cycles(
            build_memory_view(registry, evaluation_ledger=evaluation), CYCLE_START
        )
        check = check_exit_c(cycle1, cycle2)
        assert check.ok

    def test_killed_without_ic_evidence_is_violation(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path, validate_h05=False)
        cycle1, cycle2 = split_cycles(
            build_memory_view(registry, evaluation_ledger=evaluation), CYCLE_START
        )
        check = check_exit_c(cycle1, cycle2)
        assert not check.ok
        parsed = [json.loads(v) for v in check.violations]
        h05 = next(v for v in parsed if v["hypothesis_id"] == "H05")
        assert "ic" in h05["missing"]
        lifecycle.close()

    def test_untouched_scaffolding_is_excluded(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path, validate_h05=False)
        # H03/H04 are creation-only scaffolding -> not C participants
        check = check_exit_c(
            *split_cycles(build_memory_view(registry, evaluation_ledger=evaluation), CYCLE_START)
        )
        violations = [json.loads(v) for v in check.violations]
        assert all(v["hypothesis_id"] != "H03" for v in violations)
        assert all(v["hypothesis_id"] != "H04" for v in violations)
        lifecycle.close()


class TestExitD:
    def test_queryable_pool_passes(self, tmp_path):
        registry, lifecycle, evaluation = _seed_two_cycles(tmp_path)
        from sigforge.layer7_evolution.alpha.loop import bandit_eligible_pool, build_strategy_candidates

        candidates = build_strategy_candidates(
            build_memory_view(registry, evaluation_ledger=evaluation)
        )
        pool = bandit_eligible_pool(candidates)
        check = check_exit_d(candidates, pool)
        assert check.ok
        assert check.detail["candidate_count"] == 3  # H01, H06, H07
        assert check.detail["pool_count"] == 3

    def test_empty_pool_is_still_queryable(self):
        pool = BanditEligiblePool(candidates=())
        check = check_exit_d([], pool)
        assert check.ok
        assert check.detail["pool_count"] == 0

    def test_arm_flag_guard_detected(self):
        class FakePool:
            def to_dict(self) -> dict:
                return {"is_arms": True, "count": 0}

            @property
            def candidate_ids(self) -> list:
                return []

            def by_hypothesis(self, hypothesis_id: str):
                return None

        check = check_exit_d([], FakePool())
        assert not check.ok
        assert "is_arms_not_false" in check.violations


class TestRunCycleValidation:
    def test_full_exit_gate_passes(self, tmp_path):
        registry, lifecycle, evaluation = _seed_two_cycles(tmp_path)
        report = run_cycle_validation(
            registry, evaluation_ledger=evaluation, cycle_start=CYCLE_START
        )
        assert isinstance(report, CycleValidationReport)
        assert report.passed is True
        assert report.cycle1["passed"] == ["H01"]
        assert report.cycle1["killed"] == ["H02", "H05"]
        assert report.cycle1["backlog"] == ["H03", "H04"]
        assert report.cycle2["passed"] == ["H06", "H07"]
        # cycle-2 demonstrably correlates with cycle-1 memory (exit standard A)
        assert report.check("a_collision_justification").ok
        assert report.check("b_provenance_reference").ok
        assert report.check("c_evidence_chain").ok
        assert report.check("d_allocation_queryable").ok
        assert report.cycle1["death_reasons"] == {
            "IC_BELOW_RANGE": ["H02"],
            "REGIME_MISMATCH": ["H05"],
        }
        lifecycle.close()

    def test_report_flags_unexplained_repeat(self, tmp_path):
        registry, lifecycle, evaluation = _seed_two_cycles(tmp_path)
        registry.register(
            AlphaHypothesis(
                hypothesis_id="H08",
                name="repeat",
                source="ob_imbalance",
                expected_direction="long",
                effective_regime="all",
                falsifiable_ic_range=(-0.01, 0.01),
                invalidation_condition="IC below 0.01 for 200+ samples",
                status="backlog",
                description="unexplained repeat",
            )
        )
        report = run_cycle_validation(
            registry, evaluation_ledger=evaluation, cycle_start=CYCLE_START
        )
        assert report.passed is False
        assert "H08" in report.check("a_collision_justification").violations
        lifecycle.close()

    def test_registry_restore_from_ledger_revives_approved_drafts(self, tmp_path):
        registry, lifecycle, evaluation = _seed_two_cycles(tmp_path)
        lifecycle.close()
        from sigforge.layer7_evolution.alpha.hypothesis_registry import restore_from_ledger

        rebuilt = restore_from_ledger(LifecycleLedger(tmp_path / "alpha_lifecycle.db"))
        ids = sorted(h.hypothesis_id for h in rebuilt.all())
        assert ids == ["H01", "H02", "H03", "H04", "H05", "H06", "H07"]
        h06 = rebuilt.get("H06")
        assert h06 is not None
        assert h06.source == "ob_imbalance"
        assert h06.expected_direction == "long"
        assert h06.effective_regime == "all"
        assert h06.falsifiable_ic_range == (-0.02, 0.02)
        assert h06.status == "passed"  # status replayed from the ledger
        # rebuilt registry supports the full cycle validation again
        report = run_cycle_validation(
            rebuilt, evaluation_ledger=evaluation, cycle_start=CYCLE_START
        )
        assert report.cycle2["passed"] == ["H06", "H07"]
        assert report.passed is True

    def test_cli_cycle_check(self, tmp_path, capsys):
        from sigforge.cli.alpha import cmd_alpha_cycle_check

        registry, lifecycle, evaluation = _seed_two_cycles(tmp_path)
        lifecycle.close()
        ns = argparse.Namespace(
            data_dir=str(tmp_path),
            cycle_start=CYCLE_START,
            eval_db=None,
            json=True,
        )
        assert cmd_alpha_cycle_check(ns) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["passed"] is True
        assert payload["cycle2"]["passed"] == ["H06", "H07"]
        assert [c["name"] for c in payload["checks"]] == [
            "a_collision_justification",
            "b_provenance_reference",
            "c_evidence_chain",
            "d_allocation_queryable",
        ]
class TestExitBVacuousEmptyCycle1:
    """B4 BC-6 (ADR-0504): check_exit_b is vacuous when cycle 1 has no verdicts.

    An empty cycle-1 verdict set imposes no reference obligation on cycle-2
    drafts — previously every cycle-2 hypothesis was flagged, which made the
    first cycle advance (boundary=None) impossible.
    """

    def test_empty_cycle1_is_vacuous_pass(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "life.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        try:
            memories = build_memory_view(registry)
            cycle1, cycle2 = split_cycles(memories, None)  # everything is cycle 2
            check = check_exit_b(cycle1, cycle2)
            assert check.ok
            assert check.violations == ()
            assert check.detail["cycle1_verdict_ids"] == []
        finally:
            lifecycle.close()

    def test_empty_cycle1_full_gate_passes(self, tmp_path):
        # fresh ledger, no boundary: A/C/D already pass; B is the only blocker
        lifecycle = LifecycleLedger(tmp_path / "life2.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        evaluation = EvaluationLedger(tmp_path / "eval2.db")
        try:
            report = run_cycle_validation(
                registry, lifecycle_ledger=lifecycle, evaluation_ledger=evaluation
            )
            assert report.passed is True
            assert report.check("b_provenance_reference").ok
        finally:
            lifecycle.close()
