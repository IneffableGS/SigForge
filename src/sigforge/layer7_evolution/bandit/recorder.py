from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from .arms import ARM_IDS
from .outcome_replay import has_applied_settlement, is_voided
from .policy import BanditPolicy, Recommendation
from .reward import OutcomeRewardHook, RewardConfig, counterfactual_reward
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

    @property
    def policy(self) -> BanditPolicy:
        return self._policy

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

    def record_observation(
        self,
        *,
        trace_id: str,
        decision_id: str,
        strategy_id: str | None,
        symbol: str,
        regime: str,
        context: np.ndarray,
        arm: str | None = None,
        family: str | None = None,
        now: str | None = None,
    ) -> dict | None:
        """Runtime observation-only: write ``bandit_pending``, update nothing.

        Idempotent per decision_id: repeated analyze with the same decision_id
        produces exactly one observation. A missing strategy_id is recorded as
        None (never guessed). Never calls policy.update / scorecard.update /
        settle_from_outcome and never touches TradeIntent / execution.
        """

        if self._has_observation(decision_id):
            return None
        payload = {
            "decision_id": decision_id,
            "strategy_id": strategy_id,
            "symbol": symbol,
            "regime": regime,
            "timestamp": now or datetime.now(timezone.utc).isoformat(),
            "arm": arm or strategy_id,
            "family": family or strategy_id,
            "context": np.asarray(context, dtype=float).tolist(),
            "probability": None,
            "confidence": None,
            "expected_reward": None,
            "observation_only": True,
        }
        self._ledger.append(
            trace_id=trace_id,
            symbol=symbol,
            kind="bandit_pending",
            payload=payload,
        )
        return payload

    def _has_observation(self, decision_id: str) -> bool:
        try:
            records = self._ledger.by_kind("bandit_pending") or []
        except Exception:  # noqa: BLE001 - observation must never raise
            return False
        return any(
            isinstance(rec.get("payload"), dict)
            and rec["payload"].get("decision_id") == decision_id
            for rec in records
        )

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

    def settle_from_outcome(
        self,
        *,
        trace_id: str,
        context: np.ndarray,
        symbol: str,
        attributed_arm: str | None,
        hypothesis_id: str,
        reward_hook: OutcomeRewardHook | None = None,
        price_after: float = 0.0,
        drawdown: float = 0.0,
        volatility: float = 0.0,
        execution_cost: float = 0.0,
    ) -> dict:
        """Settle with real outcome reward when available; fall back to counterfactual.

        Outcome present -> calibrated reward fully overrides the counterfactual
        path and is applied to the attributed arm. Unattributed / unknown arm ->
        observation record only, no policy / scorecard weight change. The
        existing settle() is untouched and remains the counterfactual fallback.
        """
        if is_voided(self._ledger, trace_id):
            raise ValueError(f"trace_id={trace_id} is voided; outcome settlement rejected")
        if has_applied_settlement(self._ledger, trace_id):
            raise ValueError(
                f"trace_id={trace_id} already has an applied settlement; re-settle rejected"
            )
        reward = reward_hook.reward_from_outcome(trace_id) if reward_hook is not None else None
        if reward is None:
            return self.settle(
                trace_id=trace_id, price_after=price_after, drawdown=drawdown,
                volatility=volatility, execution_cost=execution_cost, symbol=symbol,
            )
        ctx = np.asarray(context, dtype=float)
        valid_arm = attributed_arm is not None and attributed_arm in ARM_IDS
        if not valid_arm:
            self._ledger.append(
                trace_id=trace_id, symbol=symbol, kind="bandit_settled",
                payload={
                    "trace_id": trace_id,
                    "hypothesis_id": hypothesis_id,
                    "arm": attributed_arm,
                    "reward": reward,
                    "context": ctx.tolist(),
                    "context_dim": int(ctx.size),
                    "return_source": "paper_alpha",
                    "applied": False,
                    "skip_reason": "unattributed_arm",
                },
            )
            return {"arm": None, "reward": reward, "applied": False,
                    "skip_reason": "unattributed_arm"}
        self._policy.update(attributed_arm, ctx, reward)
        self._scorecard.update(attributed_arm, reward)
        self._ledger.append(
            trace_id=trace_id, symbol=symbol, kind="bandit_settled",
            payload={
                "trace_id": trace_id,
                "hypothesis_id": hypothesis_id,
                "arm": attributed_arm,
                "reward": reward,
                "context": ctx.tolist(),
                "context_dim": int(ctx.size),
                "return_source": "paper_alpha",
                "applied": True,
            },
        )
        self._ledger.append(
            trace_id=trace_id, symbol=symbol, kind="bandit_state",
            payload=self._policy.to_state(),
        )
        return {"arm": attributed_arm, "reward": reward, "applied": True,
                "return_source": "paper_alpha"}
