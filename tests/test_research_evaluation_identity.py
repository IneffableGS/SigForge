"""EVALUATION IDENTITY + CROSS-RUN COMPARISON — focused tests (A-T).

No orders, no execution contact, no ledger/registry/config writes.
Real-data tests read persisted run-roots only (never synthesize a run).
"""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from sigforge.application import research_evaluation_identity as rei
from tests.conftest import requires_local_data
from sigforge.application.research_evaluation_identity import (
    ComparisonStatus,
    NotComparableReason,
    build_research_evaluation_identity,
    compare_run_roots,
    compare_runs,
    read_run_facts,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
RUN_E2E = REPO_ROOT / "data" / "foundation_runs" / "e2e-real-1"
RUN_VS02B = REPO_ROOT / "data" / "foundation_runs" / "vs02b-h03"

BASE_KWARGS = {
    "research_run_id": "f" * 64,
    "dataset_ref": "binance-spot-btcusdt-1h-1788814800000-1790611200000",
    "replay_ref": "binance-spot-btcusdt-1h-1788814800000-1790611200000-replay",
    "horizon_bars": 6,
    "tca_bps": 17.0,
}


def _facts(**overrides):
    kw = {
        "research_run_id": "f" * 64,
        "dataset_ref": BASE_KWARGS["dataset_ref"],
        "replay_ref": BASE_KWARGS["replay_ref"],
        "metric_version": "oos_aligned_forward_returns_ci_v1.0",
        "horizon_bars": 6,
        "tca_bps": 17.0,
        "evidence_type": "RESEARCH_OOS_EDGE",
        "measurement_source": "measured",
        "net_edge_bps": -8.871,
        "gross_edge_bps": 8.129,
        "ci_low_bps": -23.413,
        "ci_high_bps": 5.671,
        "sample_n": 214,
    }
    kw.update(overrides)
    return rei.RunEvaluationFacts(**kw)


# A. deterministic evaluation_id
def test_a_identity_deterministic():
    i1 = build_research_evaluation_identity(**BASE_KWARGS)
    i2 = build_research_evaluation_identity(**BASE_KWARGS)
    assert i1.evaluation_id == i2.evaluation_id
    assert i1.evaluation_id.startswith("revi-")


# B. same input => same evaluation_id (explicit repeat incl. int-like horizon)
def test_b_same_input_same_id():
    i1 = build_research_evaluation_identity(**BASE_KWARGS)
    kw = dict(BASE_KWARGS, horizon_bars="6", tca_bps=17)
    i2 = build_research_evaluation_identity(**kw)
    assert i1.evaluation_id == i2.evaluation_id


# C. changed run identity => changed evaluation_id
def test_c_run_change_changes_id():
    i1 = build_research_evaluation_identity(**BASE_KWARGS)
    i2 = build_research_evaluation_identity(**{**BASE_KWARGS, "research_run_id": "0" * 64})
    assert i1.evaluation_id != i2.evaluation_id


# D. changed metric version => changed evaluation_id
def test_d_metric_change_changes_id():
    i1 = build_research_evaluation_identity(**BASE_KWARGS)
    i2 = build_research_evaluation_identity(**{**BASE_KWARGS, "metric_version": "other-v9"})
    assert i1.evaluation_id != i2.evaluation_id


# E. changed window => changed evaluation_id
def test_e_window_change_changes_id():
    i1 = build_research_evaluation_identity(**BASE_KWARGS)
    i2 = build_research_evaluation_identity(**{**BASE_KWARGS, "horizon_bars": 12})
    assert i1.evaluation_id != i2.evaluation_id


# F. changed cost model => changed evaluation_id
def test_f_cost_change_changes_id():
    i1 = build_research_evaluation_identity(**BASE_KWARGS)
    i2 = build_research_evaluation_identity(**{**BASE_KWARGS, "tca_bps": 22.0})
    assert i1.evaluation_id != i2.evaluation_id


# G. same comparable runs => deterministic ComparisonResult
def test_g_comparison_deterministic():
    a, b = _facts(), _facts(research_run_id="0" * 64)
    r1, r2 = compare_runs(a, b), compare_runs(a, b)
    assert r1.status == ComparisonStatus.COMPARABLE
    assert r1 == r2
    assert r1.deltas["net_edge_bps"] == pytest.approx(0.0)
    assert "winner" not in dataclasses.asdict(r1)
    assert "ranking" not in dataclasses.asdict(r1)


# H. dataset mismatch => NOT_COMPARABLE
def test_h_dataset_mismatch():
    r = compare_runs(_facts(), _facts(dataset_ref="other"))
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.DATASET_MISMATCH)


# I. replay mismatch => NOT_COMPARABLE
def test_i_replay_mismatch():
    r = compare_runs(_facts(), _facts(replay_ref="other-replay"))
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.REPLAY_MISMATCH)


# J. metric version mismatch => NOT_COMPARABLE
def test_j_metric_mismatch():
    r = compare_runs(_facts(), _facts(metric_version="other-v9"))
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.METRIC_VERSION_MISMATCH)


# K. window mismatch => NOT_COMPARABLE
def test_k_window_mismatch():
    r = compare_runs(_facts(), _facts(horizon_bars=12))
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.WINDOW_MISMATCH)


# L. cost model mismatch => NOT_COMPARABLE
def test_l_cost_mismatch():
    r = compare_runs(_facts(), _facts(tca_bps=22.0))
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.COST_MODEL_MISMATCH)


# M. missing provenance => NOT_COMPARABLE
def test_m_missing_provenance():
    r = compare_runs(_facts(research_run_id=""), _facts())
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.MISSING_PROVENANCE)
    r2 = compare_runs(None, _facts())
    assert (r2.status, r2.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.INCOMPLETE_RUN)


# N. synthetic input => rejected / NOT_COMPARABLE
def test_n_synthetic_rejected():
    r = compare_runs(_facts(measurement_source="backtest"), _facts())
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.SYNTHETIC_INPUT)
    r2 = compare_runs(_facts(), _facts(measurement_source=""))
    assert r2.reason == NotComparableReason.SYNTHETIC_INPUT
    with pytest.raises(rei.EvaluationIdentityError):
        build_research_evaluation_identity(**{**BASE_KWARGS, "research_run_id": ""})


def test_n_missing_measurement():
    r = compare_runs(_facts(net_edge_bps=None), _facts())
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.MISSING_MEASUREMENT)


# O/P/Q. no ledger / registry / config writes (AST)
def _module_tree():
    src = Path(rei.__file__).read_text(encoding="utf-8")
    return src, ast.parse(src)


def _imported_modules(tree):
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def _called_names(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute):
                names.add(func.attr)
            elif isinstance(func, ast.Name):
                names.add(func.id)
    return names


def test_o_no_ledger_write():
    _, tree = _module_tree()
    joined = "\n".join(sorted(_imported_modules(tree)))
    assert "ledger" not in joined.lower()
    assert "sqlite3" not in joined
    calls = _called_names(tree)
    assert "append" not in calls
    assert "execute" not in calls
    assert "connect" not in calls


def test_p_no_registry_write():
    _, tree = _module_tree()
    mods = _imported_modules(tree)
    forbidden = {
        "sigforge.layer7_evolution.ledger",
        "sigforge.layer7_evolution.service",
        "sigforge.layer7_evolution.planner",
        "sigforge.layer7_evolution.optimizer",
        "sigforge.layer7_evolution.evolution_registry",
        "sigforge.layer7_evolution.evolution_update",
        "sigforge.layer7_evolution.controlled_pipeline",
        "sigforge.layer7_evolution.promotion",
        "sigforge.layer7_evolution.promotion.registry",
    }
    assert not (mods & forbidden), (mods & forbidden)
    calls = _called_names(tree)
    for token in ("set_active_production", "apply", "approve"):
        assert token not in calls, token


def test_q_no_config_write():
    src, tree = _module_tree()
    for token in ("yaml.safe_dump", "ConfigCenter", "write_text", "shutil.copy"):
        assert token not in src
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = getattr(func, "attr", "") or getattr(func, "id", "")
            assert name not in {"dump", "safe_dump"}, "config-dump call present"


# R/S. no production / execution contact (AST imports + tokens)
def test_r_no_production_import():
    _, tree = _module_tree()
    joined = "\n".join(sorted(_imported_modules(tree)))
    for token in ("layer5_execution", "oms", "production_strategy_decision",
                  "authorized_trade_intent", "production_authorization", "binance"):
        assert token not in joined, token


def test_s_no_execution_tokens():
    _, tree = _module_tree()
    joined = "\n".join(sorted(_imported_modules(tree)))
    calls = _called_names(tree)
    assert "layer5_execution" not in joined
    assert "oms" not in joined.split("\n")
    for token in ("set_active_production", "adapt", "authorize", "submit"):
        assert token not in calls, token


# T. comparison hash reproducibility
def test_t_hash_reproducible():
    a, b = _facts(), _facts(research_run_id="0" * 64)
    assert compare_runs(a, b).result_hash == compare_runs(a, b).result_hash
    n1 = compare_runs(a, b)
    n2 = compare_runs(_facts(), _facts(dataset_ref="other"))
    assert n2.result_hash == compare_runs(_facts(), _facts(dataset_ref="other")).result_hash
    assert n1.result_hash != n2.result_hash


# Real data: two persisted runs are NOT comparable (distinct dataset_ref) — honest fact
@requires_local_data("data/foundation_runs/e2e-real-1", "data/foundation_runs/vs02b-h03")
def test_real_two_runs_not_comparable_dataset():
    r = compare_run_roots(RUN_E2E, RUN_VS02B)
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.DATASET_MISMATCH)


# Real data: self-compare is COMPARABLE + deterministic
@requires_local_data("data/foundation_runs/e2e-real-1")
def test_real_self_compare_comparable():
    r1, r2 = compare_run_roots(RUN_E2E, RUN_E2E), compare_run_roots(RUN_E2E, RUN_E2E)
    assert r1.status == ComparisonStatus.COMPARABLE
    assert r1.result_hash == r2.result_hash
    assert r1.evaluation_id_a == r1.evaluation_id_b
    assert r1.deltas["net_edge_bps"] == pytest.approx(0.0)


# Real data: missing root => INCOMPLETE_RUN (never synthesized)
def test_real_missing_root_incomplete():
    r = compare_run_roots(REPO_ROOT / "data" / "foundation_runs" / "no-such-run", RUN_E2E)
    assert (r.status, r.reason) == (ComparisonStatus.NOT_COMPARABLE, NotComparableReason.INCOMPLETE_RUN)


@requires_local_data("data/foundation_runs/e2e-real-1")
def test_real_read_facts_e2e():
    facts = read_run_facts(RUN_E2E)
    assert facts.measurement_source == "measured"
    assert facts.metric_version == "oos_aligned_forward_returns_ci_v1.0"
    assert facts.tca_bps == pytest.approx(17.0)
    assert facts.sample_n == 214
