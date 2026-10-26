"""Regime state board: canonical engine per symbol, warm-up, invalidation, staleness."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.application.regime_board import STATE_WARMUP, WARMUP_BARS, assess_bars, regime_board
from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.universe_factor_panels import OHLCV_DB, PANEL_DIR

NOW = datetime(2026, 10, 25, 16, 0, tzinfo=timezone.utc)


def _bars(n: int, *, drift: float, swing: float, step_h: int = 4) -> list[dict]:
    start = NOW - timedelta(hours=step_h * n)
    out, price = [], 100.0
    for i in range(n):
        price *= 1 + drift + 0.002 * math.sin(i)
        out.append({"ts": (start + timedelta(hours=step_h * i)).isoformat(), "open": price,
                    "high": price * (1 + swing), "low": price * (1 - swing), "close": price, "volume": 1.0})
    return out


def test_warmup_is_not_a_label() -> None:
    row = assess_bars("BTC/USDT", _bars(WARMUP_BARS - 1, drift=0.0, swing=0.001))
    assert row["state"] == STATE_WARMUP and row["required_bars"] == WARMUP_BARS
    assert assess_bars("BTC/USDT", [])["state"] == STATE_WARMUP


def test_trend_direction_and_invalidation() -> None:
    up = assess_bars("BTC/USDT", _bars(100, drift=0.004, swing=0.002))
    assert up["state"] == "trending" and up["direction"] == "up"
    inv = up["invalidation"]
    assert inv["metric"] == "trend_gap" and inv["distance"] > 0 and "MA20 falls below MA50" in inv["condition"]
    down = assess_bars("BTC/USDT", _bars(100, drift=-0.004, swing=0.002))
    assert down["state"] == "trending" and down["direction"] == "down"


def test_high_volatility_and_ranging() -> None:
    wild = assess_bars("SOL/USDT", _bars(100, drift=0.0, swing=0.05))
    assert wild["state"] == "high_volatility" and wild["invalidation"]["metric"] == "volatility"
    calm = assess_bars("XRP/USDT", _bars(100, drift=0.0, swing=0.002))
    assert calm["state"] == "ranging" and calm["direction"] is None
    assert calm["invalidation"]["distance"] > 0


def _seed(data_dir: Path, symbols: dict[str, list[dict]]) -> None:
    (data_dir / "universe").mkdir(parents=True)
    (data_dir / "universe" / "binance_spot_v2.json").write_text(json.dumps({
        "universe_version": "binance_spot_v2", "exchange": "binance", "market_type": "spot",
        "testnet": False, "symbols": list(symbols)}), encoding="utf-8")
    (data_dir / PANEL_DIR).mkdir()
    store = OhlcvHistoryStore(data_dir / PANEL_DIR / OHLCV_DB)
    store.upsert_bars([{**b, "exchange": "binance", "symbol": s, "timeframe": "4h", "source": "t",
                        "market_type": "spot", "universe_version": "binance_spot_v2"}
                       for s, bars in symbols.items() for b in bars])


def test_board_over_the_v2_store(tmp_path: Path) -> None:
    _seed(tmp_path, {"BTC/USDT": _bars(100, drift=0.004, swing=0.002),
                     "ETH/USDT": _bars(10, drift=0.0, swing=0.002)})
    board = regime_board(tmp_path, "4h", now=NOW)
    assert board["available"] and board["authority"] == "RESEARCH_CONTEXT_ONLY"
    assert board["counts"] == {"trending_up": 1, STATE_WARMUP: 1}
    assert board["stale"] is False
    assert regime_board(tmp_path, "4h", now=NOW + timedelta(days=2))["stale"] is True
    assert regime_board(tmp_path / "none", "4h", now=NOW)["available"] is False
    with pytest.raises(ValueError):
        regime_board(tmp_path, "15m")


def test_api_route(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_paper_app

    _seed(tmp_path, {"BTC/USDT": _bars(100, drift=0.004, swing=0.002)})
    with TestClient(create_app(build_paper_app(data_dir=tmp_path, static_data=True), api_key="k")) as client:
        ok = client.get("/api/regime/board?timeframe=4h")
        bad = client.get("/api/regime/board?timeframe=5m")
    assert ok.status_code == 200 and ok.json()["rows"][0]["symbol"] == "BTC/USDT"
    assert bad.status_code == 422


def test_report_states_regime_and_invalidation() -> None:
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
    from sigforge.layer4_decision.reports.builder import _format_regime_state_line

    def snap(n: int) -> MarketSnapshot:
        bars = _bars(n, drift=0.004, swing=0.002)
        return MarketSnapshot(symbol="BTC/USDT", ohlcv=[
            OHLCVBar(timestamp=int(datetime.fromisoformat(b["ts"]).timestamp() * 1000), open=b["open"],
                     high=b["high"], low=b["low"], close=b["close"], volume=1.0) for b in bars])

    line = _format_regime_state_line(snap(100))
    assert line.startswith("市场状态: 趋势上行") and "失效条件" in line and "MA20 falls below MA50" in line
    assert _format_regime_state_line(snap(10)) == "市场状态: 预热中（10/60 根 K 线，不下结论）"
