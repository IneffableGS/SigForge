"""Paired five-day controls on artificial series only."""
from dataclasses import replace

import numpy as np
import pytest

from sigforge.layer2_factor.multiscale import compute_factor_frame
from sigforge.layer7_evolution.research.cross_sectional_momentum import generate_targets
from sigforge.layer7_evolution.research.market_snapshot import ContractState, MarketHistory
from tests.test_multiscale import END, HOUR, hourly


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


def market():
    history = {}
    states = []
    for i in range(20):
        name = f"S{i:02d}USDT"
        bars = path(i, 100+i)
        # Most liquid comes first, ties on either side of the capacity boundary.
        quote = (100 - min(i, 7) if i <= 8 else 100-i) * 1e6
        bars = replace(bars, quote_volume=np.full(121, quote))
        history[name] = MarketHistory(bars, bars.ts+HOUR+60000, "synthetic", symbol=name)
        states.append(ContractState(name, 1, 1, "TRADING", "synthetic"))
    return history, states


def pair(histories, states, **changes):
    from sigforge.layer7_evolution.research.cross_sectional_momentum import paired_price_frame

    kwargs = dict(members=tuple(s.symbol for s in states[:20]), decision_ms=END+60000)
    return paired_price_frame(histories, states, **{**kwargs, **changes})


def test_pair_uses_identical_parent_and_capacity_before_ranking_without_future_receipts():
    h, states = market()
    states.append(ContractState("S00USDT", END, END+60001, "DELISTED", "late"))
    frame = pair(h, states)
    assert set(frame.values) == set(list(h)[:8])
    assert frame == pair(dict(reversed(h.items())), states[:20])
    assert frame == pair(h, list(reversed(states[:20])))
    a = generate_targets(frame, model="A00", variant="LO")
    b = generate_targets(frame, model="A02")
    assert a.data_sha256 == b.data_sha256 and not (a.authorizes_orders or b.authorizes_orders)
    assert a.weights == dict.fromkeys(list(h)[:8], 0.125)
    assert b.weights == {"S06USDT": 0.25, "S07USDT": 0.25, "S00USDT": -0.25, "S01USDT": -0.25}
    # A removed member cannot enter either arm, even if its prior volume wins.
    states[-1] = replace(states[-1], available_at_ms=END+60000)
    after = pair(h, states)
    assert "S00USDT" not in after.values and "S08USDT" in after.values


def test_pair_does_not_backfill_missing_parent_or_lookback_with_lower_ranked_symbol():
    h, states = market()
    for inputs in (dict(members=list(h)[:19]), dict(members=[*list(h)[:19], "S00USDT"]),
                   dict(decision_ms=END), dict(decision_ms=END+60001)):
        with pytest.raises(ValueError):
            pair(h, states, **inputs)
    for name in ("S19USDT", "S00USDT"):
        with pytest.raises(ValueError):
            pair({s: v for s, v in h.items() if s != name}, states)
    item = h["S00USDT"]
    short = replace(item, bars=item.bars.slice(1,121), available_at_ms=item.available_at_ms[1:])
    with pytest.raises(ValueError, match="LOOKBACK"):
        pair({**h, "S00USDT": short}, states)
    with pytest.raises(ValueError, match="COVERAGE"):
        pair({**h, "S00USDT": replace(item, available_at_ms=item.available_at_ms+1)}, states)
    with pytest.raises(ValueError, match="COVERAGE"):
        pair(h, [replace(x, status="UNCONFIRMED") for x in states])


def test_both_arms_stop_on_a_partial_book_and_do_not_trust_an_anonymous_history():
    h, states = market()
    limited = [replace(s, status="HALTED") for s in states[:13]] + states[13:]
    with pytest.raises(ValueError, match="COVERAGE"):
        pair(h, limited)
    with pytest.raises(ValueError, match="COVERAGE"):
        pair(h, [replace(states[0], member=False), *states[1:]])
    with pytest.raises(ValueError, match="IDENTITY"):
        pair({**h, "S00USDT": replace(h["S00USDT"], symbol="")}, states)
    with pytest.raises(ValueError, match="IDENTITY"):
        pair({**h, "S00USDT": h["S01USDT"]}, states)


def test_decimal_price_scales_do_not_break_a_tie_at_the_long_cutoff():
    data = {k: path(i, value) for i, (k, value) in enumerate(
        zip("ABCDEFGH", [160., .3, 3., 110., 105., 100., 95., 90.], strict=True))}
    data["B"].close[0] = .2
    data["C"].close[0] = 2.
    result = generate_targets(compute_factor_frame(data, END), model="A02")
    assert result.scores["B"] == result.scores["C"]
    assert result.weights == {"A": .25, "B": .25, "G": -.25, "H": -.25}


def test_positive_decimal_step_is_not_flat_when_float_ratio_rounds_to_one():
    data = {"A": path(1, .011000000000000001)}
    data["A"].close[0] = .011
    assert compute_factor_frame(data, END).details["A"]["log_return_120h"] > 0
