from __future__ import annotations

import numpy as np

from .policy import BanditPolicy, Recommendation
from .reward import RewardConfig, counterfactual_reward
from .scorecard import StrategyScorecard


class BanditRecorder:
    """Observe-only orchestration: stash pending recommendation, settle counterfactual reward.

    Writes ONLY to EvaluationLedger + in-memory scorecard/policy. Never touches
    TradeIntent / Council / Execution / RiskGate / Safety.
    """

    def __init__(self, *, ledger, policy: BanditPolicy, scorecard: StrategyScorecard,
                 reward_config: RewardConfig) -> None:
        self._ledger = ledger
        self._policy = policy
        self._scorecard = scorecard
        self._reward_cfg = reward_config
        self._pending: dict[str, dict] = {}

    @property
    def scorecard(self) -> StrategyScorecard:
        return self._scorecard

    def stash(self, *, trace_id: str, symbol: str, context: np.ndarray,
              price_at_signal: float) -> Recommendation:
        rec = self._policy.recommend(context)
        self._pending[trace_id] = {
            "arm": rec.arm,
            "context": np.asarray(context, dtype=float).tolist(),
            "price_at_signal": float(price_at_signal),
        }
        self._ledger.append(
            trace_id=trace_id, symbol=symbol, kind="bandit_pending",
            payload={
                "arm": rec.arm,
                "probability": rec.probability,
                "confidence": rec.confidence,
                "expected_reward": rec.expected_reward,
                "arm_probabilities": rec.arm_probabilities,
                "price_at_signal": float(price_at_signal),
            },
        )
        return rec

    def settle(self, *, trace_id: str, price_after: float, drawdown: float,
               volatility: float, execution_cost: float, symbol: str = "") -> dict:
        pending = self._pending.pop(trace_id, None)
        if pending is None:
            raise KeyError(f"no pending bandit record for trace_id={trace_id}")
        arm = pending["arm"]
        context = np.array(pending["context"], dtype=float)
        ret = (price_after - pending["price_at_signal"]) / pending["price_at_signal"]
        reward = counterfactual_reward(
            ret=ret, drawdown=drawdown, volatility=volatility,
            execution_cost=execution_cost, config=self._reward_cfg,
        )
        self._policy.update(arm, context, reward)
        self._scorecard.update(arm, reward)
        self._ledger.append(
            trace_id=trace_id, symbol=symbol, kind="bandit_settled",
            payload={"arm": arm, "return_pct": ret, "reward": reward},
        )
        self._ledger.append(
            trace_id=trace_id, symbol=symbol, kind="bandit_state",
            payload=self._policy.to_state(),
        )
        return {"arm": arm, "reward": reward, "return_pct": ret}