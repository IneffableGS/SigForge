"""B3-I3: round digest derived accounting (ADR-B3 v0.3 BE-2 / B3-E2)."""
from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.experiment import ExperimentConfig, run_round
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _directive(**overrides) -> ResearchDirective:
    base = dict(
        symbols=["BTC/USDT"],
        sources=["open_interest"],
        contexts=[],
        budget=2,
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


class TestRoundDigest:
    def test_budget_cap_and_summary_fields(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "d")
        try:
            result = run_round(
                directive=_directive(budget=2),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
            )
            assert result.queued <= 2
            assert result.generated == result.filtered + result.queued + result.skipped
            assert result.generated >= 1
            assert isinstance(result.eliminated_reasons, dict)
            for code, count in result.eliminated_reasons.items():
                assert isinstance(code, str) and code
                assert count >= 1
        finally:
            lifecycle.close()

    def test_digest_derived_no_extra_writes(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "w")
        try:
            run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
            )
            # digest/round summary is derived: no evaluation rows, no lifecycle
            # writes beyond builtin registration, no new store types.
            assert evaluation.count() == 0
            assert len(lifecycle.events("H01")) == 1
            assert len(store.all()) == 2  # open_interest long + short candidates
        finally:
            lifecycle.close()

    def test_same_directive_seed_same_batch_id(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "r")
        try:
            a = run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
            )
            b = run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
            )
            assert a.batch_id == b.batch_id
            assert a.queue_ids == b.queue_ids
            assert a.eliminated_reasons == b.eliminated_reasons
        finally:
            lifecycle.close()