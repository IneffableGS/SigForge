# src/sigforge/layer7_evolution/alpha/scorecard.py
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

from sigforge.layer2_factor.ic import information_ratio
from sigforge.contracts.risk_metrics import sharpe, max_drawdown, calmar
from sigforge.layer7_evolution.alpha.decay import rolling_ic_stability


HOURS_PER_YEAR = 365 * 24


@dataclass
class AlphaScorecard:
    hypothesis_id: str
    ic_mean: float | None
    ic_ir: float | None
    # Unit note (HG-AUDIT-1025-05): ``sharpe`` is the per-period Sharpe of the
    # window returns unless the caller passes periods_per_year, and ``calmar``
    # uses the per-period mean return. Since HG-OI02-1026 the canonical
    # hypothesis gate judges ``sharpe_annualized`` / ``calmar_annualized``; only
    # the legacy evaluate_gate still reads these per-period fields.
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
    # Annualized on non-overlapping samples when the return horizon and the
    # sample spacing are known; None (UNKNOWN) otherwise, never guessed.
    sharpe_annualized: float | None = None
    calmar_annualized: float | None = None
    annualization: dict[str, Any] | None = None


def annualized_metrics(
    returns: list[float], *, horizon_hours: float | None, spacing_hours: float | None
) -> dict[str, Any]:
    """Annualized Sharpe and Calmar of a return series sampled every ``spacing_hours``
    whose returns each cover ``horizon_hours``.

    Overlapping samples (horizon > spacing) are thinned to every k-th return,
    k = ceil(horizon / spacing), so the series used is non-overlapping; each kept
    return is one period of max(horizon, spacing) hours.
    """
    if not returns or not horizon_hours or not spacing_hours or horizon_hours <= 0 or spacing_hours <= 0:
        return {"basis": "UNKNOWN", "sharpe_annualized": None, "calmar_annualized": None}
    step = max(1, math.ceil(horizon_hours / spacing_hours))
    thinned = list(returns[::step])
    period_hours = max(horizon_hours, spacing_hours)
    periods_per_year = HOURS_PER_YEAR / period_hours
    sh = sharpe(thinned, periods_per_year=periods_per_year)
    mdd = max_drawdown(thinned) if thinned else 0.0
    ann_return = (sum(thinned) / len(thinned)) * periods_per_year if thinned else 0.0
    return {
        "basis": "non_overlapping",
        "horizon_hours": horizon_hours,
        "spacing_hours": spacing_hours,
        "thinning_step": step,
        "samples_used": len(thinned),
        "periods_per_year": periods_per_year,
        "sharpe_annualized": sh,
        "calmar_annualized": calmar(annualized_return=ann_return, max_dd=mdd) if mdd else None,
    }


def build_scorecard(
    *,
    hypothesis_id: str,
    ics: list[float],
    window_returns: list[float],
    is_oos: Literal["IS", "OOS"],
    periods_per_year: int = 1,
    decay: float | None = None,
    execution_quality: float | None = None,
    return_horizon_hours: float | None = None,
    sample_spacing_hours: float | None = None,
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
    ann = annualized_metrics(
        window_returns, horizon_hours=return_horizon_hours, spacing_hours=sample_spacing_hours
    )
    return AlphaScorecard(
        sharpe_annualized=ann["sharpe_annualized"],
        calmar_annualized=ann["calmar_annualized"],
        annualization=ann,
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
