"""OI-34: the incremental 1h flow-panel build writes exactly what the frozen full build writes."""

import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer1_data.stream_accumulation import MarketStreamStore
from sigforge.layer2_factor.derivative_panels import FLOW_1H_DB, build_flow_panel
from sigforge.layer2_factor.flow_panel_incremental import (
    FULL_REBUILD_DAYS,
    STATE_FILE,
    build_flow_panel_incremental,
)
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_factor.universe_factor_panels import PANEL_DIR, panel_db_path

T0 = datetime(2026, 10, 24, tzinfo=timezone.utc)
SYMBOLS = ("BTC/USDT", "ETH/USDT")


def _add_hours(data_dir: Path, start_h: int, end_h: int) -> None:
    """Stream seconds and base-panel timestamps for hours [start_h, end_h)."""
    stream = MarketStreamStore(data_dir / "market_streams" / "stream_1s.db")
    base = FactorPanelStore(panel_db_path(data_dir, "1h"))
    rows = []
    for h in range(start_h, end_h):
        hour = int((T0 + timedelta(hours=h)).timestamp())
        for k, symbol in enumerate(SYMBOLS):
            if symbol == "ETH/USDT" and h % 5 == 3:
                continue  # an hour without stream data: fails the coverage rule
            for s in range(3600):
                rows.append({"symbol": symbol.replace("/", ""), "ts_s": hour + s, "bid": None, "bid_qty": None,
                             "ask": None, "ask_qty": None, "buy_qty": 1.0 + (s % 7) + k, "sell_qty": 2.0 + (h % 3),
                             "trades": 1, "high": None, "low": None})
    stream.upsert(rows)
    factor_rows, forward_rows = [], []
    for h in range(start_h + 1, end_h + 1):
        ts = (T0 + timedelta(hours=h)).isoformat()
        for symbol in SYMBOLS:
            factor_rows.append((ts, "binance", symbol, "ret_1h", 0.001 * h, "fast"))
            forward_rows.append((ts, "binance", symbol, "1h", 0.0001 * h))
    base.upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)


def _dump(db: Path) -> tuple[list, list]:
    with sqlite3.connect(db) as conn:
        return (sorted(conn.execute("SELECT ts, exchange, symbol, factor_id, value, tier FROM factor_values")),
                sorted(conn.execute("SELECT ts, exchange, symbol, horizon, return_pct FROM forward_returns")))


def test_incremental_build_matches_the_frozen_full_build(tmp_path):
    data = tmp_path / "data"
    _add_hours(data, 0, 60)
    first = build_flow_panel_incremental(data, now=T0 + timedelta(hours=61))
    assert first["mode"] == "full"
    assert (data / PANEL_DIR / STATE_FILE).is_file()

    _add_hours(data, 60, 72)
    second = build_flow_panel_incremental(data, now=T0 + timedelta(hours=73))
    assert second["mode"] == "incremental"
    # newest written ts is hour 60; the 48 h lookback starts at hour 12: hours 12..72
    assert second["timestamps"] == 61

    reference = tmp_path / "reference"
    shutil.copytree(data, reference)
    (reference / PANEL_DIR / FLOW_1H_DB).unlink()
    build_flow_panel(reference)
    assert _dump(data / PANEL_DIR / FLOW_1H_DB) == _dump(reference / PANEL_DIR / FLOW_1H_DB)
    factors, _ = _dump(data / PANEL_DIR / FLOW_1H_DB)
    assert {r[2] for r in factors} == set(SYMBOLS) and len(factors) > 100


def test_a_full_rebuild_runs_when_due_or_when_the_state_is_missing(tmp_path):
    data = tmp_path / "data"
    _add_hours(data, 0, 10)
    now = T0 + timedelta(hours=11)
    assert build_flow_panel_incremental(data, now=now)["mode"] == "full"
    assert build_flow_panel_incremental(data, now=now + timedelta(hours=12))["mode"] == "incremental"
    assert build_flow_panel_incremental(data, now=now + timedelta(days=FULL_REBUILD_DAYS))["mode"] == "full"
    (data / PANEL_DIR / STATE_FILE).unlink()
    assert build_flow_panel_incremental(data, now=now + timedelta(days=FULL_REBUILD_DAYS, hours=1))["mode"] == "full"


def test_no_stream_database_writes_nothing(tmp_path):
    assert build_flow_panel_incremental(tmp_path, now=T0)["rows"] == 0
