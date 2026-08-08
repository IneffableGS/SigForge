"""Capital Allocation Constraint (Phase AL-3.2).

Maps a validated AlphaDecision's recommended allocation into a bounded,
deterministic risk-budget / size model. Constraint-only: never places orders,
never touches OMS / exchange / truth / safety, and the resulting
``CapitalAllocation`` is a recommendation consumed later by the Decision
Approval Layer when building a TradeIntent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sigforge.contracts.alpha_decision import AlphaDecision


@dataclass(frozen=True)
class CapitalAllocationConfig:
    min_size_pct_equity: float = 0.01
    max_size_pct_equity: float = 0.10
    default_size_pct_equity: float = 0.02
    leverage_cap: int = 1
    max_notional_usdt: float | None = None


@dataclass(frozen=True)
class CapitalAllocation:
    """Bounded allocation recommendation derived from an AlphaDecision."""

    decision_id: str
    strategy_id: str
    symbol: str
    direction: str
    size_pct_equity: float
    leverage_cap: int
    max_notional_usdt: float | None = None
    risk_budget: dict[str, Any] = field(default_factory=dict)
    recommendation_only: bool = True
    source: str = "alpha_capital_allocator"

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "strategy_id": self.strategy_id,
            "symbol": self.symbol,
            "direction": self.direction,
            "size_pct_equity": self.size_pct_equity,
            "leverage_cap": self.leverage_cap,
            "max_notional_usdt": self.max_notional_usdt,
            "risk_budget": dict(self.risk_budget),
            "recommendation_only": self.recommendation_only,
            "source": self.source,
        }


class CapitalAllocationConstraint:
    """Deterministic size/risk-budget mapping (pure, no I/O)."""

    def __init__(self, config: CapitalAllocationConfig | None = None) -> None:
        self._config = config or CapitalAllocationConfig()

    def apply(
        self,
        decision: AlphaDecision,
        *,
        equity_usdt: float | None = None,
    ) -> CapitalAllocation:
        """Derive the bounded allocation for one validated decision."""

        alloc = dict(decision.recommended_allocation or {})
        weight = self._opt_float(alloc.get(decision.strategy_id))
        if weight is None:
            weight = 1.0
        if weight < 0:
            weight = 0.0

        raw = (
            self._config.default_size_pct_equity
            * weight
            * float(decision.risk_budget.get("leverage_cap") or self._config.leverage_cap)
        )
        size_pct = max(
            self._config.min_size_pct_equity,
            min(self._config.max_size_pct_equity, raw),
        )
        leverage = min(
            self._config.leverage_cap,
            int(decision.risk_budget.get("leverage_cap") or self._config.leverage_cap),
        )

        max_notional = self._config.max_notional_usdt
        if equity_usdt is not None and equity_usdt > 0:
            notional = equity_usdt * size_pct * leverage
            if max_notional is not None:
                notional = min(max_notional, notional)
            max_notional = notional

        risk_budget = {
            "min_size_pct_equity": self._config.min_size_pct_equity,
            "max_size_pct_equity": self._config.max_size_pct_equity,
            "size_pct_equity": size_pct,
            "leverage_cap": leverage,
            "max_notional_usdt": max_notional,
        }
        return CapitalAllocation(
            decision_id=decision.decision_id,
            strategy_id=decision.strategy_id,
            symbol=decision.symbol,
            direction=decision.direction,
            size_pct_equity=size_pct,
            leverage_cap=leverage,
            max_notional_usdt=max_notional,
            risk_budget=risk_budget,
        )

    def validate(self, allocation: CapitalAllocation) -> tuple[bool, list[str]]:
        """Deterministic bounds check (used before intent construction)."""

        reasons: list[str] = []
        cfg = self._config
        if not (cfg.min_size_pct_equity <= allocation.size_pct_equity <= cfg.max_size_pct_equity):
            reasons.append("SIZE_PCT_OUT_OF_BOUNDS")
        if allocation.leverage_cap < 1:
            reasons.append("LEVERAGE_INVALID")
        if (
            allocation.max_notional_usdt is not None
            and allocation.max_notional_usdt <= 0
        ):
            reasons.append("NOTIONAL_INVALID")
        return (len(reasons) == 0), reasons

    @staticmethod
    def _opt_float(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
