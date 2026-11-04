"""Universe v2 factor panels: timeframe-aware factors, incremental fetch, accumulation."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import ccxt
import pytest

from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.panel import factor_ids_for, factors_from_known_closes
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_factor.universe_factor_panels import (
    INITIAL_BARS,
    NETWORK_RETRY_DELAYS_S,
    OVERLAP_BARS,
    accumulate,
    bars_to_fetch,
    panel_db_path,
    panel_freshness,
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


def _flaky_backfill(failures: int, calls: list[str]):
    """Raise a ccxt network error ``failures`` times per timeframe, then behave like the fake backfill."""
    ok = _fake_backfill([])
    seen: dict[str, int] = {}

    def backfill(store: OhlcvHistoryStore, **kwargs):
        timeframe = kwargs["timeframe"]
        calls.append(timeframe)
        seen[timeframe] = seen.get(timeframe, 0) + 1
        if seen[timeframe] <= failures:
            raise ccxt.NetworkError("binance GET https://api.binance.com/api/v3/exchangeInfo")
        return ok(store, **kwargs)
    return backfill


def test_accumulate_retries_a_transient_network_error(tmp_path: Path) -> None:
    # 2026-11-03: one NetworkError on exchangeInfo dropped the whole 4h update until the next run 12 h later.
    _seed_universe(tmp_path)
    calls: list[str] = []
    delays: list[float] = []
    report = accumulate(tmp_path, now=NOW, timeframes=("4h",), backfill=_flaky_backfill(2, calls),
                        sleep=delays.append)
    row = report["timeframes"]["4h"]
    assert row["ok"] and row["attempts"] == 3
    assert calls == ["4h", "4h", "4h"] and delays == list(NETWORK_RETRY_DELAYS_S)


def test_accumulate_reports_a_persistent_network_error_after_the_retries(tmp_path: Path) -> None:
    _seed_universe(tmp_path)
    calls: list[str] = []
    report = accumulate(tmp_path, now=NOW, timeframes=("4h",), backfill=_flaky_backfill(99, calls),
                        sleep=lambda _s: None)
    row = report["timeframes"]["4h"]
    assert not row["ok"] and row["error"].startswith("NetworkError: ")
    assert row["attempts"] == len(NETWORK_RETRY_DELAYS_S) + 1 == len(calls)


def test_panel_freshness_flags_a_stalled_panel(tmp_path: Path) -> None:
    # 2026-11-03: the 4h and 4h-derivative panels sat at 2026-10-28T00:00 while the run itself reported ok rows.
    def seed(name: str, ts: datetime) -> None:
        FactorPanelStore(tmp_path / "panels_v2" / name).upsert_factors(
            ts=ts.isoformat(), exchange="binance", symbol="BTC/USDT", factors={"x": 1.0})

    seed("factor_panel_v2_1h.db", NOW - timedelta(hours=2))
    seed("factor_panel_v2_4h.db", NOW - timedelta(days=6))
    seed("factor_panel_v2_1d.db", NOW - timedelta(hours=40))
    fresh = panel_freshness(tmp_path, now=NOW)
    assert not fresh["1h"]["stale"] and fresh["1h"]["age_h"] == 2.0
    assert fresh["4h"]["stale"] and fresh["4h"]["newest_ts"] == (NOW - timedelta(days=6)).isoformat()
    assert not fresh["1d"]["stale"]
    assert fresh["4h_deriv"] == {"newest_ts": None, "age_h": None, "stale": True}  # never built


def test_accumulate_requires_the_v2_contract(tmp_path: Path) -> None:
    (tmp_path / "universe").mkdir()
    (tmp_path / "universe" / "binance_spot_v2.json").write_text(
        json.dumps({"universe_version": "binance_spot_v1"}), encoding="utf-8")
    with pytest.raises(ValueError):
        accumulate(tmp_path, now=NOW, backfill=_fake_backfill([]))
