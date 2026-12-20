"""Paired five-day controls on artificial series only."""
from dataclasses import replace

import numpy as np

from sigforge.layer2_factor.multiscale import compute_factor_frame
from sigforge.layer7_evolution.research.cross_sectional_momentum import generate_targets
from tests.test_multiscale import END, hourly


def path(seed, last=100.0):
    bars = hourly(seed, days=6).slice(23, 144)
    prices = np.random.default_rng(seed).uniform(15, 195, 121)
    prices[0] = 100
    prices[-1] = last
    return replace(bars, open=prices, high=prices, low=prices, close=prices,
                   quote_volume=np.full(121, 1_000_000.0), taker_buy_volume=None)


def test_endpoints_alone_determine_simple_five_day_ties_and_flat_direction():
    data = {"A": path(1, 110), "B": path(2), "C": path(6), "D": path(3, 95),
            "E": path(4, 94), "F": path(5, 90), "G": path(6, 88), "H": path(7, 80)}
    frame = compute_factor_frame(data, END)
    result = generate_targets(frame, model="A02")
    assert result.scores["B"] == result.scores["C"] == 0.0
    assert result.weights == {"A": .25, "B": .25, "G": -.25, "H": -.25}
    sign = generate_targets(frame, model="A01")
    assert not {"B", "C"} & set(sign.weights)
    assert frame.status["A"]["F6"] == "MISSING_TAKER_SIDE"


def test_same_relative_price_move_after_rescaling_and_extreme_ratios():
    base = path(2, 105)
    multiple = replace(base, **{k: getattr(base, k) * 4 for k in ("open", "high", "low", "close")})
    huge = path(1, 1e300)
    huge.close[0] = 1e-300
    data = {"A": base, "B": multiple, "C": huge}
    frame = compute_factor_frame(data, END)
    assert frame.details["A"]["log_return_120h"] == frame.details["B"]["log_return_120h"]
    assert np.isfinite(frame.details["C"]["log_return_120h"])
