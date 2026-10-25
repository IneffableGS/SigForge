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
    unit, n = timeframe[-1:], timeframe[:-1]
    if unit not in ("h", "d") or not n.isdigit():
        raise ValueError("timeframe must be hourly or daily (e.g. 4h, 1d)")
    return int(n) * (24 if unit == "d" else 1) * 3600 * 1000


def _span_label(timeframe: str, bars: int) -> str:
    return f"{int(timeframe[:-1]) * bars}{timeframe[-1]}"


def factor_ids_for(timeframe: str) -> tuple[str, str, str]:
    """(1-bar return, 6-bar return, 7-close volatility) ids for a timeframe.

    4h keeps the Phase 10 ids (ret_4h, ret_24h, vol_24h); 1h gives ret_1h,
    ret_6h, vol_6h and 1d gives ret_1d, ret_6d, vol_6d.
    """
    _bar_ms(timeframe)
    six = _span_label(timeframe, 6)
    return (f"ret_{timeframe}", f"ret_{six}", f"vol_{six}")


def factors_from_known_closes(closes: list[float], *, timeframe: str = "4h") -> dict[str, float]:
    """PIT factors from closes of bars fully closed before the target ts.

    Requires >= 7 closes for all three factors; fewer -> fewer factors (never
    fabricated). With 4h bars: ret_4h = last/last-1 - 1; ret_24h =
    last/last-7 - 1; vol_24h = stdev of last 7 closes (normalized by mean).
    Other timeframes use the same bar counts under ``factor_ids_for`` names.
    """
    ret_1, ret_6, vol_6 = factor_ids_for(timeframe)
    out: dict[str, float] = {}
    if len(closes) >= 2:
        out[ret_1] = closes[-1] / closes[-2] - 1.0
    if len(closes) >= 7:
        out[ret_6] = closes[-1] / closes[-7] - 1.0
        window = closes[-7:]
        mean = sum(window) / len(window)
        if mean:
            out[vol_6] = statistics.stdev(window) / mean
    return out


def forward_from_closes(prev_close: float, close: float) -> float:
    """(ts, ts+4h] realized return: close(ts) / close(ts-4h) - 1."""
    return close / prev_close - 1.0


def _write_rows(factor_store, factor_rows: list[tuple], forward_rows: list[tuple]) -> None:
    """One transaction per symbol when the store supports it, row-wise otherwise."""
    if hasattr(factor_store, "upsert_many"):
        factor_store.upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)
        return
    by_key: dict[tuple, dict[str, float]] = {}
    for ts, ex, sym, fid, value, _tier in factor_rows:
        by_key.setdefault((ts, ex, sym), {})[fid] = value
    for (ts, ex, sym), factors in by_key.items():
        factor_store.upsert_factors(ts=ts, exchange=ex, symbol=sym, factors=factors, tier="backfill")
    for ts, ex, sym, horizon, ret in forward_rows:
        factor_store.upsert_forward_returns(ts=ts, exchange=ex, symbol=sym, returns={horizon: ret})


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
    _bar_ms(timeframe)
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
        closes = [float(b["close"]) for b in bars]
        factor_rows: list[tuple] = []
        forward_rows: list[tuple] = []
        for i, bar in enumerate(bars):
            ts = bar["ts"]
            # PIT-1: closes of bars fully closed at ts (start <= ts - 4h). The
            # factors read at most the last 7 of them, so only those are passed
            # (the full prefix made the build quadratic in history length).
            known_closes = closes[max(0, i - 7):i]
            factors = factors_from_known_closes(known_closes, timeframe=timeframe)
            if factors:
                factor_rows.extend((ts, exchange, symbol, fid, float(v), "backfill") for fid, v in factors.items())
                factor_ts += 1
            # PIT-2 / ALIGN-1: forward needs previous closed bar (ts - 4h)
            if i >= 1:
                fwd = forward_from_closes(closes[i - 1], closes[i])
                forward_rows.append((ts, exchange, symbol, timeframe, float(fwd)))
                forward_ts += 1
            else:
                violations.append(f"forward_missing_prev:{symbol}:{ts}")
        _write_rows(factor_store, factor_rows, forward_rows)
        per_symbol[symbol] = {"bars": n, "factor_ts": factor_ts, "forward_ts": forward_ts,
                              "skipped_missing": 0}
        total_ts += factor_ts
        total_forward += forward_ts

    return {
        "universe_version": universe.get("universe_version"),
        "fingerprint": universe.get("fingerprint"),
        "exchange": exchange,
        "timeframe": timeframe,
        "horizon": timeframe,
        "factors": list(factor_ids_for(timeframe)),
        "symbols_with_data": sum(1 for s in per_symbol.values() if s["bars"] > 0),
        "symbols_total": len(per_symbol),
        "total_factor_ts": total_ts,
        "total_forward_ts": total_forward,
        "per_symbol": per_symbol,
        "pit_violations": violations,
        "execution_ts": datetime.now(timezone.utc).isoformat(),
    }
