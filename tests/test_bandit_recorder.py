import numpy as np
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from sigforge.layer7_evolution.bandit.reward import RewardConfig
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder


def _recorder(tmp_path):
    ledger = EvaluationLedger(tmp_path / "l7.db")
    pol = DiscountedLinUCB(arms=("school_livermore", "school_turtle"), dim=2, alpha=1.0, gamma=0.98)
    sc = StrategyScorecard(decay=0.9)
    return BanditRecorder(ledger=ledger, policy=pol, scorecard=sc, reward_config=RewardConfig()), ledger


def test_stash_writes_pending(tmp_path):
    rec, ledger = _recorder(tmp_path)
    r = rec.stash(trace_id="t1", symbol="BTCUSDT", context=np.array([1.0, 0.0]), price_at_signal=100.0)
    assert r.arm in ("school_livermore", "school_turtle")
    assert ledger.count("bandit_pending") == 1


def test_settle_updates_policy_scorecard_and_ledger(tmp_path):
    rec, ledger = _recorder(tmp_path)
    rec.stash(trace_id="t1", symbol="BTCUSDT", context=np.array([1.0, 0.0]), price_at_signal=100.0)
    out = rec.settle(trace_id="t1", price_after=110.0, drawdown=0.01,
                     volatility=0.02, execution_cost=0.001)
    assert out["reward"] > 0
    assert ledger.count("bandit_settled") == 1
    assert ledger.count("bandit_state") == 1
    snap = rec.scorecard.snapshot()
    assert sum(v["samples"] for v in snap.values()) == 1