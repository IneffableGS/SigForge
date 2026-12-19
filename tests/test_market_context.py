from dataclasses import replace

import numpy as np
import pytest

from sigforge.indicators.volatility_trend import atr
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.regime import (
    BayesianChangePointDetector, classify_volatility_bucket,
)
from sigforge.layer7_evolution.research.market_context import (
    Observation, derivatives_at, market_breadth, market_context,
)
from sigforge.layer7_evolution.research.market_snapshot import (
    ContractState, MarketHistory, as_of, eligible_universe,
)
from tests.test_multiscale import END, HOUR, hourly


def source(days=12):
    bars = hourly(9, days=days)
    b = replace(bars, quote_volume=bars.volume*bars.close)
    return MarketHistory(b, b.ts+HOUR, "fake")


def test_volatility_change_probability_and_prefix_filtering():
    h = source()
    clock = END - 8 * HOUR
    p = as_of(h, clock, minutes=60)
    state = market_context(p, as_of_ms=clock)
    assert state.status == "DIAGNOSTICS_ONLY" and state.contiguous_bars == 280
    b = p.bars
    vals = atr(b.high, b.low, b.close)[-200:]
    assert state.percentile == pytest.approx(100*np.mean(vals <= vals[-1]))
    assert state.signed_er == pytest.approx((b.close[-1]-b.close[-25]) / sum(abs(np.diff(b.close[-25:]))))
    detector = BayesianChangePointDetector(hazard_lambda=100, max_run_length=240)
    for i, x in enumerate(np.diff(np.log(b.close))):
        age, _ = detector.step(x)
        assert detector.run_probability_at_most(240) == pytest.approx(1)
        if i < 240:
            assert detector.run_probability_at_most(0) == pytest.approx(0.01)
    assert state.run_age == age
    assert state.recent_probability == pytest.approx(sum(detector._r_probs[:4]))
    with pytest.raises(ValueError):
        detector.run_probability_at_most(241)
    h.bars.close[-8:] = np.nan
    assert market_context(as_of(h, clock, minutes=60), as_of_ms=clock) == state


def test_gaps_reset_filter_and_insufficient_history_is_not_safe():
    h = source()
    h.available_at_ms[-7] = END + 1
    g = market_context(as_of(h, END, minutes=60), as_of_ms=END)
    b = h.bars.slice(-6)
    independent = market_context(as_of(MarketHistory(b, b.ts+HOUR, "segment"), END, minutes=60), as_of_ms=END)
    assert g.contiguous_bars == 6 and g.status == "INSUFFICIENT"
    assert g.recent_probability == independent.recent_probability
    assert g.atr14 is g.percentile is None and g.volatility == "UNKNOWN"
    h.available_at_ms[-1] = END + 1
    with pytest.raises(ValueError):
        market_context(as_of(h, END, minutes=60), as_of_ms=END)


def test_quartile_boundaries_and_independent_breadth():
    assert [classify_volatility_bucket(x).name for x in (25, 25.01, 50, 50.01, 75, 75.01)] == [
        "LOW", "MEDIUM", "MEDIUM", "HIGH", "HIGH", "EXTREME"]
    h = source(2)
    universe = eligible_universe({"S": h}, [ContractState("S", 0, 0, "TRADING", "v")],
                                 END, min_quote_24h=1)
    assert market_breadth(universe)["positive_24h"] == float(h.bars.close[-1] > h.bars.close[-25])


def obs(name, value, settle=None, t=100):
    return Observation("A", "USDT", name, t, t+1, value, "synthetic", settle)


def snapshot(rows, now=110):
    return derivatives_at(rows, symbol="A", quote="USDT", as_of_ms=now, max_age_ms=50, multiplier=2)


def test_basis_and_oi_do_not_misclassify_price_moves_as_new_contracts():
    rows = [obs("PERP_CLOSE", 105), obs("SPOT_CLOSE", 100), obs("OI_CONTRACTS", 2), obs("MARK", 104)]
    base = snapshot(rows)["features"]
    assert base["basis"] == 0.05 and base["oi_notional"] == 416
    later = snapshot(rows+[obs("MARK", 106, t=102), obs("OI_CONTRACTS", 2, t=102)])["features"]
    assert later["oi_contracts"] == base["oi_contracts"] and later["oi_notional"] == 424
    unsynced = snapshot(rows+[obs("SPOT_CLOSE", 106, t=105), obs("MARK", 106, t=105)])
    assert {"basis", "oi_notional", "book_depth", "cvd"} <= set(unsynced["blocked"])
    with pytest.raises(ValueError):
        snapshot(rows+rows)


def test_estimate_never_sees_future_settlement_and_expires():
    rates = [obs("ESTIMATED_RATE", 0.001, 120), obs("SETTLED_RATE", -0.05, 120, t=120)]
    assert snapshot(rates) == snapshot([rates[0]])
    assert snapshot(rates)["features"]["estimated_rate"] == 0.001
    assert snapshot(rates, 120)["features"]["settled_rate"] is None
    assert snapshot(rates, 120)["features"]["estimated_rate"] is None
    assert snapshot(rates, 121)["features"]["settled_rate"] == -0.05
    assert snapshot(rates, 200)["features"]["settled_rate"] is None
    with pytest.raises(ValueError):
        snapshot([obs("SETTLED_RATE", 1, 150)])
