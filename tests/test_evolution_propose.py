"""WP-M5.6: Evolution Planner — propose only; no live config write (C-M5-12/14/23)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from sigforge.layer7_evolution.evaluation_record import (
    EvaluationMetrics,
    EvaluationRecord,
    evaluation_meets_production_gate,
)
from sigforge.layer7_evolution.evolution_registry import EvolutionRegistry
from sigforge.layer7_evolution.evolution_update import (
    EvolutionClass,
    EvolutionProposal,
    ProposalKind,
)
from sigforge.layer7_evolution.planner import EvolutionPlanner, ProposalRejected
from sigforge.layer7_evolution.schema import AgentAttribution, ConfigPatch, Evaluation


def _eval_record(*, evidence: float = 0.6, aborted: bool = False) -> EvaluationRecord:
    return EvaluationRecord(
        correlation_id="c1",
        symbol="BTC/USDT",
        metrics=EvaluationMetrics(
            evidence_quality=evidence,
            hit=True,
            aborted=aborted,
        ),
        summary="ok",
    )


def _legacy_eval() -> Evaluation:
    return Evaluation(
        trace_id="t1",
        symbol="BTC/USDT",
        hit=True,
        pnl_pct=0.01,
        success=True,
        agent_attributions=[
            AgentAttribution(
                agent_id="tech",
                aligned_trades=2,
                aligned_wins=2,
                contribution_score=0.5,
            )
        ],
        summary="win",
    )


def test_propose_does_not_write_config_file(tmp_path: Path):
    weights = {
        "ranging": {"tech": 0.25, "flow": 0.25, "macro": 0.25, "sentiment": 0.25},
        "trending": {"tech": 0.4, "flow": 0.2, "macro": 0.2, "sentiment": 0.2},
    }
    path = tmp_path / "sigforge_regime_weights.yaml"
    path.write_text(yaml.safe_dump(weights), encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    reg = EvolutionRegistry()
    planner = EvolutionPlanner(registry=reg, config_dir=tmp_path)
    update = planner.propose(
        evaluations=[_legacy_eval()],
        records=[_eval_record()],
        regime="ranging",
        class_=EvolutionClass.RESEARCH,
    )
    assert update.version
    assert update.dry_run is True
    assert path.read_text(encoding="utf-8") == before
    assert reg.get(update.version) is not None


def test_config_patch_adapter_to_proposal():
    patch = ConfigPatch(
        regime="ranging",
        adjustments={"tech": 0.05},
        dry_run=True,
        message="preview",
    )
    proposal = EvolutionPlanner.patch_to_proposal(patch)
    assert proposal.kind is ProposalKind.WEIGHT_TUNE
    assert proposal.touches_live_config is True
    assert proposal.touches_hard_risk is False
    assert proposal.touches_approval_or_oms is False


def test_reject_proposal_that_touches_oms_or_approval():
    reg = EvolutionRegistry()
    planner = EvolutionPlanner(registry=reg)
    bad = EvolutionProposal(
        kind=ProposalKind.LIVE_CONFIG_SUGGEST,
        target="oms",
        payload={},
        touches_approval_or_oms=True,
    )
    with pytest.raises(ProposalRejected, match="approval|oms|OMS"):
        planner.propose_from_proposals(
            [bad],
            records=[_eval_record()],
            class_=EvolutionClass.RESEARCH,
        )


def test_production_propose_requires_evaluation_gate():
    reg = EvolutionRegistry()
    planner = EvolutionPlanner(registry=reg)
    empty = EvaluationRecord(
        correlation_id="c1",
        symbol="BTC/USDT",
        metrics=EvaluationMetrics(),
        summary="empty",
    )
    with pytest.raises(ProposalRejected, match="Evaluation Gate|production|quality"):
        planner.propose(
            evaluations=[_legacy_eval()],
            records=[empty],
            class_=EvolutionClass.PRODUCTION,
        )


def test_production_propose_with_gate_ok_still_dry_run_no_activate():
    """C-M5-23: propose ≠ activate; optimizer_auto_apply must not activate."""
    reg = EvolutionRegistry()
    planner = EvolutionPlanner(registry=reg)
    # empty evidence_quality but hit set — gate ok via hit
    record = EvaluationRecord(
        correlation_id="c1",
        symbol="BTC/USDT",
        metrics=EvaluationMetrics(hit=True, evidence_quality=0.5, aborted=False),
        summary="ok",
    )
    assert evaluation_meets_production_gate(record)
    update = planner.propose(
        evaluations=[_legacy_eval()],
        records=[record],
        class_=EvolutionClass.PRODUCTION,
        optimizer_auto_apply=True,  # must NOT become Activate
    )
    assert update.class_ is EvolutionClass.PRODUCTION
    assert update.dry_run is True
    assert update.requires_human_ack is True
    assert reg.active_production_version is None  # never auto-activated


def test_hard_risk_suggest_cannot_silently_apply():
    reg = EvolutionRegistry()
    planner = EvolutionPlanner(registry=reg)
    prop = EvolutionProposal(
        kind=ProposalKind.RISK_RULE_SUGGEST,
        target="hard_risk",
        payload={"max_dd": 0.1},
        touches_hard_risk=True,
        touches_live_config=False,
    )
    update = planner.propose_from_proposals(
        [prop],
        records=[_eval_record()],
        class_=EvolutionClass.PRODUCTION,
    )
    assert update.requires_human_ack is True
    assert update.dry_run is True
    assert reg.active_production_version is None


@pytest.mark.asyncio
async def test_service_propose_flag_skips_live_optimizer_write(tmp_path: Path):
    from sigforge.core.events.base import Event
    from sigforge.core.events.catalog import EventType
    from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore
    from sigforge.layer7_evolution.schema import TradeOutcome
    from sigforge.layer7_evolution.service import EvolutionService

    weights = {
        "ranging": {"tech": 0.25, "flow": 0.25, "macro": 0.25, "sentiment": 0.25},
    }
    (tmp_path / "sigforge_regime_weights.yaml").write_text(
        yaml.safe_dump(weights), encoding="utf-8"
    )
    before = (tmp_path / "sigforge_regime_weights.yaml").read_text(encoding="utf-8")

    svc = EvolutionService(
        memory=InMemoryMemoryStore(),
        config_dir=str(tmp_path),
        optimizer_auto_apply=True,  # legacy would write; flag must block
        optimizer_dry_run=False,
        optimizer_min_trades=1,
        agent_evaluation_enabled=True,
        evolution_propose_enabled=True,
    )
    outcome = TradeOutcome(
        trace_id="t-prop",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.02,
        agent_votes={"tech": {"bias": "long", "confidence": 0.9}},
        regime="ranging",
    )
    await svc.handle_outcome(
        Event(
            event_type=EventType.OUTCOME,
            trace_id="t-prop",
            source="test",
            payload=outcome.model_dump(mode="json"),
        )
    )
    after = (tmp_path / "sigforge_regime_weights.yaml").read_text(encoding="utf-8")
    assert after == before
    assert svc.last_evolution_update is not None
    assert svc.last_evolution_update.dry_run is True
    assert svc.evolution_registry.get(svc.last_evolution_update.version) is not None


def test_planner_dry_run_probabilistic_when_flag_on(tmp_path: Path):
    weights = {
        "ranging": {"tech": 0.25, "flow": 0.25, "macro": 0.25, "sentiment": 0.25},
        "trending": {"tech": 0.4, "flow": 0.2, "macro": 0.2, "sentiment": 0.2},
    }
    path = tmp_path / "sigforge_regime_weights.yaml"
    path.write_text(yaml.safe_dump(weights), encoding="utf-8")

    from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer

    reg = EvolutionRegistry()
    optimizer = RegimeWeightOptimizer(config_dir=tmp_path, min_trades=1, use_probabilities=True)
    planner = EvolutionPlanner(registry=reg, config_dir=tmp_path, min_trades=1)
    planner._optimizer = optimizer  # inject flag-enabled optimizer

    ev = Evaluation(
        trace_id="t1",
        symbol="BTC/USDT",
        hit=True,
        pnl_pct=0.01,
        success=True,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_attributions=[
            AgentAttribution(
                agent_id="tech",
                aligned_trades=2,
                aligned_wins=2,
                contribution_score=0.5,
                regime="trending",
            )
        ],
        summary="win",
    )
    patch = planner._dry_run_patch_sync([ev], regime="trending")
    assert patch.regime != "trending" or "probability" in patch.message.lower()
