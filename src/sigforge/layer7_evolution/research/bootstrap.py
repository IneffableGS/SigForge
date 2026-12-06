"""Shared statistical bootstrap primitives for new research callers.

Preserves all existing locked/historical per-module bootstrap implementations
untouched while providing reusable moving-block, circular-block, and cluster
bootstrap routines with explicit method metadata.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class BootstrapResult:
    """Structured output of a bootstrap mean / CI / p_positive check."""

    method: str
    mean: float | None
    ci_low: float | None
    ci_high: float | None
    p_positive: float | None
    n_samples: int
    block_size: int | None
    n_boot: int
    alpha: float
    seed: int
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "mean": self.mean,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "p_positive": self.p_positive,
            "n_samples": self.n_samples,
            "block_size": self.block_size,
            "n_boot": self.n_boot,
            "alpha": self.alpha,
            "seed": self.seed,
            "status": self.status,
        }


def _validate_boot_params(block_size: int, n_boot: int, alpha: float) -> None:
    if block_size < 1:
        raise ValueError("BLOCK_SIZE_LT_1")
    if n_boot < 1:
        raise ValueError("N_BOOT_LT_1")
    if not (0.0 < float(alpha) < 1.0):
        raise ValueError("ALPHA_OUT_OF_RANGE")


def moving_block_bootstrap(
    series: Sequence[float],
    *,
    block_size: int = 4,
    n_boot: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> BootstrapResult:
    """Moving-block bootstrap on contiguous blocks of length ``block_size``."""
    _validate_boot_params(block_size, n_boot, alpha)
    x = np.asarray(series, dtype=np.float64)
    n = int(len(x))
    mean_val = float(np.mean(x)) if n > 0 else None
    if n < max(2, 2 * block_size):
        return BootstrapResult(
            method="moving_block",
            mean=mean_val,
            ci_low=None,
            ci_high=None,
            p_positive=None,
            n_samples=n,
            block_size=block_size,
            n_boot=n_boot,
            alpha=alpha,
            seed=seed,
            status="INSUFFICIENT_SAMPLES",
        )
    rng = np.random.default_rng(seed)
    starts = np.arange(n - block_size + 1)
    k = int(np.ceil(n / block_size))
    means = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        picks = rng.choice(starts, size=k, replace=True)
        sample = np.concatenate([x[s : s + block_size] for s in picks])[:n]
        means[b] = float(np.mean(sample))
    lo, hi = np.quantile(means, [alpha / 2.0, 1.0 - alpha / 2.0])
    return BootstrapResult(
        method="moving_block",
        mean=mean_val,
        ci_low=float(lo),
        ci_high=float(hi),
        p_positive=float(np.mean(means <= 0.0)),
        n_samples=n,
        block_size=block_size,
        n_boot=n_boot,
        alpha=alpha,
        seed=seed,
        status="EVALUATED",
    )


def circular_block_bootstrap(
    series: Sequence[float],
    *,
    block_size: int = 4,
    n_boot: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> BootstrapResult:
    """Circular-block bootstrap wrapping indices modulo ``len(series)``."""
    _validate_boot_params(block_size, n_boot, alpha)
    x = np.asarray(series, dtype=np.float64)
    n = int(len(x))
    mean_val = float(np.mean(x)) if n > 0 else None
    if n < max(2, 2 * block_size):
        return BootstrapResult(
            method="circular_block",
            mean=mean_val,
            ci_low=None,
            ci_high=None,
            p_positive=None,
            n_samples=n,
            block_size=block_size,
            n_boot=n_boot,
            alpha=alpha,
            seed=seed,
            status="INSUFFICIENT_SAMPLES",
        )
    rng = np.random.default_rng(seed)
    k = int(np.ceil(n / block_size))
    offsets = np.arange(block_size)
    means = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        starts = rng.integers(0, n, size=k)
        idx = ((starts[:, None] + offsets[None, :]) % n).ravel()[:n]
        means[b] = float(np.mean(x[idx]))
    lo, hi = np.quantile(means, [alpha / 2.0, 1.0 - alpha / 2.0])
    return BootstrapResult(
        method="circular_block",
        mean=mean_val,
        ci_low=float(lo),
        ci_high=float(hi),
        p_positive=float(np.mean(means <= 0.0)),
        n_samples=n,
        block_size=block_size,
        n_boot=n_boot,
        alpha=alpha,
        seed=seed,
        status="EVALUATED",
    )


def cluster_bootstrap(
    values: Sequence[float],
    clusters: Sequence[str],
    *,
    n_boot: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> BootstrapResult:
    """Cluster bootstrap resampling whole cluster buckets with replacement."""
    _validate_boot_params(1, n_boot, alpha)
    if len(values) != len(clusters):
        raise ValueError("VALUES_CLUSTERS_LENGTH_MISMATCH")
    n = len(values)
    mean_val = float(np.mean(np.asarray(values, dtype=np.float64))) if n > 0 else None
    grouped: dict[str, list[float]] = {}
    for v, c in zip(values, clusters):
        grouped.setdefault(str(c), []).append(float(v))
    keys = sorted(grouped)
    if len(keys) < 2:
        return BootstrapResult(
            method="cluster",
            mean=mean_val,
            ci_low=None,
            ci_high=None,
            p_positive=None,
            n_samples=n,
            block_size=None,
            n_boot=n_boot,
            alpha=alpha,
            seed=seed,
            status="INSUFFICIENT_SAMPLES",
        )
    buckets = [np.asarray(grouped[k], dtype=np.float64) for k in keys]
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=np.float64)
    m = len(buckets)
    for b in range(n_boot):
        picks = rng.integers(0, m, size=m)
        sample = np.concatenate([buckets[idx] for idx in picks])
        means[b] = float(np.mean(sample))
    lo, hi = np.quantile(means, [alpha / 2.0, 1.0 - alpha / 2.0])
    return BootstrapResult(
        method="cluster",
        mean=mean_val,
        ci_low=float(lo),
        ci_high=float(hi),
        p_positive=float(np.mean(means <= 0.0)),
        n_samples=n,
        block_size=None,
        n_boot=n_boot,
        alpha=alpha,
        seed=seed,
        status="EVALUATED",
    )


__all__ = [
    "BootstrapResult",
    "circular_block_bootstrap",
    "cluster_bootstrap",
    "moving_block_bootstrap",
]
