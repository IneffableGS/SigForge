"""WP-M5.7: Controlled Config Pipeline — validate → approve → apply / rollback."""

from __future__ import annotations

import pytest

from sigforge.layer4_decision.runtime.flags import resolve_m5_flags
from sigforge.core.config.settings import AiRuntimeSettings
from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore
from sigforge.layer6_memory.facade import MemoryFacade
from sigforge.layer6_memory.layers import MemoryLayer
from sigforge.layer6_memory.schema import MemoryKind
from sigforge.layer7_evolution.controlled_pipeline import (
    ControlledConfigPipeline,
    PipelineError,
)
from sigforge.layer7_evolution.evolution_registry import EvolutionRegistry
from sigforge.layer7_evolution.evolution_update import (
    EvolutionClass,
    EvolutionProposal,
    EvolutionUpdate,
    ProposalKind,
)
from sigforge.layer7_evolution.planner import EvolutionPlanner
from sigforge.layer7_evolution.evaluation_record import (
    EvaluationMetrics,
    EvaluationRecord,
)


def _record() -> EvaluationRecord:
    return EvaluationRecord(
        correlation_id="c1",
        symbol="BTC/USDT",
        metrics=EvaluationMetrics(hit=True, evidence_quality=0.7, aborted=False),
        summary="ok",
    )


def _prod_update(reg: EvolutionRegistry, *, with_semantic: bool = False) -> EvolutionUpdate:
    proposals = [
        EvolutionProposal(
            kind=ProposalKind.WEIGHT_TUNE,
            target="weights",
            payload={"adjustments": {"tech": 0.01}},
            touches_live_config=True,
        )
    ]
    if with_semantic:
        proposals.append(
            EvolutionProposal(
                kind=ProposalKind.SEMANTIC_UPSERT,
                target="strategy_notes",
                payload={"text": "approved lesson"},
            )
        )
    planner = EvolutionPlanner(registry=reg)
    return planner.propose_from_proposals(
        proposals,
        records=[_record()],
        class_=EvolutionClass.PRODUCTION,
    )


def test_activate_flag_alone_forced_off_without_propose():
    state = resolve_m5_flags(
        AiRuntimeSettings(),
        environ={"SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE": "1"},
    )
    assert state.evolution_production_activate is False
    assert "evolution_production_activate" in state.forced_off


def test_cannot_apply_without_approval():
    reg = EvolutionRegistry()
    update = _prod_update(reg)
    pipe = ControlledConfigPipeline(reg, activate_enabled=True)
    pipe.validate(update.version)
    with pytest.raises(PipelineError, match="approv"):
        pipe.apply(update.version)


def test_cannot_short_circuit_propose_to_apply():
    reg = EvolutionRegistry()
    update = _prod_update(reg)
    pipe = ControlledConfigPipeline(reg, activate_enabled=True)
    with pytest.raises(PipelineError, match="validat|approv"):
        pipe.apply(update.version)
    assert reg.active_production_version is None


def test_apply_requires_activate_flag():
    reg = EvolutionRegistry()
    update = _prod_update(reg)
    pipe = ControlledConfigPipeline(reg, activate_enabled=False)
    pipe.validate(update.version)
    pipe.approve(update.version, approver="human-1")
    with pytest.raises(PipelineError, match="activate|PRODUCTION_ACTIVATE|disabled"):
        pipe.apply(update.version)


def test_full_pipeline_sets_production_pointer():
    reg = EvolutionRegistry()
    update = _prod_update(reg)
    pipe = ControlledConfigPipeline(reg, activate_enabled=True)
    pipe.validate(update.version)
    pipe.approve(update.version, approver="human-1")
    result = pipe.apply(update.version)
    assert result.applied is True
    assert reg.active_production_version == update.version


def test_research_cannot_apply_as_production():
    reg = EvolutionRegistry()
    planner = EvolutionPlanner(registry=reg)
    update = planner.propose_from_proposals(
        [
            EvolutionProposal(
                kind=ProposalKind.WEIGHT_TUNE,
                target="weights",
                payload={},
            )
        ],
        records=[_record()],
        class_=EvolutionClass.RESEARCH,
    )
    pipe = ControlledConfigPipeline(reg, activate_enabled=True)
    with pytest.raises(PipelineError, match="PRODUCTION|Research"):
        pipe.validate(update.version)


def test_rollback_moves_pointer_only():
    reg = EvolutionRegistry()
    u1 = _prod_update(reg)
    u2 = _prod_update(reg)
    pipe = ControlledConfigPipeline(reg, activate_enabled=True)
    for u in (u1, u2):
        pipe.validate(u.version)
        pipe.approve(u.version, approver="human-1")
        pipe.apply(u.version)
    assert reg.active_production_version == u2.version
    pipe.rollback(u1.version)
    assert reg.active_production_version == u1.version
    # history preserved
    assert reg.get(u2.version) is not None


@pytest.mark.asyncio
async def test_apply_may_write_semantic_via_evolution_role():
    reg = EvolutionRegistry()
    update = _prod_update(reg, with_semantic=True)
    store = InMemoryMemoryStore()
    facade = MemoryFacade(store)
    pipe = ControlledConfigPipeline(
        reg, activate_enabled=True, memory_facade=facade
    )
    pipe.validate(update.version)
    pipe.approve(update.version, approver="human-1")
    await pipe.apply_async(update.version)
    docs = await facade.query(
        MemoryLayer.SEMANTIC,
        "approved",
        caller_role="evaluation",
        session_id="s1",
    )
    assert any(d.kind is MemoryKind.LONG or "lesson" in d.text for d in docs)
