"""Ties in the factor must not be broken by the forward return (OI-42, HG-EVOLVE-1103 D1).

``factor_long_short_returns`` used ``sorted((factor, forward_return))``: within a group of
equal factor values the higher future returns landed in the long leg (``long`` read too
high, ``short`` too low). On the live 4h derivative panel the funding factor has ties at
63.9% of timestamps and the short-direction bias was -13.24 bps per period.
"""

from __future__ import annotations

import random

import pytest

from sigforge.layer7_evolution.alpha.measure import (
    TIES_BY_FORWARD_RETURN,
    factor_long_short_returns,
)


class _Store:
    def __init__(self, periods: dict[str, list[tuple[str, float, float]]]) -> None:
        self._p = periods  # ts -> [(symbol, factor, forward_return)]

    def load_panel(self, *, ts, exchange):
        return {s: {"f": f} for s, f, _ in self._p[ts]}

    def load_forward_returns(self, *, ts, exchange, horizon):
        return {s: r for s, _, r in self._p[ts]}


def _run(periods, **kw):
    return factor_long_short_returns(_Store(periods), exchange="x", factor_id="f", horizon="4h",
                                     timestamps=list(periods), **kw)


def test_constant_factor_earns_nothing_before_cost() -> None:
    periods = {"t": [(f"s{i}", 0.0001, r) for i, r in enumerate([-0.03, 0.01, 0.02, -0.01, 0.05, 0.0])]}
    assert _run(periods) == [pytest.approx(0.0)]
    assert _run(periods, cost_bps=17.0) == [pytest.approx(-0.0034)]
    assert _run(periods, ties=TIES_BY_FORWARD_RETURN)[0] > 0.0  # the v1 behaviour, kept for reproduction


def test_a_tie_straddling_the_leg_boundary_is_held_fractionally() -> None:
    # k = 2 of 5: the top leg is e plus one slot shared by b, c, d; the bottom leg is a plus one shared slot.
    base = [("a", 1.0, -0.02), ("b", 2.0, 0.01), ("c", 2.0, 0.04), ("d", 2.0, -0.05), ("e", 3.0, 0.03)]
    tied_mean = (0.01 + 0.04 - 0.05) / 3
    top, bottom = (0.03 + tied_mean) / 2, (-0.02 + tied_mean) / 2
    assert _run({"t": base}, quantile=0.4) == [pytest.approx(top - bottom)]
    assert _run({"t": base}, quantile=0.4, expected_direction="short") == [pytest.approx(bottom - top)]


def test_without_ties_the_result_equals_v1() -> None:
    rng = random.Random(3)
    periods = {f"t{j}": [(f"s{i}", rng.gauss(0, 1), rng.gauss(0, 0.02)) for i in range(20)] for j in range(30)}
    for direction in ("long", "short"):
        assert _run(periods, expected_direction=direction, cost_bps=17.0) == pytest.approx(
            _run(periods, expected_direction=direction, cost_bps=17.0, ties=TIES_BY_FORWARD_RETURN))


def test_unknown_tie_policy_is_rejected() -> None:
    with pytest.raises(ValueError):
        _run({"t": [("a", 1.0, 0.0), ("b", 2.0, 0.0)]}, ties="random")


def test_risk_balanced_legs_give_every_position_the_same_risk() -> None:
    # 07 R-B: the equal-weight low-volatility book is net short volatility (and beta);
    # inverse-risk weights equalize each position's weight x risk and keep gross at 2.
    from sigforge.layer7_evolution.alpha.measure import risk_balanced_leg_weights

    values = {"a": 0.01, "b": 0.02, "c": 0.03, "d": 0.05, "e": 0.08, "f": 0.13}
    top, bottom = risk_balanced_leg_weights(values, values, quantile=0.34)
    assert set(top) == {"e", "f"} and set(bottom) == {"a", "b"}
    assert sum(top.values()) + sum(bottom.values()) == pytest.approx(2.0)
    contributions = [w * values[s] for leg in (top, bottom) for s, w in leg.items()]
    assert max(contributions) == pytest.approx(min(contributions))
    assert sum(bottom.values()) > sum(top.values())  # the calm leg carries more notional


def test_risk_balanced_legs_with_equal_risk_are_the_equal_weight_legs() -> None:
    from sigforge.layer7_evolution.alpha.measure import long_short_leg_weights, risk_balanced_leg_weights

    values = {"a": 1.0, "b": 2.0, "c": 2.0, "d": 3.0, "e": 4.0}
    top, bottom = risk_balanced_leg_weights(values, {s: 0.5 for s in values}, quantile=0.3)
    expected_top, expected_bottom = long_short_leg_weights(values, 0.3)
    # one dict per approx: newer pytest rejects approx over nested structures
    assert top == pytest.approx(expected_top)
    assert bottom == pytest.approx(expected_bottom)
    with pytest.raises(ValueError):
        risk_balanced_leg_weights(values, {**{s: 0.5 for s in values}, "a": 0.0}, quantile=0.3)
