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
from .net_expectancy import NetLabel, realize_label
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


@dataclass(frozen=True)
class DecisionDay:
    """Independent account journal, including days without a new position."""
    decision_ms: int
    snapshot_sha256: str
    opened_paths: tuple[tuple[str, str], ...]  # Sorted original signal ID and closed path digest.


@dataclass(frozen=True)
class ValuationPath:
    fills: tuple[Mapping, ...]
    funding: tuple[Mapping, ...]
    expected_funding_ms: tuple[int, ...]


def _midnight_pnl(row: NetLabel, path: ValuationPath, t: int, marks: Mapping) -> tuple[float, float]:
    # Before boundary fills, after boundary settlement. A later mark cannot value an earlier day.
    mark, known = marks.get((row.signal.symbol, t), (None, None))
    if (type(known) is not int or known != t or type(mark) not in (float, int)
            or not math.isfinite(mark) or mark <= 0):
        raise ValueError("MISSING_OR_LATE_DAILY_MARK")
    amounts, costs = [], []
    for f in path.fills:
        if f["fill_ts_ms"] < t:
            if f["available_at_ms"] > t:
                raise ValueError("LATE_DAILY_FILL")
            amounts.append(f["filled_qty"] * f["point_value"] * (mark-f["fill_price"]) - f["fee_usdt"])
            shortfall = abs(f["filled_qty"]) * f["point_value"] * abs(f["fill_price"] - f["reference_price"])
            costs.append(f["fee_usdt"] + shortfall)
    for event in path.funding:
        if event["settlement_ts_ms"] <= t:
            if event["available_at_ms"] > t:
                raise ValueError("LATE_DAILY_SETTLEMENT")
            amounts.append(event["cashflow_usdt"])
    return math.fsum(amounts), math.fsum(costs)


def _book_days(arm: Arm, equity: Sequence[tuple[int, float]], *, start: int, as_of: int,
               delay_minutes: int,
               snapshots: dict[int, str], versions: set[tuple[str, str]],
               paths: Mapping[str, ValuationPath], marks: Mapping, journal: Sequence[DecisionDay]) -> np.ndarray:
    """Check each day against closed receipts plus marked, unclosed positions."""
    if len(equity) != 91 or len(journal) != 90 or len(arm.labels) != len(arm.extra_costs):
        raise ValueError("MISSING_BOOK_OBSERVATIONS")
    opened = [[] for _ in range(90)]
    for i, record in enumerate(journal):
        if (type(record.decision_ms) is not int or record.decision_ms != start + i*DAY_MS + 60_000
                or not re.fullmatch("[0-9a-f]{64}", record.snapshot_sha256)
                or snapshots.setdefault(i, record.snapshot_sha256) != record.snapshot_sha256):
            raise ValueError("MISMATCHED_DAILY_INPUT")
    for i, (t, amount) in enumerate(equity):
        if (type(t) is not int or t != start + i * DAY_MS or isinstance(amount, bool)
                or not math.isfinite(amount) or amount <= 0):
            raise ValueError("INVALID_EQUITY_CLOCK")
    curve = np.asarray([v for _, v in equity], dtype=np.float64)
    out = np.zeros((90, 5))
    out[:, 3] = np.diff(curve) / curve[:-1]
    realized, marked = np.zeros(91), np.zeros(91)
    closed_costs, active_costs = np.zeros(91), np.zeros(91)
    seen, closed = set(), {}
    for row, extra in sorted(zip(arm.labels, arm.extra_costs, strict=True),
                             key=lambda pair: pair[0].signal.decision_ms):
        row.checked_receipt()
        signal = row.signal
        key = signal.key
        day, offset = divmod(signal.decision_ms - start, DAY_MS)
        identity = (signal.symbol, signal.decision_ms)
        if (key.source_model != arm.config_id or key.book != "CS" or key.horizon_h != 168
                or key.exit_rule != "RANK_BUFFER" or (arm.config_id == "A00" and key.side != 1)
                or not 0 <= day < 90 or offset != 60_000 or identity in seen
                or closed.get(signal.symbol, -1) >= signal.decision_ms
                or row.entry_ms != signal.decision_ms + delay_minutes * 60_000
                or row.exit_ms >= start + 90 * DAY_MS or row.available_at_ms > as_of
                or row.available_at_ms - signal.decision_ms > 8 * DAY_MS
                or snapshots[day] != signal.snapshot_sha256
                or row.variable_cost is None or isinstance(extra, bool)
                or not math.isfinite(extra) or not math.isclose(row.variable_cost, extra, rel_tol=1e-12)):
            raise ValueError("INCOMPATIBLE_BOOK_LABEL")
        seen.add(identity)
        opened[day].append((signal.signal_id, row.path_sha256))
        closed[signal.symbol] = row.exit_ms
        versions.add((key.cost_version, key.feature_version))
        net = math.fsum((row.gross_pnl, -row.fees, row.funding_cashflow))
        out[day, :3] += (row.entry_notional, net, net - extra)
        first = (row.entry_ms-start)//DAY_MS + 1
        settled = (row.exit_ms-start)//DAY_MS + 1
        if row.available_at_ms > start + settled*DAY_MS:
            raise ValueError("LATE_DAILY_RECEIPT")
        realized[settled] += net
        closed_costs[settled] += row.variable_cost
        if first < settled:
            path = paths.get(row.path_sha256)
            if path is None or realize_label(
                signal, path.fills, path.funding, expected_funding_ms=path.expected_funding_ms,
                available_at_ms=row.available_at_ms,
            ) != row:
                raise ValueError("UNVERIFIED_VALUATION_PATH")
            for k in range(first, settled):
                pnl, cost = _midnight_pnl(row, path, start + k*DAY_MS, marks)
                marked[k] += pnl
                active_costs[k] += cost
    if any(tuple(sorted(day)) != rec.opened_paths for day, rec in zip(opened, journal, strict=True)):
        raise ValueError("INCOMPLETE_BOOK_PATHS")
    if (not np.isfinite(out).all() or not np.allclose(
            np.cumsum(realized) + marked, curve - curve[0], atol=1e-8, rtol=1e-10)):
        raise ValueError("BOOK_ACCOUNT_RECONCILIATION_FAILED")
    # Debit only costs already incurred by each boundary, never future exit
    # slippage, a second funding cashflow or a constant return haircut.
    stressed = curve - np.cumsum(closed_costs) - active_costs
    if not np.isfinite(stressed).all() or np.any(stressed <= 0):
        raise ValueError("INSOLVENT_COST_STRESS")
    out[:, 4] = np.diff(stressed) / stressed[:-1]
    if not np.isfinite(out[:, 4]).all():
        raise ValueError("INVALID_STRESS_PATH")
    return out


def paired_book_intervals(
    candidate: Arm, control: Arm, candidate_equity: Sequence[tuple[int, float]],
    control_equity: Sequence[tuple[int, float]], *, start_ms: int, as_of_ms: int,
    candidate_days: Sequence[DecisionDay], control_days: Sequence[DecisionDay], block_days: int = 8,
    delay_minutes: int = 1,
    paths: Mapping[str, ValuationPath] | None = None,
    marks: Mapping[tuple[str, int], tuple[float, int]] | None = None,
) -> dict:
    """Fixed-book diagnostics for a long/short account vs an equal-long control.

    Ratios divide whole-book net PnL by opening notional. Never use this
    portfolio aggregation to pool labels for directional forecasts.
    """
    if (candidate.config_id != "A02" or control.config_id != "A00"
            or candidate.common_contract_sha256 != control.common_contract_sha256
            or not re.fullmatch("[0-9a-f]{64}", control.common_contract_sha256)
            or type(start_ms) is not int or start_ms < 0 or start_ms % DAY_MS
            or type(as_of_ms) is not int or as_of_ms < start_ms + 90 * DAY_MS
            or type(delay_minutes) is not int or delay_minutes not in (1, 2)
            or type(block_days) is not int or block_days not in (8, 12, 15)):
        raise ValueError("INVALID_BOOK_COMPARISON")
    snapshots, versions = {}, set()
    a, b = (_book_days(arm, curve, start=start_ms, as_of=as_of_ms, snapshots=snapshots, versions=versions,
                       paths=paths or {}, marks=marks or {}, journal=journal, delay_minutes=delay_minutes)
            for arm, curve, journal in ((candidate, candidate_equity, candidate_days),
                                        (control, control_equity, control_days)))
    if len(versions) > 1 or candidate_equity[0][1] != control_equity[0][1]:
        raise ValueError("UNMATCHED_BOOK_VERSION_OR_CAPITAL")

    def ratios(column):
        return [float(m[:, column].sum()/m[:, 0].sum()) if m[:, 0].sum() > 0 else None for m in (a, b)]

    net = ratios(1)
    stress = ratios(2)
    difference = a[:, 3] - b[:, 3]
    stressed_difference = float((a[:, 4] - b[:, 4]).mean())
    result = dict(status="INCONCLUSIVE", formal_gate="NOT_RUN", authorizes_orders=False,
                  diagnostic_only=True, counts=[len(candidate.labels), len(control.labels)],
                  candidate_sides={s: sum(x.signal.key.side == s for x in candidate.labels) for s in (-1, 1)},
                  net_per_notional=net, stress_per_notional=stress, mean_daily_difference=float(difference.mean()),
                  stress_mean_daily_difference=stressed_difference,
                  common_days=90, block_days=block_days, delay_minutes=delay_minutes, ci95=None, by_adjusted_p=None)
    if any(m[i:i+30, 0].sum() <= 0 for m in (a, b) for i in (0, 30, 60)):
        return result
    # Common moving blocks include all assets, both arms, and idle days.
    rng = np.random.default_rng(20261218)
    n = 2000
    starts = rng.integers(0, 91-block_days, size=(n, (89+block_days)//block_days))
    indexes = (starts[:, :, None] + np.arange(block_days)).reshape(n, -1)[:, :90]
    draws = []
    for m in (a, b):
        denom = m[indexes, 0].sum(axis=1)
        if np.any(denom == 0):
            return result
        draws.append(m[indexes, 1].sum(axis=1)/denom)
    tests = {
        "absolute": (net[0], draws[0]),
        "increment": (net[0]-net[1], draws[0]-draws[1]),
        "account": (result["mean_daily_difference"], difference[indexes].mean(axis=1)),
    }
    ci = {k: tuple(map(float, np.quantile(samples, [.025, .975]))) for k, (_, samples) in tests.items()}
    p = {k: float(1+np.count_nonzero(samples-observed >= observed))/(1+n)
         for k, (observed, samples) in tests.items()}
    adjusted = exploratory_fdr(p, registered=tuple(tests))
    result.update(ci95=ci, by_adjusted_p=adjusted)
    if any(hi < 0 for _, hi in ci.values()):
        result["status"] = "NOT_SUPPORTED"
    elif (all(lo > 0 for lo, _ in ci.values()) and max(adjusted.values()) <= .10
          and stress[0] > 0 and stress[0] > stress[1] and stressed_difference > 0):
        result["status"] = "DIAGNOSTICS_ONLY"
    return result
