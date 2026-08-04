import numpy as np
import pytest

from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.bandit.outcome_replay import (
    is_voided,
    rebuild_policy_from_ledger,
    void_reward,
)
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
from sigforge.layer7_evolution.bandit.reward import (
    EvaluationLedgerRewardHook,
    RewardConfig,
)
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard

ARMS = ("school_livermore", "school_turtle")


def _setup(tmp_path):
    ledger = EvaluationLedger(tmp_path / "l7.db")
    pol = DiscountedLinUCB(arms=ARMS, dim=2, alpha=1.0, gamma=0.98)
    sc = StrategyScorecard(decay=0.9)
    rec = BanditRecorder(ledger=ledger, policy=pol, scorecard=sc, reward_config=RewardConfig())
    return rec, ledger, pol


def _settle(rec, ledger, trace_id, arm, hypothesis_id, return_pct, context=(1.0, 0.0)):
    ledger.append(
        trace_id=trace_id, symbol="BTCUSDT", kind="paper_alpha",
        payload={"return_pct": return_pct, "symbol": "BTCUSDT"},
    )
    hook = EvaluationLedgerRewardHook(ledger)
    rec.settle_from_outcome(
        trace_id=trace_id, context=np.array(context, dtype=float), symbol="BTCUSDT",
        attributed_arm=arm, hypothesis_id=hypothesis_id, reward_hook=hook,
    )


def test_void_then_rebuild_matches_never_settled(tmp_path):
    rec, ledger, pol = _setup(tmp_path)
    _settle(rec, ledger, "t1", "school_livermore", "H001", 0.02)
    _settle(rec, ledger, "t2", "school_turtle", "H002", 0.03)
    live = pol.to_state()
    assert void_reward(ledger, trace_id="t1", reason="bad outcome") is True

    rebuilt = rebuild_policy_from_ledger(ledger, policy=pol)
    assert rebuilt != live  # t1 effect removed

    # reference: fresh ledger with only t2 settled
    ref_path = tmp_path / "ref"
    ref_ledger = EvaluationLedger(ref_path / "l7.db")
    ref_pol = DiscountedLinUCB(arms=ARMS, dim=2, alpha=1.0, gamma=0.98)
    ref_sc = StrategyScorecard(decay=0.9)
    ref_rec = BanditRecorder(ledger=ref_ledger, policy=ref_pol, scorecard=ref_sc,
                             reward_config=RewardConfig())
    _settle(ref_rec, ref_ledger, "t2", "school_turtle", "H002", 0.03)
    ref_state = rebuild_policy_from_ledger(ref_ledger, policy=ref_pol)
    assert rebuilt == ref_state


def test_rebuild_without_void_matches_live(tmp_path):
    rec, ledger, pol = _setup(tmp_path)
    _settle(rec, ledger, "t1", "school_livermore", "H001", 0.02)
    _settle(rec, ledger, "t2", "school_turtle", "H002", 0.03)
    live = pol.to_state()
    rebuilt = rebuild_policy_from_ledger(ledger, policy=pol)
    assert rebuilt == live


def test_rebuild_empty_ledger_resets_to_fresh(tmp_path):
    _rec, ledger, pol = _setup(tmp_path)
    pol.update("school_livermore", np.array([1.0, 0.0]), 0.1)
    dirty = pol.to_state()
    rebuilt = rebuild_policy_from_ledger(ledger, policy=pol)
    fresh = DiscountedLinUCB(arms=ARMS, dim=2, alpha=1.0, gamma=0.98).to_state()
    assert rebuilt == fresh
    assert rebuilt != dirty


def test_duplicate_void_is_idempotent_noop(tmp_path):
    rec, ledger, pol = _setup(tmp_path)
    _settle(rec, ledger, "t1", "school_livermore", "H001", 0.02)
    assert void_reward(ledger, trace_id="t1", reason="first") is True
    count = ledger.count("bandit_reward_void")
    assert void_reward(ledger, trace_id="t1", reason="again") is False
    assert ledger.count("bandit_reward_void") == count
    assert is_voided(ledger, "t1") is True
    assert is_voided(ledger, "t2") is False


def test_settle_after_void_rejected_before_any_write(tmp_path):
    rec, ledger, pol = _setup(tmp_path)
    _settle(rec, ledger, "t1", "school_livermore", "H001", 0.02)
    void_reward(ledger, trace_id="t1", reason="voided")
    ledger.append(
        trace_id="t2", symbol="BTCUSDT", kind="paper_alpha",
        payload={"return_pct": 0.05, "symbol": "BTCUSDT"},
    )
    bytes_before = ledger.db_path.read_bytes()
    hook = EvaluationLedgerRewardHook(ledger)
    with pytest.raises(ValueError):
        rec.settle_from_outcome(
            trace_id="t1", context=np.array([1.0, 0.0]), symbol="BTCUSDT",
            attributed_arm="school_livermore", hypothesis_id="H001", reward_hook=hook,
        )
    assert ledger.db_path.read_bytes() == bytes_before
    assert ledger.count("bandit_outcome_reward") == 1  # only t1 pre-void reward


def test_void_is_append_only_history_preserved(tmp_path):
    rec, ledger, pol = _setup(tmp_path)
    _settle(rec, ledger, "t1", "school_livermore", "H001", 0.02)

    def snap():
        return [(r["kind"], r["payload"]) for r in ledger.by_trace("t1")]

    before = snap()
    void_reward(ledger, trace_id="t1", reason="voided")
    rebuilt = rebuild_policy_from_ledger(ledger, policy=pol)
    assert rebuilt is not None
    after = snap()
    assert after[:-1] == before  # history prefix unchanged, void appended
    assert after[-1][0] == "bandit_reward_void"
    assert after[-1][1]["trace_id"] == "t1"
    assert after[-1][1]["created_at"]


def test_settle_twice_rejected_before_any_write(tmp_path):
    rec, ledger, pol = _setup(tmp_path)
    _settle(rec, ledger, "t1", "school_livermore", "H001", 0.02)
    hook = EvaluationLedgerRewardHook(ledger)
    bytes_before = ledger.db_path.read_bytes()
    with pytest.raises(ValueError):
        rec.settle_from_outcome(
            trace_id="t1", context=np.array([1.0, 0.0]), symbol="BTCUSDT",
            attributed_arm="school_livermore", hypothesis_id="H001", reward_hook=hook,
        )
    assert ledger.db_path.read_bytes() == bytes_before
    assert ledger.count("bandit_outcome_reward") == 1  # only the first settle's reward
