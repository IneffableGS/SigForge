"""Per-window claim statistics (ADR-0514 / EP1 Phase 11 I4).

Each OOS cycle computes its own single-sided bootstrap CI over ITS OWN
normalized IC series; cross-cycle pooling is impossible by construction
(HG-3). All positive conditions are AND hard gates (GATE-AND). Bootstrap is a
circular block bootstrap (block length = max(1, int(sqrt(n))), R =
ClaimPolicy.bootstrap_r) with a per-window independent seed stream.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from sigforge.layer2_factor.ic import information_ratio
from sigforge.layer7_evolution.alpha.canonical import canonicalize_ic_series
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
from sigforge.layer7_evolution.alpha.decay import rolling_ic_stability

_WINDOW_SEED_MULTIPLIER = 0x9E3779B97F4A7C15


@dataclass(frozen=True)
class WindowClaimStats:
    ic_mean: float
    ic_ir: float | None
    hit_rate: float
    stability: float | None
    ci_lower: float
    ci_upper: float
    sample_n: int


def derive_window_seed(base_seed: int, window_index: int) -> int:
    """Per-window independent seed stream (HG-3): windows never share a stream."""
    return base_seed ^ (_WINDOW_SEED_MULTIPLIER * (window_index + 1))


def normalize_ics(ics: list[float], expected_direction: str) -> list[float]:
    """Direction-normalized IC series (reuses canonical.canonicalize_ic_series)."""
    return canonicalize_ic_series(ics, expected_direction)


def circular_block_bootstrap_means(
    values: list[float],
    *,
    r: int,
    seed: int,
) -> np.ndarray:
    """Shared circular block bootstrap resampling core.

    Generic over any 1-D series (block length = max(1, int(sqrt(n)))); quantile
    and decision semantics belong to callers. Extracted from ``_bootstrap_ci``
    without behavior change: same seed stream, same blocks, same means.
    """
    arr = np.asarray(list(values), dtype=float)
    n = int(arr.shape[0])
    if n < 2:
        raise ValueError("bootstrap requires >= 2 samples")
    if r < 1:
        raise ValueError("bootstrap requires >= 1 repetition")
    rng = np.random.default_rng(seed)
    block = max(1, int(math.sqrt(n)))
    blocks_per_sample = math.ceil(n / block)
    means = np.empty(r, dtype=float)
    for i in range(r):
        starts = rng.integers(0, n, size=blocks_per_sample)
        pieces = [arr[(start + np.arange(block)) % n] for start in starts]
        sample = np.concatenate(pieces)[:n]
        means[i] = sample.mean()
    return means


def _bootstrap_ci(
    ics: list[float],
    *,
    ci_level: float,
    r: int,
    window_seed: int,
) -> tuple[float, float]:
    """Circular block bootstrap over THIS window's IC series only (HG-3)."""
    means = circular_block_bootstrap_means(ics, r=r, seed=window_seed)
    alpha = 1.0 - ci_level
    lower = float(np.quantile(means, alpha))
    upper = float(np.quantile(means, 1.0 - alpha))
    return lower, upper


def window_claim_stats(
    normalized_ics: list[float],
    policy: ClaimPolicy,
    *,
    window_seed: int,
) -> WindowClaimStats:
    """One OOS cycle's statistics, computed from its own IC series only."""
    if not normalized_ics:
        raise ValueError("normalized_ics must be non-empty")
    n = len(normalized_ics)
    ic_mean = sum(normalized_ics) / n
    ic_ir = information_ratio(normalized_ics)
    hit_rate = sum(1 for x in normalized_ics if x > 0) / n
    stability = rolling_ic_stability(normalized_ics)
    ci_lower, ci_upper = _bootstrap_ci(
        normalized_ics,
        ci_level=policy.ci_level,
        r=policy.bootstrap_r,
        window_seed=window_seed,
    )
    return WindowClaimStats(
        ic_mean=ic_mean,
        ic_ir=ic_ir,
        hit_rate=hit_rate,
        stability=stability,
        ci_lower=ci_lower,
        ci_upper=ci_upper,
        sample_n=n,
    )


def evaluate_window(
    stats: WindowClaimStats,
    normalized_ic_mean: float,
    falsifiable_ic_range: tuple[float, float],
    policy: ClaimPolicy,
) -> bool:
    """AND hard gates: all positive conditions must hold (GATE-AND)."""
    _, hi = falsifiable_ic_range
    conditions = [
        stats.sample_n >= policy.sample_n_min,
        stats.ic_ir is not None and stats.ic_ir >= policy.ic_ir_min,
        stats.hit_rate > policy.hit_rate_min,
        stats.stability is not None and stats.stability >= policy.stability_min,
        stats.ci_lower > policy.ci_lower_bound_min,
        normalized_ic_mean > hi,
    ]
    return all(conditions)


def decide_falsified(
    stats: WindowClaimStats,
    normalized_ic_mean: float,
    falsifiable_ic_range: tuple[float, float],
) -> bool:
    """FALSIFIED: CI upper bound < 0, or normalized mean inside the noise band."""
    lo, hi = falsifiable_ic_range
    if stats.ci_upper < 0.0:
        return True
    return lo <= normalized_ic_mean <= hi
