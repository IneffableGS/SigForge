"""Regime state board: current market structure per symbol and timeframe (advisory).

Uses the canonical ``RegimeEngineV3`` (trending / ranging / high_volatility from
MA20-vs-MA50 distance and the 14-bar mean range) on the universe v2 bars stored
by ``layer2_factor.universe_factor_panels`` - local data, no network. Each row carries the
engine's class probabilities, the indicator values it used, a direction for a
trend (MA20 above / below MA50) and the invalidation condition implied by the
engine's own thresholds, with the distance to it.

Fewer than ``WARMUP_BARS`` closed bars is ``WARMUP``: the engine would return
"ranging" for an empty or short window, which is not a finding. A board row is
research context only; it never forms an intent or authorizes anything.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.universe_factor_panels import OHLCV_DB, PANEL_DIR, TIMEFRAMES, load_universe
from sigforge.layer2_forecast import regime_engine_v3 as engine

WARMUP_BARS = engine.WARMUP_BARS
WINDOW_BARS = 120
STATE_WARMUP = "WARMUP"
# A board older than two bars of its timeframe is stale.
_STALE_BARS = 2
_BAR_S = {"1h": 3600, "4h": 4 * 3600, "1d": 86400}


def assess_bars(symbol: str, bars: list[dict]) -> dict[str, Any]:
    """One board row from closed bars (oldest first)."""
    last_ts = bars[-1]["ts"] if bars else None
    ohlcv = [
        OHLCVBar(timestamp=int(datetime.fromisoformat(b["ts"]).timestamp() * 1000), open=b["open"],
                 high=b["high"], low=b["low"], close=b["close"], volume=b["volume"])
        for b in bars[-WINDOW_BARS:]
    ]
    described = engine.describe_state(MarketSnapshot(symbol=symbol, ohlcv=ohlcv))
    if described is None:
        return {"symbol": symbol, "state": STATE_WARMUP, "bars": len(bars), "required_bars": WARMUP_BARS,
                "last_bar_ts": last_ts, "reason": f"{len(bars)} of {WARMUP_BARS} bars"}
    return {"symbol": symbol, **described, "bars": len(bars), "last_bar_ts": last_ts}


def regime_board(data_dir: str | Path, timeframe: str = "4h", *, now: datetime | None = None) -> dict[str, Any]:
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"timeframe must be one of {TIMEFRAMES}")
    now = now or datetime.now(timezone.utc)
    data_dir = Path(data_dir)
    base = {"timeframe": timeframe, "generated_at": now.isoformat(), "authority": "RESEARCH_CONTEXT_ONLY",
            "engine": "regime_engine_v3", "thresholds": {"trend_gap": engine._TREND_THRESHOLD,
                                                       "volatility": engine._VOL_THRESHOLD}}
    db = data_dir / PANEL_DIR / OHLCV_DB
    try:
        universe = load_universe(data_dir)
    except (OSError, ValueError) as exc:
        return {**base, "available": False, "reason": f"universe v2 contract unavailable: {exc}", "rows": []}
    if not db.is_file():
        return {**base, "available": False, "reason": "no v2 bars yet (run accumulate_factor_panels.py)",
                "rows": []}
    store = OhlcvHistoryStore(db)
    rows = []
    for symbol in universe.get("symbols", []):
        bars = store.load_window(exchange=universe.get("exchange", "binance"), symbol=symbol,
                                 timeframe=timeframe, start_ts="1970-01-01T00:00:00+00:00",
                                 end_ts="2999-01-01T00:00:00+00:00")
        rows.append(assess_bars(symbol, sorted(bars, key=lambda b: b["ts"])))
    newest = max((r["last_bar_ts"] for r in rows if r.get("last_bar_ts")), default=None)
    stale = newest is None or (
        now - datetime.fromisoformat(newest)).total_seconds() > (_STALE_BARS + 1) * _BAR_S[timeframe]
    counts: dict[str, int] = {}
    for r in rows:
        key = r["state"] if r["state"] != "trending" else f"trending_{r['direction']}"
        counts[key] = counts.get(key, 0) + 1
    return {**base, "available": True, "universe_version": universe.get("universe_version"),
            "newest_bar_ts": newest, "stale": stale, "counts": counts, "rows": rows}
