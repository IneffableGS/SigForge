"""B2-I3: deaths() query primitive - delegation parity (ADR-B2 B-E2).

Covers: parity with death_ledger_by_source / _by_regime / _by_reason over the
same memory view (BD-9: reuse the projection family, never copy), content
groupings, empty-set stability, invalid group_by.
"""

import pytest

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, deaths
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import (
    death_ledger_by_reason,
    death_ledger_by_regime,
    death_ledger_by_source,
)


def _draft(draft_id: str, source: str, *, extends_prior: str | None = None) -> DraftHypothesis:
    return DraftHypothesis(
        draft_id=draft_id,
        source=source,
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description=draft_id,
        name=draft_id,
        rationale="b2 deaths fixture",
        author_of_record="b2-test",
        symbol="BTC/USDT",
        provenance=("B2-FIXTURE",),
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

    decision = approve_draft(
        _draft("DR-H06", "ob_imbalance", extends_prior="H02"),
        registry, author_of_record="b2-test",
    )
    assert decision.action == "approved", decision

    g = build_graph(registry, lifecycle_ledger=lifecycle)
    lifecycle.close()
    return g


def test_parity_source(graph):
    assert deaths(graph, group_by="source") == death_ledger_by_source(list(graph.memories))


def test_parity_regime(graph):
    assert deaths(graph, group_by="regime") == death_ledger_by_regime(list(graph.memories))


def test_parity_reason(graph):
    assert deaths(graph, group_by="reason") == death_ledger_by_reason(list(graph.memories))


def test_source_grouping_content(graph):
    by_source = deaths(graph, group_by="source")
    assert set(by_source) == {"ob_imbalance", "news_sentiment"}
    h02 = by_source["ob_imbalance"][0]
    assert h02.hypothesis_id == "H02"
    assert h02.source == "ob_imbalance"
    assert h02.reason_primary == "IC_BELOW_RANGE"
    h05 = by_source["news_sentiment"][0]
    assert h05.hypothesis_id == "H05"
    assert h05.reason_primary == "REGIME_MISMATCH"


def test_regime_grouping_content(graph):
    by_regime = deaths(graph, group_by="regime")
    assert set(by_regime) == {"all", "event_risk"}
    assert {c.hypothesis_id for c in by_regime["all"]} == {"H02"}
    assert {c.hypothesis_id for c in by_regime["event_risk"]} == {"H05"}


def test_reason_grouping_content(graph):
    by_reason = deaths(graph, group_by="reason")
    assert set(by_reason) == {"IC_BELOW_RANGE", "REGIME_MISMATCH"}
    assert {c.hypothesis_id for c in by_reason["IC_BELOW_RANGE"]} == {"H02"}
    assert {c.hypothesis_id for c in by_reason["REGIME_MISMATCH"]} == {"H05"}


def test_empty_graph_stable(tmp_path):
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    g = build_graph(registry, lifecycle_ledger=lifecycle)
    for group_by in ("source", "regime", "reason"):
        assert deaths(g, group_by=group_by) == {}
    lifecycle.close()


def test_invalid_group_by_raises(graph):
    with pytest.raises(ValueError):
        deaths(graph, group_by="source_regime")
