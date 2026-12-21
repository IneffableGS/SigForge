"""Directional risk mathematics on constructed hourly returns only."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from sigforge.layer7_evolution.research import tail_risk as risk


HOUR = 3_600_000
FIRST_FIT = 3020


def _estimate(values, *, side=1, size=None, engine=None, times=None, available=None, **kwargs):
    size = len(values) if size is None else size
    times = np.arange(1, len(values) + 1) * HOUR if times is None else times
    return (engine or risk.TailRiskEngine()).estimate(
        values, event_time_ms=times, available_at_ms=times if available is None else available,
        as_of_ms=size * HOUR, side=side, symbol="SYNTH", data_version="fixture", **kwargs,
    )


def _returns(n=3070):
    return np.random.default_rng(814).standard_t(6, n) * 0.005


def test_scale_is_lagged_and_excludes_the_return_being_standardized():
    returns = _returns(57)
    z, sigma_next = risk.ewma_residuals(returns)
    variance = np.var(returns[:20], ddof=1)
    for i, r in enumerate(returns[20:]):
        assert z[i] == pytest.approx(r / math.sqrt(variance), abs=1e-10)
        variance = .94 * variance + .06 * r**2
    assert sigma_next == pytest.approx(math.sqrt(variance), abs=1e-10)
    assert risk.TailRiskConfig().half_life_bars == pytest.approx(math.log(.5) / math.log(.94))
    for stop in range(21, len(returns) + 1):
        truncated, _ = risk.ewma_residuals(returns[:stop])
        np.testing.assert_allclose(truncated, z[:stop - 20], rtol=0, atol=1e-10)


@pytest.mark.parametrize("xi", [0., -1e-13, 1e-13])
def test_gpd_exponential_limit(xi):
    var, es = risk.gpd_var_es(threshold=2, beta=.7, xi=xi, p_u=.04, alpha=.99)
    assert (var, es) == pytest.approx((2 + .7 * math.log(4), 2.7 + .7 * math.log(4)), abs=1e-10)


@pytest.mark.parametrize("xi", [1e-320, -1e-320, math.ulp(0.), -math.ulp(0.)])
@pytest.mark.parametrize("upper", [None, 3.])
def test_subnormal_shape_preserves_bounded_and_unbounded_exponential_limit(xi, upper):
    params = dict(threshold=2., beta=.7, p_u=.04, alpha=.975, upper_bound=upper)
    expected = risk.gpd_var_es(**params, xi=0.)
    assert risk.gpd_var_es(**params, xi=xi) == pytest.approx(expected, abs=1e-12)


@pytest.mark.parametrize("xi", [-.4, 0., .38, .9])
@pytest.mark.parametrize("upper", [None, 2.75])
def test_gpd_quantile_and_mean_match_independent_integration(xi, upper):
    from scipy.integrate import quad
    from scipy.stats import genpareto

    dist = genpareto(c=xi, loc=2., scale=.55)
    right = upper if upper is not None else dist.support()[1]
    mass = dist.cdf(right)
    q = dist.ppf(.75 * mass)
    expected = q + quad(lambda x: dist.sf(x) - dist.sf(right), q, right)[0] / (.25 * mass)
    var, es = risk.gpd_var_es(threshold=2, beta=.55, xi=xi, p_u=.04, alpha=.99, upper_bound=upper)
    assert var == pytest.approx(q, abs=1e-10)
    assert es == pytest.approx(expected, rel=1e-9)
    assert 0 < var <= es < right


@pytest.mark.parametrize("bound,log2_support", [(1/3, -54), (math.nextafter(1/3, 0.), -52)])
def test_rounded_endpoint_does_not_change_truncated_mass(bound, log2_support):
    # Formula only. With xi=-3 the inverse survival is (1-s**3)/3.
    # The two binary64 bounds give exact 1-3*bound of 2**-54 and 2**-52.
    lo = 2 ** (log2_support / 3)
    hi = lo + (1-lo) * (.025 / .04)
    expected_var = (1 - hi**3) / 3
    expected_es = (1 - (hi**3 + hi**2*lo + hi*lo**2 + lo**3) / 4) / 3
    actual = risk.gpd_var_es(threshold=0., beta=1., xi=-3., p_u=.04, alpha=.975, upper_bound=bound)
    assert actual == pytest.approx((expected_var, expected_es), abs=1e-12)


@pytest.mark.parametrize("beta", [1e-5, .02, 100.])
def test_truncation_one_float_inside_negative_shape_endpoint(beta):
    xi = -.49
    end = -beta / xi
    bound = math.nextafter(end, 0.)
    params = dict(threshold=0., beta=beta, xi=xi, p_u=.04, alpha=.975)
    # The remaining mass above bound is below 1e-30 for this shape.
    # Rounding the support factor to zero must not cause log1p(-1).
    ref = risk.gpd_var_es(**params)
    actual = risk.gpd_var_es(**params, upper_bound=bound)
    assert actual == pytest.approx(ref, rel=1e-13, abs=0.)
    assert 0 < actual[0] < actual[1] < bound


@pytest.mark.parametrize("patch", [
    {"beta": 0}, {"xi": 1.}, {"xi": 1.2}, {"p_u": .004}, {"p_u": .01}, {"p_u": 1.3},
    {"alpha": .9, "p_u": .1}, {"threshold": -1}, {"upper_bound": 1.}, {"xi": math.nan},
])
def test_gpd_rejects_non_tail_probabilities_divergence_and_impossible_support(patch):
    args = dict(threshold=1., beta=.3, xi=.03, p_u=.04, alpha=.99)
    with pytest.raises(ValueError):
        risk.gpd_var_es(**(args | patch))


@pytest.mark.parametrize("patch", [
    {"window": 2999}, {"min_exceedances": 79}, {"refit_interval": 25},
    {"init_window": 19}, {"init_window": 20.}, {"alpha": .98}, {"q_u": .93},
    {"min_scale": 0.}, {"decay": math.nan}, {"shock_z": -1}, {"screen_xi": "yes"},
])
def test_invalid_or_reduced_tail_gates(patch):
    with pytest.raises(ValueError):
        risk.TailRiskConfig(**patch)


@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("alpha", [.975, .99])
def test_independent_threshold_denominator_and_gpd_fit(side, alpha):
    from scipy.stats import genpareto

    returns = _returns(FIRST_FIT)
    config = risk.TailRiskConfig(alpha=alpha)
    out = _estimate(returns, side=side, engine=risk.TailRiskEngine(config))
    assert out.status is risk.TailStatus.OK, out
    fit = out.fit
    z, sigma = risk.ewma_residuals(returns)
    x = -side * z
    threshold = np.quantile(x[x > 0], .92)
    excess = x[x > threshold] - threshold
    assert fit.threshold == pytest.approx(threshold, abs=1e-10)
    assert (fit.n_all, fit.n_positive, fit.n_exceedances) == (3000, sum(x > 0), len(excess))
    assert fit.p_u == len(excess) / 3000
    xi, _, beta = genpareto.fit(excess, floc=0)
    assert (fit.xi, fit.beta) == pytest.approx((xi, beta), abs=2e-4)
    assert fit.log_likelihood == pytest.approx(sum(genpareto.logpdf(excess, fit.xi, scale=fit.beta)), abs=1e-9)
    assert fit.converged and fit.min_support > 0 and fit.restart_distance < 1e-4
    assert fit.xi_ci95[0] < fit.xi < fit.xi_ci95[1]
    assert 0 < fit.beta_ci95[0] < fit.beta < fit.beta_ci95[1]
    var, es = risk.gpd_var_es(threshold=threshold, beta=fit.beta, xi=fit.xi, p_u=fit.p_u,
                              alpha=alpha, upper_bound=1/sigma if side == 1 else None)
    assert (out.var, out.es) == pytest.approx((sigma * var, sigma * es), abs=1e-10)
    assert out.sigma_next == sigma


def test_reuse_only_same_prefix_version_direction_and_refit_boundary():
    engine = risk.TailRiskEngine()
    data = _returns(FIRST_FIT + 25)
    n = FIRST_FIT
    later = _estimate(data, engine=engine, size=n + 24)
    first = _estimate(data, engine=engine, size=n)
    assert first.fit_end_ms == first.fit_asof_ms == first.data_end_ms == n * HOUR
    assert first.age_bars == later.age_bars == 0 and first.fit != later.fit
    assert first == _estimate(data[:n])
    for stop in range(n, n + 24):
        a = _estimate(data, engine=engine, size=stop)
        disturbed = data.copy()
        disturbed[stop:] = np.nan
        assert a == _estimate(disturbed, size=stop, engine=engine)
        assert a == _estimate(data[:stop], engine=engine)
        assert a.fit is first.fit and a.age_bars == stop - n
        assert a.fit_end_ms == n * HOUR and a.data_end_ms == stop * HOUR
        assert a.sigma_next == risk.ewma_residuals(data[:stop])[1]
    assert _estimate(data, engine=engine).fit is later.fit
    assert _estimate(data, engine=engine, size=n, side=-1).fit != first.fit
    data[5] += .002
    correction = _estimate(data, engine=engine, size=n)
    assert correction.fit.data_sha256 != first.fit.data_sha256
    assert correction.data_sha256 != first.data_sha256


def test_late_correction_and_version_never_reuse_original_fit():
    engine = risk.TailRiskEngine()
    data = _returns(FIRST_FIT + 3)
    times = np.arange(1, len(data) + 1) * HOUR
    original = _estimate(data, engine=engine)
    available = times.copy()
    available[10] = times[-1]
    changed = _estimate(data, available=available, engine=engine)
    assert changed.fit_asof_ms == times[-1] > changed.fit_end_ms
    assert changed.fit.data_sha256 != original.fit.data_sha256
    assert _estimate(data, available=available, size=FIRST_FIT, engine=engine).status is risk.TailStatus.STALE
    revised = engine.estimate(data, event_time_ms=times, available_at_ms=times, as_of_ms=times[-1],
                              side=1, symbol="SYNTH", data_version="correction")
    assert revised.fit.data_sha256 != original.fit.data_sha256


@pytest.mark.parametrize("xi,beta,conv,distance,status,reason", [
    (1.02, .5, True, 0., "DIVERGENT_ES", "INFINITE_ES"),
    (1., .5, True, 0., "DIVERGENT_ES", "INFINITE_ES"),
    (.95, .5, True, 0., "HIGH_RISK_REJECT", "NEAR_DIVERGENCE"),
    (-.4, 1e-8, True, 0., "FIT_FAILED", "OUTSIDE_GPD_SUPPORT"),
    (-.55, 100., True, 0., "UNSTABLE", "NONREGULAR_SHAPE"),
    (.2, .5, False, 0., "FIT_FAILED", "OPTIMIZER_FAILURE"),
    (.2, 0., True, 0., "FIT_FAILED", "OPTIMIZER_FAILURE"),
    (.2, .5, True, .01, "UNSTABLE", "START_SENSITIVE"),
])
def test_raw_shape_and_solver_failure_not_clipped(monkeypatch, xi, beta, conv, distance, status, reason):
    monkeypatch.setattr(risk, "_gpd_mle", lambda _y: risk._Solution(xi, beta, conv, distance))
    out = _estimate(_returns(FIRST_FIT))
    assert out.status.value == status and out.reason == reason
    assert out.fit.xi == xi and out.fit.beta == beta
    assert out.var is out.es is None


def test_threshold_sensitivity_experiment_is_separate_from_the_default():
    from scipy.stats import genpareto

    synthetic = genpareto.ppf((np.arange(1500) + .5) / 1500, c=.4)
    z = np.column_stack([-synthetic, synthetic]).flatten()
    base = risk._fit_tail(z, 1, risk.TailRiskConfig(), "synthetic")
    screened = risk._fit_tail(z, 1, risk.TailRiskConfig(screen_xi=True), "synthetic")
    assert base.xi > .35 and base.status is risk.TailStatus.OK
    assert screened.xi == base.xi and screened.status is risk.TailStatus.HIGH_RISK_REJECT
    assert screened.reason == "EXPLICIT_SHAPE_SCREEN"


def test_rare_direction_at_upper_threshold_cannot_shrink_sample_minimum():
    z = np.linspace(-1, 1, 3000)
    fit = risk._fit_tail(z, 1, risk.TailRiskConfig(q_u=.95, alpha=.975), "sparse")
    assert fit.n_exceedances == 75
    assert fit.status is risk.TailStatus.INSUFFICIENT_TAIL


def test_shock_is_not_hidden_by_cached_fit():
    data = _returns(FIRST_FIT + 2)
    data[-2] = -.90
    for size in (FIRST_FIT + 1, FIRST_FIT + 2):
        out = _estimate(data, size=size)
        assert out.status is risk.TailStatus.HIGH_RISK_REJECT
        assert out.es is out.var is None


@pytest.mark.parametrize("patch", ["nan", "missing", "future", "premature", "stale", "unit", "zero", "bad_price"])
def test_bad_data_never_mints_risk(patch):
    values = _returns(FIRST_FIT)
    times = np.arange(1, len(values) + 1) * HOUR
    available = times.copy()
    if patch == "nan":
        values[-10] = np.nan
    elif patch == "missing":
        times[300] += 1
    elif patch == "future":
        available[100] = times[-1] + 1
    elif patch == "premature":
        available[101] -= 1
    elif patch == "stale":
        times -= HOUR
    elif patch == "unit":
        times //= 1000
    elif patch == "zero":
        values[:20] = .01
    elif patch == "bad_price":
        values[10] = -1
    out = _estimate(values, times=times, available=available)
    assert out.status in {risk.TailStatus.STALE, risk.TailStatus.INVALID_SCALE}
    assert out.var is out.es is None


def test_sample_gates_and_extreme_direction_imbalance():
    assert _estimate(_returns(FIRST_FIT-1)).status is risk.TailStatus.WARMUP
    assert _estimate(abs(_returns())).status is risk.TailStatus.INSUFFICIENT_TAIL
    values = _returns()
    values[400:] = abs(values[400:])
    assert _estimate(values).status is risk.TailStatus.INSUFFICIENT_TAIL


def test_cap_bound_to_fresh_fit_direction_symbol_and_horizon():
    out = _estimate(_returns(FIRST_FIT))
    kwargs = dict(equity=1000, es_budget=.01, leverage_cap=1., side=1, symbol="SYNTH",
                  horizon_ms=HOUR, as_of_ms=out.as_of_ms)
    assert risk.evt_notional_cap(out, **kwargs) == pytest.approx(min(1000, 10 / out.es))
    assert risk.evt_notional_cap(None, **kwargs) is None
    for status in set(risk.TailStatus) - {risk.TailStatus.OK}:
        assert risk.evt_notional_cap(replace(out, status=status), **kwargs) is None
    for patch in ({"symbol": "OTHER"}, {"side": -1}, {"side": True}, {"horizon_ms": 4 * HOUR},
                  {"as_of_ms": out.as_of_ms + 1}, {"es_budget": float("nan")}, {"equity": -1}):
        assert risk.evt_notional_cap(out, **(kwargs | patch)) is None
    for patch in ({"es": None}, {"es": 0.}, {"es": 1.1}, {"es": math.nan}, {"age_bars": 24},
                  {"fit": None}, {"fit_asof_ms": out.as_of_ms + 1}):
        assert risk.evt_notional_cap(replace(out, **patch), **kwargs) is None


def test_hourly_risk_cannot_use_inconsistent_fit_or_derived_values():
    out = _estimate(_returns(FIRST_FIT))
    assert risk.valid_hourly_estimate(out)
    assert risk.valid_hourly_estimate(_estimate(_returns(FIRST_FIT + 1), side=-1))
    for patch in ({"data_sha256": "inconsistent"}, {"data_version": " "}, {"model_version": "other"},
                  {"model_version": "hourly_simple_ewma_gpd/2"},
                  {"sigma_next": out.sigma_next / 2}, {"es": out.es * .99999}, {"var": out.var * .99},
                  {"side": 0}, {"side": True}, {"age_bars": -1}, {"as_of_ms": out.as_of_ms + HOUR}):
        assert not risk.valid_hourly_estimate(replace(out, **patch))
    for patch in ({"xi": -.5}, {"xi": .95}, {"xi": 1.}, {"p_u": out.fit.p_u / 2},
                  {"beta": float("nan")}, {"n_exceedances": 4}, {"min_support": 0.},
                  {"converged": False}, {"status": risk.TailStatus.FIT_FAILED}):
        assert not risk.valid_hourly_estimate(replace(out, fit=replace(out.fit, **patch)))


def test_mixed_boolean_cannot_be_used_as_simple_return():
    with pytest.raises(ValueError, match="INVALID_SIMPLE_RETURN"):
        risk.simple_returns([.01, True, .02])
