"""Daily research scores and signed virtual targets, without any execution authority.

These are unbudgeted requests for the shared risk allocator. Point-in-time
eligibility, pending orders, stress losses, liquidity, margin, capacity, costs and
position limits must be checked by the account simulator before every fill.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer2_factor.multiscale import (
    EPSILON, WINDOWS_HOURS, FactorFrame, compute_factor_frame, mean_rank_score, standardize,
)

from .market_snapshot import ContractState, MarketHistory, eligible_universe

VERSION = "daily_cross_sectional_momentum/2"
MAX_DAYS = 7
SYMBOL_CAP = 0.25
BETA_LIMIT = 0.05
# Reconstructed and equal-weight references share the same eight inputs.
# Integer shares preserve ties through aggregation. F8 is signed only in the two controls.
_FACTOR_WEIGHTS = MappingProxyType({
    "A03": {"F1": 1},
    "A04": {"F3": 1},
    "A05": dict(zip(WINDOWS_HOURS, (25, 20, 15, 10, 5, 10, 10, 5), strict=True)),
    "A06": dict.fromkeys(WINDOWS_HOURS, 1),
    "A07": {"F1": 1, "F3": 1},
    "A07_ER": dict.fromkeys(("F1", "F3", "F7"), 1),
    # Equal budgets for absolute momentum, residual/sector, dynamics and flow.
    "A07_GROUPS": {"F1": 1, "F5": 1, "F3": 1, "F4": 1, "F2": 1, "F7": 1, "F6": 2},
})


def paired_price_frame(
    histories: Mapping[str, MarketHistory], states: Sequence[ContractState], *,
    members: Sequence[str], decision_ms: int,
) -> FactorFrame:
    """One common input for the proposed equal-long and simple relative controls.

    The caller must independently verify the contemporaneous 20-member roster.
    This function neither proves its provenance nor computes forward outcomes.
    Missing coverage stops both arms. No substitutes based on signal availability.
    """
    pool = frozenset(members)
    if (len(members) != 20 or len(pool) != 20 or any(not s.strip() for s in pool)
            or type(decision_ms) is not int or decision_ms % DAY_MS != MINUTE_MS):
        raise ValueError("INVALID_PAIRED_UNIVERSE_OR_DECISION")
    selected = {s: histories[s] for s in pool if s in histories}
    if any(history.symbol != s for s, history in selected.items()):
        raise ValueError("PAIRED_HISTORY_IDENTITY")
    snapshot = eligible_universe(
        selected, [state for state in states if state.symbol in pool], decision_ms, min_quote_24h=1.0)
    if (set(snapshot.eligible) | set(snapshot.excluded) != pool
            or set(snapshot.excluded.values()) - {"HALTED", "DELISTED", "NOT_LISTED"}
            or len(snapshot.eligible) < 8):
        raise ValueError("INCOMPLETE_PARENT_COVERAGE")
    liquid = sorted(snapshot.eligible, key=lambda s: (-snapshot.quote_24h[s], s))[:8]
    frame = compute_factor_frame({s: snapshot.eligible[s] for s in liquid}, decision_ms,
                                 snapshot_sha256=snapshot.fingerprint)
    if any("log_return_120h" not in frame.details[s] for s in liquid):
        raise ValueError("INCOMPLETE_PAIRED_LOOKBACK")
    return frame


def requires_daily_seals(model: str, variant: str) -> bool:
    return variant == "BN" or "F3" in _FACTOR_WEIGHTS.get(model, {})


@dataclass(frozen=True)
class Holding:
    """Virtual side and the timestamp of its first opening fill, not its last rebalance."""

    side: int
    opened_at_ms: int

    def __post_init__(self) -> None:
        if type(self.side) is not int or self.side not in (-1, 1):
            raise ValueError("INVALID_HOLDING_SIDE")
        if type(self.opened_at_ms) is not int or self.opened_at_ms < 0:
            raise ValueError("INVALID_HOLDING_TIME")


@dataclass(frozen=True)
class MomentumTargets:
    model: str
    variant: str
    weighting: str
    absolute_filter: bool
    as_of_ms: int
    data_sha256: str
    status: str
    scores: dict[str, float]
    contributions: dict[str, dict[str, float]]
    weights: dict[str, float]
    exits: tuple[str, ...]
    reasons: dict[str, str]
    beta_exposure: float | None
    beta_se_bound: float | None
    vintage: str
    model_version: str = VERSION
    strategy_id: str = "CS-MAPT-CS"
    horizons_h: tuple[int, ...] = (24, 72, 168)
    max_holding_hours: int = 24 * MAX_DAYS
    risk_status: str = field(default="NOT_EVALUATED", init=False)
    authorizes_orders: bool = field(default=False, init=False)


def _components(
    frame: FactorFrame, model: str, reasons: dict[str, str]
) -> tuple[dict[str, dict[str, float]], str]:
    """Return complete standardized rows. Missing factors never redistribute weights."""
    names = sorted(frame.values)
    if model == "A00_CASH":
        return {}, "OK"
    if model in ("A00", "A01", "A02"):
        rows = {}
        for s in names:
            row = frame.details[s]
            key = "close" if model == "A00" else "log_return_120h"
            value = row.get(key)
            if value is None or not math.isfinite(value):
                reasons[s] = "MISSING_SIMPLE_BASELINE_INPUT"
                continue
            rows[s] = {key: 1.0 if model == "A00" else value}
        return rows, "OK" if rows else "INSUFFICIENT_DATA"
    if model not in _FACTOR_WEIGHTS:
        raise ValueError("UNKNOWN_MOMENTUM_MODEL")
    weights = _FACTOR_WEIGHTS[model]
    complete = {}
    for s in names:
        if "F3" in weights and s == frame.benchmark:
            reasons[s] = "SELF_BENCHMARK"
            continue
        row = {}
        for fid in weights:
            value = frame.details[s].get("signed_stability") if fid == "F8" else frame.values[s].get(fid)
            status = frame.status[s].get(fid, "MISSING")
            if status != "OK" or value is None or not math.isfinite(value):
                reasons[s] = f"{fid}:{status if status != 'OK' else 'INVALID_VALUE'}"
                break
            row[fid] = value
        else:
            complete[s] = row
    strict = model in ("A05", "A06", "A07_GROUPS")
    if strict and (not complete or any(s not in complete and s != frame.benchmark for s in names)):
        return {}, "BLOCKED_INCOMPLETE_FACTORS"
    if not complete:
        return {}, "INSUFFICIENT_DATA"
    components = {s: {} for s in complete}
    for fid in weights:
        column = standardize({s: row[fid] for s, row in complete.items()}, method=frame.standardization)
        if not column:
            return {}, "UNINFORMATIVE_FACTOR"
        for s, value in column.items():
            components[s][fid] = value
    return components, "OK"


def _combine(
    rows: dict[str, dict[str, float]], model: str, method: str,
) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    if model not in _FACTOR_WEIGHTS:
        return {s: math.fsum(row.values()) for s, row in rows.items()}, rows
    shares = _FACTOR_WEIGHTS[model]
    total = sum(shares.values())
    contributions = {s: {f: v * shares[f] / total for f, v in row.items()} for s, row in rows.items()}
    if method == "rank":
        scores = {s: mean_rank_score([row[f] for f in shares], len(rows), tuple(shares.values()))
                  for s, row in rows.items()}
    else:
        scores = {s: math.fsum(row.values()) for s, row in contributions.items()}
    return scores, contributions


def _rank_sides(
    scores: Mapping[str, float], holdings: Mapping[str, Holding], variant: str
) -> tuple[dict[str, int], str]:
    """Stable rank ties. A retained leg cannot turn into a new leg via the wider band."""
    n = len(scores)
    # Integer ceilings avoid floating-point rounding at exact quantile boundaries.
    enter, retain = (20 * n + 99) // 100, (35 * n + 99) // 100
    if n < 5 or retain * 2 > n:
        return {}, "INSUFFICIENT_CROSS_SECTION"
    if math.isclose(min(scores.values()), max(scores.values()), abs_tol=EPSILON, rel_tol=EPSILON):
        return {}, "UNINFORMATIVE_CROSS_SECTION"
    ordered = sorted(scores, key=lambda s: (-scores[s], s))
    sides = {}
    for i, s in enumerate(ordered):
        existing = holdings[s].side if s in holdings else 0
        if i < (retain if existing == 1 else enter):
            sides[s] = 1
        elif variant != "LO" and n - 1 - i < (retain if existing == -1 else enter):
            sides[s] = -1
    return sides, "OK"


def _weights(
    frame: FactorFrame, sides: Mapping[str, int], variant: str, weighting: str
) -> tuple[dict[str, float], float | None, float | None, str]:
    if not sides:
        return {}, None, None, "OK"
    magnitudes = {}
    for s in sorted(sides):
        volatility = frame.details[s].get("sigma_24h") if weighting == "inverse_vol" else 1.0
        if volatility is None or not math.isfinite(volatility) or volatility <= EPSILON:
            return {}, None, None, "BLOCKED_VOLATILITY"
        magnitudes[s] = 1.0 / volatility
    total = math.fsum(magnitudes.values())
    # Leave capital unused after caps, rather than increasing a different leg.
    weights = {s: sides[s] * min(SYMBOL_CAP, m / total) for s, m in magnitudes.items()}
    if not frame.has_daily_seals:
        return weights, None, None, "OK"
    for s in weights:
        beta, se = frame.details[s].get("beta"), frame.details[s].get("beta_se")
        if beta is None or not math.isfinite(beta) or se is None or not math.isfinite(se) or se < 0:
            if variant == "BN":
                return {}, None, None, "BLOCKED_BETA_ESTIMATE"
            return weights, None, None, "OK"
    betas = {s: frame.details[s]["beta"] for s in weights}
    if variant == "BN":
        if set(sides.values()) != {-1, 1}:
            return {}, None, None, "BLOCKED_BETA_NEUTRALITY"
        legs = {side: math.fsum(w * betas[s] for s, w in weights.items() if sides[s] == side)
                for side in (1, -1)}
        if abs(legs[1] + legs[-1]) > BETA_LIMIT:
            if legs[1] * legs[-1] >= 0:
                return {}, None, None, "BLOCKED_BETA_NEUTRALITY"
            dominant = max(legs, key=lambda side: abs(legs[side]))
            scale = abs(legs[-dominant] / legs[dominant])
            weights = {s: w * scale if sides[s] == dominant else w for s, w in weights.items()}
    exposure = math.fsum(w * betas[s] for s, w in weights.items())
    # Triangle bound on standard error, without assuming independent estimation errors.
    error = math.fsum(abs(w) * frame.details[s]["beta_se"] for s, w in weights.items())
    if variant == "BN" and abs(exposure) > BETA_LIMIT:
        return {}, None, None, "BLOCKED_BETA_NEUTRALITY"
    return weights, exposure, error, "OK"


def generate_targets(
    frame: FactorFrame,
    *,
    model: str = "A07",
    variant: str = "LS",
    holdings: Mapping[str, Holding] | None = None,
    risk_exits: Iterable[str] = (),
    weighting: str = "equal",
    absolute_filter: bool = False,
) -> MomentumTargets:
    """Generate one proposed daily book. Risk exits always precede new candidates.

    A00_CASH and A00 are cash and equal-long controls. A01 compares the sign
    of the 5-day return, A02 ranks it. All other variants use fixed factor
    groups. The conditional regime variant remains unavailable without evidence.
    """
    if variant not in ("LO", "LS", "BN", "REGIME") or weighting not in ("equal", "inverse_vol"):
        raise ValueError("UNSUPPORTED_MOMENTUM_VARIANT")
    if type(absolute_filter) is not bool:
        raise ValueError("INVALID_DIRECTION_FILTER")
    if model in ("A00", "A00_CASH") and (absolute_filter or weighting != "equal" or variant == "BN"):
        raise ValueError("INVALID_BENCHMARK_OVERRIDE")
    positions = {} if holdings is None else dict(holdings)
    if any(p.opened_at_ms > frame.as_of_ms for p in positions.values()):
        raise ValueError("FUTURE_HOLDING")
    reasons = {}
    rows, status = _components(frame, model, reasons)
    if status == "OK" and requires_daily_seals(model, variant) and not frame.has_daily_seals:
        rows, status = {}, "BLOCKED_UNSEALED_HISTORY"
    scores, contributions = _combine(rows, model, frame.standardization)
    sides = {}
    if variant == "REGIME":
        status = "BLOCKED_REGIME_EVIDENCE"
    elif status == "OK":
        if model == "A00":
            sides = dict.fromkeys(scores, 1)
        elif model == "A01":
            sides = {s: 1 if v > 0 else -1 for s, v in scores.items() if v > 0 or (v < 0 and variant != "LO")}
        elif model != "A00_CASH":
            sides, status = _rank_sides(scores, positions, variant)

    forced = {risk_exits} if isinstance(risk_exits, str) else set(risk_exits)
    if any(not isinstance(s, str) or s not in frame.values and s not in positions for s in forced):
        raise ValueError("INVALID_RISK_EXIT")
    for s in sorted(set(frame.values) | set(positions)):
        held = positions.get(s)
        change = frame.details.get(s, {}).get("log_return_120h")
        if s in forced:
            reasons[s] = "RISK_EXIT"
        elif held and frame.as_of_ms - held.opened_at_ms >= MAX_DAYS * DAY_MS:
            reasons[s] = "MAX_HOLDING"
        elif s not in frame.values:
            reasons[s] = "INELIGIBLE"
        elif s not in sides:
            reasons.setdefault(s, status if status != "OK" else "OUTSIDE_TARGET")
        elif absolute_filter and (change is None or not math.isfinite(change) or sides[s] * change <= 0):
            reasons[s] = "ABSOLUTE_FILTER"
        elif held and sides[s] != held.side:
            reasons[s] = "EXIT_BEFORE_REVERSAL"
        else:
            continue
        sides.pop(s, None)

    weights, exposure, error, sizing = _weights(frame, sides, variant, weighting)
    if sizing != "OK":
        status = sizing
    for s in sides:
        reasons[s] = status if status != "OK" else "RETAIN" if s in positions else "ENTER"
    return MomentumTargets(
        model, variant, weighting, absolute_filter, frame.as_of_ms, frame.data_sha256,
        status, scores, contributions, weights, tuple(sorted(set(positions) - set(weights))),
        reasons, exposure, error, frame.vintage,
    )
