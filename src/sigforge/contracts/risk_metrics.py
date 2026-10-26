from __future__ import annotations

import math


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