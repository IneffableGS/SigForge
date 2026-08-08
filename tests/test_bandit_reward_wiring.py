"""F1: reward hook wiring (outcome -> hook -> recorder -> scorecard/policy)."""

from __future__ import annotations

import numpy as np

from sigforge.layer7_evolution.bandit.arms import ARM_IDS
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
from sigforge.layer7_evolution.bandit.reward import (
    RewardConfig,
    build_default_reward_hook,
)
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _seed_paper_alpha(ledger, trace_id: str, ret: float = 0.02) -> None:
    ledger.append(
        trace_id=trace_id,
        symbol="BTC/USDT",
        kind="paper_alpha",
        payload={"return_pct": ret, "symbol": "BTC/USDT"},
    )


def test_reward_hook_full_chain(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "bandit.db")
    _seed_paper_alpha(ledger, "trace-reward")

    policy = DiscountedLinUCB(ARM_IDS, dim=4)
    scorecard = StrategyScorecard()
    recorder = BanditRecorder(
        ledger=ledger,
        policy=policy,
        scorecard=scorecard,
        reward_config=RewardConfig(),
    )
    hook = build_default_reward_hook(ledger)

    rec = recorder.stash(
        trace_id="trace-reward",
        symbol="BTC/USDT",
        context=np.array([0.1, 0.2, 0.3, 0.4]),
        price_at_signal=65000.0,
    )
    result = recorder.settle_from_outcome(
        trace_id="trace-reward",
        context=np.array([0.1, 0.2, 0.3, 0.4]),
        symbol="BTC/USDT",
        attributed_arm=rec.arm,
        hypothesis_id="h1",
        reward_hook=hook,
    )
    assert result["reward"] is not None
    assert result["reward"] == 0.02  # default RewardConfig: 1.0*ret
    # reward record persisted
    rewards = [r for r in ledger.by_trace("trace-reward") if r["kind"] == "bandit_outcome_reward"]
    assert len(rewards) == 1
    assert rewards[0]["payload"]["source_kind"] == "paper_alpha"
    # scorecard updated with calibrated reward
    assert scorecard.snapshot()[rec.arm]["reward_mean"] == 0.02


def test_reward_hook_missing_outcome_falls_back_to_counterfactual(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "bandit2.db")
    policy = DiscountedLinUCB(ARM_IDS, dim=4)
    scorecard = StrategyScorecard()
    recorder = BanditRecorder(
        ledger=ledger,
        policy=policy,
        scorecard=scorecard,
        reward_config=RewardConfig(),
    )
    hook = build_default_reward_hook(ledger)

    rec = recorder.stash(
        trace_id="no-outcome",
        symbol="BTC/USDT",
        context=np.array([0.1, 0.2, 0.3, 0.4]),
        price_at_signal=65000.0,
    )
    result = recorder.settle_from_outcome(
        trace_id="no-outcome",
        context=np.array([0.1, 0.2, 0.3, 0.4]),
        symbol="BTC/USDT",
        attributed_arm=rec.arm,
        hypothesis_id="h1",
        reward_hook=hook,
        price_after=65010.0,
        drawdown=0.0,
        volatility=0.01,
        execution_cost=0.001,
    )
    assert result["reward"] is not None  # counterfactual fallback
