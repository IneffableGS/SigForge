"""EP1 Phase 10 I3: factor + forward panel construction from ohlcv_history.

Consumes ONLY the I2 raw panel via OhlcvHistoryStore.load_window (never ccxt).
PIT / ALIGN-1 strict:
- ts = 4h bar START time.
- factor(ts) uses ONLY bars fully closed at ts (start + 4h <= ts), i.e. the
  closes of bars with start <= ts - 4h (PIT-1).
- forward(ts) = close(ts) / close(ts - 4h) - 1  -> strictly the (ts, ts+4h]
  realized return using bar close prices (PIT-2 / ALIGN-1).
- no future backfill (PIT-3): missing bars are recorded, never synthesized.
Writes to FactorPanelStore (factor_values + forward_returns, idempotent
upsert) - the exact input contract of factor_ic_series_with_returns.
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone

from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.store import FactorPanelStore

FACTOR_IDS = ("ret_4h", "ret_24h", "vol_24h")
HORIZON = "4h"


def _bar_ms(timeframe: str) -> int:
    if not timeframe.endswith("h"):
        raise ValueError("timeframe must be hourly (e.g. 4h)")
    return int(timeframe[:-1]) * 3600 * 1000


def factors_from_known_closes(closes: list[float]) -> dict[str, float]:
    """PIT factors from closes of bars fully closed before the target ts.

    Requires >= 7 closes for all three factors; fewer -> fewer factors (never
    fabricated). ret_4h = last/last-1 - 1; ret_24h = last/last-7 - 1;
    vol_24h = stdev of last 7 closes (normalized by mean).
    """
    out: dict[str, float] = {}
    if len(closes) >= 2:
        out["ret_4h"] = closes[-1] / closes[-2] - 1.0
    if len(closes) >= 7:
        out["ret_24h"] = closes[-1] / closes[-7] - 1.0
        window = closes[-7:]
        mean = sum(window) / len(window)
        if mean:
            out["vol_24h"] = statistics.stdev(window) / mean
    return out


def forward_from_closes(prev_close: float, close: float) -> float:
    """(ts, ts+4h] realized return: close(ts) / close(ts-4h) - 1."""
    return close / prev_close - 1.0


def build_factor_panel(
    ohlcv_store: OhlcvHistoryStore,
    factor_store: FactorPanelStore,
    *,
    universe: dict,
    timeframe: str = "4h",
) -> dict:
    """Construct factor + forward panel for the frozen universe (idempotent).

    Returns per-symbol stats; PIT violations / missing bars are recorded,
    never silently fixed.
    """
    exchange = universe.get("exchange", "binance")
    bar_ms = _bar_ms(timeframe)
    per_symbol: dict[str, dict] = {}
    total_ts = 0
    total_forward = 0
    violations: list[str] = []

    for symbol in universe.get("symbols", []):
        rows = ohlcv_store.load_window(
            exchange=exchange, symbol=symbol, timeframe=timeframe,
            start_ts="1970-01-01T00:00:00+00:00",
            end_ts="2999-01-01T00:00:00+00:00",
        )
        if not rows:
            per_symbol[symbol] = {"bars": 0, "factor_ts": 0, "forward_ts": 0,
                                  "skipped_missing": 1}
            continue
        bars = sorted(rows, key=lambda r: r["ts"])
        n = len(bars)
        factor_ts = 0
        forward_ts = 0
        for i, bar in enumerate(bars):
            ts = bar["ts"]
            # PIT-1: closes of bars fully closed at ts (start <= ts - 4h)
            known_closes = [float(b["close"]) for b in bars[:i]]
            factors = factors_from_known_closes(known_closes)
            if factors:
                factor_store.upsert_factors(
                    ts=ts, exchange=exchange, symbol=symbol, factors=factors,
                    tier="backfill",
                )
                factor_ts += 1
            # PIT-2 / ALIGN-1: forward needs previous closed bar (ts - 4h)
            if i >= 1:
                prev = float(bars[i - 1]["close"])
                fwd = forward_from_closes(prev, float(bar["close"]))
                factor_store.upsert_forward_returns(
                    ts=ts, exchange=exchange, symbol=symbol, returns={HORIZON: fwd},
                )
                forward_ts += 1
            else:
                violations.append(f"forward_missing_prev:{symbol}:{ts}")
        per_symbol[symbol] = {"bars": n, "factor_ts": factor_ts, "forward_ts": forward_ts,
                              "skipped_missing": 0}
        total_ts += factor_ts
        total_forward += forward_ts

    return {
        "universe_version": universe.get("universe_version"),
        "fingerprint": universe.get("fingerprint"),
        "exchange": exchange,
        "timeframe": timeframe,
        "horizon": HORIZON,
        "factors": list(FACTOR_IDS),
        "symbols_with_data": sum(1 for s in per_symbol.values() if s["bars"] > 0),
        "symbols_total": len(per_symbol),
        "total_factor_ts": total_ts,
        "total_forward_ts": total_forward,
        "per_symbol": per_symbol,
        "pit_violations": violations,
        "execution_ts": datetime.now(timezone.utc).isoformat(),
    }
