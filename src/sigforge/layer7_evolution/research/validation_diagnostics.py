"""Read-only DSR & CSCV PBO validation diagnostics for exploratory research runs.

Always strictly exploratory (``diagnostic_only=True``, ``stat_kind="EXPLORATORY"``,
``authorizes_orders=False``). Never alters protected qualification/certification gates.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from sigforge.layer7_evolution.research.deflated_sharpe import (
    DeflatedSharpeError,
    evaluate_deflated_sharpe,
)
from sigforge.layer7_evolution.research.exploration_accounting import prior_trials_for_kind
from sigforge.layer7_evolution.research.pbo import (
    PBOError,
    probability_of_backtest_overfitting,
)

DEFAULT_LEDGER_RELPATH = Path("research") / "discovery" / "exploration_ledger.jsonl"


def daily_net_returns(rows: Sequence[Mapping[str, Any]], initial_equity: float) -> list[float]:
    """Daily realized P&L relative to equity before each day. Never skip a loss."""
    equity = initial_equity
    returns = []
    if not math.isfinite(equity) or equity <= 0:
        raise ValueError("INVALID_INITIAL_EQUITY")
    for row in rows:
        pnl = row.get("net_pnl")
        if type(pnl) not in (int, float) or not math.isfinite(pnl):
            raise ValueError("INVALID_DAILY_PNL")
        returns.append(pnl / equity)
        equity += pnl
        if equity <= 0 or not math.isfinite(equity) or not math.isfinite(returns[-1]):
            raise ValueError("INVALID_EQUITY_PATH")
    return returns


def trial_count_from_ledger(
    data_dir: Path | str | None, *, kind: str | None = None, record_id: str | None = None,
    include_current: int = 1,
) -> int | None:
    """Count same-kind attempts before the job appends. Unknown history is not N=1."""
    if not data_dir or not kind or not record_id or type(include_current) is not int or include_current < 0:
        return None
    try:
        prior = prior_trials_for_kind(Path(data_dir) / DEFAULT_LEDGER_RELPATH, kind, record_id)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None
    return prior + include_current if prior is not None else None


def dsr_was_evaluated(diag: Any) -> bool:
    """A legacy EVALUATED flag alone cannot establish the origin of the trial count."""
    if not isinstance(diag, Mapping):
        return False
    source = diag.get("trial_count_source")
    if source not in (
        "CALLER_DECLARED", "MAX_CALLER_AND_SCREENED_PAIRS",
        "LEDGER_KIND_PLUS_CURRENT:strategy_spec", "LEDGER_KIND_PLUS_CURRENT:intraday_spec",
        "LEDGER_KIND_PLUS_CURRENT:model_experiment", "LEDGER_KIND_PLUS_CURRENT:deep_sequence",
    ):
        return False
    if (diag.get("diagnostic_only") is not True or diag.get("authorizes_orders") is not False
            or diag.get("stat_kind") != "EXPLORATORY"):
        return False
    trials = diag.get("number_of_trials")
    value = diag.get("deflated_sharpe_ratio")
    return (
        diag.get("status") == "EVALUATED"
        and type(trials) is int and trials > 0
        and type(value) in (int, float) and 0 <= value <= 1
    )


def compute_dsr_diagnostic(
    returns: Sequence[float],
    *,
    number_of_trials: int | None,
    trial_count_source: str = "CALLER_DECLARED",
    benchmark_sharpe: float = 0.0,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Compute Deflated Sharpe Ratio diagnostic without failing the caller on edge cases."""
    trials = number_of_trials if type(number_of_trials) is int and number_of_trials > 0 else None
    metadata = {
        "trial_count_source": trial_count_source,
        "method": "PER_PERIOD_SR_STANDARD_ERROR_PROXY",
    }
    try:
        if trials is None:
            raise DeflatedSharpeError("TRIAL_COUNT_UNKNOWN_OR_INVALID")
        res = evaluate_deflated_sharpe(
            returns,
            number_of_trials=trials,
            benchmark_sharpe=float(benchmark_sharpe),
            alpha=float(alpha),
        )
    except (DeflatedSharpeError, OverflowError, ZeroDivisionError) as exc:
        return {
            **metadata,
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
        **metadata,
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


def unavailable_pbo(config_ids: Sequence[str], n_blocks: int, reason: str, *,
                    aligned_periods: int = 0) -> dict[str, Any]:
    return {
        "status": "NOT_APPLICABLE" if len(config_ids) < 2 else "NOT_EVALUABLE",
        "reason": reason, "pbo": None, "n_configs": len(config_ids),
        "n_blocks": n_blocks, "config_ids": list(config_ids), "aligned_periods": aligned_periods,
        "diagnostic_only": True, "stat_kind": "EXPLORATORY", "authorizes_orders": False,
    }


def evaluate_multi_config_pbo(
    runs_returns: Mapping[str, Sequence[float]], *, n_blocks: int = 16
) -> dict[str, Any]:
    """Compute CSCV PBO for series already on the identical clock. Never truncate."""
    config_ids = sorted(runs_returns)
    lengths = {len(series) for series in runs_returns.values()}
    if len(config_ids) < 2:
        return unavailable_pbo(config_ids, n_blocks, "SINGLE_CONFIG_OR_EMPTY",
                               aligned_periods=next(iter(lengths), 0))
    if len(lengths) != 1 or 0 in lengths:
        return unavailable_pbo(config_ids, n_blocks, "EMPTY_OR_UNEQUAL_PREALIGNED_SERIES")
    aligned_len = lengths.pop()
    matrix = list(zip(*(runs_returns[cid] for cid in config_ids), strict=True))
    diag = compute_pbo_diagnostic(matrix, n_blocks=n_blocks)
    return {
        **diag,
        "config_ids": config_ids,
        "aligned_periods": aligned_len,
    }


def single_run_validation_diagnostics(
    returns: Sequence[float],
    *,
    number_of_trials: int | None,
    trial_count_source: str = "CALLER_DECLARED",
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
            returns, number_of_trials=number_of_trials, trial_count_source=trial_count_source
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
    "daily_net_returns",
    "compute_pbo_diagnostic",
    "dsr_was_evaluated",
    "unavailable_pbo",
    "evaluate_multi_config_pbo",
    "single_run_validation_diagnostics",
    "trial_count_from_ledger",
]
