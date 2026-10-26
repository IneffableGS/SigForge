"""OI-36: Bybit allLiquidation events in the stream collector (side convention, kept history)."""

import importlib.util
import json
import sqlite3
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "run_market_streams.py"


def _load():
    spec = importlib.util.spec_from_file_location("run_market_streams_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bybit_position_side_maps_to_the_forceorder_order_side():
    mod = _load()
    raw = json.dumps({"topic": "allLiquidation.BTCUSDT", "type": "snapshot", "ts": 1, "data": [
        {"T": 1_000, "s": "BTCUSDT", "S": "Buy", "v": "0.5", "p": "80000"},   # a long was liquidated
        {"T": 2_000, "s": "BTCUSDT", "S": "Sell", "v": "1", "p": "81000"},    # a short was liquidated
        {"T": 3_000, "s": "BTCUSDT", "S": "?", "v": "1", "p": "1"}]})
    assert mod.parse_bybit_liquidations(raw) == [
        {"symbol": "BTCUSDT", "side": "SELL", "notional_usd": 40000.0, "event_ts_ms": 1_000},
        {"symbol": "BTCUSDT", "side": "BUY", "notional_usd": 81000.0, "event_ts_ms": 2_000}]
    assert mod.parse_bybit_liquidations(json.dumps({"op": "pong"})) == []
    assert mod.parse_bybit_liquidations("not json") == []


def test_research_store_keeps_old_events(tmp_path):
    from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

    kept = LiquidationRollupStore(tmp_path / "bybit.db", retention_ms=None)
    kept.record_event(symbol="BTCUSDT", side="SELL", notional_usd=1.0, event_ts_ms=1_000)  # 1970: very old
    kept.record_event(symbol="BTCUSDT", side="SELL", notional_usd=1.0, event_ts_ms=2_000)
    pruned = LiquidationRollupStore(tmp_path / "binance.db")
    pruned.record_event(symbol="BTCUSDT", side="SELL", notional_usd=1.0, event_ts_ms=1_000)
    pruned.record_event(symbol="BTCUSDT", side="SELL", notional_usd=1.0, event_ts_ms=2_000)
    count = lambda p: sqlite3.connect(p).execute("SELECT COUNT(*) FROM liquidation_events").fetchone()[0]
    assert count(tmp_path / "bybit.db") == 2 and count(tmp_path / "binance.db") == 0
