"""Directional one-hour loss estimates for research on linear contracts.

The caller supplies an expanding, versioned sequence of simple returns ending
at UTC bar closes. A fit can only be reused for an identical historical prefix.
No data is loaded and no estimate authorizes an order or attests calibration.
"""

from __future__ import annotations

import hashlib
import math
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from fractions import Fraction

import numpy as np

from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.series import MINUTE_MS
from sigforge.layer7_evolution.research.stat_arb_backtest import validate_bar_clock

HOUR_MS = 60 * MINUTE_MS
MODEL_VERSION = "hourly_simple_ewma_gpd/3"


class TailStatus(StrEnum):
    OK = "OK"
    WARMUP = "WARMUP"
    INSUFFICIENT_TAIL = "INSUFFICIENT_TAIL"
    INVALID_SCALE = "INVALID_SCALE"
    FIT_FAILED = "FIT_FAILED"
    UNSTABLE = "UNSTABLE"
    DIVERGENT_ES = "DIVERGENT_ES"
    STALE = "STALE"
    FALLBACK_EMPIRICAL = "FALLBACK_EMPIRICAL"
    HIGH_RISK_REJECT = "HIGH_RISK_REJECT"


def _integer(x: object) -> bool:
    return isinstance(x, (int, np.integer)) and not isinstance(x, bool)


def _finite(x: object) -> bool:
    return isinstance(x, (float, int, np.integer, np.floating)) and not isinstance(x, bool) and math.isfinite(x)


@dataclass(frozen=True)
class TailRiskConfig:
    """Only the registered hourly grid is supported. No daily scaling."""

    alpha: float = .99
    q_u: float = .92
    decay: float = .94
    init_window: int = 20
    window: int = 3000
    min_exceedances: int = 80
    refit_interval: int = 24
    min_scale: float = 1e-12
    shock_z: float = 12.
    screen_xi: bool = False

    def __post_init__(self) -> None:
        if self.alpha not in (.975, .99) or self.q_u not in (.90, .92, .95):
            raise ValueError("UNREGISTERED_TAIL_PROBABILITY")
        counts = self.init_window, self.window, self.min_exceedances, self.refit_interval
        if (not all(map(_integer, counts)) or self.init_window < 20 or self.window < 3000
                or not 80 <= self.min_exceedances <= self.window or not 1 <= self.refit_interval <= 24):
            raise ValueError("INVALID_TAIL_SAMPLE_OR_REFIT")
        if (not all(map(_finite, (self.decay, self.min_scale, self.shock_z)))
                or not 0 < self.decay < 1 or self.min_scale < 1e-12 or self.shock_z <= 0
                or not isinstance(self.screen_xi, bool)):
            raise ValueError("INVALID_TAIL_GUARD")

    @property
    def half_life_bars(self) -> float:
        return math.log(.5) / math.log(self.decay)


@dataclass(frozen=True)
class TailFit:
    status: TailStatus
    reason: str
    n_all: int
    n_positive: int
    n_exceedances: int
    threshold: float | None
    p_u: float
    data_sha256: str
    xi: float | None = None
    beta: float | None = None
    converged: bool = False
    log_likelihood: float | None = None
    min_support: float | None = None
    endpoint: float | None = None
    ks_distance: float | None = None
    restart_distance: float | None = None
    xi_ci95: tuple[float, float] | None = None
    beta_ci95: tuple[float, float] | None = None
    optimizer: str | None = None
    ci_method: str | None = None


@dataclass(frozen=True)
class RiskEstimate:
    status: TailStatus
    reason: str
    symbol: str
    side: int
    as_of_ms: int
    data_version: str
    config: TailRiskConfig
    horizon_ms: int = HOUR_MS
    model_version: str = MODEL_VERSION
    data_sha256: str | None = None
    data_end_ms: int | None = None
    fit_asof_ms: int | None = None
    fit_end_ms: int | None = None
    age_bars: int | None = None
    sigma_next: float | None = None
    fit: TailFit | None = None
    bounded: bool = False
    var: float | None = None
    es: float | None = None

    @property
    def alpha(self) -> float:
        return self.config.alpha


def visible_clock(event_time_ms: Sequence[int], available_at_ms: Sequence[int], *,
                  as_of_ms: int, step_ms: int) -> tuple[np.ndarray, np.ndarray]:
    """Require every closed bar up to the decision, including the latest one."""
    if not (_integer(as_of_ms) and 0 <= as_of_ms <= np.iinfo(np.int64).max
            and _integer(step_ms) and step_ms > 0):
        raise ValueError("INVALID_RISK_CLOCK")
    t = np.asarray(event_time_ms)
    if t.ndim != 1 or len(t) != len(available_at_ms):
        raise ValueError("MISALIGNED_RISK_CLOCK")
    if not len(t):
        return np.array([], dtype=np.int64), np.array([], dtype=np.int64)
    if t.dtype.kind not in "iu":
        raise ValueError("INVALID_EVENT_TIME")
    n = int(np.count_nonzero(t <= as_of_ms))
    if not n:
        return np.array([], dtype=np.int64), np.array([], dtype=np.int64)
    t = validate_bar_clock(t[:n], step_ms / HOUR_MS)
    a = np.asarray(available_at_ms[:n])
    if (a.ndim != 1 or a.dtype.kind not in "iu" or t[0] < 0 or t[0] % step_ms
            or t[-1] > as_of_ms or as_of_ms - int(t[-1]) >= step_ms):
        raise ValueError("OFF_GRID_OR_STALE")
    if np.any(a > as_of_ms) or np.any(a < t):
        raise ValueError("UNAVAILABLE_OR_PREMATURE")
    return t, a.astype(np.int64, copy=False)


def risk_fingerprint(metadata: dict, *arrays: np.ndarray) -> str:
    """Bind source identity and the actual synchronized, visible array bytes."""
    digest = hashlib.sha256(canonical_json(metadata).encode())
    for values in arrays:
        buf = np.ascontiguousarray(values, dtype="<i8" if values.dtype.kind in "iu" else "<f8")
        digest.update(f"{buf.dtype.str}:{buf.shape}:".encode())
        digest.update(buf)
    return digest.hexdigest()


def simple_returns(values: Sequence[float]) -> np.ndarray:
    raw = np.asarray(values)
    if (raw.ndim != 1 or raw.dtype.kind not in "iuf" or not np.all(np.isfinite(raw))
            or np.any(raw <= -1)
            or (not isinstance(values, np.ndarray) and not all(map(_finite, values)))):
        raise ValueError("INVALID_SIMPLE_RETURN")
    return raw.astype(np.float64, copy=False)


def ewma_residuals(returns: Sequence[float], config: TailRiskConfig = TailRiskConfig()) -> tuple[np.ndarray, float]:
    """Return z[init_window:] and the next scale. No warmup zero padding."""
    r = simple_returns(returns)
    if len(r) < config.init_window:
        raise ValueError("WARMUP")
    with np.errstate(over="raise", divide="raise", invalid="raise"):
        variance = float(np.var(r[:config.init_window], ddof=1))
        z = np.empty(len(r) - config.init_window)
        for j, value in enumerate(r[config.init_window:]):
            if variance <= config.min_scale**2 or not math.isfinite(variance):
                raise ValueError("INVALID_SCALE")
            z[j] = value / math.sqrt(variance)
            variance = config.decay * variance + (1 - config.decay) * value**2
        if variance <= config.min_scale**2 or not math.isfinite(variance):
            raise ValueError("INVALID_SCALE")
    return z, math.sqrt(variance)


def _bound_log_survival(bound: float, threshold: float, beta: float, xi: float) -> float:
    """Log excess survival at a physical bound, including the finite endpoint."""
    ratio = (bound - threshold) / beta
    scaled = xi * ratio
    if not xi or abs(scaled) < math.ulp(1.):
        # Exponential limit. A subnormal product loses digits on division by xi.
        return -ratio
    if scaled < -.5:
        # Near the endpoint even the sign can be lost using a rounded
        # endpoint or 1 + scaled. Recover it from the original binary inputs.
        width = Fraction(float(bound)) - Fraction(float(threshold))
        support = 1 + Fraction(float(xi)) * width / Fraction(float(beta))
        return -math.log(float(support)) / xi if support > 0 else -math.inf
    return -math.log1p(scaled) / xi


def gpd_var_es(*, threshold: float, beta: float, xi: float, p_u: float, alpha: float,
               upper_bound: float | None = None) -> tuple[float, float]:
    """Upper-loss POT estimates, optionally conditioned on a physical bound.

    For a long position, condition the excess distribution on Y < bound-u,
    retaining the unconditional threshold frequency. Integrate that truncated
    survival function analytically. Neither the fitted shape nor ES is clipped.
    """
    if (not all(map(_finite, (threshold, beta, xi, p_u, alpha))) or threshold < 0
            or beta <= 0 or xi >= 1 or not 0 < 1 - alpha < p_u <= 1 or alpha <= 1 - p_u):
        raise ValueError("INVALID_POT_EXTRAPOLATION")
    endpoint = threshold - beta / xi if xi < 0 else math.inf
    survival = (1 - alpha) / p_u
    q = -math.log(survival)
    width = None
    if upper_bound is not None:
        if not _finite(upper_bound) or upper_bound <= threshold:
            raise ValueError("IMPOSSIBLE_LOSS_SUPPORT")
        log_mass = (_bound_log_survival(upper_bound, threshold, beta, xi)
                    if upper_bound <= endpoint else -math.inf)
        if log_mass > -math.inf:
            width = upper_bound - threshold
            # Work with the retained mass itself. For a narrow truncation
            # both S(bound) and S(VaR) may round to exactly one.
            retained = -math.expm1(log_mass)
            tail_mass = retained * survival
            if not 0 < tail_mass < retained:
                raise ValueError("UNRESOLVED_TAIL_MASS")
            q = (-math.log1p(-retained * (1 - survival)) if retained < .5
                 else -math.log(math.exp(log_mass) + tail_mass))
    if not 0 < q < math.inf:
        raise ValueError("UNRESOLVED_TAIL_MASS")
    excess = beta * (math.expm1(xi * q) / xi if abs(xi * q) >= math.ulp(1.) else q)
    var = threshold + excess
    scale = beta + xi * excess  # conditional GPD scale above VaR
    if width is None:
        mean_excess = scale / (1 - xi)
    else:
        remaining = width - excess
        if remaining <= 0 or scale <= 0:
            raise ValueError("INFEASIBLE_LOSS")
        d = remaining / scale
        if (1 + abs(xi)) * d < 1e-4:
            # Integrate the density on [0, remaining] after rescaling to
            # [0, 1]. Its conditional mean tends to 1/2. The omitted terms
            # are O(((1 + |xi|) d)^3), avoiding subtraction of two scales.
            mean_excess = remaining * (.5 - (1 + xi) * d * (1 - .5 * xi * d) / 12)
        else:
            # Above VaR the survival S has scale beta + xi * excess.
            # Integrate S(t) - S(remaining) and divide by the retained
            # mass. expm1 keeps the integral stable as xi approaches one.
            hazard = -log_mass - q  # log(S(VaR) / S(bound))
            mass = -math.expm1(-hazard)
            area = scale * (-math.expm1(-(1 - xi) * hazard) / (1 - xi))
            mean_excess = (area - remaining * math.exp(-hazard)) / mass
    es = var + mean_excess
    if not (math.isfinite(es) and 0 <= var <= es < endpoint and (upper_bound is None or es < upper_bound)):
        raise ValueError("INFEASIBLE_LOSS")
    return var, es


def _negative_log_density(params: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Negative GPD log density at (xi, log beta), loc fixed to zero."""
    xi, log_beta = params
    scale = math.exp(log_beta)
    with np.errstate(invalid="raise", divide="raise", over="raise"):
        ratio = y / scale
        scaled_log = np.log1p(xi * ratio) / xi if xi else ratio
        return log_beta + (1 + xi) * scaled_log


@dataclass(frozen=True)
class _Solution:
    xi: float
    beta: float
    converged: bool
    restart_distance: float


def _gpd_mle(y: np.ndarray) -> _Solution:
    from scipy.optimize import minimize

    def objective(params: np.ndarray) -> float:
        try:
            value = float(_negative_log_density(params, y).sum())
            return value if math.isfinite(value) else math.inf
        except (FloatingPointError, OverflowError):
            return math.inf

    starts = ((0., math.log(float(y.mean()))), (.25, math.log(float(np.median(y)))))
    fits = [minimize(objective, initial, method="Nelder-Mead",
                     options={"maxiter": 500, "xatol": 1e-9, "fatol": 1e-9}) for initial in starts]
    best = min(fits, key=lambda item: item.fun)
    xi, log_beta = map(float, best.x)
    return _Solution(xi, math.exp(log_beta), all(r.success and math.isfinite(r.fun) for r in fits),
                     float(np.max(np.abs(fits[0].x - fits[1].x))))


def _conditional_ci(y: np.ndarray, mask: np.ndarray, xi: float, beta: float
                    ) -> tuple[tuple[float, float], tuple[float, float]]:
    """Local Wald diagnostics conditional on u and the volatility path.

    Invert observed information and estimate score covariance at actual hourly
    positions with a Bartlett kernel. These intervals exclude uncertainty in
    threshold and scale selection. Calibration needs a separate block analysis.
    """
    center = np.array([xi, math.log(beta)])
    step = 1e-4
    dx, db = np.eye(2) * step
    scores = np.zeros((len(mask), 2))
    hessian = np.empty((2, 2))

    def f(delta: np.ndarray) -> np.ndarray:
        return _negative_log_density(center + delta, y)

    f0 = _negative_log_density(center, y)
    for j, shift in enumerate((dx, db)):
        plus, minus = f(shift), f(-shift)
        scores[mask, j] = (plus - minus) / (2 * step)
        hessian[j, j] = np.sum(plus - 2 * f0 + minus) / step**2
    mixed = np.sum(f(dx + db) + f(-dx - db) - f(dx - db) - f(db - dx))
    hessian[0, 1] = hessian[1, 0] = mixed / (4 * step**2)
    if np.linalg.eigvalsh(hessian)[0] <= 0 or np.linalg.cond(hessian) >= 1e10:
        raise ValueError("UNSTABLE_INFORMATION")
    inverse = np.linalg.inv(hessian)
    meat = scores.T @ scores
    for lag in range(1, 25):
        cross = scores[:-lag].T @ scores[lag:]
        meat += (1 - lag / 25) * (cross + cross.T)
    spread = 1.95996398454 * np.sqrt(np.diag(inverse @ meat @ inverse))
    if not (np.all(np.isfinite(spread)) and np.all(spread > 0)):
        raise ValueError("INVALID_INTERVAL")
    shape, scale = map(float, spread)
    return (xi - shape, xi + shape), (beta * math.exp(-scale), beta * math.exp(scale))


def _fit_tail(z: np.ndarray, side: int, config: TailRiskConfig, data_sha256: str) -> TailFit:
    x = -side * z
    positive = x[x > 0]
    u = float(np.quantile(positive, config.q_u)) if len(positive) else None
    mask = x > u if u is not None else np.zeros(len(z), dtype=bool)
    count = int(mask.sum())
    fit = TailFit(TailStatus.INSUFFICIENT_TAIL, "TOO_FEW_EXCEEDANCES", len(z),
                  len(positive), count, u, count / len(z), data_sha256)
    if u is None or count < config.min_exceedances:
        return fit
    if config.alpha <= 1 - fit.p_u:
        return replace(fit, reason="POT_OUTSIDE_TAIL")
    y = x[mask] - u
    if np.ptp(y) == 0:
        return replace(fit, status=TailStatus.UNSTABLE, reason="CONSTANT_EXCESS")
    fit = replace(fit, status=TailStatus.FIT_FAILED, reason="OPTIMIZER_FAILURE",
                  optimizer="Nelder-Mead/loc=0/two_starts")
    try:
        solution = _gpd_mle(y)
        xi, beta = solution.xi, solution.beta
        if not all(map(_finite, (xi, beta, solution.restart_distance))):
            return replace(fit, reason="NONFINITE_SOLUTION")
        fit = replace(fit, xi=xi, beta=beta, converged=solution.converged,
                      restart_distance=solution.restart_distance)
        if beta <= 0 or not solution.converged:
            return fit
        support = 1 + xi * y / beta
        fit = replace(fit, min_support=float(np.min(support)), endpoint=u - beta / xi if xi < 0 else None)
        if fit.min_support <= 0 or not np.all(np.isfinite(support)):
            return replace(fit, reason="OUTSIDE_GPD_SUPPORT")
        nll = _negative_log_density(np.array([xi, math.log(beta)]), y)
        cdf = np.sort(-np.expm1(-np.log1p(xi * y / beta) / xi if xi else -y / beta))
        rank = np.arange(1, len(y) + 1) / count
        ks = float(max(np.max(rank - cdf), np.max(cdf - rank + 1 / count)))
        if not np.isfinite(nll.sum()) or not math.isfinite(ks):
            return replace(fit, reason="NONFINITE_LIKELIHOOD")
        fit = replace(fit, ks_distance=ks, log_likelihood=-float(nll.sum()))
    except (ImportError, ValueError, ArithmeticError, RuntimeError, np.linalg.LinAlgError):
        return fit
    if xi >= 1:
        return replace(fit, status=TailStatus.DIVERGENT_ES, reason="INFINITE_ES")
    if xi >= .95:
        return replace(fit, status=TailStatus.HIGH_RISK_REJECT, reason="NEAR_DIVERGENCE")
    fit = replace(fit, status=TailStatus.UNSTABLE)
    if xi <= -.5:
        return replace(fit, reason="NONREGULAR_SHAPE")
    if fit.restart_distance > 1e-4:
        return replace(fit, reason="START_SENSITIVE")
    try:
        intervals = _conditional_ci(y, mask, xi, beta)
    except (ValueError, ArithmeticError, np.linalg.LinAlgError):
        return replace(fit, reason="UNRESOLVED_INTERVAL")
    fit = replace(fit, xi_ci95=intervals[0], beta_ci95=intervals[1], ci_method="conditional_Wald_HAC24")
    if fit.xi_ci95[1] >= 1 or not 0 < fit.beta_ci95[0] < fit.beta_ci95[1] < math.inf:
        return replace(fit, reason="UNSTABLE_INTERVAL")
    # This is a descriptive discrepancy guard, not a fitted-distribution KS test.
    if ks > 1.63 / math.sqrt(count):
        return replace(fit, reason="LARGE_CDF_DISCREPANCY")
    if config.screen_xi and xi > .35:
        return replace(fit, status=TailStatus.HIGH_RISK_REJECT, reason="EXPLICIT_SHAPE_SCREEN")
    return replace(fit, status=TailStatus.OK, reason="FIT_AVAILABLE")


class TailRiskEngine:
    """Research-only fixed-origin expanding-clock estimator.

    First fit after 20 + 3000 bars by default. Subsequent fit dates are tied to
    the same origin, independent of query order. An unavailable new fit blocks
    the interval instead of extending a previous success.
    """

    def __init__(self, config: TailRiskConfig = TailRiskConfig()) -> None:
        self.config = config
        self._cache: OrderedDict[str, TailFit] = OrderedDict()

    def estimate(
        self, returns: Sequence[float], *, event_time_ms: Sequence[int],
        available_at_ms: Sequence[int], as_of_ms: int, side: int, symbol: str, data_version: str,
    ) -> RiskEstimate:
        if not (_integer(side) and side in (-1, 1)
                and all(isinstance(v, str) and v.strip() for v in (symbol, data_version))):
            raise ValueError("INVALID_RISK_IDENTITY")
        cfg = self.config
        out = RiskEstimate(TailStatus.STALE, "INVALID_CLOCK", symbol, side, as_of_ms, data_version, cfg)
        if len(returns) != len(event_time_ms):
            return replace(out, reason="MISALIGNED_RETURNS")
        try:
            t, a = visible_clock(event_time_ms, available_at_ms, as_of_ms=as_of_ms, step_ms=HOUR_MS)
        except ValueError as exc:
            return replace(out, reason=str(exc))
        n = len(t)
        out = replace(out, data_end_ms=int(t[-1]) if n else None)
        if n < cfg.init_window + cfg.window:
            return replace(out, status=TailStatus.WARMUP, reason="INSUFFICIENT_RESIDUALS")
        try:
            values = simple_returns(returns[:n])
            z, sigma = ewma_residuals(values, cfg)
        except (ValueError, ArithmeticError):
            return replace(out, status=TailStatus.INVALID_SCALE, reason="BAD_RETURNS_OR_SCALE")

        age = (len(z) - cfg.window) % cfg.refit_interval
        anchor = n - age
        metadata = dict(model=MODEL_VERSION, symbol=symbol, side=int(side), data_version=data_version,
                        config=asdict(cfg), horizon_ms=HOUR_MS)
        key = risk_fingerprint(metadata, t[:anchor], a[:anchor], values[:anchor])
        fit = self._cache.get(key)
        if fit is None:
            end = anchor - cfg.init_window
            fit = _fit_tail(z[end - cfg.window:end], side, cfg, key)
            self._cache[key] = fit
            if len(self._cache) > 64:
                self._cache.popitem(last=False)
        else:
            self._cache.move_to_end(key)
        out = replace(out, data_sha256=risk_fingerprint(metadata, t, a, values) if age else key,
                      fit_end_ms=int(t[anchor - 1]), fit_asof_ms=int(np.max(a[:anchor])),
                      age_bars=age, fit=fit, sigma_next=sigma)
        if np.any(np.abs(z[-age - 1:]) >= cfg.shock_z):
            return replace(out, status=TailStatus.HIGH_RISK_REJECT, reason="VOLATILITY_SHOCK")
        if fit.status is not TailStatus.OK:
            return replace(out, status=fit.status, reason=fit.reason)
        bound = 1 / sigma if side == 1 else None
        bounded = bound is not None and (fit.endpoint is None or fit.endpoint > bound)
        try:
            var, es = gpd_var_es(threshold=fit.threshold, beta=fit.beta, xi=fit.xi,
                                 p_u=fit.p_u, alpha=cfg.alpha, upper_bound=bound)
            var, es = var * sigma, es * sigma
            if not (0 <= var <= es < math.inf and es > 0 and (side == -1 or es < 1)):
                raise ValueError("INFEASIBLE_LOSS")
        except (ValueError, ArithmeticError):
            return replace(out, status=TailStatus.HIGH_RISK_REJECT, reason="INFEASIBLE_LOSS")
        return replace(out, status=TailStatus.OK, reason="CONDITIONAL_ESTIMATE", bounded=bounded,
                       var=var, es=es)


def valid_hourly_estimate(e: RiskEstimate | None) -> bool:
    """Common eligibility checks for sizing and realized-loss diagnostics."""
    if (not isinstance(e, RiskEstimate) or e.status is not TailStatus.OK
            or e.model_version != MODEL_VERSION or not isinstance(e.config, TailRiskConfig)
            or not isinstance(e.fit, TailFit) or e.fit.status is not TailStatus.OK or not e.fit.converged
            or not all(isinstance(v, str) and v.strip() for v in
                       (e.symbol, e.data_version, e.data_sha256, e.fit.data_sha256))
            or not all(map(_integer, (e.side, e.horizon_ms, e.as_of_ms, e.age_bars, e.fit_asof_ms,
                                      e.fit_end_ms, e.data_end_ms, e.fit.n_all, e.fit.n_exceedances)))
            or e.side not in (-1, 1) or e.horizon_ms != HOUR_MS
            or not 0 <= e.fit_end_ms <= e.fit_asof_ms <= e.as_of_ms
            or not 0 <= e.as_of_ms - e.data_end_ms < HOUR_MS
            or not 0 <= e.age_bars < e.config.refit_interval
            or e.data_end_ms - e.fit_end_ms != e.age_bars * HOUR_MS
            or (not e.age_bars and e.data_sha256 != e.fit.data_sha256)
            or not all(map(_finite, (e.sigma_next, e.var, e.es, e.fit.threshold, e.fit.xi,
                                      e.fit.beta, e.fit.p_u, e.fit.min_support)))
            or not 0 <= e.var <= e.es or e.es <= 0 or (e.side == 1 and e.es >= 1)
            or e.sigma_next <= e.config.min_scale or e.fit.beta <= 0 or e.fit.threshold <= 0
            or e.fit.min_support <= 0 or not -.5 < e.fit.xi < .95
            or (e.config.screen_xi and e.fit.xi > .35)
            or e.fit.n_all != e.config.window
            or not e.config.min_exceedances <= e.fit.n_exceedances <= e.fit.n_all
            or e.fit.p_u != e.fit.n_exceedances / e.fit.n_all):
        return False
    try:
        v, es = gpd_var_es(threshold=e.fit.threshold, beta=e.fit.beta, xi=e.fit.xi, p_u=e.fit.p_u,
                           alpha=e.alpha, upper_bound=1 / e.sigma_next if e.side == 1 else None)
    except (ValueError, ArithmeticError):
        return False
    return (math.isclose(e.var, v * e.sigma_next, rel_tol=1e-10)
            and math.isclose(e.es, es * e.sigma_next, rel_tol=1e-10))


def evt_notional_cap(
    estimate: RiskEstimate | None, *, equity: float, es_budget: float, leverage_cap: float,
    side: int, symbol: str, horizon_ms: int, as_of_ms: int,
) -> float | None:
    """One-hour candidate ceiling only. No multi-hour scaling or fallback.

    Remaining portfolio, liquidity, leverage and planned-loss limits are
    independent. None blocks new risk under this candidate, never an exit.
    """
    e = estimate
    if (not valid_hourly_estimate(e) or not all(map(_integer, (side, horizon_ms, as_of_ms)))
            or e.side != side or e.symbol != symbol or e.horizon_ms != horizon_ms
            or e.as_of_ms != as_of_ms or not all(map(_finite, (equity, es_budget, leverage_cap)))
            or not (equity > 0 and 0 < es_budget <= .01 and 0 < leverage_cap <= 1)):
        return None
    cap = equity * min(es_budget / e.es, leverage_cap)
    return cap if math.isfinite(cap) and cap > 0 else None
