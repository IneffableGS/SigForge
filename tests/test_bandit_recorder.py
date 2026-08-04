import numpy as np
import pytest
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

def _outcome_hook(ledger, return_pct=0.02, **extra):
    from sigforge.layer7_evolution.bandit.reward import EvaluationLedgerRewardHook
    data = {"return_pct": return_pct, "symbol": "BTCUSDT"}
    data.update(extra)
    ledger.append(trace_id="t1", symbol="BTCUSDT", kind="paper_alpha", payload=data)
    return EvaluationLedgerRewardHook(ledger)


def test_settle_from_outcome_overrides_counterfactual(tmp_path):
    rec, ledger = _recorder(tmp_path)
    hook = _outcome_hook(ledger, return_pct=0.02)
    before = rec.policy.to_state()
    out = rec.settle_from_outcome(
        trace_id="t1", context=np.array([1.0, 0.0]), symbol="BTCUSDT",
        attributed_arm="school_livermore", hypothesis_id="H001", reward_hook=hook,
    )
    assert out["applied"] is True
    assert out["arm"] == "school_livermore"
    assert out["reward"] == pytest.approx(0.02)
    assert rec.policy.to_state() != before
    snap = rec.scorecard.snapshot()
    assert snap["school_livermore"]["samples"] == 1
    assert ledger.count("bandit_settled") == 1
    assert ledger.count("bandit_state") == 1
    settled = [r for r in ledger.by_trace("t1") if r["kind"] == "bandit_settled"][0]
    payload = settled["payload"]
    assert payload["hypothesis_id"] == "H001"
    assert payload["arm"] == "school_livermore"
    assert payload["return_source"] == "paper_alpha"
    assert payload["context"] == [1.0, 0.0]
    assert payload["context_dim"] == 2
    assert payload["applied"] is True


def test_settle_from_outcome_falls_back_to_counterfactual(tmp_path):
    rec, ledger = _recorder(tmp_path)
    rec.stash(trace_id="t1", symbol="BTCUSDT", context=np.array([1.0, 0.0]), price_at_signal=100.0)
    from sigforge.layer7_evolution.bandit.reward import EvaluationLedgerRewardHook
    hook = EvaluationLedgerRewardHook(ledger)  # empty ledger -> no outcome
    out = rec.settle_from_outcome(
        trace_id="t1", context=np.array([1.0, 0.0]), symbol="BTCUSDT",
        attributed_arm="school_livermore", hypothesis_id="H001", reward_hook=hook,
    )
    assert set(out.keys()) == {"arm", "reward", "return_pct"}
    assert out["arm"] in ("school_livermore", "school_turtle")
    assert ledger.count("bandit_outcome_reward") == 0
    assert ledger.count("bandit_settled") == 1
    assert ledger.count("bandit_state") == 1
    snap = rec.scorecard.snapshot()
    assert sum(v["samples"] for v in snap.values()) == 1


def test_settle_from_outcome_unattributed_arm_observes_only(tmp_path):
    rec, ledger = _recorder(tmp_path)
    hook = _outcome_hook(ledger)
    before = rec.policy.to_state()
    out = rec.settle_from_outcome(
        trace_id="t1", context=np.array([1.0, 0.0]), symbol="BTCUSDT",
        attributed_arm=None, hypothesis_id="H002", reward_hook=hook,
    )
    assert out["applied"] is False
    assert out["skip_reason"] == "unattributed_arm"
    assert rec.policy.to_state() == before
    assert rec.scorecard.snapshot() == {}
    assert ledger.count("bandit_state") == 0
    assert ledger.count("bandit_outcome_reward") == 1
    settled = [r for r in ledger.by_trace("t1") if r["kind"] == "bandit_settled"][0]
    assert settled["payload"]["applied"] is False
    assert settled["payload"]["skip_reason"] == "unattributed_arm"


def test_settle_from_outcome_unknown_arm_observes_only(tmp_path):
    rec, ledger = _recorder(tmp_path)
    hook = _outcome_hook(ledger)
    before = rec.policy.to_state()
    out = rec.settle_from_outcome(
        trace_id="t1", context=np.array([1.0, 0.0]), symbol="BTCUSDT",
        attributed_arm="school_unknown", hypothesis_id="H003", reward_hook=hook,
    )
    assert out["applied"] is False
    assert out["skip_reason"] == "unattributed_arm"
    assert rec.policy.to_state() == before
    assert ledger.count("bandit_state") == 0
    assert rec.scorecard.snapshot() == {}
