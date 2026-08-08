from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol


@dataclass(frozen=True)
class RewardConfig:
    lambda_return: float = 1.0
    lambda_drawdown: float = 0.5
    lambda_volatility: float = 0.3
    lambda_cost: float = 0.2


def counterfactual_reward(
    *, ret: float, drawdown: float, volatility: float,
    execution_cost: float, config: RewardConfig,
) -> float:
    return (
        config.lambda_return * ret
        - config.lambda_drawdown * drawdown
        - config.lambda_volatility * volatility
        - config.lambda_cost * execution_cost
    )


class OutcomeRewardHook(Protocol):
    """Real-outcome reward calibration link (see EvaluationLedgerRewardHook)."""

    def reward_from_outcome(self, trace_id: str) -> float | None: ...

class EvaluationLedgerRewardHook:
    """B5 I3: calibrate real paper_alpha outcomes into bandit rewards (reward layer only).

    Reads the latest outcome record (``source_kind``, default ``paper_alpha``)
    for a trace from EvaluationLedger, computes a calibrated reward via
    RewardConfig, and appends a ``bandit_outcome_reward`` record. Does not
    touch policy / bandit state.
    """

    def __init__(
        self,
        ledger,
        reward_config: RewardConfig | None = None,
        *,
        source_kind: str = "paper_alpha",
    ) -> None:
        self._ledger = ledger
        self._config = reward_config if reward_config is not None else RewardConfig()
        self._source_kind = source_kind

    @staticmethod
    def _to_float(value: object) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _parse_outcome(self, trace_id: str) -> tuple[float | None, dict | None]:
        """Return (calibrated reward, outcome record) or (None, None)."""
        outcome = None
        for rec in self._ledger.by_trace(trace_id):
            if rec["kind"] == self._source_kind:
                outcome = rec
        if outcome is None:
            return None, None
        payload = outcome["payload"] if isinstance(outcome["payload"], dict) else {}
        ret = self._to_float(payload.get("return_pct"))
        if ret is None:
            excess_bps = self._to_float(payload.get("excess_alpha_bps"))
            if excess_bps is None:
                return None, None
            ret = excess_bps / 10000.0
        drawdown = self._to_float(payload.get("drawdown")) or 0.0
        volatility = self._to_float(payload.get("volatility")) or 0.0
        execution_cost = self._to_float(payload.get("execution_cost")) or 0.0
        reward = counterfactual_reward(
            ret=ret, drawdown=drawdown, volatility=volatility,
            execution_cost=execution_cost, config=self._config,
        )
        return reward, outcome

    def reward_from_outcome(self, trace_id: str) -> float | None:
        """Return calibrated reward and persist it, or None without writes."""
        reward, outcome = self._parse_outcome(trace_id)
        if reward is None or outcome is None:
            return None
        payload = outcome["payload"] if isinstance(outcome["payload"], dict) else {}
        symbol = str(payload.get("symbol", ""))
        self._ledger.append(
            trace_id=trace_id,
            symbol=symbol,
            kind="bandit_outcome_reward",
            payload={
                "trace_id": trace_id,
                "symbol": symbol,
                "reward": reward,
                "source_kind": self._source_kind,
                "outcome_ref": outcome["created_at"],
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return reward

    def peek_reward(self, trace_id: str) -> float | None:
        """Compute calibrated reward without writing (dry-run support)."""
        reward, _outcome = self._parse_outcome(trace_id)
        return reward


def build_default_reward_hook(
    evaluation_ledger: object,
    reward_config: RewardConfig | None = None,
) -> EvaluationLedgerRewardHook:
    """Default reward-hook wiring for bandit settlement paths."""

    return EvaluationLedgerRewardHook(
        evaluation_ledger,
        reward_config=reward_config if reward_config is not None else RewardConfig(),
    )
