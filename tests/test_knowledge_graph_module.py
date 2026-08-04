"""B2-I1: knowledge_graph module skeleton - zero-write + determinism.

Covers ADR-B2 BD-1 (read-only pure projection), BD-2 (shared assembly) and
BD-9 (no new storage). The fixture uses the real Registry / ledgers; H01-H05
builtins are auto-registered on construction.
"""

import sqlite3

from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.knowledge_graph import (
    NODE_CONTEXT,
    NODE_HYPOTHESIS,
    NODE_REASON,
    NODE_SOURCE,
    build_graph,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _row_counts(lifecycle_db, eval_db) -> tuple[int, int]:
    with sqlite3.connect(str(lifecycle_db)) as conn:
        lc = conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]
    with sqlite3.connect(str(eval_db)) as conn:
        ev = conn.execute("SELECT COUNT(*) FROM evaluation_entries").fetchone()[0]
    return lc, ev


def test_build_graph_zero_write(tmp_path):
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    before = _row_counts(tmp_path / "alpha_lifecycle.db", tmp_path / "sigforge_evaluation.db")

    graph = build_graph(registry, lifecycle_ledger=lifecycle, evaluation_ledger=evaluation)
    _ = graph.to_dict()

    after = _row_counts(tmp_path / "alpha_lifecycle.db", tmp_path / "sigforge_evaluation.db")
    assert before == after
    lifecycle.close()


def test_build_graph_determinism(tmp_path):
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")

    g1 = build_graph(registry, lifecycle_ledger=lifecycle, evaluation_ledger=evaluation)
    g2 = build_graph(registry, lifecycle_ledger=lifecycle, evaluation_ledger=evaluation)
    assert g1.to_dict() == g2.to_dict()
    lifecycle.close()


def test_builtins_assembled(tmp_path):
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    graph = build_graph(registry, lifecycle_ledger=lifecycle)
    ids = [h.hypothesis_id for h in graph.hypotheses]
    assert ids == ["H01", "H02", "H03", "H04", "H05"]

    node_types = {n.node_type for n in graph.nodes}
    assert NODE_HYPOTHESIS in node_types
    assert NODE_SOURCE in node_types
    assert NODE_CONTEXT in node_types
    # no death causes in this bare fixture -> no reason nodes yet
    assert NODE_REASON not in node_types
    lifecycle.close()
