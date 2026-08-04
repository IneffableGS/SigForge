"""B3-I2: experimenter single-round orchestration (ADR-B3 v0.3 BE-1 / BE-5 / B3-E1)."""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

import numpy as np
import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.a2_exit_gate import RETURNS

from sigforge.layer7_evolution.alpha.draft import DraftStore, approve_draft
from sigforge.layer7_evolution.alpha.experiment import (
    ExperimentConfig,
    RoundResult,
    run_round,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import build_memory_view, cycle_digest, cycle_start_from_memories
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


def _ics(seed: int, mean: float = 0.10, std: float = 0.008, n: int = 250) -> list[float]:
    return [float(x) for x in np.random.default_rng(seed).normal(mean, std, n)]


def _direction_aware_ics(registry, seed: int = 11):
    def provider(hypothesis_id: str) -> list[float]:
        direction = registry.get(hypothesis_id).expected_direction
        mean = 0.10 if direction == "long" else -0.10
        return _ics(seed, mean=mean)

    return provider


class TestRoundStopsAtQueue:
    def test_no_approval_callback_stops_at_queue(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "q")
        try:
            result = run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
            )
            assert isinstance(result, RoundResult)
            assert result.approved_ids == ()
            assert result.validated_ids == ()
            # store holds every generated draft (survivors + eliminated), zero evaluation writes
            assert result.generated == len(store.all())
            assert evaluation.count() == 0
            assert len(lifecycle.events("H01")) == 1  # builtin creation only
        finally:
            lifecycle.close()

    def test_machine_path_never_calls_approve_draft(self):
        import sigforge.layer7_evolution.alpha.experiment as exp

        src = inspect.getsource(exp)
        assert "approve_draft(" not in src  # never invoked
        assert "import approve_draft" not in src  # never imported


class TestRoundFullCycle:
    def test_approval_injection_then_auto_validate(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "full")
        try:
            def approve(draft):
                return approve_draft(
                    draft, registry,
                    memories=build_memory_view(registry),
                    author_of_record="reviewer",
                )

            result = run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
                approval_callback=approve,
                ics_provider=_direction_aware_ics(registry),
                window_returns=RETURNS,
            )
            assert result.queued >= 1
            assert len(result.approved_ids) == result.queued  # every queued draft approved
            assert result.validated_ids == result.approved_ids
            for hid in result.approved_ids:
                assert registry.get(hid).status == "passed"
                # creation -> validating -> passed
                events = [(e.from_status, e.to_status) for e in lifecycle.events(hid)]
                assert events == [("", "backlog"), ("backlog", "validating"), ("validating", "passed")]
            assert evaluation.count() == len(result.approved_ids)
            assert sorted(result.digest["passed"]) == sorted(result.approved_ids)
        finally:
            lifecycle.close()

    def test_callback_without_ics_provider_raises(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "noics")
        try:
            with pytest.raises(ValueError):
                run_round(
                    directive=_directive(),
                    registry=registry,
                    evaluation=evaluation,
                    config=ExperimentConfig(),
                    store=store,
                    cycle_id="B3C-1",
                    seed=7,
                    approval_callback=lambda d: approve_draft(d, registry, author_of_record="reviewer"),
                )
        finally:
            lifecycle.close()
class TestCycleStartDerivation:
    """B3-I6: cycle_start derived from the Ledger's last terminal event (BE-4).

    No terminal events -> None -> M5 single-cycle degradation (all backlog is
    the current cycle). After a full approved+validated round, the digest is
    scoped to the current cycle: pre-cycle builtin backlog is excluded.
    """

    def test_no_terminal_events_all_current_cycle(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "cs0")
        try:
            result = run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
            )
            assert result.digest["cycle_start"] is None
            assert "H01" in result.digest["backlog"]  # all backlog counts as current cycle
        finally:
            lifecycle.close()

    def test_boundary_derived_from_last_terminal_event(self, tmp_path: Path):
        # after a full cycle the boundary is the latest terminal event; the next
        # cycle's digest excludes the previous cycle entirely (M5 semantics).
        lifecycle, registry, evaluation, store = _env(tmp_path, "cs1")
        try:
            run_round(
                directive=_directive(),
                registry=registry,
                evaluation=evaluation,
                config=ExperimentConfig(),
                store=store,
                cycle_id="B3C-1",
                seed=7,
                approval_callback=lambda d: approve_draft(
                    d, registry, memories=build_memory_view(registry), author_of_record="reviewer"
                ),
                ics_provider=_direction_aware_ics(registry),
                window_returns=RETURNS,
            )
            memories = build_memory_view(registry)
            boundary = cycle_start_from_memories(memories)
            h07 = next(m for m in memories if m.hypothesis_id == "H07")
            assert boundary == h07.lifecycle[-1].timestamp

            # inclusive boundary (cycle_digest: terminal at/after counts):
            # everything strictly before the boundary is excluded; the single
            # latest prior-cycle hypothesis (terminal == boundary) remains
            # visible ? the frozen "last terminal event" derivation's inherent
            # one-item overlap (ADR-B3 v0.3 BE-4).
            next_digest = cycle_digest(memories, cycle_start=boundary)
            assert next_digest["passed"] == ["H07"]
            assert "H06" not in next_digest["passed"]
            assert next_digest["killed"] == []
            assert next_digest["backlog"] == []
        finally:
            lifecycle.close()
