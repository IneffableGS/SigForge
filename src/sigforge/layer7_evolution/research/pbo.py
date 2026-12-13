"""Probability of Backtest Overfitting (PBO) via Combinatorially Symmetric Cross-Validation.

Bailey, Borwein, Lopez de Prado & Zhu, "The Probability of Backtest Overfitting"
(Journal of Computational Finance, 2017). Given T periods of returns for N
configurations (parameter sets, hypotheses of one family), the rows are cut into
S contiguous blocks; every choice of S/2 blocks is an in-sample set and the rest
its out-of-sample complement. The in-sample best configuration (by Sharpe) gets
its relative OOS rank w in (0, 1) and logit l = ln(w / (1 - w)); PBO is the share
of splits with l <= 0, i.e. where the in-sample winner is at or below the OOS
median.

Pure statistics, no network, no authority: evidence input, never a verdict by itself.
CSCV v2 uses all rows, with block sizes differing by at most one.
An IS tie takes the worst OOS midrank among winners (conservative, order invariant).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations
from typing import Sequence


class PBOError(ValueError):
    """Fail-closed input error."""


@dataclass(frozen=True)
class PBOResult:
    pbo: float
    n_combinations: int
    n_configs: int
    n_blocks: int
    logits: tuple[float, ...]


def _sharpe(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        raise PBOError("SPLIT_TOO_SHORT")
    if min(values) == max(values):
        raise PBOError("UNDEFINED_SPLIT_SHARPE")
    mean = math.fsum(values) / n
    var = math.fsum((v - mean) ** 2 for v in values) / (n - 1)
    if var <= 0 or not math.isfinite(var):
        raise PBOError("UNDEFINED_SPLIT_SHARPE")
    return mean / math.sqrt(var)


def _column_sharpes(rows: list[Sequence[float]], n_configs: int) -> list[float]:
    return [_sharpe([row[j] for row in rows]) for j in range(n_configs)]


def probability_of_backtest_overfitting(
    returns: Sequence[Sequence[float]], *, n_blocks: int = 16
) -> PBOResult:
    """PBO of choosing the in-sample best of N configurations (rows = periods)."""
    if type(n_blocks) is not int or n_blocks < 2 or n_blocks % 2:
        raise PBOError("N_BLOCKS_MUST_BE_EVEN")
    # Bound both retained logits and repeated row/column scans before enumerating.
    if n_blocks > 16:
        raise PBOError("PBO_COMBINATION_BUDGET_EXCEEDED")
    rows = returns
    if len(rows) < n_blocks:
        raise PBOError("FEWER_ROWS_THAN_BLOCKS")
    n_configs = len(rows[0])
    if n_configs < 2:
        raise PBOError("NEED_AT_LEAST_TWO_CONFIGS")
    if any(len(r) != n_configs for r in rows):
        raise PBOError("RAGGED_RETURNS_MATRIX")

    splits = math.comb(n_blocks, n_blocks // 2)
    if splits * len(rows) * n_configs > 50_000_000:
        raise PBOError("PBO_WORK_BUDGET_EXCEEDED")
    try:
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
               for row in rows for x in row):
            raise PBOError("INVALID_RETURN")
    except OverflowError as exc:
        raise PBOError("INVALID_RETURN") from exc
    cuts = [i * len(rows) // n_blocks for i in range(n_blocks + 1)]
    blocks = [rows[a:b] for a, b in zip(cuts, cuts[1:])]
    logits: list[float] = []
    for chosen in combinations(range(n_blocks), n_blocks // 2):
        in_sample = [r for b in chosen for r in blocks[b]]
        out_sample = [r for b in range(n_blocks) if b not in chosen for r in blocks[b]]
        try:
            is_sharpe = _column_sharpes(in_sample, n_configs)
            oos_sharpe = _column_sharpes(out_sample, n_configs)
        except OverflowError as exc:
            raise PBOError("SHARPE_OVERFLOW") from exc
        best = max(is_sharpe)
        score = min(oos for ins, oos in zip(is_sharpe, oos_sharpe) if ins == best)
        rank = 1 + sum(v < score for v in oos_sharpe) + (oos_sharpe.count(score) - 1) / 2
        w = rank / (n_configs + 1)
        logits.append(math.log(w / (1 - w)))
    return PBOResult(
        pbo=sum(1 for lam in logits if lam <= 0) / len(logits),
        n_combinations=len(logits),
        n_configs=n_configs,
        n_blocks=n_blocks,
        logits=tuple(logits),
    )
