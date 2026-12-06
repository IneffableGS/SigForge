from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


def sharpe(returns: list[float], *, periods_per_year: float = 1) -> float | None:
    """Sharpe = mean(r)/sample_std(r) * sqrt(periods_per_year). None if <2 or zero std."""
    n = len(returns)
    if n < 2:
        return None
    mean_r = sum(returns) / n
    var = sum((r - mean_r) ** 2 for r in returns) / (n - 1)
    if var <= 0:
        return None
    std = math.sqrt(var)
    return (mean_r / std) * math.sqrt(periods_per_year)


def max_drawdown(returns: list[float]) -> float:
    """Max peak-to-trough drawdown of the compounded equity curve. Returns >= 0.0."""
    if not returns:
        return 0.0
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in returns:
        equity *= (1.0 + r)
        if equity > peak:
            peak = equity
        if peak > 0:
            dd = (peak - equity) / peak
            if dd > max_dd:
                max_dd = dd
    return max_dd


def calmar(*, annualized_return: float, max_dd: float) -> float | None:
    """Calmar = annualized_return / max_dd. None if max_dd == 0."""
    if max_dd <= 0:
        return None
    return annualized_return / max_dd


def downside_deviation(
    returns: Sequence[float], *, mar: float = 0.0, ddof: int = 0
) -> float | None:
    """Lower partial standard deviation below ``mar``. None if insufficient samples."""
    n = len(returns)
    if n < 2 or ddof < 0 or n - ddof <= 0:
        return None
    downside_sq = sum(min(0.0, float(r) - mar) ** 2 for r in returns)
    return math.sqrt(downside_sq / (n - ddof))


def sortino(
    returns: Sequence[float],
    *,
    periods_per_year: float = 1,
    mar: float = 0.0,
    ddof: int = 0,
) -> float | None:
    """Sortino = ((mean(r) - mar) / downside_deviation) * sqrt(periods_per_year)."""
    n = len(returns)
    if n < 2 or periods_per_year <= 0:
        return None
    dd = downside_deviation(returns, mar=mar, ddof=ddof)
    if dd is None or dd <= 0:
        return None
    mean_r = sum(float(r) for r in returns) / n
    return ((mean_r - mar) / dd) * math.sqrt(periods_per_year)


def cagr(returns: Sequence[float], *, periods_per_year: float = 1) -> float | None:
    """Compounded annualized growth rate from period returns. None if empty or equity <= 0."""
    n = len(returns)
    if n == 0 or periods_per_year <= 0:
        return None
    equity = 1.0
    for r in returns:
        equity *= 1.0 + float(r)
    if equity <= 0:
        return None
    return (equity ** (periods_per_year / n)) - 1.0


def max_drawdown_from_equity(equity_curve: Sequence[float]) -> float:
    """Max peak-to-trough drawdown from an equity curve. Returns >= 0.0."""
    if len(equity_curve) < 2:
        return 0.0
    peak = float(equity_curve[0])
    max_dd = 0.0
    for raw in equity_curve:
        val = float(raw)
        if val > peak:
            peak = val
        if peak > 0:
            dd = (peak - val) / peak
            if dd > max_dd:
                max_dd = dd
    return max_dd


@dataclass(frozen=True)
class MetricsSemantics:
    """Explicit statistical semantics carried alongside engine metrics."""

    return_compounding: str
    annualization_basis: str
    periods_per_year: float | None
    ddof: int
    risk_free_rate: float = 0.0
    mdd_basis: str = "compounded_period_returns"
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "return_compounding": self.return_compounding,
            "annualization_basis": self.annualization_basis,
            "periods_per_year": self.periods_per_year,
            "ddof": self.ddof,
            "risk_free_rate": self.risk_free_rate,
            "mdd_basis": self.mdd_basis,
            "notes": self.notes,
        }