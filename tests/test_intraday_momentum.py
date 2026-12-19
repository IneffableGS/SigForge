from dataclasses import replace

import numpy as np
import pytest

from sigforge.indicators.series import OHLCVSeries
from sigforge.layer7_evolution.research.intraday_momentum import select_intraday
from sigforge.layer7_evolution.research.market_snapshot import ContractState, MarketHistory, as_of

H = 3_600_000
Q = H // 4
END = H * 24 * 100 + H + Q


def inputs(n=11, days=32):
    rng = np.random.default_rng(34)
    states, sources = [], {}
    ts = np.arange(END - H * 24 * days, END + 4*H, Q)
    for i in range(n):
        s = "BTCUSDT" if i == 0 else f"S{i}USDT"
        close = np.exp(rng.normal(i * 1e-5, 0.002, len(ts)).cumsum()) * 100
        v = np.ones(len(ts))
        bars = OHLCVSeries(ts, close, close+1, close-1, close, v, timeframe_minutes=15, quote_volume=close)
        states.append(ContractState(s, 0, 0, "TRADING", "test"))
        sources[s] = MarketHistory(bars, ts + Q, "test")
    return sources, states


def select(m, *, model="CSMOM", held=None):
    return select_intraday(*m, decision_ms=END, min_quote_24h=10, model=model, held=held)


def test_hourly_regressions_do_not_reuse_daily_fit_or_forming_candles():
    data = inputs()
    sources, states = data
    result = select(data)
    assert len(result.sides) == 8 and not result.authorizes_orders
    assert result.residual_status["S1USDT"] == "OK"
    assert result.residual_status["BTCUSDT"] == "SELF_BENCHMARK"
    y, x = [np.diff(np.log(as_of(sources[s], END, minutes=60).bars.close[-745:]))
            for s in ("S1USDT", "BTCUSDT")]
    eps = []
    for day in range(720, 744):
        design = np.column_stack([np.ones(720), x[day-720:day]])
        a, b = np.linalg.lstsq(design, y[day-720:day], rcond=None)[0]
        eps.append(y[day] - a - b*x[day])
    row = result.features["S1USDT"]
    assert row["beta"] == pytest.approx(b)
    assert row["residual_12h"] == pytest.approx(sum(eps[-12:]), abs=1e-12)
    assert row["atr_15m"] >= 2
    four = as_of(sources["S1USDT"], END, minutes=240).bars
    r = np.diff(np.log(four.close[-7:]))
    assert row["trend_4h"] == pytest.approx(r.sum() / (np.linalg.norm(r)+1e-12))
    for hist in sources.values():
        hist.bars.close[hist.bars.ts >= END] = np.nan
    assert select(data) == result
    # The incomplete 1h bucket cannot change ranks. The 15m digest may change.
    fast = sources["S1USDT"].bars
    fast.close[fast.ts == END-Q] += 0.1
    assert select(data).scores == result.scores
    assert select(data).fingerprint != result.fingerprint


def test_latency_late_revision_and_no_rank_control():
    sources, states = inputs(n=2)
    assert not select((sources, states)).sides
    tsmom = select((sources, states), model="TSMOM")
    assert tsmom.sides
    s = "S1USDT"
    sources[s].available_at_ms[-512] += 2*H
    result = select((sources, states), model="TSMOM")
    assert result.residual_status[s] == "LATE_HOURLY_PUBLICATION"
    assert result.sides == tsmom.sides
    sources[s].available_at_ms[-17] = END + 1
    result = select((sources, states), model="TSMOM", held={s: 1})
    assert result.exits == (s,) and result.excluded[s] == "MISSING_15M"
    with pytest.raises(ValueError):
        select_intraday(sources, states, decision_ms=END-1, min_quote_24h=1, model="CSMOM")


def test_no_hidden_residual_gate_and_30_50_buffer():
    data = inputs(10, days=2)
    r = select(data)
    assert set(r.residual_status.values()) == {"INSUFFICIENT_30D_FIT"}
    names = sorted(r.scores, key=lambda s: -r.scores[s])
    assert len(r.sides) == 6 and names[4] not in r.sides
    old = select(data, held={names[4]: 1, names[-1]: 1})
    assert old.sides[names[4]] == 1 and old.exits == (names[-1],)
    aligned = select(data, model="STRUCTURE")
    assert all(aligned.features[s]["trend_4h"] * side > 0 for s, side in aligned.sides.items())
    data[1][1] = replace(data[1][1], member=False)
    assert not select(data).sides
