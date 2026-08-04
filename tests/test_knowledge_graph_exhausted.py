"""B2-I5: sources_exhausted() query primitive (ADR-B2 BD-7).

Covers: threshold matrix (min_deaths 1/2/3), survivor exemption, result
shape, zero write (query-only, never persisted), invalid threshold.
"""

import sqlite3

import pytest

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, sources_exhausted
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger


def _draft(draft_id: str, source: str, *, regime: str = "all", extends_prior: str | None = None) -> DraftHypothesis:
    return DraftHypothesis(
        draft_id=draft_id,
        source=source,
        expected_direction="long",
        effective_regime=regime,
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description=draft_id,
        name=draft_id,
        rationale="b2 exhausted fixture",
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

    # ob_imbalance: one kill + one passed survivor -> never exhausted
    h06 = approve_draft(_draft("DR-A", "ob_imbalance", extends_prior="H02"), registry,
                        author_of_record="b2-test")
    assert h06.action == "approved", h06
    assert h06.hypothesis_id is not None
    registry.update_status(h06.hypothesis_id, "passed", reason_primary="GATE_PASSED",
                           evidence="gate verdict=passed")

    # news_sentiment: two kills, no survivors -> exhausted from min_deaths=2
    h07 = approve_draft(_draft("DR-B", "news_sentiment", regime="event_risk", extends_prior="H05"),
                        registry, author_of_record="b2-test")
    assert h07.action == "approved", h07
    assert h07.hypothesis_id is not None
    kill(h07.hypothesis_id, "IC_BELOW_RANGE")

    g = build_graph(registry, lifecycle_ledger=lifecycle)
    lifecycle.close()
    return g


def _by_source(rows: list[dict]) -> dict:
    return {row["source"]: row for row in rows}


def test_threshold_matrix(graph):
    at_1 = _by_source(sources_exhausted(graph, min_deaths=1))
    at_2 = _by_source(sources_exhausted(graph, min_deaths=2))
    at_3 = _by_source(sources_exhausted(graph, min_deaths=3))

    assert at_1["news_sentiment"]["exhausted"] is True
    assert at_2["news_sentiment"]["exhausted"] is True
    assert at_3["news_sentiment"]["exhausted"] is False  # only 2 kills < 3

    assert at_1["ob_imbalance"]["exhausted"] is False  # survivor exemption
    assert at_2["ob_imbalance"]["exhausted"] is False
    assert at_3["ob_imbalance"]["exhausted"] is False

    assert at_3["funding_zscore"]["exhausted"] is False
    assert at_3["ma_crossover"]["exhausted"] is False


def test_survivor_exemption(graph):
    rows = _by_source(sources_exhausted(graph, min_deaths=1))
    ob = rows["ob_imbalance"]
    assert ob["killed_count"] == 1
    assert ob["survivor_count"] == 1
    assert ob["killed_hypothesis_ids"] == ["H02"]
    assert ob["survivor_hypothesis_ids"] == ["H06"]
    assert ob["exhausted"] is False


def test_killed_accumulation(graph):
    rows = _by_source(sources_exhausted(graph, min_deaths=2))
    news = rows["news_sentiment"]
    assert news["killed_count"] == 2
    assert news["survivor_count"] == 0
    assert set(news["killed_hypothesis_ids"]) == {"H05", "H07"}
    assert news["exhausted"] is True


def test_result_sorted_and_shaped(graph):
    rows = sources_exhausted(graph, min_deaths=2)
    assert [r["source"] for r in rows] == sorted(r["source"] for r in rows)
    for row in rows:
        assert set(row) == {
            "source", "killed_count", "survivor_count",
            "killed_hypothesis_ids", "survivor_hypothesis_ids", "exhausted",
        }


def test_zero_write(graph, tmp_path):
    db_path = tmp_path / "alpha_lifecycle.db"
    with sqlite3.connect(str(db_path)) as conn:
        before = conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]
    _ = sources_exhausted(graph, min_deaths=2)
    with sqlite3.connect(str(db_path)) as conn:
        after = conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]
    assert before == after


def test_invalid_min_deaths_raises(graph):
    with pytest.raises(ValueError):
        sources_exhausted(graph, min_deaths=0)
