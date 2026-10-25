"""H-XREV-4H evaluator (frozen with docs/research/2026-10-26-h-xrev-4h-preregistration.md).

Cross-sectional short-horizon reversal on the universe v2 4h panel
(``layer2_factor.v2_panels``): at each 4h timestamp, long the 30% of symbols
with the lowest trailing 4h return and short the 30% with the highest
(``factor_long_short_returns`` with ``expected_direction="short"``), net of
2 x ``PRODUCTION_CONSERVATIVE_TCA_BPS`` per period (full turnover of both
legs). The panel's factor at ``ts`` uses only bars closed before ``ts`` and
its forward return is the bar starting at ``ts``, so every period is
point-in-time; 4h periods do not overlap.

The past year was used to discover the effect, so only timestamps after the
freeze count. The gate is evaluated once, at ``MIN_PERIODS`` periods.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.alpha.measure import factor_long_short_returns
from sigforge.layer7_evolution.research.wave2a import PanelTrade
from sigforge.layer7_evolution.research.wave2b import time_block_bootstrap_mean_ci

UNIT_ID = "H-XREV-4H"
FACTOR_ID = "ret_4h"
HORIZON = "4h"
EXPECTED_DIRECTION = "short"  # reversal: the factor's low end is held long
QUANTILE = 0.3
COST_BPS = PRODUCTION_CONSERVATIVE_TCA_BPS
MIN_PERIODS = 360
MIN_TRADES = 50
MIN_CI_LOW_BPS = 22.0
BLOCK_SIZE = 6  # one day of 4h periods
SEED = 0
N_BOOT = 2000


def periods_after(timestamps: Sequence[str], freeze_at: datetime) -> list[str]:
    return [ts for ts in sorted(timestamps) if datetime.fromisoformat(ts) >= freeze_at]


def build_periods(factor_store, *, exchange: str, timestamps: Sequence[str]) -> list[PanelTrade]:
    """One portfolio period per timestamp that has a forward return for at least two symbols."""
    usable = [ts for ts in timestamps
              if len(factor_store.load_forward_returns(ts=ts, exchange=exchange, horizon=HORIZON)) >= 2]
    nets = factor_long_short_returns(factor_store, exchange=exchange, factor_id=FACTOR_ID, horizon=HORIZON,
                                     timestamps=usable, expected_direction=EXPECTED_DIRECTION,
                                     quantile=QUANTILE, cost_bps=COST_BPS)
    cost = 2 * COST_BPS
    return [PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(ts).timestamp()), direction=1,
                       regime="all", gross_bps=net * 1e4 + cost, net_bps=net * 1e4, mae_bps=None)
            for ts, net in zip(usable, nets)]


def evaluate(periods: Sequence[PanelTrade]) -> dict[str, Any]:
    n = len(periods)
    base = {"unit_id": UNIT_ID, "n_periods": n, "min_periods": MIN_PERIODS, "cost_bps_per_period": 2 * COST_BPS}
    if n < MIN_PERIODS:
        return {**base, "verdict": "EVIDENCE MISSING", "reason": f"{n} of {MIN_PERIODS} periods"}
    low, mean, high = time_block_bootstrap_mean_ci(periods, block_size=BLOCK_SIZE, seed=SEED, n_boot=N_BOOT)
    passed = n >= MIN_TRADES and mean is not None and mean > 0 and low is not None and low >= MIN_CI_LOW_BPS
    return {**base, "verdict": "PASS" if passed else "FAIL", "net_edge_bps": mean, "ci_low_bps": low,
            "ci_high_bps": high, "gross_mean_bps": sum(p.gross_bps for p in periods) / n}
