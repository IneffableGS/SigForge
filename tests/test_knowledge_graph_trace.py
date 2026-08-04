"""B2-I4: lineage_trace() query primitive (ADR-B2 BD-4).

Covers: single-hop flat fallback, single-hop structured lineage, edge types
(EXTENDS / COUNTERS / OVERRIDES), multi-hop BFS, unknown provenance, unknown
id, and cycle detection. The cycle case is assembled by hand because the real
ledger pipeline assigns sequential ids and cannot produce a cycle.
"""

import pytest

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis, HypothesisRegistry
from sigforge.layer7_evolution.alpha.knowledge_graph import (
    EDGE_COUNTERS,
    EDGE_EXTENDS,
    EDGE_OVERRIDES,
    GraphEdge,
    KnowledgeGraph,
    build_graph,
    lineage_trace,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage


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
        rationale="b2 trace fixture",
        author_of_record="b2-test",
        symbol="BTC/USDT",
        provenance=("B2-FIXTURE",),
        context=context,
        lineage=lineage,
        extends_prior=extends_prior,
    )


@pytest.fixture
def graph(tmp_path):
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

    def approve(draft: DraftHypothesis) -> str:
        decision = approve_draft(draft, registry, author_of_record="b2-test")
        assert decision.action == "approved", decision
        assert decision.hypothesis_id is not None
        return decision.hypothesis_id

    h06 = approve(_draft("DR-H06", "ob_imbalance", extends_prior="H02"))  # flat fallback
    approve(_draft("DR-H07", "open_interest"))                             # no lineage at all
    h08 = approve(_draft(
        "DR-H08", "ob_imbalance", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02",
                                evidence="vol filter"),
    ))
    h09 = approve(_draft(
        "DR-H09", "funding_zscore", context="event_risk",
        lineage=ResearchLineage(basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H05",
                                evidence="counter event-risk kill"),
    ))
    h10 = approve(_draft(
        "DR-H10", "ob_imbalance",
        lineage=ResearchLineage(basis=LineageBasis.OVERRIDE_PRIOR, ref_hypothesis_id="H02",
                                evidence="human veto"),
    ))
    h14 = approve(_draft(
        "DR-H14", "funding_zscore",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id=h06,
                                evidence="chain probe"),
    ))  # h14 -> h06 -> H02 multi-hop chain

    g = build_graph(registry, lifecycle_ledger=lifecycle)
    lifecycle.close()
    return g, {"h06": h06, "h08": h08, "h09": h09, "h10": h10, "h14": h14}


def _ids(hops: list[dict]) -> list[str]:
    return [h["hypothesis_id"] for h in hops]


def test_flat_single_hop(graph):
    g, ids = graph
    trace = lineage_trace(g, ids["h06"])
    assert trace["lineage_provenance"] == "flat"
    assert _ids(trace["upstream"]) == ["H02"]
    assert trace["upstream"][0]["hop"] == 1
    assert trace["upstream"][0]["edge_type"] == EDGE_EXTENDS
    assert trace["upstream"][0]["basis"] is None  # flat evidence has no basis
    assert trace["cycle_detected"] is False
    # downstream: h14 extends h06
    assert ids["h14"] in _ids(trace["downstream"])


def test_lineage_single_hop(graph):
    g, ids = graph
    trace = lineage_trace(g, ids["h08"])
    assert trace["lineage_provenance"] == "lineage"
    assert _ids(trace["upstream"]) == ["H02"]
    assert trace["upstream"][0]["edge_type"] == EDGE_EXTENDS
    assert trace["upstream"][0]["basis"] == "EXTENDS_PRIOR"
    assert trace["upstream"][0]["provenance"]["source"] == "lineage"


def test_counters_edge(graph):
    g, ids = graph
    trace = lineage_trace(g, ids["h09"])
    assert _ids(trace["upstream"]) == ["H05"]
    assert trace["upstream"][0]["edge_type"] == EDGE_COUNTERS
    assert trace["upstream"][0]["basis"] == "COUNTER_HYPOTHESIS"


def test_overrides_edge(graph):
    g, ids = graph
    trace = lineage_trace(g, ids["h10"])
    assert _ids(trace["upstream"]) == ["H02"]
    assert trace["upstream"][0]["edge_type"] == EDGE_OVERRIDES
    assert trace["upstream"][0]["basis"] == "OVERRIDE_PRIOR"


def test_multi_hop_upstream(graph):
    g, ids = graph
    trace = lineage_trace(g, ids["h14"])
    assert trace["lineage_provenance"] == "lineage"
    assert _ids(trace["upstream"]) == [ids["h06"], "H02"]
    assert [h["hop"] for h in trace["upstream"]] == [1, 2]
    assert trace["upstream"][1]["edge_type"] == EDGE_EXTENDS


def test_multi_hop_downstream(graph):
    g, ids = graph
    trace = lineage_trace(g, "H02")
    downstream = _ids(trace["downstream"])
    assert set(downstream) == {ids["h06"], ids["h08"], ids["h10"], ids["h14"]}
    hops = {h["hypothesis_id"]: h["hop"] for h in trace["downstream"]}
    assert hops[ids["h06"]] == 1
    assert hops[ids["h14"]] == 2


def test_unknown_provenance(graph):
    g, _ = graph
    trace = lineage_trace(g, "H01")
    assert trace["lineage_provenance"] == "unknown"
    assert trace["upstream"] == []
    assert trace["downstream"] == []
    assert trace["cycle_detected"] is False


def test_unknown_id_raises(graph):
    g, _ = graph
    with pytest.raises(KeyError):
        lineage_trace(g, "H999")


def _cycle_graph() -> KnowledgeGraph:
    """Hand-built A->B->A cycle: the ledger pipeline cannot produce one."""
    a = AlphaHypothesis(
        hypothesis_id="H20", name="cycle a", source="src_a",
        expected_direction="long", effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02), invalidation_condition="ic",
    )
    b = AlphaHypothesis(
        hypothesis_id="H21", name="cycle b", source="src_b",
        expected_direction="long", effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02), invalidation_condition="ic",
    )
    e_ab = GraphEdge(EDGE_EXTENDS, "H20", "H21", {"source": "lineage", "basis": "EXTENDS_PRIOR"})
    e_ba = GraphEdge(EDGE_EXTENDS, "H21", "H20", {"source": "lineage", "basis": "EXTENDS_PRIOR"})
    return KnowledgeGraph(hypotheses=(a, b), nodes=(), edges=(e_ab, e_ba), memories=())


def test_cycle_detected_and_terminates():
    trace = lineage_trace(_cycle_graph(), "H20")
    assert trace["cycle_detected"] is True
    # BFS terminates with the other node reachable at hop 1
    assert _ids(trace["upstream"]) == ["H21"]
    assert _ids(trace["downstream"]) == ["H21"]
