"""Independent counterexamples to risk and net-label contracts on constructed data."""
from dataclasses import replace

import pytest

from sigforge.layer7_evolution.research.net_expectancy import diagnose_forecasts, fit_forecaster, realize_label
from sigforge.layer7_evolution.research.paired_diagnostics import Arm, paired_expectancy
from sigforge.layer7_evolution.research.tail_risk import gpd_var_es
from tests.test_net_expectancy import D, H, KEY, WINDOW, features, fill, funding_row, label, receipts
from tests.test_paired_diagnostics import OPTIONS


@pytest.mark.parametrize("xi", [0., 1e-13, -1e-13, .4, -.4, .9])
@pytest.mark.parametrize("beta", [2e7, 1e18])
def test_narrow_truncation_preserves_the_conditional_tail_mean(xi, beta):
    # The excess is nearly uniform on [0, 1]. Integrate the density itself
    # (without a CDF inverse or subtraction of similar survival probabilities).
    import math
    from scipy.integrate import quad
    from scipy.optimize import brentq

    def density(x):
        return math.exp(-(1 + xi) * math.log1p(xi * x / beta) / xi if xi else -x / beta)

    total = quad(density, 0., 1.)[0]
    boundary = brentq(lambda x: quad(density, 0., x)[0] - .75 * total, 0., 1.)
    expected = 2 + quad(lambda x: x * density(x), boundary, 1.)[0] / (.25 * total)
    var, es = gpd_var_es(threshold=2., beta=beta, xi=xi, p_u=.04, alpha=.99, upper_bound=3.)
    assert var == pytest.approx(2 + boundary, abs=1e-11)
    assert es == pytest.approx(expected, abs=1e-11)


@pytest.mark.parametrize("xi,beta", [
    (.949, 5250.538793103453),  # Just outside the narrow-interval expansion.
    (.949, 7200.),
    (.999999999999, .7),  # Formula domain only. The fit gate still rejects xi >= .95.
])
def test_bounded_es_near_the_series_boundary_matches_density_integration(xi, beta):
    import math
    from scipy.integrate import quad

    def density(x):
        return math.exp(-(1 + xi) * math.log1p(xi * x / beta) / xi)

    var, es = gpd_var_es(threshold=2., beta=beta, xi=xi, p_u=.08, alpha=.975, upper_bound=3.)
    lower = var - 2.
    tail = quad(density, lower, 1.)[0]
    assert tail / quad(density, 0., 1.)[0] == pytest.approx(.025 / .08, abs=1e-12)
    expected = 2. + quad(lambda x: x * density(x), lower, 1.)[0] / tail
    assert es == pytest.approx(expected, abs=1e-10)


def _daily_arm(name, returns):
    labels = []
    for i, value in enumerate(returns):
        s = features(i)
        t = i * D + H
        px = 100 * (1 + value)
        fills = [
            dict(fill(t, 1, 100.), decision_ts_ms=s.decision_ms, reference_price=100.),
            dict(fill(t + 4*H, -1, px), reference_price=px),
        ]
        labels.append(realize_label(s, receipts(s, fills), [], expected_funding_ms=(), available_at_ms=t+4*H))
    return Arm(name, "a"*64, tuple(labels), (0.,)*len(labels), .02)


@pytest.mark.parametrize("increment", [True, False])
def test_crossing_zero_takes_precedence_over_a_nonpositive_mean(increment):
    neutral = .02 if increment else 0.
    returns = [neutral]*42
    returns[10] -= .01
    returns[30] += .009
    candidate = _daily_arm("candidate", returns)
    baseline = _daily_arm("baseline", [.02 if increment else -.02]*42)
    report = paired_expectancy(candidate, baseline, **OPTIONS)
    interval = report["increment_ci95" if increment else "ci95"]
    assert interval[0] < 0 < interval[1]
    assert report["status"] == "INCONCLUSIVE"
    assert not report["authorizes_orders"]


def _path(day=1, *, rule="RANK_BUFFER", delay=0, receipt_lag=0, **terms):
    model = "TSMOM" if rule in ("FIXED", "RANK_BUFFER") else "STRUCTURE"
    signal = features(day, key=replace(KEY, horizon_h=24, exit_rule=rule, source_model=model))
    start = signal.decision_ms + H
    due = start + D
    rows = [dict(fill(start, 2., 100., multiplier=5), decision_ts_ms=signal.decision_ms),
            fill(due + delay, -2., 80., multiplier=5)]
    return dict(signal=signal, fills=receipts(signal, rows, trigger=due, **terms),
                expected_funding_ms=(), funding_events=[], available_at_ms=due+delay+receipt_lag)


def test_delayed_exit_keeps_the_loss_and_purges_by_actual_availability():
    early = realize_label(**_path(delay=H, receipt_lag=1))
    assert early.net_return == pytest.approx(-.2)
    assert early.exit_ms - early.entry_ms == 25*H
    assert early.exit_trigger_ms == early.scheduled_exit_ms == early.entry_ms + D
    assert early.available_at_ms == early.exit_ms + 1
    # Nominal 24h ends before the cutoff. The delayed receipt is at the cutoff.
    late = realize_label(**_path(94, delay=H, receipt_lag=22*H))
    assert late.scheduled_exit_ms < late.available_at_ms == WINDOW.train_end_ms
    key = early.signal.key
    records = [early, *(label(features(i, key=key)) for i in (7, 12, 16, 20))]
    params = dict(key=key, window=WINDOW, model="empirical", condition="normal", n_boot=20)
    fit = fit_forecaster(records, **params)
    assert fit.status == "FITTED" and fit.block_ms == 26*H + 1
    assert fit_forecaster([*records, late], **params).fit_sha256 == fit.fit_sha256


@pytest.mark.parametrize("bad", ["absent", "late", "before_entry", "wrong_schedule", "not_triggered"])
def test_overdue_position_requires_evidence_of_an_exit_attempt(bad):
    path = _path(delay=H)
    first, last = path["fills"]
    if bad == "absent":
        del last["exit_trigger_ms"]
    elif bad == "late":
        last["exit_trigger_ms"] += 1
    elif bad == "before_entry":
        last["exit_trigger_ms"] = first["fill_ts_ms"] - 1
    elif bad == "wrong_schedule":
        last["scheduled_exit_ms"] += H
    else:
        last["reason"] = "REDUCE"
    with pytest.raises(ValueError, match="EXIT_TRIGGER|SCHEDULE|EXIT_REASON"):
        realize_label(**path)


@pytest.mark.parametrize("delay", [-H, H])
def test_fixed_horizon_deviations_are_identifiable_rejections(delay):
    path = _path(rule="FIXED", delay=delay)
    if delay < 0:
        last = path["fills"][-1]
        last.update(reason="RISK_EXIT", exit_trigger_ms=last["fill_ts_ms"])
    with pytest.raises(ValueError, match="FIXED_HORIZON_EXCEPTION"):
        realize_label(**path)


@pytest.mark.parametrize("field", [
    "signal_id", "available_at_ms", "book", "exit_rule", "horizon_hours", "effective_stop",
    "effective_target", "scheduled_exit_ms", "trail_multiple",
])
def test_partial_or_missing_execution_contract_is_never_accepted(field):
    path = _path()
    for row in path["fills"]:
        del row[field]
    with pytest.raises(ValueError):
        realize_label(**path)


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("part", [0, 1, 2, 3])
def test_signal_id_binds_model_symbol_clock_and_snapshot(index, part):
    path = _path()
    row = path["fills"][index]
    values = row["signal_id"].split(":")
    values[part] = ("CSMOM", "B", "0", "f"*64)[part]
    row["signal_id"] = ":".join(values)
    with pytest.raises(ValueError, match="SIGNAL"):
        realize_label(**path)


@pytest.mark.parametrize("rule,terms", [
    ("FIXED", dict(stop=99)), ("RANK_BUFFER", dict(target=102)),
    ("FIXED_2R", dict(stop=99, target=101)), ("FIXED_2R", dict(target=102)),
    ("STRUCTURE", dict(stop=99, target=90)), ("ATR_TRAIL", dict(stop=99)),
    ("ATR_TRAIL", dict(stop=99, trail=-1)),
])
def test_rule_name_cannot_substitute_for_valid_effective_protection(rule, terms):
    with pytest.raises(ValueError, match="PROTECTION"):
        realize_label(**_path(rule=rule, **terms))


def _settled_partial_path():
    path = _path()
    first, last = path["fills"]
    at = first["fill_ts_ms"] + H + 11
    # Settlement at the partial reduction uses the pre-fill quantity. A second
    # settlement one ms later and the boundary exit use the remaining position.
    partial = dict(last, fill_ts_ms=at, available_at_ms=at, exit_trigger_ms=at, reason="REDUCE",
                   filled_qty=-.5, fill_price=100.)
    path["fills"].insert(1, partial)
    last["filled_qty"] = -1.5
    path["expected_funding_ms"] = at, at+1, last["fill_ts_ms"]
    path["funding_events"] = [funding_row(at, 2., .002, multiplier=5, mark=110.),
                              funding_row(at+1, 1.5, -.001, multiplier=5),
                              funding_row(last["fill_ts_ms"], 1.5, 0., multiplier=5)]
    return path


def test_partial_fill_uses_pre_settlement_quantity_and_signed_cash_once():
    row = realize_label(**_settled_partial_path())
    assert row.funding_cashflow == pytest.approx(-2.2 + .75)
    assert row.net_return == pytest.approx((-150 - 2.2 + .75) / 1000)


@pytest.mark.parametrize("changes", [
    {"cashflow_usdt": 2.2}, {"signed_qty": 1.5, "cashflow_usdt": -1.65},
    {"signed_qty": -2., "cashflow_usdt": 2.2}, {"point_value": 1., "cashflow_usdt": -.44},
    {"funding_rate": -.002}, {"mark": 0., "cashflow_usdt": 0.}, {"mark": 111.},
    {"cashflow_usdt": float("nan")}, {"funding_rate": None},
])
def test_funding_receipt_cannot_fabricate_credits_or_change_inventory(changes):
    path = _settled_partial_path()
    path["funding_events"][0].update(changes)
    with pytest.raises(ValueError, match="FUNDING"):
        realize_label(**path)


@pytest.mark.parametrize("field", ["available_at_ms", "mark", "funding_rate", "point_value", "signed_qty"])
def test_incomplete_funding_receipts_fail_closed(field):
    path = _settled_partial_path()
    del path["funding_events"][0][field]
    with pytest.raises(ValueError):
        realize_label(**path)


def test_event_ledger_to_label_preserves_halt_partial_exit_and_funding_after_due():
    from tests.test_shared_events import A, T, add, run, sample

    data = sample(n=36, book="INTRA", slots=(5, 6, 10, 18, 24, 30, 31))
    t = T + 4*H
    key = replace(KEY, horizon_h=24, exit_rule="RANK_BUFFER")
    signal = replace(features(key=key, symbol=A), decision_ms=t, available_at_ms=t)
    add(data, 3, .02, book="INTRA", horizon_hours=24, exit_rule="RANK_BUFFER",
        signal_id=f"TSMOM:{A}:{t}:{'d'*64}")
    data["execution"].status[A][29] = "HALTED"
    data["panels"][A].volume[28] = 40.
    ledger = run(data)
    assert [r["fill_bar"] for r in ledger["fills"]] == [5, 30, 31]
    path = dict(signal=signal, fills=ledger["fills"], funding_events=ledger["funding_events"],
                expected_funding_ms=tuple(T + i*H for i in (6, 10, 18, 24, 30, 31)),
                available_at_ms=T + 31*H)
    row = realize_label(**path)
    assert row.exit_trigger_ms == row.scheduled_exit_ms == T + 29*H
    assert row.exit_ms == row.available_at_ms == T + 31*H
    assert row.funding_cashflow == pytest.approx(-2.2*5 - 1.76)
    assert row.entry_notional * row.net_return == pytest.approx(ledger["summary"]["ending_equity"] - 100000)
    with pytest.raises(ValueError, match="FUNDING"):
        realize_label(**(path | {"expected_funding_ms": path["expected_funding_ms"][:-2]}))


def test_only_reconciled_labels_reach_training():
    rows = [label(features(day)) for day in range(10)]
    opts = dict(key=KEY, window=WINDOW, model="empirical", condition="normal", n_boot=10)
    with pytest.raises(ValueError, match="LABEL_RECEIPT"):
        fit_forecaster([*rows[:-1], replace(rows[-1], funding_cashflow=100.)], **opts)
    s = features(100)
    # Unseen outcomes are filtered before verification and never affect training.
    fit = fit_forecaster(rows, **opts)
    assert fit.fit_sha256 == fit_forecaster([*rows, replace(label(s), gross_pnl=99.)], **opts).fit_sha256


def test_forecast_scoring_rejects_modified_realized_pnl():
    rows = [label(features(day)) for day in range(10)]
    fit = fit_forecaster(rows, key=KEY, window=WINDOW, model="empirical", condition="normal", n_boot=10)
    s = features(100)
    with pytest.raises(ValueError, match="LABEL_RECEIPT"):
        diagnose_forecasts([(fit.predict(s), replace(label(s), gross_pnl=99.))], evaluated_at_ms=110*D)


def test_paired_comparison_rejects_relabelled_signal_snapshot():
    a = _daily_arm("candidate", [.02]*42)
    b = _daily_arm("baseline", [.01]*42)
    other = replace(a.labels[0].signal, snapshot_sha256="f"*64)
    stale = replace(a.labels[0], signal=other)
    with pytest.raises(ValueError, match="LABEL_RECEIPT"):
        paired_expectancy(replace(a, labels=(stale, *a.labels[1:])), b, **OPTIONS)


def test_paired_arm_must_not_switch_feature_vintage_inside_the_clock():
    a = _daily_arm("candidate", [.02]*42)
    b = _daily_arm("baseline", [.01]*42)
    s = features(0, key=replace(KEY, feature_version="different"))
    fills = [dict(fill(H, 1, 100.), decision_ts_ms=0, reference_price=100.),
             dict(fill(5*H, -1, 102.), reference_price=102.)]
    other = realize_label(s, receipts(s, fills), [], expected_funding_ms=(), available_at_ms=5*H)
    with pytest.raises(ValueError, match="MIXED_ARM"):
        paired_expectancy(replace(a, labels=(other, *a.labels[1:])), b, **OPTIONS)


def test_common_fold_receipt_records_mature_training_only_and_never_promotes_scores():
    rows = [label(features(day)) for day in range(10)]
    late = label(features(95), delay=D)
    opts = dict(key=KEY, window=WINDOW, model="empirical", condition="normal", n_boot=10)
    fit = fit_forecaster([*rows, late], **opts)
    query = features(100)
    forecast = fit.predict(query)
    pair = (forecast, label(query))
    report = diagnose_forecasts([pair], evaluated_at_ms=110*D, n_boot=10)
    assert report["formal_gate"] == "NOT_RUN" and not report["probability_gate"]
    receipt, = report["training_receipts"]
    assert receipt["model_version"] == forecast.model_version
    assert receipt["source_model"] == "TSMOM"
    assert receipt["fit_sha256"] == fit_forecaster(rows, **opts).fit_sha256
    assert receipt["n_mature"] == receipt["n_condition"] == receipt["n_blocks"] == 10
    assert receipt["latest_available_ms"] == 9*D + 5*H
    assert receipt["window"] == dict(train_start_ms=0, train_end_ms=96*D,
                                     evaluation_start_ms=97*D, evaluation_end_ms=111*D)
    assert receipt["embargo_ms"] == receipt["block_ms"] == D
    assert receipt["n_boot"] == 10 and receipt["seed"] == 20261218
    assert report["unverified_predictions"] == 0
    for hand_scored in (replace(forecast, p_profit=.3), replace(forecast, training_receipt=None)):
        descriptive = diagnose_forecasts([(hand_scored, pair[1])], evaluated_at_ms=110*D, n_boot=10)
        assert descriptive["formal_gate"] == "NOT_RUN"
        assert descriptive["training_receipts"] == [] and descriptive["unverified_predictions"] == 1
        assert descriptive["status"] == "DIAGNOSTIC_ONLY" and not descriptive["probability_gate"]


def test_hand_supplied_training_expectancy_has_no_formal_gate_or_fold_attestation():
    a = _daily_arm("candidate", [.02]*42)
    b = _daily_arm("baseline", [.01]*42)
    report = paired_expectancy(a, b, **OPTIONS)
    assert report["status"] == "DIAGNOSTICS_ONLY"
    assert report["formal_gate"] == "NOT_RUN"
    assert report["training_provenance"] == "EXTERNAL_UNVERIFIED"
    assert report["diagnostic_only"] and not report["authorizes_orders"]


@pytest.mark.parametrize("increase", [True, False])
def test_pending_exit_cannot_precede_a_subsequent_rebalance(increase):
    sig = features(key=replace(KEY, book="CS", source_model="A02", horizon_h=168, exit_rule="RANK_BUFFER"))
    t = sig.decision_ms
    delta = 1 if increase else -1
    rows = [dict(fill(t+H, 3, 100.), decision_ts_ms=t),
            dict(fill(t+D+H, delta, 100.), decision_ts_ms=t+D),
            fill(t+2*D+H, -1, 100.), fill(t+3*D+H, -2-delta, 100.)]
    records = receipts(sig, rows, trigger=t+2*H)
    if increase:
        records[1]["instruction_signal_id"] = f"A02:A:{t+D}:" + "a"*64
    else:
        records[1].update(reason="REDUCE", exit_trigger_ms=t+D+H)
    params = dict(expected_funding_ms=(), available_at_ms=t+3*D+H)
    with pytest.raises(ValueError, match="INVALID_EXIT_TRIGGER"):
        realize_label(sig, records, [], **params)
    # Two fills of one pending exit retain the same, now valid, first trigger.
    for row in records[2:]:
        row["exit_trigger_ms"] = t+D+2*H
    assert realize_label(sig, records, [], **params).exit_trigger_ms == t+D+2*H
