"""Common-clock exploratory comparisons. No trial execution, qualification or promotion."""
from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby

import numpy as np

from sigforge.indicators.series import DAY_MS

from .gianluca_wave_expectancy.ablation import _compute_expectancy_decay
from .net_expectancy import NetLabel
from .virtual_signals import VirtualHistory, VirtualResult


@dataclass(frozen=True)
class Arm:
    config_id: str
    common_contract_sha256: str  # dates, horizon, risk, universe, costs and execution convention
    labels: tuple[NetLabel, ...]
    extra_costs: tuple[float, ...]  # matched quote debits for doubling fees + execution shortfall
    training_expectancy: float


def _daily(arm: Arm, days: Sequence[int], book: str, as_of_ms: int, block_days: int):
    if (not arm.config_id.strip() or not re.fullmatch("[a-f0-9]{64}", arm.common_contract_sha256)
            or len(arm.extra_costs) != len(arm.labels) or not math.isfinite(arm.training_expectancy)):
        raise ValueError("INVALID_ARM")
    if len({row.signal.key for row in arm.labels}) > 1:
        raise ValueError("MIXED_ARM_CONTRACT")
    by_day = {d: i for i, d in enumerate(days)}
    result = np.zeros((len(days), 3))
    outcomes, names = [], {}
    seen = set()
    for row, extra in zip(arm.labels, arm.extra_costs, strict=True):
        signal = row.signal
        slot = by_day.get(signal.decision_ms // DAY_MS * DAY_MS)
        if (slot is None or row.available_at_ms > as_of_ms or signal.key.book != book
                or row.available_at_ms - signal.decision_ms > block_days * DAY_MS
                or isinstance(extra, bool) or not math.isfinite(extra) or extra < row.fees
                or row.variable_cost is None
                or not math.isclose(extra, row.variable_cost, rel_tol=1e-12, abs_tol=1e-12)):
            raise ValueError("OUTSIDE_FOLD_OR_INVALID_COST_BLOCK")
        key = (signal.symbol, signal.decision_ms)
        if key in seen:
            raise ValueError("DUPLICATE_LABEL")
        row.checked_receipt()
        seen.add(key)
        net = row.net_return
        result[slot] += (1, net, net - row.variable_cost/row.entry_notional)
        names[signal.symbol] = names.get(signal.symbol, 0.0) + net
        outcomes.append(net)
    count = len(outcomes)
    mean = math.fsum(outcomes)/count if count else None
    loss = -math.fsum(x for x in outcomes if x < 0)
    win = math.fsum(x for x in outcomes if x > 0)
    decay = (_compute_expectancy_decay(arm.training_expectancy, mean)
             if mean is not None and arm.training_expectancy > 0 else (None, None))
    stats = {
        "n": count, "traded_days": int(np.count_nonzero(result[:, 0])),
        "mean": mean, "mean_2x": float(result[:, 2].sum())/count if count else None,
        "positive_share": sum(x > 0 for x in outcomes)/count if count else None,
        "profit_factor_by_return": win/loss if loss else None, "decay": decay[0],
        "decay_over_half": decay[1], "absolute_change": mean-arm.training_expectancy if count else None,
        "symbol_contribution": {s: x/count for s, x in sorted(names.items())},
    }
    return result, stats


def paired_expectancy(
    candidate: Arm, baseline: Arm, *, book: str, folds: Sequence[tuple[int, int]],
    as_of_ms: int, block_days: int, n_boot: int = 2000, seed: int = 20261218,
) -> dict:
    """Paired moving-block intervals for ratios of sums, one draw per date across all assets.

    Folds must be adjacent, disjoint UTC OOS intervals. Count filled entries,
    never treat an idle day as a zero-return trade. Use full elapsed time,
    including publication delay, for the minimum dependence block.
    """
    if (book not in ("CS", "INTRA") or candidate.config_id == baseline.config_id
            or candidate.common_contract_sha256 != baseline.common_contract_sha256
            or not folds or type(as_of_ms) is not int or type(n_boot) is not int or n_boot < 2000
            or type(block_days) is not int or block_days < (7 if book == "CS" else 1)):
        raise ValueError("INVALID_COMPARISON_CONTRACT")
    strata = {(r.signal.key.horizon_h, r.signal.key.cost_version, r.signal.key.side, r.signal.key.exit_rule)
              for arm in (candidate, baseline) for r in arm.labels}
    if len(strata) > 1:
        raise ValueError("UNMATCHED_HORIZON_COST_SIDE_OR_EXIT")
    days, stops = [], [0]
    for i, (start, end) in enumerate(folds):
        if (any(type(t) is not int or t % DAY_MS for t in (start, end)) or not 0 <= start < end <= as_of_ms
                or i and folds[i-1][1] != start):
            raise ValueError("INVALID_COMMON_CLOCK")
        days.extend(range(start, end, DAY_MS))
        stops.append(len(days))
    left, x = _daily(candidate, days, book, as_of_ms, block_days)
    right, y = _daily(baseline, days, book, as_of_ms, block_days)
    windows = []
    for lo, hi in zip(stops, stops[1:]):
        window = [m[lo:hi].sum(axis=0) for m in (left, right)]
        windows.append(tuple(float(row[1]/row[0]) if row[0] else None for row in window))
    n = len(days)
    summary = {
        "status": "INCONCLUSIVE", "unit": "PER_FILLED_ENTRY_NOTIONAL",
        "candidate": x, "baseline": y, "fold_means": windows, "block_days": block_days,
        "n_boot": n_boot, "seed": seed, "ci95": None, "increment_ci95": None,
        "stratum_horizon_cost_side_exit": next(iter(strata), None),
        "training_provenance": "EXTERNAL_UNVERIFIED", "formal_gate": "NOT_RUN",
        "authorizes_orders": False, "diagnostic_only": True,
    }
    if (len(folds) < 3 or any(None in w for w in windows) or n < 2*block_days
            or min(hi-lo for lo, hi in zip(stops, stops[1:])) < (30 if book == "CS" else 14)):
        return summary
    rng = np.random.default_rng(seed)
    joined = np.column_stack((left[:, :2], right[:, :2]))
    draws = np.empty((n_boot, 2))
    for i in range(n_boot):
        starts = rng.integers(0, n - block_days + 1, size=(n+block_days-1)//block_days)
        index = (starts[:, None] + np.arange(block_days)).ravel()[:n]
        a, av, b, bv = joined[index].sum(axis=0)
        if a == 0 or b == 0:
            return {**summary, "reason": "EMPTY_BOOTSTRAP_ARM"}
        draws[i] = (av/a, av/a-bv/b)
    ci, inc = np.quantile(draws, [.025, .975], axis=0).T
    summary.update(ci95=tuple(map(float, ci)), increment_ci95=tuple(map(float, inc)))
    if ci[0] <= 0 <= ci[1] or inc[0] <= 0 <= inc[1]:
        return summary
    if x["mean"] <= 0 or x["mean"] <= y["mean"]:
        summary["status"] = "NOT_SUPPORTED"
    elif ci[0] > 0 and inc[0] > 0 and x["mean_2x"] > 0:
        summary["status"] = "DIAGNOSTICS_ONLY"
    return summary


def exploratory_fdr(pvalues: Mapping[str, float], *, registered: Sequence[str]) -> dict[str, float]:
    """BY adjustment at family level. Never infer unobserved or discarded p-values."""
    from scipy.stats import false_discovery_control

    names = sorted(registered)
    if (not names or len(set(names)) != len(names) or names != sorted(pvalues)
            or any(isinstance(v, bool) or not 0 <= v <= 1 for v in pvalues.values())):
        raise ValueError("INCOMPLETE_TEST_FAMILY")
    corrected = false_discovery_control([pvalues[n] for n in names], method="by")
    return dict(zip(names, map(float, corrected), strict=True))


def sequence_diagnostics(history: VirtualHistory) -> dict:
    """Wald-Wolfowitz runs in publication order, break-even counts as non-win.

    No iid p-value is asserted for overlapping virtual trades. Conditional
    wins replay the online prior-batch filter, including cancellation latency.
    """
    if history.pending:
        return {"status": "UNRESOLVED", "enabled": False}
    rows = history.settled
    events = (*rows, *history.unfilled)
    if len({r.symbol for r in events}) > 1 or len({r.signal_id for r in events}) != len(events):
        raise ValueError("AMBIGUOUS_SIGNAL_SEQUENCE")
    flags = [r.net_pnl > 0 for r in rows]
    m, n = sum(flags), len(flags)
    if min(m, n-m) < 2:
        return {"status": "INSUFFICIENT", "enabled": False}
    runs = 1 + sum(x != y for x, y in zip(flags, flags[1:]))
    z = 2*m*(n-m)
    variance = z*(z-n)/(n*n*(n-1))
    # Only when ALL earlier signals have a receipt can their latest result
    # be used. A cancellation can mask a decision, but is never a loss.
    after, masked, known_at, previous = [], 0, -1, None
    by_decision = sorted(events, key=lambda r: r.decision_ms)
    for t, batch in groupby(by_decision, key=lambda r: r.decision_ms):
        current = list(batch)
        for r in current:
            if isinstance(r, VirtualResult):
                if known_at > t:
                    masked += 1
                elif previous is not None and previous.net_pnl <= 0:
                    after.append(r.net_pnl > 0)
        for r in current:
            known_at = max(known_at, r.available_at_ms)
            if isinstance(r, VirtualResult) and (previous is None or
                    (r.available_at_ms, r.signal_id) > (previous.available_at_ms, previous.signal_id)):
                previous = r
    return {
        "status": "DIAGNOSTICS_ONLY", "enabled": False, "runs": runs,
        "runs_z": (runs-1-z/n)/math.sqrt(variance), "n_after_nonwin": len(after),
        "win_after_nonwin": sum(after)/len(after) if after else None,
        "unconditional_win": m/n, "masked_pending": masked,
    }
