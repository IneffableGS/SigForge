"""No real returns. Control and relative arms differ by sign mix, never by the market clock."""
from dataclasses import replace

import pytest

from sigforge.layer7_evolution.research.net_expectancy import ForecastKey, realize_label
from sigforge.layer7_evolution.research.paired_diagnostics import Arm, paired_book_intervals
from tests.test_net_expectancy import D, features, fill, receipts

START = 400*D
END = START+90*D
MINUTE = 60000


def synthetic(model, i, side, delta):
    key = ForecastKey("CS", side, 168, "RANK_BUFFER", "fee-v1", "v3", model)
    signal = replace(features(400+i, key=key, symbol="A" if side > 0 else "B"),
                     decision_ms=START+i*D+MINUTE)
    q = 1 if side == 1 else 2
    t = signal.decision_ms
    rows = [dict(fill(t+MINUTE, side*q, 100., symbol=signal.symbol), decision_ts_ms=t, reference_price=100.),
            dict(fill(t+4*MINUTE, -side*q, 100.+side*delta, fee=0.25*q, symbol=signal.symbol),
                 reference_price=100.+side*delta)]
    path = receipts(signal, rows)
    for r in path:
        r["signal_id"] = signal.signal_id
        r["instruction_signal_id"] = signal.signal_id if r["instruction_signal_id"] else ""
    return realize_label(signal, path, [], expected_funding_ms=(), available_at_ms=t+5*MINUTE)


def arm(model, shift):
    signs = (1, -1) if model == "A02" else (1,)
    labels, curve = [], [(START, 100_000.)]
    for i in range(90):
        rows = [synthetic(model, i, s, shift+(1-s)/2) for s in signs] if i % 2 == 0 else []
        labels.extend(rows)
        curve.append((START+(i+1)*D, curve[-1][1] + sum(x.gross_pnl-x.fees for x in rows)))
    return Arm(model, "d"*64, tuple(labels), tuple(x.variable_cost for x in labels), 0.0), curve


def evaluate(left, right, **kw):
    a, x = left
    b, y = right
    options = dict(start_ms=START, as_of_ms=END, block_days=8)
    return paired_book_intervals(a, b, x, y, **{**options, **kw})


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
