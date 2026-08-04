"""EP1 Phase 10 I2: 4h OHLCV backfill tests (B-2 / BAR-1 / PIT / REPLAY-1 / storage contract).

All network-dependent paths are mocked; the deterministic fake source makes
REPLAY-1 and content-hash assertions meaningful.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.layer2_factor.backfill import backfill_ohlcv_history, end_cutoff_ms
from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore

TIMEFRAME = "4h"
BAR_MS = 4 * 3600 * 1000


class FakeExchange:
    def __init__(self, market_type="spot", testnet=False):
        self.market_type = market_type
        self.testnet = testnet


class FakeSource:
    def __init__(self, exchange):
        self.exchange = exchange

    async def fetch(self, query):
        # deterministic bars from since .. cutoff (already-closed bars only)
        since = query.since
        cutoff = end_cutoff_ms(timeframe=TIMEFRAME)
        out = []
        ts = since
        i = 0
        while ts <= cutoff:
            close = 100.0 + (i % 7) * 0.5
            out.append({
                "timestamp": ts, "open": close - 0.1, "high": close + 0.3,
                "low": close - 0.3, "close": close, "volume": 1000.0 + i,
            })
            ts += BAR_MS
            i += 1
        # append one UNFINISHED bar (ts > cutoff) that BAR-1 must exclude
        out.append({"timestamp": cutoff + BAR_MS, "open": 101.0, "high": 102.0,
                    "low": 99.0, "close": 101.5, "volume": 5000.0})
        return out


def _universe(*, symbols=("BTC/USDT", "ETH/USDT")):
    return {
        "universe_version": "binance_spot_v1",
        "fingerprint": "test-fp",
        "exchange": "binance",
        "testnet": False,
        "market_type": "spot",
        "symbols": list(symbols),
        "unavailable": [],
    }


def _patch_sources(monkeypatch, universe, *, fail_market=None, fail_testnet=None):
    monkeypatch.setattr(
        "sigforge.layer2_factor.backfill.create_binance_exchange_strict",
        lambda *, market_type, testnet: FakeExchange(market_type=market_type, testnet=testnet),
    )
    monkeypatch.setattr(
        "sigforge.layer2_factor.backfill.CcxtOHLCVSource", FakeSource
    )


# ---------------- B-2 fail-fast ----------------


def test_backfill_requires_explicit_testnet_market_type(tmp_path, monkeypatch):
    store = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    u = _universe()
    _patch_sources(monkeypatch, u)
    with pytest.raises(TypeError):
        backfill_ohlcv_history(store, universe=u, market_type="spot")  # no testnet
    with pytest.raises(TypeError):
        backfill_ohlcv_history(store, universe=u, testnet=False)  # no market_type


def test_backfill_rejects_testnet_true_vs_universe(tmp_path, monkeypatch):
    store = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    u = _universe()
    _patch_sources(monkeypatch, u)
    with pytest.raises(ValueError, match="testnet"):
        backfill_ohlcv_history(store, universe=u, market_type="spot", testnet=True)


def test_backfill_rejects_market_type_mismatch(tmp_path, monkeypatch):
    store = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    u = _universe()
    _patch_sources(monkeypatch, u)
    with pytest.raises(ValueError, match="market_type"):
        backfill_ohlcv_history(store, universe=u, market_type="future", testnet=False)


# ---------------- BAR-1 ----------------


def test_bar1_excludes_unfinished_bar(tmp_path, monkeypatch):
    store = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    u = _universe(symbols=("BTC/USDT",))
    _patch_sources(monkeypatch, u)
    result = backfill_ohlcv_history(store, universe=u, market_type="spot", testnet=False,
                                    target_bars=5)
    # fake source returns 6 bars (5 closed + 1 unfinished); only 5 written
    assert result["rows_written"] == 5
    assert result["rows_skipped_incomplete"] == 1
    assert store.count(symbol="BTC/USDT") == 5
    # no unfinished bar in store: last ts == cutoff
    cutoff = end_cutoff_ms(timeframe=TIMEFRAME)
    window = store.load_window(exchange="binance", symbol="BTC/USDT", timeframe="4h",
                               start_ts="1970-01-01T00:00:00+00:00",
                               end_ts="2999-01-01T00:00:00+00:00")
    assert all(datetime.fromisoformat(r["ts"]).timestamp() * 1000 <= cutoff for r in window)


def test_end_cutoff_ms_boundary():
    # now exactly at a 4h boundary -> current bucket unfinished -> cutoff = now - 4h
    now = datetime(2026, 8, 4, 12, 0, 0, tzinfo=timezone.utc)
    cutoff = end_cutoff_ms(now, timeframe="4h")
    assert cutoff == int(datetime(2026, 8, 4, 8, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)


# ---------------- PIT / window ----------------


def test_since_end_window_correct(tmp_path, monkeypatch):
    store = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    u = _universe(symbols=("BTC/USDT",))
    _patch_sources(monkeypatch, u)
    result = backfill_ohlcv_history(store, universe=u, market_type="spot", testnet=False,
                                    target_bars=10)
    assert result["rows_written"] == 10
    # requested range covers target bars before cutoff (no future bars)
    cutoff = end_cutoff_ms(timeframe=TIMEFRAME)
    since = cutoff - (10 - 1) * BAR_MS  # exactly target_bars closed bars incl. cutoff
    assert result["requested_since_iso"] == datetime.fromtimestamp(since / 1000, tz=timezone.utc).isoformat()


# ---------------- REPLAY-1 ----------------


def test_replay_idempotent_no_duplicates(tmp_path, monkeypatch):
    store = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    u = _universe()
    _patch_sources(monkeypatch, u)
    r1 = backfill_ohlcv_history(store, universe=u, market_type="spot", testnet=False, target_bars=8)
    count1 = store.count()
    rows1 = store.load_window(exchange="binance", symbol="BTC/USDT", timeframe="4h",
                              start_ts="1970-01-01T00:00:00+00:00",
                              end_ts="2999-01-01T00:00:00+00:00")
    r2 = backfill_ohlcv_history(store, universe=u, market_type="spot", testnet=False, target_bars=8)
    count2 = store.count()
    assert count2 == count1  # no row growth
    assert store.duplicate_keys() == 0  # no duplicate keys
    rows2 = store.load_window(exchange="binance", symbol="BTC/USDT", timeframe="4h",
                              start_ts="1970-01-01T00:00:00+00:00",
                              end_ts="2999-01-01T00:00:00+00:00")
    assert rows1 == rows2  # identical content (REPLAY-1)
    assert r1["rows_written"] == r2["rows_written"]


# ---------------- OHLCV storage contract ----------------


def test_storage_schema_and_load_window(tmp_path):
    store = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    store.upsert_bars([
        {"ts": "2026-08-01T00:00:00+00:00", "exchange": "binance", "symbol": "BTC/USDT",
         "timeframe": "4h", "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5,
         "volume": 10.0, "source": "binance_ccxt", "market_type": "spot",
         "universe_version": "binance_spot_v1"},
    ])
    rows = store.load_window(exchange="binance", symbol="BTC/USDT", timeframe="4h",
                             start_ts="2026-08-01T00:00:00+00:00",
                             end_ts="2026-08-01T04:00:00+00:00")
    assert len(rows) == 1
    assert rows[0]["close"] == 1.5
    assert rows[0]["universe_version"] == "binance_spot_v1"
    # range-exclusive: ts outside range not returned
    assert store.load_window(exchange="binance", symbol="BTC/USDT", timeframe="4h",
                             start_ts="2026-08-02T00:00:00+00:00",
                             end_ts="2026-08-03T00:00:00+00:00") == []
    assert store.duplicate_keys() == 0


# ---------------- Universe binding ----------------


def test_only_universe_symbols_processed(tmp_path, monkeypatch):
    store = OhlcvHistoryStore(tmp_path / "ohlcv.db")
    u = _universe(symbols=("BTC/USDT",))  # only one symbol in universe
    _patch_sources(monkeypatch, u)
    result = backfill_ohlcv_history(store, universe=u, market_type="spot", testnet=False,
                                    target_bars=4)
    assert set(result["symbols"]) == {"BTC/USDT"}
    assert store.count(exchange="binance") == 4  # ETH never fetched
