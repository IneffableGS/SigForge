# src/sigforge/layer7_evolution/alpha/scorecard.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sigforge.layer2_factor.ic import information_ratio
from sigforge.layer2_forecast.risk_metrics import sharpe, max_drawdown, calmar
from sigforge.layer7_evolution.alpha.decay import rolling_ic_stability


@dataclass
class AlphaScorecard:
    hypothesis_id: str
    ic_mean: float | None
    ic_ir: float | None
    sharpe: float | None
    max_dd: float | None
    calmar: float | None
    stability: float | None
    decay: float | None
    execution_quality: float | None
    sample_n: int
    is_oos: Literal["IS", "OOS"]
    # Raw IC series evidence (ADR-EP1 AD-2 / I5): canonical normalization must
    # NOT mutate this list; Alpha Memory keeps raw + normalized side by side.
    ic_series: list[float] | None = None


def build_scorecard(
    *,
    hypothesis_id: str,
    ics: list[float],
    window_returns: list[float],
    is_oos: Literal["IS", "OOS"],
    periods_per_year: int = 1,
    decay: float | None = None,
    execution_quality: float | None = None,
) -> AlphaScorecard:
    """Aggregate all judge metrics into one serializable scorecard.
    Pure computation only: reads metric inputs, never touches execution/TradeIntent.
    """
    ic_mean = (sum(ics) / len(ics)) if ics else None
    ic_ir = information_ratio(ics)
    sh = sharpe(window_returns, periods_per_year=periods_per_year)
    mdd = max_drawdown(window_returns) if window_returns else None
    ann_return = (sum(window_returns) / len(window_returns)) if window_returns else 0.0
    cal = calmar(annualized_return=ann_return, max_dd=mdd) if mdd else None
    stab = rolling_ic_stability(ics)
    return AlphaScorecard(
        hypothesis_id=hypothesis_id,
        ic_mean=ic_mean,
        ic_ir=ic_ir,
        sharpe=sh,
        max_dd=mdd,
        calmar=cal,
        stability=stab,
        decay=decay,
        execution_quality=execution_quality,
        sample_n=len(ics),
        is_oos=is_oos,
        ic_series=list(ics) if ics else None,
    )
