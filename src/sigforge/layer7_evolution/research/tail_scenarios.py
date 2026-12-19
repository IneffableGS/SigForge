"""Research-only horizon losses on synchronous, versioned simple returns.

Positions have fixed signed initial notionals relative to equity. Each path is
buy-and-hold. It does not model intra-horizon stops, liquidation or rebalancing.
No estimate here certifies a model, changes a position or authorizes an order.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from sigforge.layer7_evolution.research.bootstrap import circular_block_bootstrap
from sigforge.layer7_evolution.research.stat_arb_backtest import validate_bar_clock
from sigforge.layer7_evolution.research.tail_risk import (
    HOUR_MS,
    RiskEstimate,
    TailStatus,
    _finite,
    _integer,
    risk_fingerprint,
    simple_returns,
    valid_hourly_estimate,
    visible_clock,
)

HORIZONS_MS = tuple(h * HOUR_MS for h in (4, 12, 24, 72, 168))
SCENARIO_VERSION = "joint_buy_hold/1"
STRESS_NAMES = ("market_co_move", "gap", "funding", "liquidity", "correlation_rise", "extreme_loss")


def _tail_mass(n: int, alpha: float) -> Fraction:
    # Preserve integral order-statistic boundaries, e.g. .99 with 100 paths.
    return (1 - Fraction(str(alpha))) * n


def _loss_array(losses: Sequence[float]) -> np.ndarray:
    raw = np.asarray(losses)
    if (raw.ndim != 1 or not raw.size or raw.dtype.kind not in "iuf"
            or not np.all(np.isfinite(raw))
            or (not isinstance(losses, np.ndarray) and not all(map(_finite, losses)))):
        raise ValueError("INVALID_LOSSES")
    return raw.astype(np.float64, copy=False)


def empirical_var_es(losses: Sequence[float], alpha: float) -> tuple[float, float]:
    """Generalized inverse CDF and exact integral of the upper empirical tail."""
    if not _finite(alpha) or not 0 < alpha < 1:
        raise ValueError("INVALID_ALPHA")
    x = _loss_array(losses)
    mass = _tail_mass(len(x), alpha)
    whole = int(mass)
    boundary = len(x) - whole - 1
    ordered = np.partition(x, boundary)
    var = float(ordered[boundary])
    if not whole or np.max(ordered) == var:
        return var, var
    # Divide each term before summation to keep large but finite losses finite.
    full = ordered[boundary + 1:] / float(mass)
    return var, math.fsum(full) + float((mass - whole) / mass) * var


@dataclass(frozen=True)
class HistoricalScenarios:
    as_of_ms: int
    horizon_ms: int
    step_ms: int
    alpha: float
    weights: tuple[tuple[str, float], ...]
    data_version: str
    cost_version: str
    data_sha256: str
    first_end_ms: int
    last_end_ms: int
    n_paths: int
    losses: tuple[float, ...]
    var: float
    es: float
    nonoverlap_var: float
    nonoverlap_es: float
    market_sha256: str

    @property
    def n_nonoverlap(self) -> int:
        return 1 + (self.n_paths - 1) // (self.horizon_ms // self.step_ms)

    @property
    def coverage_ms(self) -> int:
        return self.last_end_ms - self.first_end_ms + self.horizon_ms

    def is_current(self) -> bool:
        return (all(map(_integer, (self.as_of_ms, self.first_end_ms, self.last_end_ms,
                                    self.step_ms, self.horizon_ms, self.n_paths)))
                and self.horizon_ms in HORIZONS_MS and self.step_ms > 0
                and self.horizon_ms % self.step_ms == 0 and self.alpha in (.975, .99)
                and self.n_paths > 0 and len(self.losses) in (0, self.n_paths)
                and 0 <= self.first_end_ms <= self.last_end_ms
                and 0 <= self.as_of_ms - self.last_end_ms < self.step_ms
                and self.last_end_ms - self.first_end_ms == (self.n_paths - 1) * self.step_ms)


def historical_scenarios(
    returns: Mapping[str, Sequence[float]], *, weights: Mapping[str, float], costs: Sequence[float],
    event_time_ms: Sequence[int], available_at_ms: Sequence[int], as_of_ms: int, horizon_ms: int,
    alpha: float, data_version: str, cost_version: str, step_ms: int = HOUR_MS,
    retain_losses: bool = True,
) -> HistoricalScenarios:
    """Compute joint holding-period losses without scaling one-step estimates.

    Each row's availability is the latest of the synchronized input sources.
    costs[i] is the full horizon net debit / starting equity, including signed
    funding, for the path ending at i. Only completed paths consume a cost.
    Nonoverlap starts at the first complete path and never shifts with as_of.
    Set retain_losses=False for rolling calibration to avoid storing the
    entire overlapping history once per decision. All estimators are identical.
    """
    if (not _integer(horizon_ms) or horizon_ms not in HORIZONS_MS
            or not _integer(step_ms) or step_ms not in (HOUR_MS // 4, HOUR_MS, 4 * HOUR_MS, 24 * HOUR_MS)
            or horizon_ms % step_ms or alpha not in (.975, .99) or not isinstance(retain_losses, bool)):
        raise ValueError("INVALID_SCENARIO_GRID")
    if (not returns or set(returns) != set(weights)
            or not all(isinstance(s, str) and s.strip() for s in (*returns, data_version, cost_version))
            or not all(map(_finite, weights.values())) or not any(weights.values())):
        raise ValueError("INVALID_SCENARIO_IDENTITY")
    if any(len(v) != len(event_time_ms) for v in (*returns.values(), costs)):
        raise ValueError("MISALIGNED_SCENARIO_INPUT")
    t, a = visible_clock(event_time_ms, available_at_ms, as_of_ms=as_of_ms, step_ms=step_ms)
    k = horizon_ms // step_ms
    if len(t) < k:
        raise ValueError("NO_COMPLETE_HORIZON")
    charges = _loss_array(costs[k - 1:len(t)])
    positions = tuple((name, float(weights[name])) for name in sorted(weights))
    paths = [simple_returns(returns[name][:len(t)]) for name, _ in positions]
    losses = charges.copy()
    try:
        with np.errstate(over="raise", invalid="raise"):
            for (_, weight), r in zip(positions, paths, strict=True):
                # Sum log gross returns only for compounding. P&L is linear in
                # the resulting horizon SIMPLE return of each underlying.
                prefix = np.cumsum(np.concatenate(([0.], np.log1p(r))))
                holding = np.expm1(prefix[k:] - prefix[:-k])
                if np.any(holding <= -1):
                    raise ValueError("UNRESOLVED_PRICE_RATIO")
                losses -= weight * holding
    except FloatingPointError as exc:
        raise ValueError("NONFINITE_HORIZON_LOSS") from exc
    digest = risk_fingerprint(dict(model=SCENARIO_VERSION, weights=positions,
                                   data_version=data_version, cost_version=cost_version,
                                   horizon_ms=int(horizon_ms), step_ms=int(step_ms), alpha=float(alpha)),
                              t, a, charges, *paths)
    return HistoricalScenarios(
        as_of_ms, horizon_ms, step_ms, alpha, positions, data_version, cost_version, digest,
        int(t[k - 1]), int(t[-1]), len(losses), tuple(map(float, losses)) if retain_losses else (),
        *empirical_var_es(losses, alpha),
        *empirical_var_es(losses[::k], alpha),
        risk_fingerprint({"symbols": sorted(weights), "data_version": data_version}, t, a, *paths),
    )


@dataclass(frozen=True)
class FallbackPolicy:
    """Explicit research contract. No implicit thresholds or budget."""
    contract_id: str
    horizon_ms: int
    alpha: float
    min_nonoverlap_tail: int
    min_coverage_ms: int
    max_stress_loss: float
    budget_fraction: float


@dataclass(frozen=True)
class FallbackResult:
    status: TailStatus
    reason: str
    conservative_loss: float | None = None
    budget_fraction: float | None = None
    contract_id: str | None = None
    scenario_sha256: str | None = None
    as_of_ms: int | None = None


def empirical_fallback(
    *, scenarios: HistoricalScenarios, policy: FallbackPolicy | None,
    stress_losses: Mapping[str, float], stress_as_of_ms: int,
) -> FallbackResult:
    """Fail closed on missing, stale or mismatched stress and coverage evidence.

    Nonoverlap count is a support check, not proof of statistical independence.
    Stress values are losses of this exposure in the same equity units.
    """
    p = policy
    s = scenarios
    reject = TailStatus.HIGH_RISK_REJECT
    if (not isinstance(p, FallbackPolicy) or not isinstance(s, HistoricalScenarios)
            or not isinstance(p.contract_id, str) or not p.contract_id.strip()
            or not _integer(p.horizon_ms) or p.horizon_ms != s.horizon_ms or p.alpha != s.alpha
            or not _integer(p.min_nonoverlap_tail) or p.min_nonoverlap_tail <= 0
            or not _integer(p.min_coverage_ms) or p.min_coverage_ms <= 0
            or not _finite(p.max_stress_loss) or p.max_stress_loss <= 0
            or not _finite(p.budget_fraction) or not 0 < p.budget_fraction < 1):
        return FallbackResult(reject, "MISSING_OR_INVALID_FALLBACK_CONTRACT")
    if not s.is_current():
        return FallbackResult(reject, "STALE_OR_MISMATCHED_SCENARIO")
    if (s.coverage_ms < p.min_coverage_ms
            or _tail_mass(s.n_nonoverlap, s.alpha) < int(p.min_nonoverlap_tail)):
        return FallbackResult(TailStatus.INSUFFICIENT_TAIL, "INSUFFICIENT_NONOVERLAP_COVERAGE")
    if (not _integer(stress_as_of_ms) or stress_as_of_ms != s.as_of_ms
            or not isinstance(stress_losses, Mapping) or not set(STRESS_NAMES).issubset(stress_losses)
            or not all(map(_finite, stress_losses.values()))
            or not all(map(_finite, (s.es, s.nonoverlap_es, s.var, s.nonoverlap_var)))
            or not 0 < s.var <= s.es or not 0 < s.nonoverlap_var <= s.nonoverlap_es):
        return FallbackResult(reject, "INVALID_OR_STALE_STRESS_OR_ES")
    loss = max(s.es, s.nonoverlap_es, *stress_losses.values())
    if loss > p.max_stress_loss:
        return FallbackResult(reject, "STRESS_LIMIT_EXCEEDED")
    return FallbackResult(TailStatus.FALLBACK_EMPIRICAL, "REDUCED_EMPIRICAL_BUDGET",
                          float(loss), p.budget_fraction, p.contract_id, s.data_sha256, s.as_of_ms)


@dataclass(frozen=True)
class TailObservation:
    """Forecast paired with its realized loss on the same exposure and horizon.

    For the hourly model loss is -side * simple_return per unit notional.
    Joint paths require fixed-weight buy-and-hold losses including the forecast
    cost contract. The caller must supply realized, not forecast, costs.
    """
    forecast: RiskEstimate | HistoricalScenarios
    state: str
    state_available_at_ms: int
    loss: float
    loss_end_ms: int
    loss_available_at_ms: int
    fallback: FallbackResult | None = None


@dataclass(frozen=True)
class Moment:
    n: int
    mean: float | None
    ci95: tuple[float, float] | None


@dataclass(frozen=True)
class TailDiagnostics:
    n_decisions: int
    n_fallback: int
    n_rejected: int
    n_exceptions: int
    n_ties: int
    mean_var: float | None
    mean_es: float | None
    mean_loss: float | None
    mean_loss_on_exception: float | None
    exception_rate: Moment
    lagged_hit_product: Moment
    es_residual: Moment
    fz0: Moment

    @property
    def fallback_rate(self) -> float | None:
        return self.n_fallback / self.n_decisions if self.n_decisions else None

    @property
    def forecast_rate(self) -> float | None:
        return self.fz0.n / self.n_decisions if self.n_decisions else None


@dataclass(frozen=True)
class CalibrationReport:
    status: str
    reason: str
    subject: str | tuple[tuple[str, float], ...]
    side: int | None
    horizon_ms: int
    alpha: float
    state: str | None
    as_of_ms: int
    model_version: str
    data_version: str
    cost_version: str | None
    min_nonoverlap_tail: int | None
    step_ms: int
    block_size: int
    nonoverlap_block_size: int
    n_boot: int
    seed: int
    n_distinct_fits: int
    n_successful_fits: int
    threshold_range: tuple[float, float] | None
    xi_range: tuple[float, float] | None
    overlapping: TailDiagnostics
    nonoverlap: TailDiagnostics

    @property
    def fit_success_rate(self) -> float | None:
        return self.n_successful_fits / self.n_distinct_fits if self.n_distinct_fits else None


def _moment(values: np.ndarray, mask: np.ndarray, block: int, n_boot: int, seed: int) -> Moment:
    """First-order block CI for a conditional mean on the original time grid.

    Resample the influence values I_t * (x_t - mean) / mean(I) with the same
    circular draws for every moment and state. Do not compress gaps or resample
    just the hits. Intervals are linearized, not clipped to parameter bounds.
    """
    n = int(mask.sum())
    if not n:
        return Moment(0, None, None)
    mean = float(values[mask].mean())
    if n < 2 or len(mask) < block * 2 or np.count_nonzero(
        np.logical_or.reduceat(mask, np.arange(0, len(mask), block))
    ) < 2:
        return Moment(n, mean, None)
    influence = np.where(mask, values - mean, 0.) * (len(mask) / n)
    boot = circular_block_bootstrap(influence, block_size=block, n_boot=n_boot, seed=seed)
    return Moment(n, mean, (mean + boot.ci_low, mean + boot.ci_high))


def _diagnostics(
    rows: Sequence[TailObservation], state: str | None, lag: int, block: int, n_boot: int, seed: int,
) -> TailDiagnostics:
    q = 1. - rows[0].forecast.alpha
    selected = np.array([state is None or row.state == state for row in rows])
    forecasts = [row.forecast for row in rows]
    fallback = np.array([r.fallback is not None and r.fallback.status is TailStatus.FALLBACK_EMPIRICAL
                         for r in rows])
    # A stress-derived fallback is never a regular VaR/ES forecast.
    valid = np.array([r.fallback is None and (isinstance(r.forecast, HistoricalScenarios)
                       or r.forecast.status is TailStatus.OK) for r in rows])
    scored = selected & valid
    loss = np.array([row.loss for row in rows], dtype=float)
    v = np.array([f.var if ok else 0. for f, ok in zip(forecasts, valid, strict=True)])
    e = np.array([f.es if ok else 1. for f, ok in zip(forecasts, valid, strict=True)])
    hit = loss > v
    centered = hit.astype(float) - q
    lagged = np.zeros_like(centered)
    pairs = np.zeros_like(valid)
    if lag < len(rows):
        # The previous hit is a conditioning variable only after settlement.
        released = np.array([rows[i-lag].loss_available_at_ms <= forecasts[i].as_of_ms
                             for i in range(lag, len(rows))])
        pairs[lag:] = scored[lag:] & valid[:-lag] & released
        lagged[lag:] = centered[lag:] * centered[:-lag]
    with np.errstate(invalid="raise", over="raise", divide="raise"):
        excess = np.maximum(loss - v, 0.) / q
        residual = e - v - excess
        # Patton, Ziegel & Chen (2019), eq. 6, sign-reversed for upper losses.
        fz0 = (excess + v) / e + np.log(e) - 1.

    def average(x: np.ndarray, select: np.ndarray = scored) -> float | None:
        return float(x[select].mean()) if select.any() else None

    def moment(x: np.ndarray, select: np.ndarray = scored) -> Moment:
        return _moment(x, select, block, n_boot, seed)

    return TailDiagnostics(
        int(selected.sum()), int((selected & fallback).sum()), int((selected & ~fallback & ~valid).sum()),
        int((scored & hit).sum()), int((scored & (loss == v)).sum()), average(v), average(e),
        average(loss), average(loss, scored & hit), moment(hit.astype(float)), moment(lagged, pairs),
        moment(residual), moment(fz0),
    )


def _identity(f: RiskEstimate | HistoricalScenarios) -> tuple:
    if isinstance(f, RiskEstimate):
        return f.symbol, f.side, f.config, f.model_version, f.horizon_ms, f.data_version
    return f.weights, f.step_ms, f.alpha, f.horizon_ms, f.data_version, f.cost_version


def _validate_observation(row: TailObservation, first: RiskEstimate | HistoricalScenarios, cutoff: int) -> None:
    f = row.forecast
    if _identity(f) != _identity(first):
        raise ValueError("MIXED_FORECAST_CONTRACT")
    if (not isinstance(row.state, str) or not row.state.strip()
            or not all(map(_integer, (f.as_of_ms, row.state_available_at_ms,
                                      row.loss_end_ms, row.loss_available_at_ms)))
            or not 0 <= row.state_available_at_ms <= f.as_of_ms
            or row.loss_end_ms != f.as_of_ms + f.horizon_ms
            or not row.loss_end_ms <= row.loss_available_at_ms <= cutoff
            or not _finite(row.loss)):
        raise ValueError("INVALID_STATE_OR_LOSS_CLOCK")
    if isinstance(f, RiskEstimate):
        if (row.fallback is not None or f.horizon_ms != HOUR_MS or f.side not in (-1, 1)
                or not isinstance(f.status, TailStatus) or f.status is TailStatus.FALLBACK_EMPIRICAL
                or row.loss * f.side >= 1):
            raise ValueError("INVALID_DIRECTIONAL_CONTRACT")
        if f.status is not TailStatus.OK:
            return
        if not valid_hourly_estimate(f):
            raise ValueError("INVALID_OR_STALE_FIT")
    elif not f.is_current():
        raise ValueError("INVALID_OR_STALE_SCENARIOS")
    elif row.fallback is not None:
        fb = row.fallback
        if fb.status is TailStatus.FALLBACK_EMPIRICAL and (
            fb.scenario_sha256 != f.data_sha256 or fb.as_of_ms != f.as_of_ms or not fb.contract_id
        ):
            raise ValueError("UNBOUND_FALLBACK")
        if fb.status is TailStatus.OK:
            raise ValueError("INVALID_FALLBACK_STATUS")
        return
    if not (_finite(f.var) and _finite(f.es) and f.es > 0 and f.es >= f.var):
        raise ValueError("INVALID_FZ0_FORECAST")


def calibrate_tail(
    observations: Sequence[TailObservation], *, as_of_ms: int, step_ms: int, block_size: int,
    state: str | None = None, min_nonoverlap_tail: int | None = None, n_boot: int = 2000, seed: int = 0,
) -> CalibrationReport:
    """Diagnose one contract on a complete, settled forecast calendar.

    No pooling across directions, exposures, horizons, data or model versions.
    For a state-specific run keep every decision, including refusals. Strict
    hits target 1-alpha for continuous losses. Atoms at VaR, sparse tails or
    missing preregistration preclude a conclusion. FZ0 is a comparative score
    (lower is better), not a test of calibration. No result here is a G6 pass.
    """
    if (not observations or not all(map(_integer, (as_of_ms, step_ms, block_size, n_boot, seed)))
            or step_ms <= 0 or n_boot < 2 or seed < 0
            or (min_nonoverlap_tail is not None and
                (not _integer(min_nonoverlap_tail) or min_nonoverlap_tail <= 0))
            or (state is not None and (not isinstance(state, str) or not state.strip()))):
        raise ValueError("INVALID_CALIBRATION_CONTRACT")
    f = observations[0].forecast
    lag, remainder = divmod(f.horizon_ms, step_ms)
    if remainder or block_size < max(2, lag):
        raise ValueError("BLOCK_OR_STEP_MISMATCH")
    validate_bar_clock([r.forecast.as_of_ms for r in observations], step_ms / HOUR_MS)
    fits = {}
    for row in observations:
        _validate_observation(row, f, as_of_ms)
        if (state is None or row.state == state) and isinstance(row.forecast, RiskEstimate):
            fit = row.forecast.fit
            if fit is not None:
                fits[fit.data_sha256] = fit
    successful = [fit for fit in fits.values() if fit.status is TailStatus.OK]

    def span(values: list[float]) -> tuple[float, float] | None:
        return (min(values), max(values)) if values else None

    main = _diagnostics(observations, state, lag, block_size, n_boot, seed)
    # Nonoverlap removes label overlap, not serial dependence.
    control_block = max(2, math.ceil(block_size / lag))
    control = main if lag == 1 else _diagnostics(observations[::lag], state, 1, control_block, n_boot, seed)
    reason = None
    if min_nonoverlap_tail is None:
        reason = "TAIL_MINIMUM_UNSPECIFIED"
    elif (_tail_mass(control.exception_rate.n, f.alpha) < int(min_nonoverlap_tail)
          or control.n_exceptions < min_nonoverlap_tail):
        reason = "SPARSE_NONOVERLAP_TAIL"
    elif main.n_ties:
        reason = "ATOM_AT_VAR"
    elif any(metric.ci95 is None for d in (main, control)
             for metric in (d.exception_rate, d.lagged_hit_product, d.es_residual, d.fz0)):
        reason = "INSUFFICIENT_TIME_BLOCKS"
    return CalibrationReport(
        "INCONCLUSIVE" if reason else "DIAGNOSTICS_ONLY", reason or "REQUIRES_G6_REVIEW",
        f.symbol if isinstance(f, RiskEstimate) else f.weights,
        f.side if isinstance(f, RiskEstimate) else None, f.horizon_ms, f.alpha, state, as_of_ms,
        f.model_version if isinstance(f, RiskEstimate) else SCENARIO_VERSION, f.data_version,
        f.cost_version if isinstance(f, HistoricalScenarios) else None, min_nonoverlap_tail,
        step_ms, block_size, control_block, n_boot, seed, len(fits), len(successful),
        span([fit.threshold for fit in successful]), span([fit.xi for fit in successful]), main, control,
    )
