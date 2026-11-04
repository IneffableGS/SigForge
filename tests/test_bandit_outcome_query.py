import pytest

from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.bandit.outcome_query import OutcomeQuery
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from tests.bandit_history import write_settlement


def _setup(tmp_path):
    ledger = EvaluationLedger(tmp_path / "l7.db")
    pol = DiscountedLinUCB(arms=("school_livermore", "school_turtle"), dim=2, alpha=1.0, gamma=0.98)
    return pol, ledger


def test_empty_db_returns_empty_without_raise(tmp_path):
    _rec, ledger = _setup(tmp_path)
    q = OutcomeQuery(ledger)
    assert q.by_trace("missing") is None
    assert q.by_hypothesis("H001") == {
        "hypothesis_id": "H001", "settle_count": 0, "cumulative_reward": 0.0, "traces": [],
    }
    assert q.by_arm("school_livermore") == {
        "arm": "school_livermore", "settle_count": 0, "cumulative_reward": 0.0, "traces": [],
    }


def test_queries_agree_after_applied_settlement(tmp_path):
    rec, ledger = _setup(tmp_path)
    write_settlement(ledger, rec, trace_id="t1", arm="school_livermore", hypothesis_id="H001",
                     return_pct=0.02, context=(1.0, 0.0))
    q = OutcomeQuery(ledger)
    by_trace = q.by_trace("t1")
    assert by_trace is not None
    assert by_trace["applied_count"] == 1
    assert by_trace["reward_records"] == 1
    assert by_trace["arm"] == "school_livermore"
    assert by_trace["hypothesis_id"] == "H001"
    assert by_trace["cumulative_reward"] == pytest.approx(0.02)
    by_hyp = q.by_hypothesis("H001")
    assert by_hyp["settle_count"] == 1
    assert by_hyp["cumulative_reward"] == pytest.approx(0.02)
    assert by_hyp["traces"] == ["t1"]
    by_arm = q.by_arm("school_livermore")
    assert by_arm["settle_count"] == 1
    assert by_arm["cumulative_reward"] == pytest.approx(0.02)
    assert by_arm["traces"] == ["t1"]


def test_queries_exclude_observations_and_other_arms(tmp_path):
    rec, ledger = _setup(tmp_path)
    write_settlement(ledger, rec, trace_id="t1", arm=None, hypothesis_id="H001",
                     return_pct=0.02, context=(1.0, 0.0))
    write_settlement(ledger, rec, trace_id="t2", arm="school_turtle", hypothesis_id="H002",
                     return_pct=0.03, context=(0.0, 1.0))
    q = OutcomeQuery(ledger)
    assert q.by_arm("school_livermore")["settle_count"] == 0
    assert q.by_arm("school_turtle")["settle_count"] == 1
    assert q.by_arm("school_turtle")["traces"] == ["t2"]
    assert q.by_hypothesis("H001")["settle_count"] == 0
    assert q.by_hypothesis("H002")["settle_count"] == 1
    assert q.by_trace("t1")["applied_count"] == 0
    assert q.by_trace("t1")["settle_records"] == 1
    assert q.by_trace("t2")["applied_count"] == 1
