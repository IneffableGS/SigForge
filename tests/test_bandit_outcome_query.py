import numpy as np
import pytest

from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.bandit.outcome_query import OutcomeQuery
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
from sigforge.layer7_evolution.bandit.reward import (
    EvaluationLedgerRewardHook,
    RewardConfig,
)
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard


def _setup(tmp_path):
    ledger = EvaluationLedger(tmp_path / "l7.db")
    pol = DiscountedLinUCB(arms=("school_livermore", "school_turtle"), dim=2, alpha=1.0, gamma=0.98)
    sc = StrategyScorecard(decay=0.9)
    rec = BanditRecorder(ledger=ledger, policy=pol, scorecard=sc, reward_config=RewardConfig())
    return rec, ledger


def _seed_outcome(ledger, trace_id, return_pct, symbol="BTCUSDT"):
    ledger.append(
        trace_id=trace_id, symbol=symbol, kind="paper_alpha",
        payload={"return_pct": return_pct, "symbol": symbol},
    )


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
    _seed_outcome(ledger, "t1", 0.02)
    hook = EvaluationLedgerRewardHook(ledger)
    rec.settle_from_outcome(
        trace_id="t1", context=np.array([1.0, 0.0]), symbol="BTCUSDT",
        attributed_arm="school_livermore", hypothesis_id="H001", reward_hook=hook,
    )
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
    _seed_outcome(ledger, "t1", 0.02)
    _seed_outcome(ledger, "t2", 0.03)
    hook = EvaluationLedgerRewardHook(ledger)
    rec.settle_from_outcome(
        trace_id="t1", context=np.array([1.0, 0.0]), symbol="BTCUSDT",
        attributed_arm=None, hypothesis_id="H001", reward_hook=hook,
    )
    rec.settle_from_outcome(
        trace_id="t2", context=np.array([0.0, 1.0]), symbol="BTCUSDT",
        attributed_arm="school_turtle", hypothesis_id="H002", reward_hook=hook,
    )
    q = OutcomeQuery(ledger)
    assert q.by_arm("school_livermore")["settle_count"] == 0
    assert q.by_arm("school_turtle")["settle_count"] == 1
    assert q.by_arm("school_turtle")["traces"] == ["t2"]
    assert q.by_hypothesis("H001")["settle_count"] == 0
    assert q.by_hypothesis("H002")["settle_count"] == 1
    assert q.by_trace("t1")["applied_count"] == 0
    assert q.by_trace("t1")["settle_records"] == 1
    assert q.by_trace("t2")["applied_count"] == 1
