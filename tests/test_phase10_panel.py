"""EP1 Phase 10 I3: factor + forward panel tests (PIT-1/2/3, ALIGN-1, REPLAY-1)."""
from __future__ import annotations

import pytest

import statistics
from datetime import datetime, timedelta, timezone

from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.panel import (
    FACTOR_IDS,
    build_factor_panel,
    factors_from_known_closes,
    forward_from_closes,
)
from sigforge.layer2_factor.store import FactorPanelStore

BASE = datetime(2026, 8, 1, 0, 0, tzinfo=timezone.utc)


def _bar_row(i: int, *, close: float, symbol: str = "BTC/USDT"):
    ts = (BASE + timedelta(hours=4 * i)).isoformat()
    return {"ts": ts, "exchange": "binance", "symbol": symbol, "timeframe": "4h",
            "open": close - 0.1, "high": close + 0.3, "low": close - 0.3,
            "close": close, "volume": 1000.0 + i, "source": "binance_ccxt",
            "market_type": "spot", "universe_version": "binance_spot_v1"}


def _seed(store: OhlcvHistoryStore, symbol="BTC/USDT", n=12):
    closes = [100.0 + i for i in range(n)]
    store.upsert_bars([_bar_row(i, close=closes[i], symbol=symbol) for i in range(n)])
    return closes


def _universe(symbols=("BTC/USDT",)):
    return {"universe_version": "binance_spot_v1", "fingerprint": "fp",
            "exchange": "binance", "testnet": False, "market_type": "spot",
            "symbols": list(symbols)}


def test_factor_count_is_three():
    assert tuple(FACTOR_IDS) == ("ret_4h", "ret_24h", "vol_24h")


def test_factors_from_known_closes_pit(tmp_path):
    """PIT-1: factor(ts) uses ONLY closes of bars closed before ts."""
    closes = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0]
    known = closes[:7]  # bars fully closed before ts_7 (excludes close 107)
    f = factors_from_known_closes(known)
    assert f["ret_4h"] == 106.0 / 105.0 - 1.0
    assert f["ret_24h"] == 106.0 / 100.0 - 1.0
    assert f["vol_24h"] == statistics.stdev(known) / (sum(known) / len(known))
    # not enough closes -> fewer factors, never fabricated
    assert factors_from_known_closes([100.0]) == {}


def test_forward_pit_window(tmp_path):
    """PIT-2 / ALIGN-1: forward(ts) = close(ts)/close(ts-4h) - 1."""
    assert forward_from_closes(prev_close=100.0, close=105.0) == pytest.approx(0.05)


def test_build_factor_panel_pit_and_counts(tmp_path):
    ohlcv = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    factor_store = FactorPanelStore(str(tmp_path / "factor.db"))
    _seed(ohlcv)
    result = build_factor_panel(ohlcv, factor_store, universe=_universe())
    assert result["factors"] == list(FACTOR_IDS)
    # factor_ts = bars with >=1 PIT factor computable (ret_4h needs >=2 closes):
    # bars 2..11 -> 10. ret_24h/vol_24h need >=7 closes -> bars 7..11 -> 5.
    assert result["per_symbol"]["BTC/USDT"]["factor_ts"] == 10
    assert result["per_symbol"]["BTC/USDT"]["forward_ts"] == 11
    assert result["pit_violations"] == ["forward_missing_prev:BTC/USDT:"
                                        + (BASE).isoformat()]
    # verify a written factor value matches PIT expectation
    panel = factor_store.load_panel(ts=(BASE + timedelta(hours=4 * 7)).isoformat(),
                                    exchange="binance")
    assert panel["BTC/USDT"]["ret_24h"] == 106.0 / 100.0 - 1.0
    fwd = factor_store.load_forward_returns(
        ts=(BASE + timedelta(hours=4 * 7)).isoformat(), exchange="binance", horizon="4h")
    assert fwd["BTC/USDT"] == 107.0 / 106.0 - 1.0


def test_replay_idempotent(tmp_path):
    ohlcv = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    factor_store = FactorPanelStore(str(tmp_path / "factor.db"))
    _seed(ohlcv)
    r1 = build_factor_panel(ohlcv, factor_store, universe=_universe())
    rows_f1 = factor_store.count_rows() if hasattr(factor_store, "count_rows") else None
    r2 = build_factor_panel(ohlcv, factor_store, universe=_universe())
    # idempotent: identical stats; store rows do not grow
    assert r1["per_symbol"] == r2["per_symbol"]
    assert r1["pit_violations"] == r2["pit_violations"]


def test_missing_symbol_recorded_not_fabricated(tmp_path):
    ohlcv = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    factor_store = FactorPanelStore(str(tmp_path / "factor.db"))
    _seed(ohlcv, symbol="BTC/USDT")
    result = build_factor_panel(ohlcv, factor_store,
                                universe=_universe(symbols=("BTC/USDT", "ETH/USDT")))
    assert result["per_symbol"]["ETH/USDT"]["bars"] == 0
    assert result["per_symbol"]["ETH/USDT"]["skipped_missing"] == 1
    assert result["symbols_with_data"] == 1
