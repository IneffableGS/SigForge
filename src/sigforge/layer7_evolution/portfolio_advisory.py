"""Wave F3: portfolio advisory engine (advisory only).

Correlation matrix, inverse-volatility weights, concentration and a notional
allocation advice (within capital_max). Never touches capital management,
execution, or orders. Fail-closed: <2 symbols or missing data -> no_data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return None
    return num / (den_x * den_y)


@dataclass(frozen=True)
class PortfolioAdvisoryReport:
    available: bool
    symbols: tuple[str, ...]
    correlation: dict[str, dict[str, float]]
    inverse_vol_weights: dict[str, float]
    concentration: float
    capital_max: float
    allocation_advice: dict[str, float]
    no_data: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "symbols": list(self.symbols),
            "correlation": {
                s: dict(v) for s, v in sorted(self.correlation.items())
            },
            "inverse_vol_weights": dict(self.inverse_vol_weights),
            "concentration": self.concentration,
            "capital_max": self.capital_max,
            "allocation_advice": dict(self.allocation_advice),
            "no_data": self.no_data,
            "reasons": list(self.reasons),
        }


def build_portfolio_advisory(
    returns_by_symbol: dict[str, list[float]],
    *,
    capital_max: float,
) -> PortfolioAdvisoryReport:
    symbols = [s for s, r in returns_by_symbol.items() if len(r) >= 2]
    if len(symbols) < 2:
        return PortfolioAdvisoryReport(
            available=False,
            symbols=tuple(symbols),
            correlation={},
            inverse_vol_weights={},
            concentration=0.0,
            capital_max=float(capital_max),
            allocation_advice={},
            no_data=True,
            reasons=("insufficient symbols (<2) for portfolio advisory",),
        )
    correlation: dict[str, dict[str, float]] = {}
    vols: dict[str, float] = {}
    for a in symbols:
        correlation[a] = {}
        mean_a = sum(returns_by_symbol[a]) / len(returns_by_symbol[a])
        vols[a] = math.sqrt(
            sum((x - mean_a) ** 2 for x in returns_by_symbol[a])
            / (len(returns_by_symbol[a]) - 1)
        ) or 1e-9
        for b in symbols:
            if a == b:
                correlation[a][b] = 1.0
            else:
                corr = _pearson(returns_by_symbol[a], returns_by_symbol[b])
                correlation[a][b] = round(corr, 4) if corr is not None else 0.0
    inv_vol = {s: 1.0 / vols[s] for s in symbols}
    total = sum(inv_vol.values())
    weights = {s: inv_vol[s] / total for s in symbols}
    concentration = sum(w * w for w in weights.values())
    allocation = {s: round(weights[s] * float(capital_max), 4) for s in symbols}
    return PortfolioAdvisoryReport(
        available=True,
        symbols=tuple(symbols),
        correlation=correlation,
        inverse_vol_weights={s: round(w, 4) for s, w in weights.items()},
        concentration=round(concentration, 4),
        capital_max=float(capital_max),
        allocation_advice=allocation,
        no_data=False,
    )
