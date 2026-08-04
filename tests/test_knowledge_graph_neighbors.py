"""B2-I6: semantic_neighbors() query primitive (ADR-B2 BD-5).

Covers: deterministic Jaccard v0.1, exact-match score 1.0, evolution guard
(same source + different context is NOT a duplicate), advisory envelope only
(no GateVerdict / no eliminating verdict), top_k, zero-overlap, invalid k.
"""

import pytest

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.knowledge_graph import (
    MATCHER_VERSION,
    build_graph,
    semantic_neighbors,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage


def _draft(
    draft_id: str,
    source: str,
    *,
    name: str,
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
        description=name,
        name=name,
        rationale="b2 neighbors fixture",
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

    h06 = approve(_draft("DR-H06", "ob_imbalance", name="ob imbalance vol filter",
                         extends_prior="H02"))
    h08 = approve(_draft(
        "DR-H08", "ob_imbalance", name="ob imbalance conditioned", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02",
                                evidence="vol filter"),
    ))
    h10 = approve(_draft(
        "DR-H10", "ob_imbalance", name="ob override",
        lineage=ResearchLineage(basis=LineageBasis.OVERRIDE_PRIOR, ref_hypothesis_id="H02",
                                evidence="human veto"),
    ))

    g = build_graph(registry, lifecycle_ledger=lifecycle)
    lifecycle.close()
    return g, {"h06": h06, "h08": h08, "h10": h10}


# Token-identical to the H02 builtin (source + direction + context + name + description).
_H02_CLAIM = {
    "source": "ob_imbalance",
    "expected_direction": "long",
    "context": "all",
    "name": "Orderbook Imbalance Momentum",
    "description": "Orderbook bid/ask imbalance predicts short-term price direction.",
}


def test_determinism(graph):
    g, _ = graph
    first = semantic_neighbors(g, _H02_CLAIM)
    second = semantic_neighbors(g, _H02_CLAIM)
    assert first == second


def test_exact_match_scores_one(graph):
    g, _ = graph
    result = semantic_neighbors(g, _H02_CLAIM, top_k=5)
    assert result["neighbors"][0] == {"hypothesis_id": "H02", "score": 1.0}


def test_advisory_envelope_only(graph):
    g, _ = graph
    result = semantic_neighbors(g, _H02_CLAIM)
    assert set(result) == {"matcher_version", "neighbors"}
    assert result["matcher_version"] == MATCHER_VERSION
    # advisory only: no gate / verdict / duplicate fields are ever emitted
    for neighbor in result["neighbors"]:
        assert set(neighbor) == {"hypothesis_id", "score"}


def test_same_source_different_context_not_duplicate(graph):
    g, ids = graph
    result = semantic_neighbors(g, _H02_CLAIM, top_k=10)
    by_id = {n["hypothesis_id"]: n["score"] for n in result["neighbors"]}
    # conditioned / override variants share source + direction but are NOT
    # token-identical to H02 -> below 1.0 (advisory only, never a duplicate)
    assert by_id[ids["h08"]] < 1.0
    assert by_id[ids["h10"]] < 1.0


def test_top_k_limits(graph):
    g, _ = graph
    result = semantic_neighbors(g, _H02_CLAIM, top_k=2)
    assert len(result["neighbors"]) <= 2


def test_zero_overlap_returns_empty(graph):
    g, _ = graph
    result = semantic_neighbors(g, {"source": "zzz_unknown_source", "name": "zzz"})
    assert result["neighbors"] == []


def test_invalid_top_k_raises(graph):
    g, _ = graph
    with pytest.raises(ValueError):
        semantic_neighbors(g, _H02_CLAIM, top_k=0)
