"""As-of common risk on synchronous simple returns, separate from tail dependence."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import ClassVar

import numpy as np

from .tail_risk import HOUR_MS, TailRiskConfig, _finite, _integer, risk_fingerprint, simple_returns, visible_clock


@dataclass(frozen=True)
class DependenceSnapshot:
    as_of_ms: int
    end_ms: int
    step_ms: int
    n: int
    symbols: tuple[str, ...]
    benchmark: str
    data_version: str
    data_sha256: str
    decay: float
    init_window: int
    min_abs_correlation: float
    covariance: tuple[tuple[float, ...], ...]
    correlation: tuple[tuple[float, ...], ...]
    beta: tuple[float, ...]
    edges: tuple[tuple[str, str, float], ...]
    groups: tuple[tuple[str, ...], ...]
    tail_dependence: ClassVar[None] = None
    authorizes_orders: ClassVar[bool] = False


def _components(names, edges):
    """Connected components of the absolute-correlation graph, including isolated names."""
    neighbours = {s: set() for s in names}
    for a, b, _ in edges:
        neighbours[a].add(b)
        neighbours[b].add(a)
    for name in names:
        if name not in neighbours:
            continue
        group, todo = set(), {name}
        while todo:
            s = todo.pop()
            group.add(s)
            todo.update(neighbours.pop(s) - group)
        yield tuple(sorted(group))


def dependence_snapshot(
    returns: Mapping[str, Sequence[float]], *, benchmark: str, min_abs_correlation: float,
    event_time_ms: Sequence[int], available_at_ms: Sequence[int], as_of_ms: int,
    step_ms: int, data_version: str, config: TailRiskConfig = TailRiskConfig(),
) -> DependenceSnapshot:
    """Next BAR conditional covariance, in simple return squared, without annualization.

    Provide a full common clock and maximum publication time across all inputs
    at each close. The benchmark is a member of that clock. Freeze the edge
    threshold before evaluation. Correlation edges retain their sign even
    when the absolute value is used for conservative common-risk grouping.
    This is not the trailing OLS used to compute past momentum residuals.
    """
    if (len(returns) < 2 or benchmark not in returns
            or not all(isinstance(s, str) and s.strip() for s in (*returns, data_version))
            or not _integer(step_ms) or step_ms not in (HOUR_MS, 4 * HOUR_MS)
            or not _finite(min_abs_correlation) or not 0 < min_abs_correlation <= 1):
        raise ValueError("INVALID_DEPENDENCE_CONTRACT")
    if any(len(r) != len(event_time_ms) for r in returns.values()):
        raise ValueError("MISALIGNED_DEPENDENCE_INPUT")
    t, a = visible_clock(event_time_ms, available_at_ms, as_of_ms=as_of_ms, step_ms=step_ms)
    start = config.init_window
    if len(t) < start:
        raise ValueError("WARMUP")
    symbols = tuple(sorted(returns))
    panel = np.column_stack([simple_returns(returns[s][:len(t)]) for s in symbols])
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            cov = np.cov(panel[:start], rowvar=False, ddof=1)
            if np.any(np.diag(cov) <= config.min_scale**2):
                raise ValueError("INVALID_SCALE")
            # A common rank-one update, never pairwise deletion of missing data.
            for row in panel[start:]:
                cov *= config.decay
                cov += (1 - config.decay) * np.outer(row, row)
                if np.any(np.diag(cov) <= config.min_scale**2):
                    raise ValueError("INVALID_SCALE")
            sig = np.sqrt(np.diag(cov))
            corr = cov / np.outer(sig, sig)
            j = symbols.index(benchmark)
            beta = cov[:, j] / cov[j, j]
    except FloatingPointError as exc:
        raise ValueError("INVALID_DEPENDENCE_MATRIX") from exc
    if (not all(np.isfinite(v).all() for v in (cov, corr, beta))
            or np.max(np.abs(corr)) > 1 + 1e-12):
        raise ValueError("INVALID_DEPENDENCE_MATRIX")
    np.clip(corr, -1., 1., out=corr)  # roundoff only
    np.fill_diagonal(corr, 1.)
    edges = tuple((symbols[i], symbols[k], float(corr[i, k]))
                  for i, k in zip(*np.triu_indices(len(symbols), k=1), strict=True)
                  if abs(corr[i, k]) >= min_abs_correlation)
    digest = risk_fingerprint(dict(
        model="simple_ewma_dependence/1", benchmark=benchmark, symbols=symbols, data_version=data_version,
        step_ms=int(step_ms), decay=float(config.decay), init_window=int(start),
        min_scale=float(config.min_scale), min_abs_correlation=float(min_abs_correlation),
    ), t, a, panel)
    return DependenceSnapshot(
        as_of_ms, int(t[-1]), step_ms, len(t), symbols, benchmark, data_version, digest,
        config.decay, start, min_abs_correlation, tuple(tuple(map(float, row)) for row in cov),
        tuple(tuple(map(float, row)) for row in corr), tuple(map(float, beta)),
        edges, tuple(_components(symbols, edges)),
    )
