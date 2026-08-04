"""B2-I8: `sf alpha graph` CLI - 5 read-only subcommand smoke tests + zero write.

Covers the frozen CLI surface (deaths / trace / exhausted / neighbors /
collisions), JSON + human output paths, unknown-id handling, empty-claim
guard, and the zero-write invariant (graph queries never add ledger rows).
"""

from __future__ import annotations

import argparse
import json

import pytest
import sqlite3

from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.lineage import LineageBasis, ResearchLineage


def _draft(draft_id: str, source: str, *, context: str = "",
           lineage: ResearchLineage | None = None,
           extends_prior: str | None = None) -> DraftHypothesis:
    return DraftHypothesis(
        draft_id=draft_id,
        source=source,
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
        description=draft_id,
        name=draft_id,
        rationale="b2 cli fixture",
        author_of_record="b2-test",
        symbol="BTC/USDT",
        provenance=("B2-FIXTURE",),
        context=context,
        lineage=lineage,
        extends_prior=extends_prior,
    )


def _seed_graph(tmp_path):
    """Kill H02 / H05 and approve lineage hypotheses, mirroring the unit fixtures."""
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

    h06 = approve(_draft("DR-H06", "ob_imbalance", extends_prior="H02"))
    registry.update_status(h06, "passed", reason_primary="GATE_PASSED",
                           evidence="gate verdict=passed")  # real survivor
    approve(_draft(
        "DR-H08", "ob_imbalance", context="high_volatility",
        lineage=ResearchLineage(basis=LineageBasis.EXTENDS_PRIOR, ref_hypothesis_id="H02",
                                evidence="vol filter"),
    ))
    cycle_start = lifecycle.events(h06)[0].timestamp
    lifecycle.close()
    return cycle_start



@pytest.fixture
def seeded(tmp_path):
    cycle_start = _seed_graph(tmp_path)
    return tmp_path, cycle_start


def _json_out(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def test_deaths_smoke_json(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_deaths

    tmp_path, _ = seeded
    ns = argparse.Namespace(group_by="source", data_dir=str(tmp_path), json=True)
    assert cmd_alpha_graph_deaths(ns) == 0
    payload = _json_out(capsys)
    assert set(payload) == {"ob_imbalance", "news_sentiment"}
    assert payload["ob_imbalance"][0]["reason_primary"] == "IC_BELOW_RANGE"


def test_trace_smoke_json(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_trace

    tmp_path, _ = seeded
    ns = argparse.Namespace(hypothesis_id="H06", data_dir=str(tmp_path), json=True)
    assert cmd_alpha_graph_trace(ns) == 0
    trace = _json_out(capsys)
    assert trace["lineage_provenance"] == "flat"
    assert trace["upstream"][0]["hypothesis_id"] == "H02"


def test_trace_unknown_id_fails(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_trace

    tmp_path, _ = seeded
    ns = argparse.Namespace(hypothesis_id="H999", data_dir=str(tmp_path), json=True)
    assert cmd_alpha_graph_trace(ns) == 1
    assert "unknown" in capsys.readouterr().out


def test_exhausted_smoke(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_exhausted

    tmp_path, _ = seeded
    ns = argparse.Namespace(min_deaths=2, data_dir=str(tmp_path), json=True)
    assert cmd_alpha_graph_exhausted(ns) == 0
    rows = _json_out(capsys)
    by_source = {r["source"]: r for r in rows}
    # news_sentiment: H05 killed only -> 1 < min_deaths=2 -> not exhausted
    assert by_source["news_sentiment"]["exhausted"] is False
    # ob_imbalance: 1 kill + approved survivor -> not exhausted
    assert by_source["ob_imbalance"]["exhausted"] is False
    assert by_source["ob_imbalance"]["survivor_count"] == 1


def test_exhausted_threshold_min1(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_exhausted

    tmp_path, _ = seeded
    ns = argparse.Namespace(min_deaths=1, data_dir=str(tmp_path), json=True)
    assert cmd_alpha_graph_exhausted(ns) == 0
    rows = _json_out(capsys)
    by_source = {r["source"]: r for r in rows}
    assert by_source["news_sentiment"]["exhausted"] is True
    assert by_source["ob_imbalance"]["exhausted"] is False  # survivor exemption


def test_neighbors_smoke(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_neighbors

    tmp_path, _ = seeded
    ns = argparse.Namespace(
        source="funding_zscore", expected_direction="", context="", name="",
        description="", top_k=3, data_dir=str(tmp_path), json=True,
    )
    assert cmd_alpha_graph_neighbors(ns) == 0
    result = _json_out(capsys)
    assert set(result) == {"matcher_version", "neighbors"}
    assert result["matcher_version"] == "semantic_matcher_v0.1"
    assert result["neighbors"][0]["hypothesis_id"] == "H01"


def test_neighbors_empty_claim_fails(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_neighbors

    tmp_path, _ = seeded
    ns = argparse.Namespace(
        source="", expected_direction="", context="", name="",
        description="", top_k=5, data_dir=str(tmp_path), json=True,
    )
    assert cmd_alpha_graph_neighbors(ns) == 1
    assert "claim" in capsys.readouterr().out


def test_collisions_smoke(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_collisions

    tmp_path, cycle_start = seeded
    ns = argparse.Namespace(cycle_start=cycle_start, data_dir=str(tmp_path), json=True)
    assert cmd_alpha_graph_collisions(ns) == 0
    view = _json_out(capsys)
    assert set(view) == {"ok", "collisions", "violations"}
    assert view["ok"] is True
    assert view["violations"] == []
    assert len(view["collisions"]) >= 1


def test_collisions_human_readable(seeded, capsys):
    from sigforge.cli.alpha import cmd_alpha_graph_collisions

    tmp_path, _ = seeded
    ns = argparse.Namespace(cycle_start=None, data_dir=str(tmp_path), json=False)
    assert cmd_alpha_graph_collisions(ns) == 0
    out = capsys.readouterr().out
    assert "collision view: PASS" in out


def test_cli_queries_zero_write(seeded, capsys):
    """All 5 graph commands add no rows to the Lifecycle Ledger."""
    from sigforge.cli.alpha import (
        cmd_alpha_graph_collisions,
        cmd_alpha_graph_deaths,
        cmd_alpha_graph_exhausted,
        cmd_alpha_graph_neighbors,
        cmd_alpha_graph_trace,
    )

    tmp_path, cycle_start = seeded
    db = tmp_path / "alpha_lifecycle.db"
    with sqlite3.connect(str(db)) as conn:
        before = conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]

    calls = [
        (cmd_alpha_graph_deaths, argparse.Namespace(group_by="reason", data_dir=str(tmp_path), json=True)),
        (cmd_alpha_graph_trace, argparse.Namespace(hypothesis_id="H06", data_dir=str(tmp_path), json=True)),
        (cmd_alpha_graph_exhausted, argparse.Namespace(min_deaths=2, data_dir=str(tmp_path), json=True)),
        (cmd_alpha_graph_neighbors, argparse.Namespace(
            source="funding_zscore", expected_direction="", context="", name="",
            description="", top_k=2, data_dir=str(tmp_path), json=True)),
        (cmd_alpha_graph_collisions, argparse.Namespace(cycle_start=cycle_start, data_dir=str(tmp_path), json=True)),
    ]
    for fn, ns in calls:
        assert fn(ns) == 0
        capsys.readouterr()

    with sqlite3.connect(str(db)) as conn:
        after = conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]
    assert before == after
