import numpy as np

from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.bandit.outcome_replay import (
    is_voided,
    rebuild_policy_from_ledger,
    void_reward,
)
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from tests.bandit_history import write_settlement

ARMS = ("school_livermore", "school_turtle")


def _setup(tmp_path):
    ledger = EvaluationLedger(tmp_path / "l7.db")
    pol = DiscountedLinUCB(arms=ARMS, dim=2, alpha=1.0, gamma=0.98)
    return pol, ledger, pol


def _settle(pol, ledger, trace_id, arm, hypothesis_id, return_pct, context=(1.0, 0.0)):
    write_settlement(ledger, pol, trace_id=trace_id, arm=arm, hypothesis_id=hypothesis_id,
                     return_pct=return_pct, context=context)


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
    _settle(ref_pol, ref_ledger, "t2", "school_turtle", "H002", 0.03)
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
