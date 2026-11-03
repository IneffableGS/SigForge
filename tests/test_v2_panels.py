"""Universe v2 factor panels: timeframe-aware factors, incremental fetch, accumulation."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.panel import factor_ids_for, factors_from_known_closes
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_factor.universe_factor_panels import (
    INITIAL_BARS,
    OVERLAP_BARS,
    accumulate,
    bars_to_fetch,
    panel_db_path,
)

NOW = datetime(2026, 10, 25, 15, 30, tzinfo=timezone.utc)
SYMBOLS = ["BTC/USDT", "ETH/USDT"]


def test_factor_ids_keep_the_4h_names() -> None:
    assert factor_ids_for("4h") == ("ret_4h", "ret_24h", "vol_24h")
    assert factor_ids_for("1h") == ("ret_1h", "ret_6h", "vol_6h")
    assert factor_ids_for("1d") == ("ret_1d", "ret_6d", "vol_6d")
    with pytest.raises(ValueError):
        factor_ids_for("15m")
    closes = [100.0, 101.0, 102.0, 101.0, 103.0, 104.0, 105.0]
    assert factors_from_known_closes(closes) == factors_from_known_closes(closes, timeframe="4h")
    assert set(factors_from_known_closes(closes, timeframe="1d")) == {"ret_1d", "ret_6d", "vol_6d"}


def test_bars_to_fetch_initial_and_incremental() -> None:
    assert bars_to_fetch({"BTC/USDT": None}, "1h", now=NOW) == INITIAL_BARS["1h"]
    # last closed 1h bar at NOW starts 14:00; newest stored 10:00 -> 4 missing bars
    newest = {"BTC/USDT": "2026-10-25T10:00:00+00:00", "ETH/USDT": "2026-10-25T14:00:00+00:00"}
    assert bars_to_fetch(newest, "1h", now=NOW) == 4 + 1 + OVERLAP_BARS
    up_to_date = {s: "2026-10-25T14:00:00+00:00" for s in SYMBOLS}
    assert bars_to_fetch(up_to_date, "1h", now=NOW) == 1 + OVERLAP_BARS
    long_ago = {s: "2020-01-01T00:00:00+00:00" for s in SYMBOLS}
    assert bars_to_fetch(long_ago, "4h", now=NOW) == INITIAL_BARS["4h"]


def _seed_universe(data_dir: Path) -> None:
    (data_dir / "universe").mkdir(parents=True)
    (data_dir / "universe" / "binance_spot_v2.json").write_text(json.dumps({
        "universe_version": "binance_spot_v2", "fingerprint": "fp-v2", "exchange": "binance",
        "testnet": False, "market_type": "spot", "symbols": SYMBOLS,
    }), encoding="utf-8")


def _fake_backfill(calls: list[dict]):
    def backfill(store: OhlcvHistoryStore, *, universe, market_type, testnet, timeframe,
                 target_bars, end_cutoff_iso):
        calls.append({"timeframe": timeframe, "target_bars": target_bars})
        if timeframe == "1d":
            raise RuntimeError("venue down")
        step = timedelta(hours=1 if timeframe == "1h" else 4)
        start = NOW.replace(minute=0) - step * 30
        rows = [
            {"ts": (start + step * i).isoformat(), "exchange": "binance", "symbol": s,
             "timeframe": timeframe, "open": 1, "high": 1, "low": 1, "close": 100 + i + k,
             "volume": 1, "source": "fake", "market_type": market_type,
             "universe_version": universe["universe_version"]}
            for k, s in enumerate(universe["symbols"]) for i in range(30)
        ]
        return {"rows_written": store.upsert_bars(rows)}
    return backfill


def test_accumulate_builds_panels_and_isolates_failures(tmp_path: Path) -> None:
    _seed_universe(tmp_path)
    calls: list[dict] = []
    report = accumulate(tmp_path, now=NOW, backfill=_fake_backfill(calls))
    tf = report["timeframes"]
    assert report["universe_version"] == "binance_spot_v2" and report["fingerprint"] == "fp-v2"
    assert tf["4h"]["ok"] and tf["1h"]["ok"]
    assert tf["1d"] == {"timeframe": "1d", "ok": False, "error": "RuntimeError: venue down"}
    assert tf["1h"]["factors"] == ["ret_1h", "ret_6h", "vol_6h"]
    assert tf["4h"]["symbols_with_data"] == 2 and tf["4h"]["pit_violations"] == 2  # first bar has no prev
    ts, panel = FactorPanelStore(panel_db_path(tmp_path, "1h")).load_latest_panel(exchange="binance")
    assert ts is not None and set(panel) == set(SYMBOLS) and "ret_6h" in panel["BTC/USDT"]

    # Second run only fetches what is missing since the newest stored bar.
    calls.clear()
    accumulate(tmp_path, now=NOW, timeframes=("1h",), backfill=_fake_backfill(calls))
    assert calls[0]["target_bars"] < INITIAL_BARS["1h"]


def test_accumulate_requires_the_v2_contract(tmp_path: Path) -> None:
    (tmp_path / "universe").mkdir()
    (tmp_path / "universe" / "binance_spot_v2.json").write_text(
        json.dumps({"universe_version": "binance_spot_v1"}), encoding="utf-8")
    with pytest.raises(ValueError):
        accumulate(tmp_path, now=NOW, backfill=_fake_backfill([]))
