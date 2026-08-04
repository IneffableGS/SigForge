"""B2-I7: collision_view() query primitive (ADR-B2 BD-8 #5).

Covers: byte-identical parity with cycle.check_exit_a / split_cycles (M5
assertion semantics never drift), justified collisions (extends / override),
single-cycle degenerate mode, unjustified repeat -> violation, empty graph.
"""

import time

import pytest

from sigforge.layer7_evolution.alpha.cycle import check_exit_a, split_cycles
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, collision_view
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage
from sigforge.layer7_evolution.alpha.memory import build_memory_view


def _draft(
    draft_id: str,
    source: str,
    *,
    context: str = "",
    lineage: ResearchLineage | None = None,
    extends_prior: str | None = None,
) -> DraftHypothesis:
    return DraftHypothesis(
        draft_id=draft_id,
        source=source,
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description=draft_id,
        name=draft_id,
        rationale="b2 collisions fixture",
        author_of_record="b2-test",
        symbol="BTC/USDT",
        provenance=("B2-FIXTURE",),
        context=context,
        lineage=lineage,
        extends_prior=extends_prior,
    )


@pytest.fixture
def graph_with_start(tmp_path):
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)

    def kill(hid: str, reason: str) -> None:
        registry.update_status(
            hid, "validating", reason_primary="SAMPLE_INSUFFICIENT",
            evidence="validation started",
        )
        registry.update_status(
            hid, "killed", reason_primary=reason, evidence="gate verdict=killed",
        )

    kill("H02", "IC_BELOW_RANGE")
    kill("H05", "REGIME_MISMATCH")
    time.sleep(0.01)  # guarantee kill timestamps < approval timestamps

    def approve(draft: DraftHypothesis) -> str:
        decision = approve_draft(draft, registry, author_of_record="b2-test")
        assert decision.action == "approved", decision
        assert decision.hypothesis_id is not None
        return decision.hypothesis_id

    h06 = approve(_draft("DR-H06", "ob_imbalance", extends_prior="H02"))
    h08 = approve(_draft(
        "DR-H08", "ob_imbalance", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02",
                                evidence="vol filter"),
    ))
    h10 = approve(_draft(
        "DR-H10", "ob_imbalance",
        lineage=ResearchLineage(basis=LineageBasis.OVERRIDE_PRIOR, ref_hypothesis_id="H02",
                                evidence="human veto"),
    ))

    cycle_start = lifecycle.events(h06)[0].timestamp
    g = build_graph(registry, lifecycle_ledger=lifecycle)
    lifecycle.close()
    return g, cycle_start, {"h06": h06, "h08": h08, "h10": h10}


@pytest.fixture
def violation_graph(tmp_path):
    """An ob_imbalance approval that predates the H02 kill in the memory view.

    The draft is approved against a stale pre-kill memory snapshot, so it
    carries no lineage justification while colliding with the now-killed H02.
    """
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    pre_kill_memories = build_memory_view(registry)

    registry.update_status(
        "H02", "validating", reason_primary="SAMPLE_INSUFFICIENT",
        evidence="validation started",
    )
    registry.update_status(
        "H02", "killed", reason_primary="IC_BELOW_RANGE", evidence="gate verdict=killed",
    )
    time.sleep(0.01)

    decision = approve_draft(
        _draft("DR-X", "ob_imbalance"),
        registry, memories=pre_kill_memories, author_of_record="b2-test",
    )
    assert decision.action == "approved", decision
    assert decision.hypothesis_id is not None
    cycle_start = lifecycle.events(decision.hypothesis_id)[0].timestamp

    g = build_graph(registry, lifecycle_ledger=lifecycle)
    lifecycle.close()
    return g, cycle_start


def _direct_view(g, cycle_start: str | None) -> dict:
    cycle1, cycle2 = split_cycles(list(g.memories), cycle_start)
    direct = check_exit_a(cycle1, cycle2)
    return {
        "ok": direct.ok,
        "collisions": direct.detail.get("collisions", []),
        "violations": list(direct.violations),
    }


def test_parity_with_check_exit_a(graph_with_start):
    g, cycle_start, _ = graph_with_start
    assert collision_view(g, cycle_start=cycle_start) == _direct_view(g, cycle_start)


def test_justified_collisions(graph_with_start):
    g, cycle_start, ids = graph_with_start
    view = collision_view(g, cycle_start=cycle_start)
    assert view["ok"] is True
    assert view["violations"] == []
    by_id = {c["hypothesis_id"]: c for c in view["collisions"]}
    assert set(by_id) == {ids["h06"], ids["h08"], ids["h10"]}
    assert by_id[ids["h06"]]["justification"] == "extends_prior"
    assert by_id[ids["h08"]]["justification"] == "extends_prior"
    assert by_id[ids["h10"]]["justification"] == "human_override"
    assert by_id[ids["h06"]]["killed_hypothesis_ids"] == ["H02"]


def test_no_boundary_single_cycle_degenerate(graph_with_start):
    g, _, _ = graph_with_start
    view = collision_view(g)  # cycle_start=None -> everything is cycle 2
    assert view["ok"] is True
    assert view["collisions"] == []
    assert view["violations"] == []


def test_unjustified_repeat_is_violation(violation_graph):
    g, cycle_start = violation_graph
    view = collision_view(g, cycle_start=cycle_start)
    assert view["ok"] is False
    assert view["violations"] == ["H06"]
    h06 = next(c for c in view["collisions"] if c["hypothesis_id"] == "H06")
    assert h06["justification"] is None


def test_empty_graph_no_collisions(tmp_path):
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    g = build_graph(registry, lifecycle_ledger=lifecycle)
    view = collision_view(g)
    assert view == {"ok": True, "collisions": [], "violations": []}
    lifecycle.close()
