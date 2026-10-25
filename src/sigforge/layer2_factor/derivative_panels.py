"""Point-in-time factor panels from the new information sources (OI-11 step 4).

Factors at the timestamps of the universe v2 panels, from data strictly
before each timestamp, with the forward return copied from the matching v2
spot panel (``factor_panel_v2_{tf}.db``):

* 4h panel (``factor_panel_v2_4h_deriv.db``), from data/derivatives_history.db
  (Binance USDT-M 5m series):
  - ``taker_4h``  = log(sum buyVol / sum sellVol) over the 48 5m points in [ts-4h, ts)
  - ``oiconf_4h`` = (OI(last point < ts) / OI(last point < ts-4h) - 1) * sign(ret_4h(ts))
  - ``funding``   = the last funding rate settled before ts
* 1h panel (``factor_panel_v2_1h_flow.db``), from the live stream collector
  (data/market_streams/stream_1s.db; filled gaps are not used, so a gappy
  hour simply fails the coverage rule):
  - ``flow_1h`` = (buy_qty - sell_qty) / (buy_qty + sell_qty) over [ts-1h, ts),
    only when at least ``MIN_FLOW_COVERAGE`` of the hour's seconds are covered.

Missing inputs give no value for that symbol/timestamp (never interpolated).
"""
from __future__ import annotations

import json
import math
import sqlite3
from bisect import bisect_left
from datetime import datetime
from pathlib import Path
from typing import Any

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_factor.v2_panels import PANEL_DIR, panel_db_path

DERIV_4H_DB = "factor_panel_v2_4h_deriv.db"
FLOW_1H_DB = "factor_panel_v2_1h_flow.db"
FIVE_MIN_MS = 300_000
MIN_FLOW_COVERAGE = 0.8
EXCHANGE = "binance"


def _pair(symbol: str) -> str:
    return symbol.replace("/", "")


def _ms(ts: str) -> int:
    return int(datetime.fromisoformat(ts).timestamp() * 1000)


def _series(conn: sqlite3.Connection, series: str, symbol: str) -> list[tuple[int, dict]]:
    return [(int(ts), json.loads(p)) for ts, p in conn.execute(
        "SELECT ts, payload FROM derivative_points WHERE series = ? AND symbol = ? AND period = '5m' ORDER BY ts",
        (series, symbol))]


def _last_before(points: list[tuple[int, Any]], keys: list[int], t_ms: int):
    i = bisect_left(keys, t_ms) - 1
    return points[i] if i >= 0 else None


def derivative_factors_at(ts: str, *, taker, oi, funding, ret_4h: float | None) -> dict[str, float]:
    """The three 4h factors at ``ts`` from sorted (ts_ms, payload) series."""
    t = _ms(ts)
    out: dict[str, float] = {}
    t_keys = [p[0] for p in taker]
    lo, hi = bisect_left(t_keys, t - 4 * 3_600_000), bisect_left(t_keys, t)
    window = taker[lo:hi]
    if len(window) >= 40:  # most of the 48 points
        buy = sum(float(p["buyVol"]) for _, p in window)
        sell = sum(float(p["sellVol"]) for _, p in window)
        if buy > 0 and sell > 0:
            out["taker_4h"] = math.log(buy / sell)
    o_keys = [p[0] for p in oi]
    now, before = _last_before(oi, o_keys, t), _last_before(oi, o_keys, t - 4 * 3_600_000)
    if now and before and now[0] >= t - 2 * FIVE_MIN_MS and ret_4h is not None and ret_4h != 0:
        a, b = float(now[1]["sumOpenInterest"]), float(before[1]["sumOpenInterest"])
        if b > 0:
            out["oiconf_4h"] = (a / b - 1.0) * (1.0 if ret_4h > 0 else -1.0)
    f_keys = [p[0] for p in funding]
    last = _last_before(funding, f_keys, t)
    if last and last[0] >= t - 9 * 3_600_000:  # funding settles every 8h
        out["funding"] = float(last[1])
    return out


def build_derivative_panel(data_dir: str | Path) -> dict[str, Any]:
    data_dir = Path(data_dir)
    base = FactorPanelStore(panel_db_path(data_dir, "4h"))
    out = FactorPanelStore(data_dir / PANEL_DIR / DERIV_4H_DB)
    stamps = base.list_timestamps(exchange=EXCHANGE, limit=1_000_000, ascending=True)
    db = data_dir / "derivatives_history.db"
    rows = 0
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        first = conn.execute("SELECT MIN(ts) FROM derivative_points").fetchone()[0]
        if first is None:
            return {"rows": 0}
        stamps = [s for s in stamps if _ms(s) >= first + 4 * 3_600_000]
        panels = {ts: base.load_panel(ts=ts, exchange=EXCHANGE) for ts in stamps}
        forwards = {ts: base.load_forward_returns(ts=ts, exchange=EXCHANGE, horizon="4h") for ts in stamps}
        symbols = sorted({sym for p in panels.values() for sym in p})
        for symbol in symbols:
            pair = _pair(symbol)
            taker, oi = _series(conn, "taker_ratio", pair), _series(conn, "open_interest", pair)
            funding = [(int(t), float(json.loads(p)["fundingRate"])) for t, p in conn.execute(
                "SELECT funding_time, payload FROM funding_rates WHERE symbol = ? ORDER BY funding_time", (pair,))]
            factor_rows, forward_rows = [], []
            for ts in stamps:
                factors = derivative_factors_at(ts, taker=taker, oi=oi, funding=funding,
                                                ret_4h=panels[ts].get(symbol, {}).get("ret_4h"))
                fwd = forwards[ts].get(symbol)
                if not factors or fwd is None:
                    continue
                factor_rows += [(ts, EXCHANGE, symbol, k, float(v), "deriv") for k, v in factors.items()]
                forward_rows.append((ts, EXCHANGE, symbol, "4h", float(fwd)))
            out.upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)
            rows += len(forward_rows)
    return {"rows": rows, "timestamps": len(stamps)}


def flow_factor(rows: list[tuple[float, float, int]], seconds: int = 3600) -> float | None:
    """Imbalance over one hour of (buy_qty, sell_qty, ts_s) rows; None when coverage is low."""
    if len({r[2] for r in rows}) < MIN_FLOW_COVERAGE * seconds:
        return None
    buy, sell = sum(r[0] for r in rows), sum(r[1] for r in rows)
    return (buy - sell) / (buy + sell) if buy + sell > 0 else None


def build_flow_panel(data_dir: str | Path) -> dict[str, Any]:
    data_dir = Path(data_dir)
    base = FactorPanelStore(panel_db_path(data_dir, "1h"))
    out = FactorPanelStore(data_dir / PANEL_DIR / FLOW_1H_DB)
    stream = data_dir / "market_streams" / "stream_1s.db"
    if not stream.is_file():
        return {"rows": 0}
    with sqlite3.connect(f"file:{stream.as_posix()}?mode=ro", uri=True) as conn:
        first = conn.execute("SELECT MIN(ts_s) FROM stream_1s").fetchone()[0]
        if first is None:
            return {"rows": 0}
        stamps = [s for s in base.list_timestamps(exchange=EXCHANGE, limit=1_000_000, ascending=True)
                  if _ms(s) // 1000 >= first + 3600]
        rows_written = 0
        for ts in stamps:
            t = _ms(ts) // 1000
            fwd = base.load_forward_returns(ts=ts, exchange=EXCHANGE, horizon="1h")
            factor_rows, forward_rows = [], []
            for symbol, ret in fwd.items():
                live = conn.execute("SELECT buy_qty, sell_qty, ts_s FROM stream_1s WHERE symbol = ? AND ts_s >= ? "
                                    "AND ts_s < ?", (_pair(symbol), t - 3600, t)).fetchall()
                value = flow_factor(live)
                if value is None:
                    continue
                factor_rows.append((ts, EXCHANGE, symbol, "flow_1h", float(value), "flow"))
                forward_rows.append((ts, EXCHANGE, symbol, "1h", float(ret)))
            if factor_rows:
                out.upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)
                rows_written += len(factor_rows)
    return {"rows": rows_written, "timestamps": len(stamps)}

