"""No real returns. Control and relative arms differ by sign mix, never by the market clock."""
from dataclasses import replace

import pytest

from sigforge.layer7_evolution.research.net_expectancy import ForecastKey, realize_label
from sigforge.layer7_evolution.research.paired_diagnostics import Arm, paired_book_intervals
from tests.test_net_expectancy import D, features, fill, receipts

START = 400*D
END = START+90*D
MINUTE = 60000


def synthetic(model, i, side, delta, *, delay=1, receipt_offset=5*MINUTE):
    key = ForecastKey("CS", side, 168, "RANK_BUFFER", "fee-v1", "v3", model)
    signal = replace(features(400+i, key=key, symbol="A" if side > 0 else "B"),
                     decision_ms=START+i*D+MINUTE)
    q = 1 if side == 1 else 2
    t = signal.decision_ms
    rows = [dict(fill(t+delay*MINUTE, side*q, 100., symbol=signal.symbol), decision_ts_ms=t, reference_price=100.),
            dict(fill(t+4*MINUTE, -side*q, 100.+side*delta, fee=0.25*q, symbol=signal.symbol),
                 reference_price=100.+side*delta)]
    path = receipts(signal, rows)
    for r in path:
        r["signal_id"] = signal.signal_id
        r["instruction_signal_id"] = signal.signal_id if r["instruction_signal_id"] else ""
    return realize_label(signal, path, [], expected_funding_ms=(), available_at_ms=t+receipt_offset)


def arm(model, shift, *, delay=1):
    signs = (1, -1) if model == "A02" else (1,)
    labels, curve = [], [(START, 100_000.)]
    for i in range(90):
        rows = [synthetic(model, i, s, shift+(1-s)/2, delay=delay) for s in signs] if i % 2 == 0 else []
        labels.extend(rows)
        curve.append((START+(i+1)*D, curve[-1][1] + sum(x.gross_pnl-x.fees for x in rows)))
    return Arm(model, "d"*64, tuple(labels), tuple(x.variable_cost for x in labels), 0.0), curve


def evaluate(left, right, **kw):
    a, x = left
    b, y = right
    options = dict(start_ms=START, as_of_ms=END, block_days=8,
                   candidate_days=days(a), control_days=days(b))
    return paired_book_intervals(a, b, x, y, **{**options, **kw})


def days(arm):
    from sigforge.layer7_evolution.research.paired_diagnostics import DecisionDay

    return tuple(DecisionDay(START+i*D+MINUTE, "d"*64, tuple(sorted(
        (v.signal.signal_id, v.path_sha256) for v in arm.labels if v.signal.decision_ms == START+i*D+MINUTE
    ))) for i in range(90))


def test_account_ratio_uses_notional_weights_and_daily_increment_preserves_idle_days():
    a = arm("A02", 2.)
    b = arm("A00", 1.)
    result = evaluate(a, b)
    assert result == evaluate(a, b)
    assert result["status"] == "DIAGNOSTICS_ONLY"
    assert not result["authorizes_orders"] and result["formal_gate"] == "NOT_RUN"
    assert result["counts"] == [90, 45]
    assert result["candidate_sides"] == {-1: 45, 1: 45}
    assert result["net_per_notional"] == pytest.approx([7.25/300, 0.75/100])
    assert result["stress_per_notional"] == pytest.approx([6.5/300, 0.50/100])
    assert result["ci95"]["increment"] == pytest.approx([7.25/300-.0075]*2)
    expected = sum((7.25/(100000+i*7.25) - .75/(100000+i*.75)) for i in range(45))/90
    assert result["mean_daily_difference"] == pytest.approx(expected, abs=1e-14)
    expected_stress = sum((6.5/(100000+i*6.5) - .5/(100000+i*.5)) for i in range(45))/90
    assert result["stress_mean_daily_difference"] == pytest.approx(expected_stress, abs=1e-14)
    assert max(result["by_adjusted_p"].values()) <= .1
    assert evaluate(arm("A02", -3.), b)["status"] == "NOT_SUPPORTED"
    assert evaluate(arm("A02", 2.), b, block_days=15)["common_days"] == 90


def test_account_check_rejects_unknown_or_changed_receipts_and_mismatched_dates():
    a, x = arm("A02", 2.)
    b, y = arm("A00", 1.)
    for invalid in [x[:-1], x[:20]+x[21:]+[x[-1]], [(START, 50_000.), *x[1:]],
                    [*x[:-1], (END, 100000.)], [*x[:10], (START+10*D, float("nan")), *x[11:]]]:
        with pytest.raises(ValueError):
            evaluate((a, invalid), (b, y))
    for kwargs in [dict(as_of_ms=END-1), dict(block_days=7), dict(start_ms=START+1)]:
        with pytest.raises(ValueError):
            evaluate((a, x), (b, y), **kwargs)
    for change in [dict(config_id="A00"), dict(common_contract_sha256="b"*64),
                   dict(extra_costs=(0.,)*90), dict(labels=(*a.labels[:-1], a.labels[0])),
                   dict(labels=(replace(a.labels[0], gross_pnl=2.1), *a.labels[1:]))]:
        with pytest.raises(ValueError):
            evaluate((replace(a, **change), x), (b, y))
    with pytest.raises(ValueError):
        evaluate((a, x), (replace(b, labels=tuple(a.labels[:45])), y))


def test_idle_arms_are_not_zero_return_episodes():
    a, _ = arm("A02", 2.)
    x = [(START+i*D, 100000.) for i in range(91)]
    answer = evaluate((replace(a, labels=(), extra_costs=()), x), arm("A00", 1.))
    assert answer["status"] == "INCONCLUSIVE" and answer["net_per_notional"][0] is None


def test_one_day_cash_inflation_cannot_manufacture_a_paired_edge():
    a, x = arm("A02", 2.)
    b, y = arm("A00", 1.)
    x[2] = (x[2][0], x[2][1] * 2)
    with pytest.raises(ValueError, match="ACCOUNT_RECONCILIATION"):
        evaluate((a, x), (b, y))


def test_open_at_midnight_needs_the_actual_path_and_as_of_mark():
    from sigforge.layer7_evolution.research.paired_diagnostics import ValuationPath

    a, x = arm("A02", 2.)
    b = arm("A00", 1.)
    row = a.labels[0]
    t = row.signal.decision_ms
    rows = [dict(fill(t+MINUTE, 1, 100.), decision_ts_ms=t, reference_price=100.),
            dict(fill(t+2*MINUTE, -.5, 102., fee=.125), reference_price=102.),
            dict(fill(t+D, -.5, 102., fee=.125), reference_price=102.)]
    booked = receipts(row.signal, rows)
    booked[1]["reason"] = "REDUCE"
    later = realize_label(row.signal, booked, [], expected_funding_ms=(), available_at_ms=t+D)
    a = replace(a, labels=(later, *a.labels[1:]))
    x[1] = (x[1][0], x[1][1]+.625)  # +1 realized, +1.5 on 0.5 still held, -0.125 in fees
    key = ("A", START+D)
    path = ValuationPath(tuple(booked), (), ())
    opts = dict(paths={later.path_sha256: path}, marks={key: (103.0, START+D)})
    checked = evaluate((a, x), b, **opts)
    assert checked["status"] == "DIAGNOSTICS_ONLY"
    # End of day one holds half of this long. Extra fees accrue only on actual fills.
    ordinary = evaluate(arm("A02", 2.), b)["stress_mean_daily_difference"]
    first = (x[1][1] - 100_000) - .125 - .5
    adjustment = (first/100000 + (6.5-first)/(100000+first) - 6.5/100000)/90
    assert checked["stress_mean_daily_difference"] == pytest.approx(ordinary+adjustment, abs=1e-14)
    for update in (dict(paths={}), dict(marks={}), dict(marks={key:(103., START+D+1)}),
                   dict(marks={key:(103.01, START+D)}), dict(marks={key:(float("nan"), START+D)})):
        with pytest.raises(ValueError):
            evaluate((a, x), b, **{**opts, **update})
    booked[0]["reference_price"] = 99.
    with pytest.raises(ValueError):
        evaluate((a, x), b, **opts)


def test_alternating_idle_days_still_require_matching_decisions_and_all_paths():
    a, b = arm("A02", 2.), arm("A00", 1.)
    records = days(a[0])
    for bad in [records[:-1], (*records[:1], replace(records[1], snapshot_sha256="f"*64), *records[2:]),
                (replace(records[0], opened_paths=()), *records[1:]),
                (replace(records[0], decision_ms=START), *records[1:])]:
        with pytest.raises(ValueError):
            evaluate(a, b, candidate_days=bad)
    # Two equal and opposite currency outcomes can leave ending equity unchanged.
    left, x = arm("A02", -.5)
    assert x[1][1] == x[0][1] - 0.25
    first = synthetic("A02", 0, 1, -.25)
    with_zero_pair = replace(left, labels=(first, *left.labels[1:]))
    # +0.50 on the short and -0.50 on the long. Removing both changes turnover.
    x = [(t, v if i == 0 else v+.25) for i, (t, v) in enumerate(x)]
    dropped = replace(with_zero_pair, labels=left.labels[2:], extra_costs=left.extra_costs[2:])
    with pytest.raises(ValueError, match="PATH"):
        evaluate((dropped, x), b, candidate_days=days(with_zero_pair))


def test_matched_delay_is_checked_against_fills_in_both_books():
    delayed = arm("A02", 2., delay=2)
    with pytest.raises(ValueError, match="BOOK_LABEL"):
        evaluate(delayed, arm("A00", 1.))
    assert evaluate(delayed, arm("A00", 1., delay=2), delay_minutes=2)["status"] == "DIAGNOSTICS_ONLY"
    with pytest.raises(ValueError, match="BOOK_COMPARISON"):
        evaluate(delayed, arm("A00", 1., delay=2), delay_minutes=True)


def test_realized_pnl_is_not_known_at_midnight_before_the_closing_receipt():
    a, equity = arm("A02", 2.)
    first = synthetic("A02", 0, 1, 2., receipt_offset=D-MINUTE+1)
    with pytest.raises(ValueError, match="LATE_DAILY_RECEIPT"):
        evaluate((replace(a, labels=(first, *a.labels[1:])), equity), arm("A00", 1.))


def test_cost_stress_cannot_continue_through_nonpositive_daily_equity():
    def tiny_book(model, shift):
        book, equity = arm(model, shift)
        return book, [(t, v-99_999.75) for t, v in equity]

    with pytest.raises(ValueError, match="INSOLVENT_COST_STRESS"):
        evaluate(tiny_book("A02", -.4), tiny_book("A00", 1.))
