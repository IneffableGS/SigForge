"""B3-I6: schedule gates + cycle id (ADR-B3 v0.3 BE-3 / BE-4, BF-1 方案 A / B3-E4)."""
from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.experiment import (
    ExperimentConfig,
    check_cycle_monotonic,
    evaluate_schedule,
    run_experiment,
    validate_cycle_id,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _directive(**overrides) -> ResearchDirective:
    base = dict(
        symbols=["BTC/USDT"],
        sources=["open_interest"],
        contexts=[],
        budget=3,
        reference_cycle="B3C-1",
    )
    base.update(overrides)
    return ResearchDirective(**base)


def _env(tmp_path: Path, tag: str):
    lifecycle = LifecycleLedger(tmp_path / f"life_{tag}.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(tmp_path / f"eval_{tag}.db")
    store = DraftStore(tmp_path / f"drafts_{tag}.json")
    return lifecycle, registry, evaluation, store


class TestCycleId:
    def test_format_enforced(self):
        assert validate_cycle_id("B3C-1") == 1
        assert validate_cycle_id("B3C-42") == 42
        for bad in ("B3C-x", "B3C-", "B1-EXIT", "B3C--1", "", "B3C-1.5"):
            with pytest.raises(ValueError):
                validate_cycle_id(bad)

    def test_monotonic_advisory_never_blocks(self):
        assert check_cycle_monotonic("B3C-2", floor_n=2) is not None
        assert check_cycle_monotonic("B3C-3", floor_n=2) is None
        assert check_cycle_monotonic("B3C-1") is None
        assert check_cycle_monotonic("B3C-1", floor_n=1).startswith("cycle B3C-1")


class TestScheduleGate:
    def test_concurrency_reject(self):
        v = evaluate_schedule(ExperimentConfig(), active_runs=1)
        assert v.passed is False
        assert "concurrency" in v.reason

    def test_frequency_reject(self):
        cfg = ExperimentConfig(min_interval_seconds=60)
        v = evaluate_schedule(
            cfg, last_run_at="2026-08-04T00:00:00+00:00", now="2026-08-04T00:00:30+00:00"
        )
        assert v.passed is False
        assert "frequency" in v.reason

    def test_frequency_pass_after_interval(self):
        cfg = ExperimentConfig(min_interval_seconds=60)
        v = evaluate_schedule(
            cfg, last_run_at="2026-08-04T00:00:00+00:00", now="2026-08-04T00:01:00+00:00"
        )
        assert v.passed is True

    def test_zero_interval_always_passes(self):
        v = evaluate_schedule(
            ExperimentConfig(),
            last_run_at="2026-08-04T00:00:00+00:00",
            now="2026-08-04T00:00:01+00:00",
        )
        assert v.passed is True

    def test_pure_deterministic(self):
        cfg = ExperimentConfig(min_interval_seconds=3600)
        a = evaluate_schedule(
            cfg, last_run_at="2026-08-04T00:00:00+00:00", now="2026-08-04T00:00:30+00:00"
        )
        b = evaluate_schedule(
            cfg, last_run_at="2026-08-04T00:00:00+00:00", now="2026-08-04T00:00:30+00:00"
        )
        assert a == b


class TestRunExperiment:
    def test_schedule_rejection_zero_side_effects(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "se")
        try:
            result = run_experiment(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
                active_runs=1,
            )
            assert result.rounds == ()
            assert result.schedule["passed"] is False
            assert evaluation.count() == 0
            assert len(lifecycle.events("H01")) == 1
            assert len(store.all()) == 0
        finally:
            lifecycle.close()

    def test_multi_round_same_batch_and_floor_warning(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "mr")
        try:
            result = run_experiment(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(max_rounds=2),
                store=store,
                cycle_id="B3C-1",
                seed=7,
                cycle_floor=1,
            )
            assert len(result.rounds) == 2
            assert any("monotonic" in w for w in result.warnings)
            assert result.rounds[1].queue_ids == result.rounds[0].queue_ids
            assert result.rounds[1].eliminated_reasons == result.rounds[0].eliminated_reasons
            assert len(store.all()) == 2  # idempotent overwrite, no duplication
        finally:
            lifecycle.close()

    def test_invalid_cycle_id_rejected_before_writes(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "cid")
        try:
            with pytest.raises(ValueError):
                run_experiment(
                    directive=_directive(),
                    registry=registry,
                    evaluation=evaluation,
                    config=ExperimentConfig(),
                    store=store,
                    cycle_id="B1-EXIT",
                    seed=7,
                )
            assert evaluation.count() == 0
            assert len(store.all()) == 0
        finally:
            lifecycle.close()