"""Artificial panels and explicit execution clocks, including audit counterexamples."""
from dataclasses import replace

import numpy as np
import pytest

from sigforge.indicators.series import DAY_MS
from sigforge.layer2_factor.multiscale import DailyClose, HOUR, compute_factor_frame
from sigforge.layer2_factor.multiscale_research import (
    HorizonLabel, evaluate_cross_section, evaluate_factor_history, factor_dependence, neutralize_scores,
)
from sigforge.layer7_evolution.research.cross_sectional_momentum import Holding, generate_targets
from tests.test_multiscale import END, universe


def test_risk_symbol_and_frozen_snapshot():
    f = compute_factor_frame(universe(), END)
    original = generate_targets(f, model="A02")
    name = next(s for s in original.weights if original.weights[s] > 0)
    r = generate_targets(f, model="A02", holdings={name: Holding(1, END - 1)}, risk_exits=name)
    assert name not in r.weights and name in r.exits
    with pytest.raises(ValueError):
        generate_targets(f, model="A02", risk_exits=b"ABC")
    with pytest.raises(TypeError):
        f.details[name]["log_return_120h"] = 100
    assert f.details["BTCUSDT"]["beta"] == 1
    assert f.status["BTCUSDT"]["F3"] == "SELF_BENCHMARK"
    d = f.details[name]
    assert d["signed_stability"] == pytest.approx(d["momentum_24h"] / (1 + d["volatility_shift"]))


def test_group_assignment_precedes_label_and_includes_coverage():
    x = {str(i): i for i in range(12)}
    y = x.copy()
    del y["2"]
    result = evaluate_cross_section(x, y)
    assert result.status == "PARTIAL_LABELS" and result.n == 11 and result.eligible == 12
    assert result.quartile_observed == (2, 3, 3, 3)
    assert result.quartile_returns == (0.5, 4, 7, 10)
    assert result.ic == result.rank_ic == pytest.approx(1)
    assert result.monotonicity == pytest.approx(1)
    assert evaluate_cross_section(x, dict.fromkeys(x, 1)).ic is None


def test_horizon_latency_and_available_labels():
    f = compute_factor_frame(universe(), END)
    labels = [
        HorizonLabel(s, END, END + HOUR, END + 25 * HOUR, END + 26 * HOUR,
                     100, 100 + d["F1"], f.data_sha256)
        for s, d in f.values.items()
    ]

    def evaluate(rows, offset=26):
        return evaluate_factor_history([f], rows, factor_id="F1", evaluated_at_ms=END + offset * HOUR,
                                       entry_delay_ms=HOUR)
    assert evaluate(labels)[24][END].ic == pytest.approx(1)
    assert evaluate(labels, 25)[24][END].n == 0
    assert evaluate(labels)[168][END].status == "INSUFFICIENT_ASSETS"
    with pytest.raises(ValueError, match="DUPLICATE"):
        evaluate(labels + labels)
    with pytest.raises(ValueError, match="DELAY"):
        evaluate([replace(labels[0], entry_ms=END + 100 * DAY_MS, exit_ms=END + 101 * DAY_MS,
                          available_at_ms=END + 101 * DAY_MS)], 3000)
    for kw in ({"entry_price": True}, {"frame_sha256": ""}, {"symbol": ""},
               {"exit_price": 1e-50}, {"available_at_ms": END}):
        with pytest.raises(ValueError):
            replace(labels[0], **kw)


@pytest.mark.parametrize("seed,noise", [(24, 2.01e-8), (56, 2.1e-8), (19, 1.2)])
def test_dependence_no_gram_matrix_inversion(seed, noise):
    f = compute_factor_frame(universe(11), END)
    rng = np.random.default_rng(seed)
    a = rng.normal(size=12)
    b = a + noise * rng.normal(size=12)
    rows = {s: dict(d, F1=x, F2=y) for (s, d), x, y in zip(f.values.items(), a, b, strict=True)}
    r = factor_dependence(replace(f, values=rows), ("F1", "F2"))
    if noise < 1e-6:
        assert r["status"] == "COLLINEAR" and r["vif"] is None
    else:
        assert r["vif"]["F1"] == pytest.approx(1 / (1 - np.corrcoef(a, b)[0, 1] ** 2))
        assert r["vif"]["F2"] == pytest.approx(r["vif"]["F1"])
        residual = neutralize_scores(dict(enumerate(b)), {"beta": dict(enumerate(a))})
        assert abs(np.dot(list(residual.values()), a)) < 1e-10


def test_sealed_daily_fit_ignores_late_rewrite_of_historical_closes():
    panel = universe()
    tape = [DailyClose(END - i * DAY_MS, END - i * DAY_MS, "a" * 64,
                       {s: float(b.close[-i * 24 - 1]) for s, b in panel.items()})
            for i in range(90, -1, -1)]

    def calc(rows):
        return compute_factor_frame(panel, END, snapshot_sha256="a" * 64, daily_closes=rows)
    f = calc(tape)
    assert f.status["S00"]["F3"] == "OK" and f.vintage == "DAILY_SEALS"
    # A correction after the old day is visible now, but that day's close was sealed.
    b = panel["S00"]
    b.close[-241] *= 1.001
    after = calc(tape)
    assert after.details["S00"]["residual_30d"] == f.details["S00"]["residual_30d"]
    assert after.values["S00"]["F3"] == f.values["S00"]["F3"]
    assert after.details["S00"]["residual_30d"] != compute_factor_frame(panel, END).details["S00"]["residual_30d"]
    assert calc(tape[:-6] + tape[-5:]).values["S00"]["F3"] is None
    with pytest.raises(ValueError):
        calc(tape + [tape[-1]])
