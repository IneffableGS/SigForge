"""Turnover of long-short legs, shared by the factor screen and the amended units (2026-11-04)."""
from __future__ import annotations

import numpy as np
import pytest

from sigforge.layer7_evolution.alpha.measure import (
    factor_long_short_periods,
    factor_long_short_returns,
    leg_turnover,
)
from sigforge.layer7_evolution.research.factor_screen import screen_factor


class _Store:
    def __init__(self, periods: dict[str, list[tuple[str, float, float]]]) -> None:
        self._p = periods  # ts -> [(symbol, factor, forward_return)]

    def load_panel(self, *, ts, exchange):
        return {s: {"f": f} for s, f, _ in self._p[ts]}

    def load_forward_returns(self, *, ts, exchange, horizon):
        return {s: r for s, _, r in self._p[ts]}


def test_leg_turnover_first_period_is_full():
    assert leg_turnover(({"a": 1.0}, {"b": 1.0}), None) == 1.0


def test_leg_turnover_unchanged_weights_is_zero():
    legs = ({"a": 0.5, "b": 0.5}, {"c": 1.0})
    assert leg_turnover(legs, legs) == 0.0


def test_leg_turnover_full_replacement_is_one():
    assert leg_turnover(({"a": 1.0}, {"b": 1.0}), ({"c": 1.0}, {"d": 1.0})) == 1.0
    # half of one leg replaced: (0.5 + 0) / 2
    assert leg_turnover(({"a": 0.5, "x": 0.5}, {"b": 1.0}), ({"a": 0.5, "y": 0.5}, {"b": 1.0})) == 0.25


def test_periods_gross_matches_factor_long_short_returns_at_zero_cost():
    rng = np.random.default_rng(3)
    periods = {f"t{i}": [(f"s{j}", float(rng.normal()), float(rng.normal(0, 0.01))) for j in range(7)]
               for i in range(5)}
    store = _Store(periods)
    for direction in ("long", "short"):
        expected = factor_long_short_returns(store, exchange="x", factor_id="f", horizon="4h",
                                             timestamps=list(periods), expected_direction=direction)
        got = factor_long_short_periods(store, exchange="x", factor_id="f", horizon="4h",
                                        timestamps=list(periods), expected_direction=direction)
        assert [ts for ts, _, _ in got] == list(periods)
        assert [g for _, g, _ in got] == pytest.approx(expected)
        assert got[0][2] == 1.0


def test_periods_skip_timestamps_without_two_symbols():
    periods = {"t0": [("a", 1.0, 0.01)], "t1": [("a", 1.0, 0.01), ("b", 2.0, -0.01)]}
    got = factor_long_short_periods(_Store(periods), exchange="x", factor_id="f", horizon="4h",
                                    timestamps=list(periods), expected_direction="long")
    assert [ts for ts, _, _ in got] == ["t1"]


def test_factor_screen_card_unchanged_after_refactor():
    rng = np.random.default_rng(7)
    syms = [f"S{i}" for i in range(8)]
    factors, forwards = {}, {}
    for t in range(60):
        ts = f"2026-01-{1 + t // 6:02d}T{(t % 6) * 4:02d}:00:00+00:00"
        factors[ts] = {s: float(rng.normal()) for s in syms}
        forwards[ts] = {s: float(rng.normal(0, 0.01)) for s in syms}
    # values captured from the inline implementation before the refactor
    expected = {
        1: (0.725, 4.5247372131565955, -20.125262786843404, -50.74213870446066),
        3: (0.25833333333333336, -2.3485404120813937, -11.131873745414726, -32.41490160850796),
    }
    for every, (turn, gross, net, lo) in expected.items():
        card = screen_factor(factors, forwards, direction="long", cost_bps=17.0, block_size=6,
                             rebalance_every=every)
        assert card["mean_turnover"] == pytest.approx(turn, abs=1e-12)
        assert card["gross_bps"] == pytest.approx(gross, abs=1e-9)
        assert card["net_turnover_scaled_bps"] == pytest.approx(net, abs=1e-9)
        assert card["scaled_net_boot_lo_bps"] == pytest.approx(lo, abs=1e-9)
