"""Deterministic, invented fills and features. No data files or experiment runner."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from sigforge.layer7_evolution.research.net_expectancy import (
    ForecastKey, SignalFeatures, TrainingWindow, binary_expectancy,
    diagnose_forecasts, fit_forecaster, realize_label,
)

H = 3_600_000
D = 24 * H
KEY = ForecastKey("INTRA", 1, 4, "FIXED", "taker-v1", "features-v1", source_model="TSMOM")
WINDOW = TrainingWindow(0, 96 * D, 97 * D, 111 * D)


def features(day=3, x=1.0, symbol="A", key=KEY, condition="normal"):
    return SignalFeatures(
        key, symbol, day * D, day * D, ("trend",), (x,), condition, "d" * 64,
    )


def fill(ms, qty, price, fee=0.0, multiplier=1.0, symbol="A"):
    return dict(
        symbol=symbol, fill_ts_ms=ms, filled_qty=qty, fill_price=price,
        fee_usdt=fee, point_value=multiplier,
    )


def receipts(signal, fills, *, stop=None, target=None, trail=None, trigger=None):
    """Invent a complete, internally consistent ledger before applying test mutations."""
    key = signal.key
    model = "A02" if key.book == "CS" else "TSMOM" if key.exit_rule in ("FIXED", "RANK_BUFFER") else "STRUCTURE"
    identity = f"{model}:{signal.symbol}:{signal.decision_ms}:{signal.snapshot_sha256}"
    due = fills[0]["fill_ts_ms"] + key.horizon_h * H
    result = []
    for row in fills:
        ts = row["fill_ts_ms"]
        opening = row["filled_qty"] * key.side > 0
        close_reason = "TIME_EXIT" if ts >= due else "TARGET_EXIT"
        result.append(dict(
            row, book=key.book, horizon_hours=key.horizon_h, exit_rule=key.exit_rule,
            signal_id=identity, instruction_signal_id=identity if opening else "",
            scheduled_exit_ms=due, exit_trigger_ms=None if opening else (trigger or ts),
            effective_stop=stop, effective_target=target, trail_multiple=trail, available_at_ms=ts,
            reason="OPEN_OR_INCREASE" if opening else close_reason,
        ))
    return result


def funding_row(ms, qty, rate, *, multiplier=1., mark=100., symbol="A"):
    return dict(symbol=symbol, settlement_ts_ms=ms, available_at_ms=ms,
                signed_qty=qty, point_value=multiplier, funding_rate=rate, mark=mark,
                cashflow_usdt=-qty*multiplier*mark*rate)


def label(signal, net=0.01, delay=0):
    entry = signal.decision_ms + H
    exit_at = entry + signal.key.horizon_h * H
    side = signal.key.side
    fills = [
        dict(fill(entry, side, 100, symbol=signal.symbol), decision_ts_ms=signal.decision_ms),
        fill(exit_at, -side, 100 * (1 + side * net), symbol=signal.symbol),
    ]
    return realize_label(signal, receipts(signal, fills), [], expected_funding_ms=(), available_at_ms=exit_at + delay)


def observations():
    return [
        # The two extreme feature values determine sign, the middle is noisy.
        label(features(i, x), 0.05 * x + (0.03 if i % 3 == 0 else -0.03))
        for i in range(96)
        for x in ((i % 5 - 2) / 2,)
    ]


def fitted(rows, model="empirical", window=WINDOW, **kwargs):
    return fit_forecaster(rows, key=KEY, window=window, model=model, condition="normal",
                          n_boot=24, **kwargs)


def test_linear_perpetual_event_uses_entry_notional_and_signed_cashflows_once():
    signal = features(key=replace(KEY, side=-1, exit_rule="STRUCTURE", source_model="STRUCTURE"))
    t = signal.decision_ms
    fills = [
        dict(fill(t + 1, -2, 100, 0.50, 5), decision_ts_ms=t),
        fill(t + H, 0.5, 80, 0.20, 5),
        fill(t + 2 * H, 1.5, 110, 0.30, 5),
    ]
    fills = receipts(signal, fills, stop=120., target=75.)
    fills[1]["reason"] = "REDUCE"  # separate partial reduction before the eventual full exit
    events = [funding_row(t + H, -2, .002, multiplier=5)]
    params = dict(expected_funding_ms=(t + H,), available_at_ms=t + 3 * H)
    outcome = realize_label(signal, fills, events, **params)
    assert outcome.entry_notional == 1000
    assert outcome.gross_return == pytest.approx(-25 / 1000)
    assert outcome.net_return == pytest.approx((-25 - 1 + 2) / 1000)
    assert outcome.exit_ms == t + 2 * H and outcome.available_at_ms == t + 3 * H
    with pytest.raises(TypeError):
        realize_label(signal, fills, events, slippage_usdt=2, **params)
    with pytest.raises(ValueError, match="FUNDING"):
        realize_label(signal, fills, [], **params)
    assert label(features(key=replace(KEY, side=-1))).net_return == pytest.approx(0.01)


@pytest.mark.parametrize("fault", [
    "backdate", "late_exit", "label_leak", "feature_leak", "incomplete", "multiplier",
    "symbol", "fee", "future_report", "reopen", "flat_entry", "bad_price", "bad_qty",
    "missing_funding", "duplicate_funding", "funding_at_open",
])
def test_bad_paths_and_times_rejected(fault):
    signal = features()
    t = signal.decision_ms
    fills = [fill(t + 1, 2, 100), fill(t + 4 * H + 1, -2, 100)]
    fills[0]["decision_ts_ms"] = t
    fills = receipts(signal, fills)
    available = t + 5 * H
    funding = [funding_row(t + H, 2, .005)]
    expected = (t + H,)
    if fault == "backdate":
        fills[0]["fill_ts_ms"] = t
    elif fault == "late_exit":
        fills[1]["fill_ts_ms"] += 1
    elif fault == "label_leak":
        available = t + 2 * H
    elif fault == "feature_leak":
        with pytest.raises(ValueError):
            replace(signal, available_at_ms=t + 1)
        return
    elif fault == "incomplete":
        fills[1]["filled_qty"] = -1
    elif fault == "multiplier":
        fills[1]["point_value"] = 0.5
    elif fault == "symbol":
        fills[0]["symbol"] = "Z"
    elif fault == "fee":
        fills[0]["fee_usdt"] = -1
    elif fault == "future_report":
        funding[0]["available_at_ms"] = available + 1
    elif fault == "reopen":
        signal = replace(signal, key=replace(KEY, exit_rule="FIXED_2R", source_model="STRUCTURE"))
        fills[1]["fill_ts_ms"] = t + H
        fills.extend([fill(t + 2 * H, 1, 1), fill(t + 3 * H, -1, 1)])
        fills = receipts(signal, fills, stop=99, target=102)
    elif fault == "flat_entry":
        fills[0]["filled_qty"] = 0
    elif fault == "bad_price":
        fills[1]["fill_price"] = float("nan")
    elif fault == "bad_qty":
        fills[0]["filled_qty"] = float("inf")
    elif fault == "missing_funding":
        funding = []
    elif fault == "duplicate_funding":
        funding += funding
        expected += expected
    elif fault == "funding_at_open":
        expected = (t + 1,)
        funding[0]["settlement_ts_ms"] = t + 1
    with pytest.raises(ValueError):
        realize_label(signal, fills, funding, expected_funding_ms=expected, available_at_ms=available)


@pytest.mark.parametrize("model", ["empirical", "ridge", "logistic"])
def test_unseen_assets_late_labels_and_order_cannot_change_model(model):
    history = observations()
    query = features(100)
    forecast = fitted(history, model).predict(query)
    delayed = label(features(94, 9999, "B"), -0.99, 4 * D)
    future_asset = label(features(100, -10000, "B"), 1e6)
    shuffled = [future_asset, *reversed(history), delayed]
    assert forecast == fitted(shuffled, model).predict(query)
    assert forecast.status == "UNCALIBRATED"
    assert forecast.training_end == WINDOW.train_end_ms
    assert forecast.horizon == 4 and 0 < forecast.p_profit < 1
    assert forecast.uncertainty > 0
    assert forecast.robust_return() == pytest.approx(forecast.expected_net_return - forecast.uncertainty)
    assert not forecast.authorizes_orders and not forecast.probability_gate
    assert forecast.fit_sha256 != fitted(history[:-1], model).predict(query).fit_sha256


def test_empirical_smoothing_conditional_mean_and_unconditional_baseline():
    rows = [
        label(features(day, condition="normal" if day < 10 else "other"),
              0.02 if day < 3 else -0.01) for day in range(20)
    ]
    result = fitted(rows).predict(features(97))
    assert result.p_profit == pytest.approx(4 / 12)
    assert result.baseline_p_profit == pytest.approx(3 / 20)
    assert result.expected_net_return == pytest.approx(-0.001)
    assert result.quantiles == pytest.approx((-0.01, -0.01, 0.02))
    assert result.uncertainty < 0.01
    assert binary_expectancy(0.4, 0.02, 0.01, 0.001) == pytest.approx(0.001)


def test_ridge_train_only_scaling_intercept_contributions_and_ordinary_solution():
    rows = observations()
    x = np.array([r.signal.values[0] for r in rows])
    z = (x - x.mean()) / x.std()
    y = np.array([r.net_return for r in rows])
    forecast = fitted(rows, "ridge").predict(features(100, 0.75))
    slope = (z @ (y - y.mean())) / (z @ z + 1)
    expected = y.mean() + slope * ((0.75 - x.mean()) / x.std())
    assert forecast.expected_net_return == pytest.approx(expected, abs=1e-13)
    assert forecast.intercept == pytest.approx(y.mean())
    assert dict(forecast.contributions)["trend"] == pytest.approx(expected - y.mean())


def test_logistic_estimates_profit_and_expectation_from_actual_net_outcomes():
    rows = observations()
    fit = fitted(rows, "logistic")
    lo, hi = fit.predict(features(100, -1)), fit.predict(features(100, 1))
    assert hi.p_profit > lo.p_profit
    p = hi.p_profit
    y = np.array([r.net_return for r in rows])
    assert hi.expected_net_return == pytest.approx(p * y[y > 0].mean() + (1 - p) * y[y <= 0].mean())
    assert math.log(p / (1 - p)) == pytest.approx(hi.intercept + dict(hi.contributions)["trend"])


@pytest.mark.parametrize("days", [0, 1, 2])
def test_missing_independent_time_blocks_does_not_imply_zero_uncertainty(days):
    forecast = fitted(observations()[:days]).predict(features(100))
    assert forecast.status == "INSUFFICIENT"
    assert forecast.uncertainty is None and forecast.p_profit is None
    assert forecast.robust_return() is None


def test_missing_outcome_class_and_invalid_extrapolation_fail_closed():
    fit = fitted([label(features(i)) for i in range(50)], "logistic")
    assert fit.predict(features(101)).status == "INSUFFICIENT"
    fit = fitted(observations(), "ridge")
    for query in (
        features(96), features(111), features(102, condition="unseen"),
        features(102, key=replace(KEY, cost_version="new")),
        replace(features(102), feature_names=("new",)),
    ):
        with pytest.raises(ValueError):
            fit.predict(query)


def test_common_windows_and_training_contract():
    with pytest.raises(ValueError, match="EMBARGO"):
        fitted(observations(), window=replace(WINDOW, evaluation_start_ms=96 * D))
    with pytest.raises(ValueError, match="EMBARGO"):
        fit_forecaster([], key=replace(KEY, book="CS", horizon_h=24, source_model="A02"),
                       window=WINDOW, model="empirical", condition="normal")
    with pytest.raises(ValueError, match="DUPLICATE"):
        fitted([*observations(), observations()[0]])
    with pytest.raises(ValueError):
        fitted([*observations(), label(features(25, symbol="B", key=replace(KEY, horizon_h=12)))])
    with pytest.raises(ValueError):
        replace(KEY, side=True)
    with pytest.raises(ValueError):
        replace(KEY, horizon_h=168)


def test_same_clock_cross_section_moves_together_in_bootstrap():
    rows = observations()
    duplicated = rows + [label(replace(r.signal, symbol="B"), r.net_return) for r in rows]
    single = fitted(rows).predict(features(97))
    paired = fitted(duplicated).predict(features(97))
    assert paired.uncertainty == pytest.approx(single.uncertainty, abs=1e-14)


def test_diagnostics_shared_labels_proper_scores_and_no_test_calibration():
    fit = fitted(observations(), "logistic")
    signals = [features(i + 97, x, symbol) for i in range(12) for symbol, x in (("A", -1), ("B", 1))]
    pairs = [(fit.predict(s), label(s, 0.02 if i % 6 in (0, 1, 3) else -0.01))
             for i, s in enumerate(signals)]
    report = diagnose_forecasts(pairs, evaluated_at_ms=111 * D)
    y = np.asarray([r.net_return > 0 for _, r in pairs], dtype=float)
    p = np.asarray([f.p_profit for f, _ in pairs])
    assert report["model"]["brier_score"] == pytest.approx(np.mean((p - y) ** 2))
    assert report["model"]["log_loss"] == pytest.approx(-np.mean(y * np.log(p) + (1-y) * np.log(1-p)))
    assert len(report["model"]["reliability_bins"]) >= 1
    assert report["model"]["calibration_slope"] is not None
    assert report["model"]["calibration_intercept"] is not None
    assert report["baseline"]["calibration_status"] == "UNIDENTIFIABLE"
    assert report["model"]["crossings"] == 0 and report["model"]["interval_width"] > 0
    assert len(report["model"]["pinball_loss"]) == 3
    assert not report["probability_gate"]
    with pytest.raises(ValueError):
        diagnose_forecasts(pairs, evaluated_at_ms=108 * D)
    with pytest.raises(ValueError):
        diagnose_forecasts(pairs + [pairs[0]], evaluated_at_ms=111 * D)
    with pytest.raises(ValueError):
        diagnose_forecasts([(pairs[0][0], pairs[1][1])], evaluated_at_ms=111 * D)


def test_edge_is_diagnostic_and_only_for_current_matching_directional_risk():
    forecast = fitted(observations()).predict(features(100))
    inp = dict(symbol="A", side=1, horizon_h=4, as_of_ms=100 * D, directional_es=0.1, risk_status="OK")
    assert forecast.research_edge(**inp) == pytest.approx(forecast.robust_return() / (0.1 + 1e-12))
    for invalid in [
        dict(horizon_h=24), dict(side=-1), dict(as_of_ms=100 * D - 1), dict(symbol="B"),
        dict(directional_es=math.nan), dict(directional_es=0), dict(risk_status="STALE"),
    ]:
        assert forecast.research_edge(**{**inp, **invalid}) is None
    with pytest.raises(ValueError):
        forecast.robust_return(kappa=-1)



def test_calendar_at_exit_is_charged_and_fill_prices_already_contain_slippage():
    s = features(1)
    start = s.decision_ms + 1
    end = start + 4 * H
    entry = dict(fill(start, 1.5, 100, 0.15), side="buy", slippage_usdt=1.50, decision_ts_ms=s.decision_ms)
    exit_fill = dict(fill(end, -1.5, 110, 0.165), side="sell", slippage_usdt=0.50)
    entry, exit_fill = receipts(s, [entry, exit_fill])
    events = [funding_row(end, 1.5, .0002)]
    params = dict(expected_funding_ms=(end,), available_at_ms=end)
    outcome = realize_label(s, [entry, exit_fill], events, **params)
    assert outcome.net_return == pytest.approx((15 - 0.315 - 0.03) / 150)
    assert outcome.variable_cost is None  # no reference prices to verify the 2x debit
    for bad_entry in (
        {k: v for k, v in entry.items() if k != "decision_ts_ms"},
        dict(entry, side="sell"),
        dict(entry, decision_ts_ms=s.decision_ms - 1),
        dict(entry, available_at_ms=end + 1),
        dict(entry, point_value=0),
        dict(entry, post_position_qty=1),
    ):
        with pytest.raises(ValueError):
            realize_label(s, [bad_entry, exit_fill], events, **params)


def test_bootstrap_independent_replay_and_no_single_class_draw_discarded():
    rows = [
        label(features(i, symbol=symbol), (j + 1) * (i - 3) / 100)
        for i in range(8) for j, symbol in enumerate(("A", "B", "C")[:1 + i % 3])
    ]
    n_boot = 2000
    fit = fit_forecaster(rows, key=KEY, window=WINDOW, model="empirical", condition="normal")
    result = fit.predict(features(97))
    rng = np.random.default_rng(20261218)
    draws = rng.choice(np.arange(8), size=(n_boot, 8), replace=True)
    grouped = [[r.net_return for r in rows if r.signal.decision_ms == i * D] for i in range(8)]
    means = np.array([np.mean([x for i in group for x in grouped[i]]) for group in draws])
    assert result.uncertainty == pytest.approx(means.std(ddof=1), abs=1e-14)
    assert result.robust_return(0) == pytest.approx(result.expected_net_return)
    assert result.robust_return(2) == pytest.approx(result.expected_net_return - 2 * result.uncertainty)
    rare = [label(features(i, x=i), 0.05 if i == 0 else -0.01) for i in range(12)]
    rejected = fitted(rare, model="logistic")
    assert rejected.status == "INSUFFICIENT"
    assert "ONE_CLASS_RESAMPLE" in rejected.reason


def test_shared_cs_cutoff_uses_delayed_labels_and_longer_block_for_latency():
    cs = replace(KEY, book="CS", horizon_h=168, source_model="A02")
    window = TrainingWindow(0, 200 * D, 207 * D, 237 * D)
    rows = [label(features(i, key=cs), (i - 90) / 10000) for i in range(200)]
    fit = fit_forecaster(rows, key=cs, window=window, model="empirical", condition="normal", n_boot=10)
    assert fit.n_train == 193  # last 7 entries have not closed at train_end
    assert fit.block_ms == 7 * D + H
    assert fit.predict(features(207, key=cs)).horizon == 168


def test_calibration_line_independent_closed_form_and_reliability():
    fit = fitted(observations())
    pairs = []
    for i in range(12):
        for symbol, p, wins in (("A", 0.2, 3), ("B", 0.8, 9)):
            s = features(97 + i, symbol=symbol)
            f = replace(fit.predict(s), p_profit=p)
            pairs.append((f, label(s, 0.02 if i < wins else -0.01)))
    report = diagnose_forecasts(pairs, evaluated_at_ms=110 * D, n_boot=12)
    model = report["model"]
    assert model["calibration_status"] == "DIAGNOSTIC_ONLY"
    assert model["calibration_intercept"] == pytest.approx(0.0, abs=1e-7)
    assert model["calibration_slope"] == pytest.approx(math.log(3) / math.log(4), abs=1e-7)
    assert model["brier_score"] == pytest.approx(0.19)
    assert model["ece"] == pytest.approx(0.05)
    assert model["interval_coverage"] == pytest.approx(1.0)
    assert model["mean_squared_error"] == pytest.approx(
        np.mean([(f.expected_net_return - r.net_return)**2 for f, r in pairs])
    )
    assert report["paired_loss_reduction"]["brier"]["mean"] == pytest.approx(
        report["baseline"]["brier_score"] - model["brier_score"], abs=1e-8,
    )
    assert report["n_blocks"] == 12 and report["net_decision_validation"] == "NOT_RUN"


@pytest.mark.parametrize("fault", ["version", "cross", "invalid", "gated", "late", "uncertainty"])
def test_diagnostics_blocks_incompatible_or_unusable_outputs(fault):
    fit = fitted(observations())
    a, b = features(98), features(99)
    f, g = fit.predict(a), fit.predict(b)
    problems = {
        "version": dict(model_version="new"),
        "cross": dict(quantiles=(1.0, 0.0, 2.0)),
        "invalid": dict(p_profit=math.nan),
        "gated": dict(status="BLOCKED"),
        "late": dict(training_end=99 * D),
        "uncertainty": dict(uncertainty=-1.0),
    }
    with pytest.raises(ValueError):
        diagnose_forecasts([(f, label(a)), (replace(g, **problems[fault]), label(b))],
                           evaluated_at_ms=110 * D, n_boot=4)


def test_one_time_block_cannot_supply_reliable_score_intervals():
    fit = fitted(observations())
    pairs = []
    for symbol in ("A", "B"):
        s = features(97, symbol=symbol)
        pairs.append((fit.predict(s), label(s)))
    report = diagnose_forecasts(pairs, evaluated_at_ms=110 * D)
    assert report["model"]["calibration_status"] == "UNIDENTIFIABLE"
    assert report["paired_loss_reduction"]["brier"]["ci_low"] is None
    assert report["paired_loss_reduction"]["brier"]["status"] == "INSUFFICIENT_SAMPLES"
