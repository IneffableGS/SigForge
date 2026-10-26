"""B3-I4: experimenter idempotency / replay / resume (ADR-B3 v0.3 BE-6 / B3-E3)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.a2_exit_gate import RETURNS

from dataclasses import replace

from sigforge.layer7_evolution.alpha.draft import DraftStore, approve_draft, reject_draft
from sigforge.layer7_evolution.alpha.lineage import ProvenanceRef
from sigforge.layer7_evolution.alpha.experiment import (
    ExperimentConfig,
    resume_state,
    run_round,
)
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import run_validation
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import build_memory_view
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy

# Flow and parity tests on per-period scorecards (injected ICs carry no sampling
# frequency, so annualization is UNKNOWN): pin the pre-HG-OI02-1026 basis.
_PER_PERIOD = ValidationPolicy(risk_metric_basis="per_period")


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


def _approve(registry):
    def cb(draft):
        return approve_draft(
            draft, registry, memories=build_memory_view(registry), author_of_record="reviewer"
        )

    return cb


def _injected_validate_hook(registry, evaluation):
    """Injected Measurement Evidence hook (ADR-0511): fixed-seed IC injection
    via run_validation, preserving the deterministic replay semantics."""

    def hook(hypothesis):
        direction = hypothesis.expected_direction
        ics = _ics(11, mean=0.10 if direction == "long" else -0.10)
        return run_validation(
            registry, evaluation,
            hypothesis_id=hypothesis.hypothesis_id,
            source_spec=SourceSpec.for_factor(hypothesis.source),
            window_returns=RETURNS,
            ics=ics,
            regime=hypothesis.effective_regime,
            policy=_PER_PERIOD,
        )

    return hook


def _run_kwargs(*, registry, evaluation, store, **overrides):
    kwargs = dict(
        directive=_directive(),
        registry=registry,
        evaluation=evaluation,
        config=ExperimentConfig(),
        store=store,
        cycle_id="B3C-1",
        seed=7,
    )
    kwargs.update(overrides)
    return kwargs


class TestResumeState:
    def test_resume_state_after_queue_stop(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "rs")
        try:
            r = run_round(**_run_kwargs(registry=registry, evaluation=evaluation, store=store))
            state = resume_state(registry, store)
            assert state["pending_queue"] == r.queue_ids
            assert set(state["approved"]) == {"H01", "H02", "H03", "H04", "H05"}
            assert state["terminal"] == []
            assert state["validating"] == []
        finally:
            lifecycle.close()

    def test_resume_state_after_full_cycle(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "rs2")
        try:
            r = run_round(
                **_run_kwargs(
                    registry=registry,
                    evaluation=evaluation,
                    store=store,
                    approval_callback=_approve(registry),
                )
            )
            run_round(
                **_run_kwargs(
                    registry=registry,
                    evaluation=evaluation,
                    store=store,
                    validate_hook=_injected_validate_hook(registry, evaluation),
                )
            )
            state = resume_state(registry, store)
            assert sorted(state["approved"]) == ["H01", "H02", "H03", "H04", "H05", *r.approved_ids]
            # production semantics: the snapshot validation round also validates
            # untouched builtin backlog, so terminal includes more than the two
            # approved drafts; the approved ones must be terminal.
            assert all(h in state["terminal"] for h in r.approved_ids)
            assert state["pending_queue"] == r.queue_ids  # store keeps queue; removal is the approve CLI's job
        finally:
            lifecycle.close()


class TestReplayResume:
    def test_resume_after_full_cycle_no_duplicate_writes(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "rr")
        try:
            approve_kwargs = _run_kwargs(
                registry=registry,
                evaluation=evaluation,
                store=store,
                approval_callback=_approve(registry),
            )
            r1 = run_round(**approve_kwargs)
            assert r1.skipped == 0
            assert len(r1.approved_ids) == r1.queued == 2
            # mirror the approve CLI: approved drafts leave the store
            for d in store.all():
                store.remove(d.draft_id)
            # validation round: round-start snapshot validates the approved backlog
            hook_kwargs = _run_kwargs(
                registry=registry,
                evaluation=evaluation,
                store=store,
                validate_hook=_injected_validate_hook(registry, evaluation),
            )
            run_round(**hook_kwargs)
            rows_before = sum(len(lifecycle.events(h.hypothesis_id)) for h in registry.all())
            eval_before = evaluation.count()

            r2 = run_round(**hook_kwargs)
            # memory-driven generation: the source is now known -> zero candidates,
            # zero writes (BE-6: resume never duplicates Ledger rows).
            assert r2.generated == 0
            assert r2.approved_ids == ()
            assert r2.validated_ids == ()
            assert r2.queued == 0
            rows_after = sum(len(lifecycle.events(h.hypothesis_id)) for h in registry.all())
            assert rows_after == rows_before
            assert evaluation.count() == eval_before
            assert len(store.all()) == 0
        finally:
            lifecycle.close()

    def test_deferred_draft_resumes_from_queue(self, tmp_path: Path):
        lifecycle, registry, evaluation, store = _env(tmp_path, "rr2")
        try:
            # round 1: human approves the LONG draft, defers the SHORT one
            # (reject_draft = governance "skip", no Ledger write; the deferred
            # draft stays PENDING in the queue for a later approval).
            def human_governance(draft):
                if draft.expected_direction == "long":
                    return approve_draft(
                        draft, registry, memories=build_memory_view(registry),
                        author_of_record="reviewer",
                    )
                return reject_draft(draft, reason="human governance: deferred")

            kwargs = _run_kwargs(
                registry=registry,
                evaluation=evaluation,
                store=store,
                approval_callback=human_governance,
            )
            r1 = run_round(**kwargs)
            # validation round validates the approved long draft
            run_round(
                **_run_kwargs(
                    registry=registry,
                    evaluation=evaluation,
                    store=store,
                    validate_hook=_injected_validate_hook(registry, evaluation),
                )
            )
            assert len(r1.approved_ids) == 1  # long only
            # mirror the approve CLI: the approved draft leaves the store
            hid = r1.approved_ids[0]
            h = registry.get(hid)
            contract = (h.source, h.expected_direction, h.effective_regime, h.falsifiable_ic_range, h.invalidation_condition)
            for d in store.all():
                if (
                    d.source,
                    d.expected_direction,
                    d.effective_regime,
                    d.falsifiable_ic_range,
                    d.invalidation_condition,
                ) == contract:
                    store.remove(d.draft_id)

            # resume state is derived purely from Ledger + DraftStore
            state = resume_state(registry, store)
            assert hid in state["approved"]
            assert hid in state["terminal"]
            assert len(state["pending_queue"]) == 1  # the deferred short draft

            # resume: operator approves the deferred draft from the queue
            pending = store.load(state["pending_queue"][0])
            assert pending is not None
            # ADR-0512: NEW_SOURCE approval requires a locatable human
            # provenance once cycle-1 verdicts exist (cycle-2 semantics).
            if pending.lineage and pending.lineage.basis.value == "NEW_SOURCE":
                h02_events = lifecycle.events("H02")
                h02_ts = h02_events[-1].timestamp if h02_events else "2026-08-04T00:00:00+00:00"
                pending = replace(
                    pending,
                    human_approved_provenance=(
                        ProvenanceRef(
                            cycle_id="B3C-1", hypothesis_id="H02", verdict="passed",
                            decision_reference=f"terminal:H02:{h02_ts}",
                        ),
                    ),
                )
            decision = approve_draft(
                pending, registry, memories=build_memory_view(registry),
                author_of_record="reviewer",
            )
            assert decision.action == "approved" and decision.hypothesis_id
            run_validation(
                registry, evaluation, hypothesis_id=decision.hypothesis_id,
                source_spec=SourceSpec.for_factor(registry.get(decision.hypothesis_id).source),  # type: ignore[union-attr]
                window_returns=RETURNS, ics=_ics(12, mean=-0.10),
                policy=_PER_PERIOD,
            )
            assert registry.get(decision.hypothesis_id).status == "passed"
            # the validation round also validated builtin backlog, so evidence
            # count includes builtins; the approved draft's evidence must exist
            rows = [r for r in evaluation.by_kind("alpha_validation")
                    if r["payload"].get("hypothesis_id") == decision.hypothesis_id]
            assert len(rows) >= 1
        finally:
            lifecycle.close()