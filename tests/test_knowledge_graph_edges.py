"""B2-I2: node / edge construction (ADR-B2 BD-4 full mapping matrix).

Covers: HAS_SOURCE / VALID_IN / DIED_WITH attribute edges; lineage code ->
edge mapping (NEW_SOURCE/NEW_CONTEXT express via attribute edges; EXTENDS /
COUNTERS / CONDITIONS / OVERRIDES via hypothesis refs); A2-era flat
extends_prior / human_override fallback; edge provenance fields; unknown refs
are not linked; reason nodes stay inside REASON_PRIMARY_CODES.
"""

import pytest

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.knowledge_graph import (
    EDGE_CONDITIONS,
    EDGE_COUNTERS,
    EDGE_DIED_WITH,
    EDGE_EXTENDS,
    EDGE_HAS_SOURCE,
    EDGE_OVERRIDES,
    EDGE_VALID_IN,
    NODE_CONTEXT,
    NODE_HYPOTHESIS,
    NODE_REASON,
    NODE_SOURCE,
    build_graph,
)
from sigforge.layer7_evolution.alpha.lifecycle import REASON_PRIMARY_CODES, LifecycleLedger
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage


def _draft(
    draft_id: str,
    source: str,
    *,
    context: str = "",
    lineage: ResearchLineage | None = None,
    extends_prior: str | None = None,
    human_override: str | None = None,
    regime: str = "all",
    name: str | None = None,
) -> DraftHypothesis:
    return DraftHypothesis(
        draft_id=draft_id,
        source=source,
        expected_direction="long",
        effective_regime=regime,
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description=name or draft_id,
        name=name or draft_id,
        rationale="b2 graph test fixture",
        author_of_record="b2-test",
        symbol="BTC/USDT",
        provenance=("B2-FIXTURE",),
        context=context,
        lineage=lineage,
        extends_prior=extends_prior,
        human_override=human_override,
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

    approve(_draft("DR-H06", "ob_imbalance", extends_prior="H02",
                   name="ob imbalance vol filter"))
    approve(_draft("DR-H07", "open_interest", name="open interest momentum"))
    approve(_draft(
        "DR-H08", "ob_imbalance", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02",
                                evidence="vol filter"),
        name="ob imbalance conditioned",
    ))
    approve(_draft(
        "DR-H09", "funding_zscore", context="event_risk",
        lineage=ResearchLineage(basis=LineageBasis.COUNTER_HYPOTHESIS, ref_hypothesis_id="H05",
                                evidence="counter event-risk kill"),
        name="funding counter",
    ))
    approve(_draft(
        "DR-H10", "ob_imbalance",
        lineage=ResearchLineage(basis=LineageBasis.OVERRIDE_PRIOR, ref_hypothesis_id="H02",
                                evidence="human veto"),
        name="ob override",
    ))
    approve(_draft(
        "DR-H11", "funding_zscore", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.CONDITIONING),
        name="funding conditioned no ref",
    ))
    approve(_draft(
        "DR-H12", "funding_zscore", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.CONDITIONING, ref_hypothesis_id="H01"),
        name="funding conditioned ref H01",
    ))
    approve(_draft(
        "DR-H13", "open_interest",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H999",
                                evidence="unknown ref"),
        name="unknown ref probe",
    ))

    g = build_graph(registry, lifecycle_ledger=lifecycle)
    lifecycle.close()
    return g


def _edge_set(graph, edge_type: str) -> set[tuple[str, str]]:
    return {(e.source, e.target) for e in graph.edges_of(edge_type)}


def test_node_matrix(graph):
    assert len(graph.nodes_of(NODE_HYPOTHESIS)) == 13  # H01-H05 + H06-H13
    assert {n.node_id for n in graph.nodes_of(NODE_SOURCE)} == {
        "funding_zscore", "ob_imbalance", "ma_crossover",
        "volatility_breakout", "news_sentiment", "open_interest",
    }
    assert {n.node_id for n in graph.nodes_of(NODE_CONTEXT)} == {
        "all", "event_risk", "high_volatility", "trending",
    }
    reasons = {n.node_id for n in graph.nodes_of(NODE_REASON)}
    assert reasons == {"IC_BELOW_RANGE", "REGIME_MISMATCH"}
    assert reasons <= set(REASON_PRIMARY_CODES)


def test_attribute_edges(graph):
    has_source = _edge_set(graph, EDGE_HAS_SOURCE)
    assert ("H01", "funding_zscore") in has_source
    assert ("H02", "ob_imbalance") in has_source
    assert ("H06", "ob_imbalance") in has_source

    valid_in = _edge_set(graph, EDGE_VALID_IN)
    assert ("H05", "event_risk") in valid_in      # builtin regime
    assert ("H08", "high_volatility") in valid_in  # explicit context
    assert ("H09", "event_risk") in valid_in
    assert ("H12", "high_volatility") in valid_in


def test_died_with_edges(graph):
    died = _edge_set(graph, EDGE_DIED_WITH)
    assert died == {("H02", "IC_BELOW_RANGE"), ("H05", "REGIME_MISMATCH")}


def test_flat_extends_fallback(graph):
    extends = _edge_set(graph, EDGE_EXTENDS)
    assert ("H06", "H02") in extends
    h06 = [e for e in graph.edges_of(EDGE_EXTENDS) if e.source == "H06"][0]
    assert h06.provenance["source"] == "flat_extends_prior"
    assert "ledger_ref" in h06.provenance


def test_structured_lineage_edges(graph):
    extends = _edge_set(graph, EDGE_EXTENDS)
    assert ("H08", "H02") in extends
    h08 = [e for e in graph.edges_of(EDGE_EXTENDS) if e.source == "H08"][0]
    assert h08.provenance["source"] == "lineage"
    assert h08.provenance["basis"] == "EXTENDS_PRIOR"
    assert h08.provenance["ref_hypothesis_id"] == "H02"
    assert h08.provenance["context"] == "high_volatility"

    counters = _edge_set(graph, EDGE_COUNTERS)
    assert counters == {("H09", "H05")}

    overrides = _edge_set(graph, EDGE_OVERRIDES)
    assert overrides == {("H10", "H02")}
    h10 = [e for e in graph.edges_of(EDGE_OVERRIDES) if e.source == "H10"][0]
    assert h10.provenance["basis"] == "OVERRIDE_PRIOR"
    assert h10.provenance["lineage_evidence"] == "human veto"


def test_conditioning_edge_rule(graph):
    conditions = _edge_set(graph, EDGE_CONDITIONS)
    # CONDITIONING without ref -> no hypothesis edge (only VALID_IN context)
    assert ("H11", "H01") not in conditions
    assert ("H11", "H02") not in conditions
    # CONDITIONING with ref -> CONDITIONS edge
    assert conditions == {("H12", "H01")}


def test_builtin_has_no_lineage_edges(graph):
    for edge_type in (EDGE_EXTENDS, EDGE_COUNTERS, EDGE_CONDITIONS, EDGE_OVERRIDES):
        assert all(e.source != "H01" for e in graph.edges_of(edge_type))


def test_unknown_ref_not_linked(graph):
    for edge_type in (EDGE_EXTENDS, EDGE_COUNTERS, EDGE_CONDITIONS, EDGE_OVERRIDES):
        assert all(e.target != "H999" for e in graph.edges_of(edge_type))


def test_edge_counts_frozen(graph):
    counts = {t: len(graph.edges_of(t)) for t in (
        EDGE_HAS_SOURCE, EDGE_VALID_IN, EDGE_DIED_WITH,
        EDGE_EXTENDS, EDGE_COUNTERS, EDGE_CONDITIONS, EDGE_OVERRIDES,
    )}
    assert counts == {
        EDGE_HAS_SOURCE: 13,
        EDGE_VALID_IN: 17,    # 13 regime + 4 explicit context
        EDGE_DIED_WITH: 2,
        EDGE_EXTENDS: 2,      # H06 flat + H08 lineage
        EDGE_COUNTERS: 1,
        EDGE_CONDITIONS: 1,
        EDGE_OVERRIDES: 1,
    }


def test_override_prior_without_ref_no_hypothesis_edge(tmp_path):
    """BD-4 reconciliation: OVERRIDE_PRIOR without ref_hypothesis_id builds no
    hypothesis->hypothesis edge (G3 does not require a ref for this code); the
    approval stays legal because the exemption is carried by evidence."""
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    registry.update_status(
        "H02", "validating", reason_primary="SAMPLE_INSUFFICIENT",
        evidence="validation started",
    )
    registry.update_status(
        "H02", "killed", reason_primary="IC_BELOW_RANGE", evidence="gate verdict=killed",
    )
    decision = approve_draft(
        _draft(
            "DR-OVR-NOREF", "ob_imbalance",
            lineage=ResearchLineage(basis=LineageBasis.OVERRIDE_PRIOR,
                                    evidence="human veto, no ref"),
        ),
        registry, author_of_record="b2-test",
    )
    assert decision.action == "approved", decision
    g = build_graph(registry, lifecycle_ledger=lifecycle)
    assert not any(
        e.edge_type == EDGE_OVERRIDES and e.source == decision.hypothesis_id
        for e in g.edges
    )
    lifecycle.close()
