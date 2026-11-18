from __future__ import annotations

import asyncio
import json

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinalyze.client import CoinalyzeClient
from sigforge.layer1_data.sources.coinalyze.symbols import coinalyze_binance_symbol
from sigforge.layer1_data.sources.derivatives_stack import DerivativesStackSource
from sigforge.layer1_data.sources.liquidation.binance_ws import (
    _consume_binance_force_orders,
    _parse_force_order_message,
)
from sigforge.layer1_data.sources.liquidation.merge import pick_liquidation_payload
from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore


def test_coinalyze_symbol_mapping():
    assert coinalyze_binance_symbol("BTC/USDT") == "BTCUSDT_PERP.A"
    assert coinalyze_binance_symbol("SOL/USDT:USDT") == "SOLUSDT_PERP.A"


def test_coinalyze_client_url_path():
    client = CoinalyzeClient("test-key")
    url = f"{client._base_url}/{'/liquidation-history'.lstrip('/')}"
    assert url == "https://api.coinalyze.net/v1/liquidation-history"


def test_parse_binance_force_order_message():
    raw = json.dumps(
        {
            "e": "forceOrder",
            "E": 1_700_000_000_000,
            "o": {
                "s": "BTCUSDT",
                "S": "SELL",
                "q": "0.01",
                "p": "50000",
                "ap": "50000",
                "z": "0.01",
                "T": 1_700_000_000_000,
            },
        }
    )
    parsed = _parse_force_order_message(raw)
    assert parsed == ("BTCUSDT", "SELL", 500.0, 1_700_000_000_000)


def test_rollup_store_24h(tmp_path):
    import time

    now_ms = int(time.time() * 1000)
    store = LiquidationRollupStore(tmp_path / "liq.db")
    store.record_event(symbol="BTCUSDT", side="SELL", notional_usd=1000.0, event_ts_ms=now_ms)
    store.record_event(symbol="BTCUSDT", side="BUY", notional_usd=400.0, event_ts_ms=now_ms + 100)
    rollup = store.rollup_24h("BTC/USDT")
    assert rollup["liquidation_long_usd"] == 1000.0
    assert rollup["liquidation_short_usd"] == 400.0
    assert rollup["liquidation_24h_usd"] == 1400.0


def test_pick_liquidation_priority():
    picked = pick_liquidation_payload(
        [
            {"source": "coinalyze_derivatives", "liquidation_24h_usd": 100.0},
            {
                "source": "binance_liquidation_rollup",
                "liquidation_24h_usd": 200.0,
                "liquidation_long_usd": 120.0,
                "liquidation_short_usd": 80.0,
            },
        ]
    )
    assert picked is not None
    assert picked["source"] == "binance_liquidation_rollup"
    assert picked["liquidation_24h_usd"] == 200.0


@pytest.mark.asyncio
async def test_stack_uses_coinalyze_liquidation(monkeypatch, tmp_path):
    async def fake_binance_fetch(query):
        return {
            "status": "available",
            "long_short_ratio": 1.1,
            "source": "binance_derivatives",
        }

    async def fake_coinalyze_fetch(query):
        return {
            "status": "available",
            "source": "coinalyze_derivatives",
            "liquidation_24h_usd": 1_500_000.0,
            "liquidation_long_usd": 900_000.0,
            "liquidation_short_usd": 600_000.0,
            "liquidation_heatmap_bias": "long_cascade_risk",
        }

    async def fake_rollup_fetch(query):
        return {"status": "fetch_failed", "source": "binance_liquidation_rollup"}

    async def fake_xoomar_fetch(query):
        return {
            "status": "available",
            "source": "xoomar_market_liquidation",
            "scope": "market_wide",
            "liquidation_24h_usd": 9_000_000_000.0,
            "liquidation_long_usd": 5_000_000_000.0,
            "liquidation_short_usd": 4_000_000_000.0,
        }

    stack = DerivativesStackSource(
        "",
        coinglass_enabled=False,
        coinalyze_api_key="fake",
        binance_rollup_db_path=str(tmp_path / "liq.db"),
        binance_ws_autostart=False,
    )
    monkeypatch.setattr(stack._binance, "fetch", fake_binance_fetch)
    monkeypatch.setattr(stack._coinalyze, "fetch", fake_coinalyze_fetch)
    monkeypatch.setattr(stack._binance_rollup, "fetch", fake_rollup_fetch)
    monkeypatch.setattr(stack._xoomar, "fetch", fake_xoomar_fetch)

    payload = await stack.fetch(DataQuery(symbol="SOL/USDT", kind=DataKind.DERIVATIVES))
    assert payload["liquidation_24h_usd"] == 1_500_000.0
    assert payload["long_short_ratio"] == 1.1
    assert payload.get("market_liquidation_24h_usd") == 9_000_000_000.0
    assert "coinalyze_derivatives" in payload["source"]


@pytest.mark.asyncio
async def test_force_order_listener_logs_the_error_type_and_the_downtime(caplog, tmp_path):
    from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

    store = LiquidationRollupStore(str(tmp_path / "liq.db"))
    attempts = []
    message = json.dumps({"e": "forceOrder", "E": 1, "o": {"s": "BTCUSDT", "S": "SELL", "q": "1", "p": "100",
                                                           "ap": "100", "z": "1", "T": 1_000}})

    class _WS:
        def __init__(self):
            self.sent = False

        async def recv(self):
            if self.sent:
                raise asyncio.CancelledError
            self.sent = True
            return message

    async def connect(url):
        attempts.append(url)
        if len(attempts) < 3:
            raise TimeoutError  # str() is empty: the type must be logged
        return _WS()

    async def no_sleep(_s):
        return None

    with caplog.at_level("WARNING"), pytest.raises(asyncio.CancelledError):
        await _consume_binance_force_orders(store, connect=connect, sleep=no_sleep)
    text = caplog.text
    assert text.count("disconnected: TimeoutError") == 2
    assert "retry in 1s" in text and "retry in 2s" in text
    assert text.count("reconnected after") == 1


def _fill(store, *, start_ms: int, end_ms: int, every_ms: int, symbol: str = "BTCUSDT") -> None:
    for t in range(start_ms, end_ms, every_ms):
        store.record_event(symbol=symbol, side="SELL", notional_usd=1000.0, event_ts_ms=t)


def test_coverage_counts_silences_longer_than_15_minutes(tmp_path):
    import time

    from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

    now = int(time.time() * 1000)
    full = LiquidationRollupStore(tmp_path / "full.db")
    _fill(full, start_ms=now - 86_400_000 + 60_000, end_ms=now, every_ms=5 * 60_000)
    assert full.coverage_24h(now_ms=now) == 1.0
    gap = LiquidationRollupStore(tmp_path / "gap.db")
    _fill(gap, start_ms=now - 86_400_000 + 60_000, end_ms=now - 4 * 3_600_000, every_ms=5 * 60_000)
    _fill(gap, start_ms=now - 3_600_000, end_ms=now, every_ms=5 * 60_000)  # a 3 h outage
    assert 0.85 < gap.coverage_24h(now_ms=now) < 0.88
    burst = LiquidationRollupStore(tmp_path / "burst.db")  # filled only during a 30 s analyze run
    _fill(burst, start_ms=now - 60_000, end_ms=now - 30_000, every_ms=1000)
    assert burst.coverage_24h(now_ms=now) < 0.02


@pytest.mark.asyncio
async def test_rollup_with_insufficient_coverage_yields_to_other_sources(tmp_path):
    import time

    from sigforge.layer1_data.sources.liquidation.binance_rollup import BinanceLiquidationRollupSource
    from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

    now = int(time.time() * 1000)
    short_lived = tmp_path / "short.db"
    _fill(LiquidationRollupStore(short_lived), start_ms=now - 60_000, end_ms=now - 30_000, every_ms=1000)
    out = await BinanceLiquidationRollupSource(db_path=str(short_lived)).fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert out["status"] == "fetch_failed" and out["reason"] == "insufficient_coverage"
    # pick_liquidation_payload then falls through to the next source with USD
    coinalyze = {"source": "coinalyze_derivatives", "liquidation_24h_usd": 5e6,
                 "liquidation_long_usd": 3e6, "liquidation_short_usd": 2e6}
    assert pick_liquidation_payload([out, coinalyze]) is coinalyze

    collector = tmp_path / "collector.db"
    _fill(LiquidationRollupStore(collector), start_ms=now - 86_400_000 + 60_000, end_ms=now, every_ms=5 * 60_000)
    ok = await BinanceLiquidationRollupSource(db_path=str(collector)).fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert ok["status"] == "available" and ok["window_coverage"] == 1.0
    assert ok["liquidation_long_usd"] == pytest.approx(1000.0 * 288, rel=0.01)


def test_kept_history_does_not_change_the_24h_rollup(tmp_path):
    import time

    from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

    now = int(time.time() * 1000)
    store = LiquidationRollupStore(tmp_path / "kept.db", retention_ms=None)
    store.record_event(symbol="BTCUSDT", side="SELL", notional_usd=5e6, event_ts_ms=now - 3 * 86_400_000)
    store.record_event(symbol="BTCUSDT", side="SELL", notional_usd=1e3, event_ts_ms=now - 60_000)
    out = store.rollup_24h("BTC/USDT")
    assert out["event_count"] == 1 and out["liquidation_24h_usd"] == 1e3
    import sqlite3
    with sqlite3.connect(tmp_path / "kept.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM liquidation_events").fetchone()[0] == 2  # history kept
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='idx_liq_ts'").fetchone()


@pytest.mark.asyncio
async def test_listener_passes_the_retention_to_its_store(tmp_path, monkeypatch):
    import sigforge.layer1_data.sources.liquidation.binance_ws as ws

    seen = {}

    async def fake_consume(store, **_):
        seen["retention"] = store._retention_ms

    monkeypatch.setattr(ws, "_consume_binance_force_orders", fake_consume)
    monkeypatch.setattr(ws, "_listener_task", None)
    task = ws.ensure_binance_liquidation_listener(db_path=str(tmp_path / "l.db"), retention_ms=None)
    await task
    assert seen == {"retention": None}


@pytest.mark.asyncio
async def test_stack_clears_binance_degraded_when_coinalyze_supplies_liquidation(tmp_path, monkeypatch):
    async def fake_binance_fetch(query):
        return {
            "status": "degraded",
            "long_short_ratio": 1.8,
            "liquidation_24h_usd": None,
            "liquidation_heatmap_bias": "short_squeeze_risk",
            "source": "binance_derivatives",
        }

    async def fake_coinalyze_fetch(query):
        return {
            "status": "available",
            "source": "coinalyze_derivatives",
            "liquidation_24h_usd": 12_000_000.0,
            "liquidation_long_usd": 7_000_000.0,
            "liquidation_short_usd": 5_000_000.0,
        }

    async def fake_rollup_fetch(query):
        return {"status": "fetch_failed", "source": "binance_liquidation_rollup"}

    stack = DerivativesStackSource(
        "",
        coinglass_enabled=False,
        coinalyze_api_key="fake",
        binance_rollup_db_path=str(tmp_path / "liq.db"),
        binance_ws_autostart=False,
        xoomar_enabled=False,
    )
    monkeypatch.setattr(stack._binance, "fetch", fake_binance_fetch)
    monkeypatch.setattr(stack._coinalyze, "fetch", fake_coinalyze_fetch)
    monkeypatch.setattr(stack._binance_rollup, "fetch", fake_rollup_fetch)

    payload = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert payload["status"] == "available"
    assert payload["liquidation_24h_usd"] == 12_000_000.0

