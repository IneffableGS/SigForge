"""Causal scenario arithmetic and calibration on generated fixtures only."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from sigforge.layer7_evolution.research import tail_scenarios as scenarios
from sigforge.layer7_evolution.research.tail_risk import HOUR_MS as HOUR
from sigforge.layer7_evolution.research.tail_risk import TailStatus


@pytest.mark.parametrize("alpha,expected", [
    (.75, (1., 9.)), (.625, (1., (9 + .5) / 1.5)), (.5, (1., 5.)), (.99, (9., 9.)),
])
def test_fractional_tail_mass_and_ties(alpha, expected):
    assert scenarios.empirical_var_es([1., -8., 9., 1.], alpha) == pytest.approx(expected)
    assert scenarios.empirical_var_es(range(100), .99) == (98., 99.)


@pytest.mark.parametrize("values,alpha", [([], .99), ([np.nan], .99), ([0], 1), ([1], 0), ([True], .5)])
def test_invalid_empirical_input(values, alpha):
    with pytest.raises(ValueError):
        scenarios.empirical_var_es(values, alpha)


def _inputs(n=800, h=4):
    t = np.arange(1, n+1) * HOUR
    r = np.random.default_rng(941).standard_t(8, size=(2, n)) * .004
    return dict(returns={"A": r[0], "B": r[1]}, weights={"A": .4, "B": -.6},
                event_time_ms=t, available_at_ms=t.copy(), as_of_ms=int(t[-1]), step_ms=HOUR,
                horizon_ms=h * HOUR, alpha=.975, data_version="generated", cost_version="fee+funding",
                costs=np.linspace(-.0001, .0005, n))


@pytest.mark.parametrize("h", [4, 12, 24, 72, 168])
def test_compound_horizon_signed_joint_paths_and_costs(h):
    inputs = _inputs(h=h)
    actual = scenarios.historical_scenarios(**inputs)
    x, y = inputs["returns"].values()
    manual = [-.4 * (np.prod(1+x[i-h:i]) - 1) + .6 * (np.prod(1+y[i-h:i]) - 1) + inputs["costs"][i-1]
              for i in range(h, len(x)+1)]
    np.testing.assert_allclose(actual.losses, manual, atol=1e-10, rtol=0)
    assert actual.n_nonoverlap == len(manual[::h])
    assert (actual.var, actual.es) == pytest.approx(scenarios.empirical_var_es(manual, .975), abs=1e-10)
    assert actual.nonoverlap_es == pytest.approx(scenarios.empirical_var_es(manual[::h], .975)[1], abs=1e-10)
    inputs["returns"] = dict(reversed(inputs["returns"].items()))
    inputs["weights"] = dict(reversed(inputs["weights"].items()))
    assert actual == scenarios.historical_scenarios(**inputs)


def test_perfect_hedge_has_only_net_cost_in_every_scenario():
    data = _inputs()
    data["returns"]["B"] = data["returns"]["A"]
    data["weights"] = {"A": .5, "B": -.5}
    result = scenarios.historical_scenarios(**data)
    np.testing.assert_allclose(result.losses, data["costs"][3:], rtol=0, atol=1e-12)


def test_future_funding_and_other_assets_are_excluded_from_scenario_hash():
    data = _inputs()
    data["as_of_ms"] -= HOUR * 6
    expected = scenarios.historical_scenarios(**data)
    data["returns"]["B"][-6:] = np.nan
    data["costs"][-6:] = np.nan
    assert expected == scenarios.historical_scenarios(**data)
    data["costs"][-7] = np.nan
    with pytest.raises(ValueError):
        scenarios.historical_scenarios(**data)


@pytest.mark.parametrize("bad", ["timing", "misaligned", "unavailable", "missing", "horizon", "coverage", "cost"])
def test_scenario_contract_errors_block_instead_of_filling(bad):
    data = _inputs()
    if bad == "timing":
        data["event_time_ms"][3] += 1
    elif bad == "misaligned":
        data["returns"]["A"] = data["returns"]["A"][:-1]
    elif bad == "unavailable":
        data["available_at_ms"][1] = data["as_of_ms"] + 1
    elif bad == "missing":
        data["returns"].pop("A")
    elif bad == "horizon":
        data["horizon_ms"] = HOUR
    elif bad == "coverage":
        data["as_of_ms"] = HOUR
    elif bad == "cost":
        data["cost_version"] = ""
    with pytest.raises(ValueError):
        scenarios.historical_scenarios(**data)


def test_fallback_needs_explicit_independent_tail_coverage_and_stress_contract():
    run = scenarios.historical_scenarios(**_inputs())
    policy = scenarios.FallbackPolicy(contract_id="synthetic", horizon_ms=4 * HOUR, alpha=.975,
                                      min_nonoverlap_tail=5, min_coverage_ms=800 * HOUR,
                                      max_stress_loss=.2, budget_fraction=.4)
    shocks = dict.fromkeys(scenarios.STRESS_NAMES, .12)
    kwargs = dict(scenarios=run, policy=policy, stress_losses=shocks, stress_as_of_ms=run.as_of_ms)
    result = scenarios.empirical_fallback(**kwargs)
    assert result.status is TailStatus.FALLBACK_EMPIRICAL
    assert result.budget_fraction == .4 and result.conservative_loss == .12
    for patch in ({"policy": None}, {"policy": replace(policy, min_nonoverlap_tail=6)},
                  {"policy": replace(policy, min_coverage_ms=801 * HOUR)},
                  {"policy": replace(policy, horizon_ms=12 * HOUR)},
                  {"stress_losses": {}}, {"stress_as_of_ms": run.as_of_ms + 1},
                  {"stress_losses": shocks | {"gap": .21}}, {"stress_losses": shocks | {"gap": np.nan}}):
        rejected = scenarios.empirical_fallback(**(kwargs | patch))
        assert rejected.status not in (TailStatus.OK, TailStatus.FALLBACK_EMPIRICAL)
        assert rejected.conservative_loss is None and rejected.budget_fraction is None


def _observations(n=192):
    inputs = _inputs(800 + n)
    rows = []
    for i in range(n):
        at = (800 + i) * HOUR
        forecast = scenarios.historical_scenarios(**(inputs | {"as_of_ms": at}), retain_losses=False)
        # Designed hits every 20 decisions, independent of the estimated scale.
        loss = .12 if i % 20 == 0 else -.01
        rows.append(scenarios.TailObservation(
            forecast, "calm" if i % 5 else "shock", at, loss, at + 4 * HOUR, at + 4 * HOUR,
        ))
    return rows


def _report(rows, **kwargs):
    defaults = dict(as_of_ms=rows[-1].loss_end_ms, step_ms=HOUR, block_size=8, seed=7,
                    n_boot=40, min_nonoverlap_tail=1)
    return scenarios.calibrate_tail(rows, **(defaults | kwargs))


def test_fz0_upper_loss_sign_es_residual_and_settled_lag():
    rows = _observations()
    report = _report(rows)
    assert report.status == "DIAGNOSTICS_ONLY"
    assert report == _report(rows)
    assert report.subject == rows[0].forecast.weights and report.side is None
    assert report.horizon_ms == 4 * HOUR and report.alpha == .975
    assert report.model_version == scenarios.SCENARIO_VERSION and report.data_version == "generated"
    assert report.cost_version == "fee+funding" and report.min_nonoverlap_tail == 1
    assert report.as_of_ms == rows[-1].loss_end_ms
    assert report.fit_success_rate is None
    assert _report(rows, block_size=4).nonoverlap_block_size == 2
    for group, sample, lag in ((report.overlapping, rows, 4), (report.nonoverlap, rows[::4], 1)):
        assert group.n_decisions == group.exception_rate.n == len(sample)
        assert group.n_exceptions == 10
        assert not (group.n_fallback or group.n_rejected or group.n_ties)
        y = np.array([-r.loss for r in sample])
        v = np.array([-r.forecast.var for r in sample])
        e = np.array([-r.forecast.es for r in sample])
        hits = (y < v).astype(float)
        # Independent lower-return-tail convention in Patton et al. Eq. 6.
        scores = -(y <= v).astype(float) * (v - y) / (.025 * e) + v / e + np.log(-e) - 1
        assert group.fz0.mean == pytest.approx(scores.mean(), abs=1e-12)
        assert group.es_residual.mean == pytest.approx(np.mean(v - e - hits * (v-y) / .025), abs=1e-12)
        assert group.mean_loss_on_exception == pytest.approx(.12)
        assert group.exception_rate.mean == pytest.approx(hits.mean())
        assert group.lagged_hit_product.n == len(sample) - lag
        expected = np.mean((hits[:-lag] - .025) * (hits[lag:] - .025))
        assert group.lagged_hit_product.mean == pytest.approx(expected, abs=1e-12)
    rows[0] = replace(rows[0], loss_available_at_ms=rows[0].loss_end_ms + 1)
    delayed = _report(rows)
    assert delayed.overlapping.lagged_hit_product.n == len(rows) - 5
    assert delayed.nonoverlap.lagged_hit_product.n == len(rows[::4]) - 2


def test_state_has_common_calendar_block_draws_and_does_not_change_nonoverlap_origin():
    rows = _observations(160)
    report = _report(rows, state="shock")
    control = report.nonoverlap
    assert control.n_decisions == control.exception_rate.n == 8
    assert report.status == "INCONCLUSIVE" and report.reason == "SPARSE_NONOVERLAP_TAIL"
    hit = np.array([r.loss > r.forecast.var for r in rows], dtype=float)
    state = np.array([r.state == "shock" for r in rows])
    assert report.overlapping.exception_rate.n == state.sum() == 32
    mean = hit[state].mean()
    assert report.overlapping.exception_rate.mean == mean
    rng = np.random.default_rng(7)
    draws = []
    for _ in range(40):
        indices = np.concatenate([np.arange(s, s+8) % len(rows)
                                  for s in rng.integers(0, len(rows), size=20)])
        draws.append(mean + sum((hit[indices] - mean) * state[indices]) / state.sum())
    assert report.overlapping.exception_rate.ci95 == pytest.approx(np.quantile(draws, [.025, .975]))
    missing = _report(rows, state="not_observed")
    assert missing.status == "INCONCLUSIVE" and missing.overlapping.n_decisions == 0
    assert missing.overlapping.fz0 == scenarios.Moment(0, None, None)


@pytest.mark.parametrize("index,valid_pairs", [(0, 34), (4, 32)])
def test_fallback_is_reported_without_scoring_stress_as_calibrated_es(index, valid_pairs):
    rows = _observations(40)
    policy = scenarios.FallbackPolicy("synthetic", 4 * HOUR, .975, 5, 800 * HOUR, .2, .4)
    stress = dict.fromkeys(scenarios.STRESS_NAMES, .1)
    s = rows[index].forecast
    fallback = scenarios.empirical_fallback(scenarios=s, policy=policy, stress_losses=stress,
                                             stress_as_of_ms=s.as_of_ms)
    rows[index] = replace(rows[index], fallback=fallback)
    rows[index + 1] = replace(rows[index + 1], fallback=scenarios.empirical_fallback(
        scenarios=rows[index + 1].forecast, policy=None, stress_losses=stress, stress_as_of_ms=s.as_of_ms,
    ))
    r = _report(rows)
    assert r.overlapping.n_fallback == r.overlapping.n_rejected == 1
    assert r.overlapping.fz0.n == 38
    assert r.overlapping.forecast_rate == 38/40 and r.overlapping.fallback_rate == 1/40
    assert r.nonoverlap.n_fallback == 1 and r.nonoverlap.n_rejected == 0
    # The first four rows can only be lagged observations. Interior rows
    # excluded from scoring can invalidate both ends of different pairs.
    assert r.overlapping.lagged_hit_product.n == valid_pairs
    rows[index + 1] = replace(rows[index + 1], fallback=fallback)
    with pytest.raises(ValueError, match="UNBOUND_FALLBACK"):
        _report(rows)


def test_ties_and_absent_preregistration_do_not_promote():
    rows = _observations(160)
    assert _report(rows, min_nonoverlap_tail=None).reason == "TAIL_MINIMUM_UNSPECIFIED"
    rows[1] = replace(rows[1], loss=rows[1].forecast.var)
    tied = _report(rows)
    assert tied.status == "INCONCLUSIVE" and tied.reason == "ATOM_AT_VAR"
    assert tied.overlapping.n_ties == 1 and tied.overlapping.n_exceptions == 8


@pytest.mark.parametrize("bad", ["gap", "pending", "premature", "future_state", "wrong_end",
                                 "nan", "alpha", "cost_version", "exposure", "es"])
def test_mismatched_or_unsettled_labels_block_calibration(bad):
    rows = _observations(10)
    r = rows[1]
    if bad == "gap":
        del rows[1]
    elif bad == "pending":
        rows[1] = replace(r, loss_available_at_ms=rows[-1].loss_end_ms + 1)
    elif bad == "premature":
        rows[1] = replace(r, loss_available_at_ms=r.loss_end_ms - 1)
    elif bad == "future_state":
        rows[1] = replace(r, state_available_at_ms=r.forecast.as_of_ms + 1)
    elif bad == "wrong_end":
        rows[1] = replace(r, loss_end_ms=r.loss_end_ms - HOUR)
    elif bad == "nan":
        rows[1] = replace(r, loss=np.nan)
    else:
        patch = {"alpha": {"alpha": .99}, "cost_version": {"cost_version": "other"},
                 "exposure": {"weights": (("A", 1.),)}, "es": {"es": 0.}}
        rows[1] = replace(r, forecast=replace(r.forecast, **patch[bad]))
    with pytest.raises(ValueError):
        _report(rows)


@pytest.mark.parametrize("bad", [
    {"block_size": 3}, {"step_ms": 3 * HOUR}, {"min_nonoverlap_tail": 0},
    {"state": " "}, {"n_boot": 1}, {"seed": -1},
])
def test_invalid_dependence_contract(bad):
    with pytest.raises(ValueError):
        _report(_observations(10), **bad)


def test_hourly_direction_fit_reuse_counts_and_rejections():
    from sigforge.layer7_evolution.research.tail_risk import TailRiskEngine

    n = 3070
    x = np.random.default_rng(814).standard_t(6, n) * .005
    t = np.arange(1, n+1) * HOUR
    engine = TailRiskEngine()
    rows = []
    for i in range(3018, 3064):
        f = engine.estimate(x, event_time_ms=t, available_at_ms=t, as_of_ms=t[i],
                            side=1, symbol="SYNTH", data_version="fixture")
        rows.append(scenarios.TailObservation(f, "all", t[i], -x[i+1], t[i+1], t[i+1]))
    report = _report(rows)
    assert report.status == "INCONCLUSIVE" and report.reason == "SPARSE_NONOVERLAP_TAIL"
    assert report.overlapping == report.nonoverlap
    assert report.overlapping.n_rejected == 1
    assert report.subject == "SYNTH" and report.side == 1
    assert report.n_distinct_fits == report.n_successful_fits == 2
    assert report.fit_success_rate == 1 and report.cost_version is None
    assert report.xi_range == tuple(sorted({r.forecast.fit.xi for r in rows[1:]}))
    assert report.threshold_range == tuple(sorted({r.forecast.fit.threshold for r in rows[1:]}))
    original = rows[1]
    for patch in ({"side": -1}, {"model_version": "other"}, {"age_bars": 24},
                  {"fit_asof_ms": original.forecast.as_of_ms + 1}):
        rows[1] = replace(original, forecast=replace(original.forecast, **patch))
        with pytest.raises(ValueError):
            _report(rows)


def test_empirical_integral_matches_discrete_cvar_objective():
    values = np.random.default_rng(10).integers(-20, 30, 137) / 100
    for alpha in (.004, .01, .5, .75, .975, .99, .999):
        var, es = scenarios.empirical_var_es(values, alpha)
        objectives = [z + np.mean(np.maximum(values - z, 0)) / (1 - alpha) for z in values]
        assert var == np.quantile(values, alpha, method="inverted_cdf")
        assert es == pytest.approx(min(objectives), abs=1e-12)
    assert scenarios.empirical_var_es([1e308] * 20, .5) == (1e308, 1e308)
    with pytest.raises(ValueError, match="INVALID_LOSSES"):
        scenarios.empirical_var_es([.1, False], .975)


def test_invalid_stress_budgets_and_stale_scenarios_fail_closed():
    s = scenarios.historical_scenarios(**_inputs())
    p = scenarios.FallbackPolicy("synthetic", 4 * HOUR, .975, 5, 800 * HOUR, .2, .4)
    kwargs = dict(scenarios=s, policy=p, stress_losses=dict.fromkeys(scenarios.STRESS_NAMES, .1),
                  stress_as_of_ms=s.as_of_ms)
    for patch in ({"budget_fraction": 1}, {"budget_fraction": 0}, {"max_stress_loss": np.nan},
                  {"contract_id": ""}, {"min_nonoverlap_tail": 0}, {"min_coverage_ms": True}):
        result = scenarios.empirical_fallback(**(kwargs | {"policy": replace(p, **patch)}))
        assert result.status == TailStatus.HIGH_RISK_REJECT and result.budget_fraction is None
    for patch in ({"last_end_ms": s.as_of_ms - HOUR}, {"first_end_ms": s.first_end_ms - HOUR},
                  {"es": 0.}, {"nonoverlap_es": np.nan}, {"nonoverlap_var": -1.}):
        result = scenarios.empirical_fallback(**(kwargs | {"scenarios": replace(s, **patch)}))
        assert result.status == TailStatus.HIGH_RISK_REJECT and result.budget_fraction is None


def test_nonoverlap_anchor_and_visible_hash_on_every_prefix():
    inputs = _inputs(n=32)
    expected = scenarios.historical_scenarios(**inputs)
    for end in range(4, 33):
        prefix = inputs | {"as_of_ms": end * HOUR}
        visible = scenarios.historical_scenarios(**prefix)
        short = prefix | {key: inputs[key][:end] for key in ("event_time_ms", "available_at_ms", "costs")}
        short["returns"] = {symbol: values[:end] for symbol, values in inputs["returns"].items()}
        assert visible == scenarios.historical_scenarios(**short)
        assert visible.losses == pytest.approx(expected.losses[:end-3], abs=1e-12)
        assert visible.n_nonoverlap == end // 4
        assert visible.coverage_ms == end * HOUR
        compact = scenarios.historical_scenarios(**prefix, retain_losses=False)
        assert compact == replace(visible, losses=())
        assert compact.is_current() and compact.n_nonoverlap == visible.n_nonoverlap
        assert compact.n_paths == len(visible.losses)
