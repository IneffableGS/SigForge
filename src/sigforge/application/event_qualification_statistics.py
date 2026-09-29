"""EVQ-2: canonical directional event statistics (Long / Short).

Computes per-direction OOS forward statistics from a direction-adjusted gross
return series (bps, positive = edge direction):

    gross_mean -> minus canonical conservative_tca cost -> net_edge
    significance -> two-sided 95% CI from the shared circular block bootstrap
    resampling core (``claim_stats.circular_block_bootstrap_means``); quantile
    and decision semantics live here, not in the shared core.

Sample gate (``n >= min_n``) is recorded, never bypassed: a small n with a
large net still reports ``sample_sufficient = False`` and the verdict layer
maps it to INSUFFICIENT without consulting net or CI.

Stability and regime are diagnostic-only (HD-04 Model E / HD-05 Option B):
they are computed/recorded for provenance and can never enter a verdict.
This module emits no verdict at all; verdicts belong to
``event_qualification_verdict``.

Inputs must be time-ordered for the split-half time description to be
meaningful; ordering itself is the caller's (measurement plane) provenance.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Literal

from sigforge.layer7_evolution.alpha.claim_stats import (
    circular_block_bootstrap_means,
)

Direction = Literal["long", "short"]

DIRECTIONS: tuple[str, str] = ("long", "short")
CI_LEVEL: float = 0.95
CI_ALPHA: float = 1.0 - CI_LEVEL


class EventStatisticsError(RuntimeError):
    """Fail-closed statistics error (machine-readable reason)."""


def derive_event_seed(*parts: str) -> int:
    """Canonical deterministic seed from input identity parts."""
    if not parts:
        raise EventStatisticsError("EVENT_SEED_PARTS_MISSING")
    for part in parts:
        if not isinstance(part, str) or not part:
            raise EventStatisticsError("EVENT_SEED_PART_INVALID")
    digest = hashlib.sha256(
        json.dumps(list(parts), separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()
    return int(digest[:16], 16)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


@dataclass(frozen=True)
class DirectionalEventStats:
    direction: str
    n: int
    gross_mean_bps: float | None
    cost_bps: float
    cost_provenance: str
    net_edge_bps: float | None
    ci_low_bps: float | None
    ci_high_bps: float | None
    bootstrap_r: int
    bootstrap_seed: int
    sample_sufficient: bool
    stability_diagnostic: dict[str, Any]
    regime_diagnostic: dict[str, Any]


def _validate_returns(returns: Any) -> list[float]:
    if not isinstance(returns, list):
        raise EventStatisticsError("EVENT_RETURNS_INVALID")
    values: list[float] = []
    for item in returns:
        if not _is_number(item) or not math.isfinite(item):
            raise EventStatisticsError("EVENT_RETURNS_INVALID")
        values.append(float(item))
    return values


def _split_half_description(values: list[float], cost: float) -> dict[str, Any]:
    if len(values) < 2:
        return {"status": "unavailable", "reason": "fewer than 2 samples"}
    half = len(values) // 2
    first = values[:half]
    second = values[half:]
    return {
        "status": "diagnostic_only",
        "blocking": False,
        "first_half_n": len(first),
        "second_half_n": len(second),
        "first_half_net_bps": sum(first) / len(first) - cost,
        "second_half_net_bps": sum(second) / len(second) - cost,
    }


def _regime_description(tags: Any, n: int) -> dict[str, Any]:
    if tags is None:
        return {"status": "unavailable", "reason": "no regime tags supplied"}
    if not isinstance(tags, list):
        raise EventStatisticsError("EVENT_REGIME_INVALID")
    if len(tags) != n:
        raise EventStatisticsError("EVENT_REGIME_INVALID")
    counts: dict[str, int] = {}
    for tag in tags:
        if not isinstance(tag, str) or not tag.strip():
            raise EventStatisticsError("EVENT_REGIME_INVALID")
        counts[tag] = counts.get(tag, 0) + 1
    return {"status": "diagnostic_only", "blocking": False, "counts": counts}


def compute_directional_stats(
    *,
    direction: str,
    gross_returns_bps: list[float],
    cost_bps: float,
    cost_provenance: str,
    min_n: int,
    bootstrap_r: int,
    seed: int,
    regime_tags: list[str] | None = None,
) -> DirectionalEventStats:
    """Compute one direction's event statistics (no verdict)."""
    if direction not in DIRECTIONS:
        raise EventStatisticsError("EVENT_DIRECTION_INVALID")
    values = _validate_returns(gross_returns_bps)
    if not _is_number(cost_bps) or not math.isfinite(cost_bps) or cost_bps <= 0:
        raise EventStatisticsError("EVENT_COST_INVALID")
    if not isinstance(cost_provenance, str) or not cost_provenance.strip():
        raise EventStatisticsError("EVENT_COST_PROVENANCE_MISSING")
    if not isinstance(min_n, int) or isinstance(min_n, bool) or min_n < 1:
        raise EventStatisticsError("EVENT_SAMPLE_THRESHOLD_INVALID")
    if (
        not isinstance(bootstrap_r, int)
        or isinstance(bootstrap_r, bool)
        or bootstrap_r < 1
    ):
        raise EventStatisticsError("EVENT_BOOTSTRAP_CONFIG_INVALID")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise EventStatisticsError("EVENT_BOOTSTRAP_CONFIG_INVALID")

    cost = float(cost_bps)
    n = len(values)
    sufficient = n >= min_n
    gross = sum(values) / n if n else None
    net = gross - cost if gross is not None else None
    low: float | None = None
    high: float | None = None
    if n >= 2:
        import numpy as np

        means = circular_block_bootstrap_means(values, r=bootstrap_r, seed=seed)
        low = float(np.quantile(means, CI_ALPHA / 2.0)) - cost
        high = float(np.quantile(means, 1.0 - CI_ALPHA / 2.0)) - cost
    return DirectionalEventStats(
        direction=direction,
        n=n,
        gross_mean_bps=gross,
        cost_bps=cost,
        cost_provenance=cost_provenance,
        net_edge_bps=net,
        ci_low_bps=low,
        ci_high_bps=high,
        bootstrap_r=bootstrap_r,
        bootstrap_seed=seed,
        sample_sufficient=sufficient,
        stability_diagnostic=_split_half_description(values, cost),
        regime_diagnostic=_regime_description(regime_tags, n),
    )
