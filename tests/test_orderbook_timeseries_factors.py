"""Sprint 3A Commit 3: OFI / depth-slope-trend factors + framework wiring."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from sigforge.layer1_data.sources.orderbook.binance_ws import OrderbookDiff
from sigforge.layer1_data.sources.orderbook.timeseries_store import (
    OrderbookTimeseriesStore,
)


def _diff(event_ts: int, bid_qty: float, ask_qty: float) -> OrderbookDiff:
    return OrderbookDiff(
        symbol="BTCUSDT",
        event_ts_ms=event_ts,
        first_update_id=event_ts,
        final_update_id=event_ts + 1,
        bids=((100.0, bid_qty),),
        asks=((100.5, ask_qty),),
    )


def test_ofi_buy_dominated_is_positive(tmp_path) -> None:
    from sigforge.layer2_factor.orderbook_timeseries import compute_orderbook_timeseries

    store = OrderbookTimeseriesStore(tmp_path / "ob.db")
    for ts in range(1000, 5000, 1000):
        store.record_diff(_diff(ts, bid_qty=3.0, ask_qty=0.5))
    factors = compute_orderbook_timeseries(store, "BTCUSDT", window_sec=60, now_ms=5000)
    assert factors["ob_ofi_1m"] > 0.0
    assert -1.0 <= factors["ob_ofi_1m"] <= 1.0


def test_ofi_empty_store_returns_empty(tmp_path) -> None:
    from sigforge.layer2_factor.orderbook_timeseries import compute_orderbook_timeseries

    store = OrderbookTimeseriesStore(tmp_path / "ob.db")
    assert compute_orderbook_timeseries(store, "BTCUSDT", window_sec=60, now_ms=5000) == {}


def test_depth_slope_trend_from_snapshots(tmp_path) -> None:
    from sigforge.layer2_factor.orderbook_timeseries import compute_orderbook_timeseries

    store = OrderbookTimeseriesStore(tmp_path / "ob.db")
    # Bid dominance grows over time -> depth-slope ratio (near/total) rises.
    for i, ts in enumerate([1000, 2000, 3000, 4000]):
        bid = 100.0 + i
        store.record_snapshot(
            symbol="BTCUSDT",
            ts_ms=ts,
            best_bid=100.0,
            best_ask=100.5,
            bid_depth_notional=bid * 10.0,
            ask_depth_notional=1000.0,
            spread_bps=5.0,
            imbalance=0.0,
            levels={
                "bids": [
                    [100.0, 10.0 + i],
                    [99.0, 50.0],
                    [98.0, 50.0],
                    [97.0, 50.0],
                    [96.0, 50.0],
                    [95.0, 50.0],
                ],
                "asks": [
                    [100.5, 5.0],
                    [101.0, 200.0],
                    [102.0, 200.0],
                    [103.0, 200.0],
                    [104.0, 200.0],
                    [105.0, 200.0],
                ],
            },
        )
    factors = compute_orderbook_timeseries(store, "BTCUSDT", window_sec=60, now_ms=5000)
    assert factors["ob_depth_slope_trend"] > 0.0


def test_cvd_slope_now_available_from_trades_and_registered() -> None:
    from sigforge.layer2_factor.orderbook_timeseries import CVD_SLOPE_STATUS
    from sigforge.layer2_factor.registry import FACTOR_SETS

    # Sprint 3C: CVD slope is now backed by the real trades data plane.
    assert CVD_SLOPE_STATUS == "AVAILABLE"
    assert "ob_cvd_slope_1m" in FACTOR_SETS["orderbook"]


def test_timeseries_factor_ids_registered() -> None:
    from sigforge.layer2_factor.registry import FACTOR_SETS

    assert "ob_ofi_1m" in FACTOR_SETS["orderbook"]
    assert "ob_depth_slope_trend" in FACTOR_SETS["orderbook"]


async def test_engine_orderbook_store_resolves_under_data_dir(tmp_path) -> None:
    from sigforge.application.factor_engine import FactorEngine
    from sigforge.layer1_data.sources.orderbook.binance_ws import (
        stop_binance_orderbook_listener,
    )

    settings = SimpleNamespace(
        factor_lab=SimpleNamespace(db_path="factor_panel.db"),
        universe=SimpleNamespace(exchange="binance", compute_workers=2),
        data_providers=SimpleNamespace(
            orderbook_feed=SimpleNamespace(
                enabled=True,
                ws_autostart=True,
                max_queue_size=50,
                window_sec=60,
                symbols=["BTC/USDT"],
            )
        ),
    )
    app = SimpleNamespace(settings=settings, data_dir=tmp_path)
    engine = object.__new__(FactorEngine)
    engine._app = app
    engine._settings = settings
    store = engine._orderbook_store()
    assert store is not None
    assert store.path == tmp_path / "orderbook_timeseries.db"
    stop_binance_orderbook_listener(key="futures")
    await asyncio.sleep(0.05)
