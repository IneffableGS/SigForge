"""OI-11 step 4 hypothesis family evaluator (frozen with
docs/research/2026-10-26-h-newinfo-family-preregistration.md).

Four units, one per new information source, each a cross-sectional
long-short portfolio over universe v2 (``measure.factor_long_short_returns``,
top / bottom 30%, net of 2 x ``PRODUCTION_CONSERVATIVE_TCA_BPS`` per period)
on the point-in-time panels of ``layer2_factor.derivative_panels``. Only
periods at or after ``FREEZE_AT`` count; each unit is evaluated once, at its
``min_periods``; before that the verdict is EVIDENCE MISSING.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.alpha.measure import factor_long_short_returns
from sigforge.layer7_evolution.research.wave2a import PanelTrade
from sigforge.layer7_evolution.research.wave2b import time_block_bootstrap_mean_ci

FREEZE_AT = datetime.fromisoformat("2026-10-26T00:00:00+00:00")
QUANTILE = 0.3
COST_BPS = PRODUCTION_CONSERVATIVE_TCA_BPS
MIN_TRADES = 50
MIN_CI_LOW_BPS = 22.0
SEED = 0
N_BOOT = 2000
FAMILY_SIZE = 4


@dataclass(frozen=True)
class Unit:
    unit_id: str
    panel_db: str  # file under data/panels_v2/
    factor_id: str
    horizon: str
    expected_direction: str  # "long": hold the top of the factor; "short": hold the bottom
    min_periods: int
    block_size: int  # periods per day


UNITS: dict[str, Unit] = {
    u.unit_id: u for u in (
        Unit("H-TAKER-4H", "factor_panel_v2_4h_deriv.db", "taker_4h", "4h", "long", 360, 6),
        Unit("H-OICONF-4H", "factor_panel_v2_4h_deriv.db", "oiconf_4h", "4h", "long", 360, 6),
        Unit("H-FUND-4H", "factor_panel_v2_4h_deriv.db", "funding", "4h", "short", 360, 6),
        Unit("H-OFLOW-1H", "factor_panel_v2_1h_flow.db", "flow_1h", "1h", "long", 720, 24),
    )
}


def post_freeze(timestamps: Sequence[str]) -> list[str]:
    return [ts for ts in sorted(timestamps) if datetime.fromisoformat(ts) >= FREEZE_AT]


def build_periods(unit: Unit, factor_store, *, exchange: str, timestamps: Sequence[str]) -> list[PanelTrade]:
    usable = [ts for ts in timestamps
              if sum(1 for fid in factor_store.load_panel(ts=ts, exchange=exchange).values()
                     if unit.factor_id in fid) >= 2]
    nets = factor_long_short_returns(factor_store, exchange=exchange, factor_id=unit.factor_id,
                                     horizon=unit.horizon, timestamps=usable,
                                     expected_direction=unit.expected_direction, quantile=QUANTILE,
                                     cost_bps=COST_BPS)
    cost = 2 * COST_BPS
    return [PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(ts).timestamp()), direction=1,
                       regime="all", gross_bps=net * 1e4 + cost, net_bps=net * 1e4, mae_bps=None)
            for ts, net in zip(usable, nets)]


def evaluate(unit: Unit, periods: Sequence[PanelTrade]) -> dict[str, Any]:
    n = len(periods)
    base = {"unit_id": unit.unit_id, "family_size": FAMILY_SIZE, "n_periods": n, "min_periods": unit.min_periods,
            "cost_bps_per_period": 2 * COST_BPS}
    if n < unit.min_periods:
        return {**base, "verdict": "EVIDENCE MISSING", "reason": f"{n} of {unit.min_periods} periods"}
    low, mean, high = time_block_bootstrap_mean_ci(periods, block_size=unit.block_size, seed=SEED, n_boot=N_BOOT)
    passed = n >= MIN_TRADES and mean is not None and mean > 0 and low is not None and low >= MIN_CI_LOW_BPS
    return {**base, "verdict": "PASS" if passed else "FAIL", "net_edge_bps": mean, "ci_low_bps": low,
            "ci_high_bps": high, "gross_mean_bps": sum(p.gross_bps for p in periods) / n}
