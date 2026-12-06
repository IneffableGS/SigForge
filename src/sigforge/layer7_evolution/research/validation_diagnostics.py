"""Read-only DSR & CSCV PBO validation diagnostics for exploratory research runs.

Always strictly exploratory (``diagnostic_only=True``, ``stat_kind="EXPLORATORY"``,
``authorizes_orders=False``). Never alters protected qualification/certification gates.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.research.deflated_sharpe import (
    DeflatedSharpeError,
    evaluate_deflated_sharpe,
)
from sigforge.layer7_evolution.research.exploration_accounting import exploration_summary
from sigforge.layer7_evolution.research.pbo import (
    PBOError,
    probability_of_backtest_overfitting,
)

DEFAULT_LEDGER_RELPATH = Path("research") / "discovery" / "exploration_ledger.jsonl"


def trial_count_from_ledger(
    data_dir: Path | str | None, *, include_current: int = 1
) -> int:
    """Count exploratory trials recorded in the discovery ledger (read-only)."""
    inc = max(0, int(include_current))
    if data_dir is None:
        return max(1, inc)
    ledger_path = Path(data_dir) / DEFAULT_LEDGER_RELPATH
    if not ledger_path.is_file():
        return max(1, inc)
    try:
        summary = exploration_summary(ledger_path)
        prior = int(summary.get("tests_conducted") or 0)
    except (OSError, ValueError, KeyError, TypeError):
        prior = 0
    return max(1, prior + inc)


def compute_dsr_diagnostic(
    returns: Sequence[float],
    *,
    number_of_trials: int,
    benchmark_sharpe: float = 0.0,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Compute Deflated Sharpe Ratio diagnostic without failing the caller on edge cases."""
    trials = max(1, int(number_of_trials))
    try:
        res = evaluate_deflated_sharpe(
            returns,
            number_of_trials=trials,
            benchmark_sharpe=float(benchmark_sharpe),
            alpha=float(alpha),
        )
    except DeflatedSharpeError as exc:
        return {
            "status": "NOT_EVALUABLE",
            "reason": str(exc),
            "number_of_trials": trials,
            "sample_length": len(returns),
            "deflated_sharpe_ratio": None,
            "p_value": None,
            "is_statistically_significant": None,
            "diagnostic_only": True,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
        }
    return {
        "status": "EVALUATED",
        **res.to_dict(),
        "diagnostic_only": True,
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
    }


def compute_pbo_diagnostic(
    returns_matrix: Sequence[Sequence[float]], *, n_blocks: int = 16
) -> dict[str, Any]:
    """Compute CSCV PBO diagnostic from a T x N returns matrix."""
    n_configs = len(returns_matrix[0]) if returns_matrix else 0
    if not returns_matrix or n_configs < 2:
        return {
            "status": "NOT_APPLICABLE",
            "reason": "SINGLE_CONFIG_OR_EMPTY",
            "pbo": None,
            "n_configs": n_configs,
            "n_blocks": int(n_blocks),
            "diagnostic_only": True,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
        }
    try:
        res = probability_of_backtest_overfitting(returns_matrix, n_blocks=n_blocks)
    except PBOError as exc:
        return {
            "status": "NOT_EVALUABLE",
            "reason": str(exc),
            "pbo": None,
            "n_configs": n_configs,
            "n_blocks": int(n_blocks),
            "diagnostic_only": True,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
        }
    return {
        "status": "EVALUATED",
        "pbo": res.pbo,
        "n_combinations": res.n_combinations,
        "n_configs": res.n_configs,
        "n_blocks": res.n_blocks,
        "diagnostic_only": True,
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
    }


def evaluate_multi_config_pbo(
    runs_returns: Mapping[str, Sequence[float]], *, n_blocks: int = 16
) -> dict[str, Any]:
    """Compute CSCV PBO across >=2 exploratory run return series."""
    config_ids = sorted(str(k) for k in runs_returns)
    if len(config_ids) < 2:
        return {
            "status": "NOT_APPLICABLE",
            "reason": "SINGLE_CONFIG_OR_EMPTY",
            "pbo": None,
            "n_configs": len(config_ids),
            "n_blocks": int(n_blocks),
            "config_ids": config_ids,
            "aligned_periods": len(next(iter(runs_returns.values()))) if runs_returns else 0,
            "diagnostic_only": True,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
        }
    aligned_len = min(len(runs_returns[cid]) for cid in config_ids)
    matrix = [
        [float(runs_returns[cid][t]) for cid in config_ids]
        for t in range(aligned_len)
    ]
    diag = compute_pbo_diagnostic(matrix, n_blocks=n_blocks)
    return {
        **diag,
        "config_ids": config_ids,
        "aligned_periods": aligned_len,
    }


def single_run_validation_diagnostics(
    returns: Sequence[float],
    *,
    number_of_trials: int,
    purge_gap: int | None = None,
    post_test_embargo: str = "NOT_APPLICABLE",
) -> dict[str, Any]:
    """Build standard validation_diagnostics block for a single-run authoring job."""
    return {
        "diagnostic_only": True,
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "purge_gap": purge_gap,
        "post_test_embargo": post_test_embargo,
        "deflated_sharpe": compute_dsr_diagnostic(
            returns, number_of_trials=number_of_trials
        ),
        "pbo": {
            "status": "NOT_APPLICABLE",
            "reason": "SINGLE_CONFIG_RUN_REQUIRES_MULTI_CONFIG_MATRIX",
            "pbo": None,
            "n_configs": 1,
            "n_blocks": 16,
            "diagnostic_only": True,
        },
    }


__all__ = [
    "DEFAULT_LEDGER_RELPATH",
    "compute_dsr_diagnostic",
    "compute_pbo_diagnostic",
    "evaluate_multi_config_pbo",
    "single_run_validation_diagnostics",
    "trial_count_from_ledger",
]
