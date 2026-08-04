"""B5 I3 tests: OutcomeRewardHook over EvaluationLedger paper_alpha records."""

import pytest

from sigforge.layer7_evolution.bandit.reward import (
    EvaluationLedgerRewardHook,
    RewardConfig,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _seed_outcome(ledger, trace_id="trace-1", **payload) -> None:
    data = {"return_pct": 0.02, "symbol": "BTC/USDT"}
    data.update(payload)
    symbol = data.get("symbol", "")
    ledger.append(trace_id=trace_id, symbol=str(symbol), kind="paper_alpha", payload=data)


class TestRewardFromOutcome:
    def test_returns_calibrated_reward_and_appends(self, tmp_path):
        ledger = EvaluationLedger(tmp_path / "eval.db")
        _seed_outcome(ledger)
        hook = EvaluationLedgerRewardHook(ledger)
        reward = hook.reward_from_outcome("trace-1")
        assert reward is not None
        # RewardConfig defaults: 1.0*ret - 0.5*dd - 0.3*vol - 0.2*cost = 0.02
        assert reward == pytest.approx(0.02)
        assert ledger.count("bandit_outcome_reward") == 1
        rec = ledger.by_trace("trace-1")[-1]
        assert rec["kind"] == "bandit_outcome_reward"
        assert rec["payload"]["source_kind"] == "paper_alpha"
        assert rec["payload"]["reward"] == pytest.approx(0.02)
        assert rec["payload"]["outcome_ref"]
        assert rec["payload"]["created_at"]

    def test_excess_alpha_bps_fallback(self, tmp_path):
        ledger = EvaluationLedger(tmp_path / "eval.db")
        _seed_outcome(ledger, return_pct=None, excess_alpha_bps=100)
        hook = EvaluationLedgerRewardHook(ledger)
        reward = hook.reward_from_outcome("trace-1")
        assert reward == pytest.approx(100 / 10000.0)
        assert ledger.count("bandit_outcome_reward") == 1

    def test_missing_outcome_returns_none_zero_writes(self, tmp_path):
        ledger = EvaluationLedger(tmp_path / "eval.db")
        hook = EvaluationLedgerRewardHook(ledger)
        assert hook.reward_from_outcome("no-such-trace") is None
        assert ledger.count("bandit_outcome_reward") == 0

    def test_unparsable_outcome_returns_none_zero_writes(self, tmp_path):
        ledger = EvaluationLedger(tmp_path / "eval.db")
        ledger.append(
            trace_id="trace-1", symbol="BTC/USDT", kind="paper_alpha",
            payload={"foo": 1},
        )
        hook = EvaluationLedgerRewardHook(ledger)
        assert hook.reward_from_outcome("trace-1") is None
        assert ledger.count("bandit_outcome_reward") == 0

    def test_custom_config_applied(self, tmp_path):
        ledger = EvaluationLedger(tmp_path / "eval.db")
        _seed_outcome(
            ledger, return_pct=0.02, drawdown=0.01, volatility=0.02, execution_cost=0.005
        )
        hook = EvaluationLedgerRewardHook(ledger, reward_config=RewardConfig())
        reward = hook.reward_from_outcome("trace-1")
        assert reward == pytest.approx(1.0 * 0.02 - 0.5 * 0.01 - 0.3 * 0.02 - 0.2 * 0.005)
        assert ledger.count("bandit_outcome_reward") == 1


class TestRewardLayerIsolation:
    def test_policy_state_untouched_by_reward(self, tmp_path):
        from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB

        ledger = EvaluationLedger(tmp_path / "eval.db")
        _seed_outcome(ledger, return_pct=0.03, symbol="BTC/USDT")
        policy = DiscountedLinUCB(arms=("school_livermore", "school_turtle"), dim=3)
        before = policy.to_state()
        hook = EvaluationLedgerRewardHook(ledger)
        assert hook.reward_from_outcome("trace-1") == pytest.approx(0.03)
        assert policy.to_state() == before
        assert ledger.count("bandit_outcome_reward") == 1
