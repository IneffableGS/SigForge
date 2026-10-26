"""Sprint 3C Commit 3: ob_cvd_slope_1m factor + framework wiring."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from sigforge.layer1_data.sources.trades.binance_ws import TradeTick
from sigforge.layer1_data.sources.trades.timeseries_store import TradeTimeseriesStore


def _tick(ts: int, qty: float, maker: bool) -> TradeTick:
    return TradeTick(
        symbol="BTCUSDT",
        ts_ms=ts,
        price=100.0,
        qty=qty,
        is_buyer_maker=maker,
        agg_trade_id=ts,
    )


def test_buy_dominated_cvd_slope_is_positive(tmp_path) -> None:
    from sigforge.layer2_factor.trades import compute_cvd_slope

    store = TradeTimeseriesStore(tmp_path / "trades.db")
    for ts, qty, maker in [
        (1000, 3.0, False),
        (2000, 1.0, True),
        (3000, 2.0, False),
        (4000, 2.5, False),
    ]:
        store.record_tick(_tick(ts, qty, maker))
    factors = compute_cvd_slope(store, "BTCUSDT", window_sec=60, now_ms=5000)
    assert factors["ob_cvd_slope_1m"] > 0.0
    assert -1.0 <= factors["ob_cvd_slope_1m"] <= 1.0


def test_empty_trades_store_returns_empty(tmp_path) -> None:
    from sigforge.layer2_factor.trades import compute_cvd_slope

    store = TradeTimeseriesStore(tmp_path / "trades.db")
    assert compute_cvd_slope(store, "BTCUSDT", window_sec=60, now_ms=5000) == {}


async def test_engine_trades_store_resolves_under_data_dir(tmp_path) -> None:
    from sigforge.layer1_data.sources.trades.binance_ws import (
        stop_binance_trades_listener,
    )
    from sigforge.application.factor_engine import FactorEngine

    settings = SimpleNamespace(
        data_providers=SimpleNamespace(
            trades_feed=SimpleNamespace(
                enabled=True,
                ws_autostart=True,
                max_queue_size=50,
                window_sec=60,
                symbols=["BTC/USDT"],
            )
        )
    )
    app = SimpleNamespace(settings=settings, data_dir=tmp_path)
    engine = object.__new__(FactorEngine)
    engine._app = app
    engine._settings = settings
    store = engine._trades_store()
    assert store is not None
    assert store.path == tmp_path / "trades_timeseries.db"
    stop_binance_trades_listener(key="futures")
    await asyncio.sleep(0.05)
