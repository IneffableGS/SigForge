"""Cross-sectional diagnostics on a common daily clock. No sign selection or data I/O."""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from sigforge.indicators.series import DAY_MS
from sigforge.layer2_factor.ic import information_ratio, pearson
from sigforge.layer2_factor.multiscale_research import HORIZONS_H, SectionStatistics

from .bootstrap import circular_block_bootstrap


def _series(xs: list[float], block: int, seed: int, n_boot: int, continuous: bool) -> dict:
    n = len(xs)
    ci, lag = None, None
    if continuous and n:
        lag = pearson(xs[:-1], xs[1:])
        interval = circular_block_bootstrap(xs, block_size=block, n_boot=n_boot, seed=seed)
        if interval.ci_low is not None:
            ci = (interval.ci_low, interval.ci_high)
    return {
        "n_days": n, "mean": math.fsum(xs) / n if n else None, "icir": information_ratio(xs),
        "lag1": lag, "mean_ci95": ci, "status": "DIAGNOSTICS_ONLY" if ci else "INCONCLUSIVE",
    }


def factor_decay(
    history: Mapping[int, Mapping[int, SectionStatistics]], *,
    block_days: int = 7, n_boot: int = 2000, seed: int = 20261218,
) -> dict:
    """Keep one observation per UTC day regardless of asset count.

    Factor decay uses the same decision dates at every horizon. No imputation
    or joining across gaps for lags or block resampling. Report the realized
    day count and block equivalents, not an independent observation claim.
    """
    if (set(history) != set(HORIZONS_H) or type(block_days) is not int
            or block_days * 24 < max(HORIZONS_H) or type(n_boot) is not int or n_boot < 1):
        raise ValueError("INVALID_DECAY_CONTRACT")
    days = sorted(set.union(*(set(rows) for rows in history.values())))
    if any(type(d) is not int or d % DAY_MS for d in days):
        raise ValueError("INVALID_DAILY_CLOCK")
    common = [d for d in days if all(d in history[h] and history[h][d].status == "OK" for h in HORIZONS_H)]
    continuous = all(b - a == DAY_MS for a, b in zip(common, common[1:]))
    stats = {}
    for h in HORIZONS_H:
        rows = [history[h][d] for d in common]
        stats[h] = {
            "complete_days": sum(r.status == "OK" for r in history[h].values()),
            "ic": _series([r.ic for r in rows], block_days, seed, n_boot, continuous),
            "rank_ic": _series([r.rank_ic for r in rows], block_days, seed, n_boot, continuous),
            "quartile_returns": np.mean([r.quartile_returns for r in rows], axis=0).tolist() if rows else None,
            "asset_observations": sum(r.n for r in rows),
        }
    return {
        "frequency": "UTC_DAILY", "annualized": False, "observed_days": len(days),
        "common_days": common, "n_full_blocks": len(common) // block_days if continuous else None,
        "contiguous": continuous, "block_days": block_days, "n_boot": n_boot, "seed": seed,
        "horizons_hours": stats, "return_basis": "LONG_GROSS_FIXED_HORIZON",
    }
