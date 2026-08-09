"""Sprint 3A Commit 4: orderbook factor IC/OOS evidence — RESEARCH ONLY.

Deterministic replay of a SIMULATED orderbook factor series through the
factor -> return -> IC -> OOS chain. The output proves the data plane
pipeline RUNS end to end (gate criterion); it is explicitly NOT live alpha
evidence. Every record is marked SIMULATED / RESEARCH_ONLY.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any

from sigforge.layer2_factor.ic import information_ratio, pearson
from sigforge.layer2_factor.orderbook_timeseries import ORDERBOOK_TIMESERIES_FACTOR_IDS
from sigforge.layer2_factor.trades import TRADES_FACTOR_IDS

DISCLAIMER = (
    "SIMULATED / RESEARCH_ONLY - pipeline integrity evidence, "
    "not live alpha validity"
)

_IC_LOOKBACK = 5


def _simulated_series(
    n_windows: int, seed: int
) -> tuple[dict[str, list[float]], list[float]]:
    """Deterministic simulated factor + forward-return series (NOT live data)."""
    rng = random.Random(seed)
    factor_ids = ORDERBOOK_TIMESERIES_FACTOR_IDS + TRADES_FACTOR_IDS
    factors: dict[str, list[float]] = {fid: [] for fid in factor_ids}
    returns: list[float] = []
    for w in range(n_windows):
        ofi = math.sin(w / 5.0) * 0.5 + (rng.random() - 0.5) * 0.2
        trend = math.cos(w / 7.0) * 0.3 + (rng.random() - 0.5) * 0.1
        factors["ob_ofi_1m"].append(ofi)
        factors["ob_depth_slope_trend"].append(trend)
        factors["ob_cvd_slope_1m"].append(
            math.cos(w / 9.0) * 0.4 + (rng.random() - 0.5) * 0.15
        )
        returns.append(0.005 * ofi + (rng.random() - 0.5) * 0.01)
    return factors, returns


@dataclass(frozen=True)
class OrderbookEvidenceReport:
    factor_ids: tuple[str, ...]
    ic_series: dict[str, list[float]]
    ic_mean: dict[str, float]
    ic_ir: dict[str, float | None]
    oos_ic_mean: dict[str, float]
    sample_windows: int
    simulated: bool = True
    research_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "factor_ids": list(self.factor_ids),
            "ic_series": self.ic_series,
            "ic_mean": self.ic_mean,
            "ic_ir": self.ic_ir,
            "oos_ic_mean": self.oos_ic_mean,
            "sample_windows": self.sample_windows,
            "simulated": True,
            "research_only": True,
            "disclaimer": DISCLAIMER,
        }


def run_orderbook_evidence_replay(
    *,
    n_windows: int = 120,
    seed: int = 42,
    oos_fraction: float = 0.3,
) -> OrderbookEvidenceReport:
    """Replay the simulated series through IC / OOS (deterministic, research-only)."""
    factors, returns = _simulated_series(n_windows, seed)
    split = max(1, int(n_windows * (1.0 - oos_fraction)))
    ic_series: dict[str, list[float]] = {}
    ic_mean: dict[str, float] = {}
    ic_ir: dict[str, float | None] = {}
    oos_ic_mean: dict[str, float] = {}
    factor_ids = ORDERBOOK_TIMESERIES_FACTOR_IDS + TRADES_FACTOR_IDS
    for fid in factor_ids:
        xs = factors[fid]
        ics = [
            v
            for i in range(_IC_LOOKBACK, n_windows)
            if (v := pearson(xs[i - _IC_LOOKBACK : i], returns[i - _IC_LOOKBACK : i]))
            is not None
        ]
        ic_series[fid] = ics
        ic_mean[fid] = round(sum(ics) / len(ics), 4) if ics else 0.0
        ic_ir[fid] = information_ratio(ics)
        oos_ic = pearson(xs[split:], returns[split:])
        oos_ic_mean[fid] = round(oos_ic, 4) if oos_ic is not None else 0.0
    return OrderbookEvidenceReport(
        factor_ids=tuple(factor_ids),
        ic_series=ic_series,
        ic_mean=ic_mean,
        ic_ir=ic_ir,
        oos_ic_mean=oos_ic_mean,
        sample_windows=n_windows,
    )
