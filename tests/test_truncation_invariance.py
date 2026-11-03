"""Look-ahead check by future replacement (the idea behind Freqtrade's LookaheadAnalysis).

Everything computed for bar index <= k must be identical whether the bars after k
are the real continuation or an unrelated path. A function that reads the future
changes its output for some index <= k and fails here.
"""

import math
import random

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.panel import build_factor_panel
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_forecast.training.dataset import build_training_rows
from sigforge.layer7_evolution.research.evaluator import causal_regime
from sigforge.layer7_evolution.research.hypotheses import builtin_hypotheses
from tests.test_factor_forward_panel import _bar_row, _universe

_N = 160
_CUT = 100
_HOUR_MS = 3_600_000


def _path(seed: int) -> tuple[list[OHLCVBar], list[float], list[float]]:
    rng = random.Random(seed)
    price = 100.0
    bars: list[OHLCVBar] = []
    funding: list[float] = []
    oi: list[float] = []
    for i in range(_N):
        prev = price
        price *= math.exp(rng.gauss(0.0, 0.02))
        bars.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * _HOUR_MS,
                open=prev,
                high=max(prev, price) * 1.004,
                low=min(prev, price) * 0.996,
                close=price,
                volume=rng.uniform(50.0, 150.0),
            )
        )
        funding.append(rng.gauss(0.0, 0.0006))
        oi.append(1e6 * (1.0 + 0.1 * rng.random()))
    return bars, funding, oi


def _real_and_spliced():
    real = _path(1)
    other = _path(2)
    spliced = tuple(a[: _CUT + 1] + b[_CUT + 1 :] for a, b in zip(real, other))
    return real, spliced


@pytest.mark.parametrize("feature_set", ["ohlcv", "extended"])
def test_training_features_and_regime_ignore_the_future(feature_set):
    (bars_a, fund_a, oi_a), (bars_b, fund_b, oi_b) = _real_and_spliced()
    rows_a = build_training_rows(
        bars_a, horizon=6, feature_set=feature_set, funding_rates=fund_a, open_interest=oi_a
    )
    rows_b = build_training_rows(
        bars_b, horizon=6, feature_set=feature_set, funding_rates=fund_b, open_interest=oi_b
    )
    past_a = [r for r in rows_a if r.bar_index <= _CUT]
    past_b = [r for r in rows_b if r.bar_index <= _CUT]
    assert past_a and len(past_a) == len(past_b)
    for ra, rb in zip(past_a, past_b):
        assert ra.features == rb.features, ra.bar_index
        assert ra.regime == rb.regime, ra.bar_index


def test_causal_regime_ignores_the_future():
    (bars_a, _, _), (bars_b, _, _) = _real_and_spliced()
    for i in range(_CUT + 1):
        assert causal_regime(bars_a, i) == causal_regime(bars_b, i), i


@pytest.mark.parametrize(
    "hypothesis_id, signal_fn",
    [(h.hypothesis_id, fn) for h, fn in builtin_hypotheses()],
)
def test_preregistered_signals_ignore_the_future(hypothesis_id, signal_fn):
    # Full series are passed on purpose: a signal may only read bars[:index + 1].
    (bars_a, fund_a, _), (bars_b, fund_b, _) = _real_and_spliced()
    for i in range(_CUT + 1):
        a = signal_fn(bars_a, {"funding": fund_a}, i)
        b = signal_fn(bars_b, {"funding": fund_b}, i)
        assert a == b, (hypothesis_id, i)


def test_pit_factor_panel_ignores_the_future(tmp_path):
    # panel.py: ts is the bar START, so at ts_k the known bars are 0..k-1 and bar k
    # (closing at ts_k + 4h) is already the future that forward(ts_k) measures.
    k = 21
    rng = random.Random(3)
    closes_a = [100.0 * math.exp(0.01 * i + rng.gauss(0.0, 0.01)) for i in range(40)]
    closes_b = closes_a[:k] + [c * 1.5 for c in closes_a[k:]]
    stamps = [_bar_row(i, close=1.0)["ts"] for i in range(2, k + 1)]  # factors need >= 2 closes
    stores = []
    for name, closes in (("a", closes_a), ("b", closes_b)):
        ohlcv = OhlcvHistoryStore(tmp_path / f"ohlcv_{name}.db")
        ohlcv.upsert_bars([_bar_row(i, close=c) for i, c in enumerate(closes)])
        store = FactorPanelStore(tmp_path / f"panel_{name}.db")
        build_factor_panel(ohlcv, store, universe=_universe())
        stores.append(store)

    def factors(store):
        return [store.load_panel(ts=ts, exchange="binance") for ts in stamps]

    def forward(store, ts):
        return store.load_forward_returns(ts=ts, exchange="binance", horizon="4h")

    assert all(factors(stores[0]))
    assert factors(stores[0]) == factors(stores[1])
    for ts in stamps[:-1]:
        assert forward(stores[0], ts) == forward(stores[1], ts), ts
    # A true forward return does depend on the future (contrast with the live engine below).
    assert forward(stores[0], stamps[-1]) != forward(stores[1], stamps[-1])


def test_live_engine_forward_return_depends_on_the_future():
    # P0-A (fixed): the value stored for bucket b is the (b, b+h] return, so it must
    # change when the bars after b change.
    from datetime import datetime, timedelta, timezone

    from sigforge.layer2_factor.registry import realized_forward_returns

    (bars_a, _, _), (bars_b, _, _) = _real_and_spliced()
    end_index = _CUT + 4  # bars _CUT+1.._CUT+4 differ between the two paths
    as_of = datetime.fromtimestamp((bars_a[end_index].timestamp + _HOUR_MS) / 1000, tz=timezone.utc)
    start_a, fwd_a = realized_forward_returns(bars_a, timeframe="1h", as_of=as_of, horizons=["4h"])["4h"]
    start_b, fwd_b = realized_forward_returns(bars_b, timeframe="1h", as_of=as_of, horizons=["4h"])["4h"]
    assert start_a == start_b == as_of - timedelta(hours=4)
    assert fwd_a != fwd_b
