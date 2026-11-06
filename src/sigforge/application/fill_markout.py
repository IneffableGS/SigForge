"""Real-fill markout diagnostic (实盘成交 markout 诊断; HG-EXEC-INFRA-1105 step 1c).

For every real fill (``account_event_stream.AccountFill``), on the per-second quotes of the same venue
(``layer1_data.stream_accumulation``, Binance USDⓈ-M mainnet):

- ``half_spread_bps``        half the arrival spread, against the arrival mid;
- ``slippage_vs_touch_bps``  the convention of ``benchmark_truth.execution_slippage_bps``: a buy against
                             the arrival ask, a sell against the arrival bid; positive = cost;
- ``cost_vs_mid_bps``        the fill against the arrival mid; positive = cost (half spread + slippage);
- ``fee_bps``                commission / notional, USDT fees only (another asset is never converted);
- ``markout_bps[h]``         the mid ``h`` seconds after the fill second against the fill price, for h in
                             1 / 10 / 60 / 300; positive = the price moved in the fill's favour.

Arrival quote: the last per-second row of the two seconds before the fill second. The row of the fill
second already contains the fill, so it is never the arrival quote (no look-ahead); with one row per
second the arrival quote can be up to about two seconds older than the fill. A markout quote is the last
row at or before ``fill second + h``, at most two seconds old and never before the fill second.

Fail-closed: no arrival quote -> ``NO_QUOTE``; a fill of another venue -> ``REFERENCE_VENUE_MISMATCH``
(Demo Trading has its own book: on 2026-11-04 its fills were -31 to +55 bps away from the mainnet mid).
Nothing is ever defaulted to zero. Output is an execution diagnostic, never Economic truth.
"""
from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from sigforge.application.account_event_stream import AccountFill
from sigforge.application.quote_fill_model import Quote

HORIZONS_S = (1, 10, 60, 300)
MAX_QUOTE_AGE_S = 2
REFERENCE_VENUE = "mainnet"  # data/market_streams/stream_1s.db is Binance USDⓈ-M mainnet (fstream.binance.com)
STATUS_OK = "OK"
STATUS_NO_QUOTE = "NO_QUOTE"
STATUS_VENUE_MISMATCH = "REFERENCE_VENUE_MISMATCH"

QuoteSource = Callable[[str, int, int], list[Quote]]


def _mid(q: Quote) -> float | None:
    if q.bid is None or q.ask is None or q.bid <= 0 or q.ask <= 0:
        return None
    return (q.bid + q.ask) / 2


def _last(quotes: Iterable[Quote], start_s: int, end_s: int) -> Quote | None:
    usable = [q for q in quotes if start_s <= q.ts_s <= end_s and _mid(q) is not None]
    return max(usable, key=lambda q: q.ts_s) if usable else None


def _empty(fill: AccountFill, status: str, fill_venue: str) -> dict[str, Any]:
    return {"symbol": fill.symbol, "trade_id": fill.trade_id, "order_id": fill.order_id, "side": fill.side,
            "maker": fill.maker, "trade_ms": fill.trade_ms, "fill_venue": fill_venue, "status": status,
            "arrival_quote_s": None, "half_spread_bps": None, "slippage_vs_touch_bps": None,
            "cost_vs_mid_bps": None, "fee_bps": None, "fee_note": None,
            "markout_bps": {str(h): None for h in HORIZONS_S}}


def measure_fill(fill: AccountFill, quotes: QuoteSource, *, fill_venue: str,
                 reference_venue: str = REFERENCE_VENUE) -> dict[str, Any]:
    if fill_venue != reference_venue:
        return _empty(fill, STATUS_VENUE_MISMATCH, fill_venue)
    fill_s = fill.trade_ms // 1000
    window = quotes(fill.symbol, fill_s - MAX_QUOTE_AGE_S, fill_s + max(HORIZONS_S))
    arrival = _last(window, fill_s - MAX_QUOTE_AGE_S, fill_s - 1)
    if arrival is None:
        return _empty(fill, STATUS_NO_QUOTE, fill_venue)
    row = _empty(fill, STATUS_OK, fill_venue)
    price, buy = float(fill.price), fill.side.upper() == "BUY"
    sign = 1.0 if buy else -1.0
    mid = _mid(arrival)
    touch = arrival.ask if buy else arrival.bid
    row["arrival_quote_s"] = arrival.ts_s
    row["half_spread_bps"] = (arrival.ask - arrival.bid) / mid / 2 * 10_000
    row["slippage_vs_touch_bps"] = sign * (price - touch) / touch * 10_000
    row["cost_vs_mid_bps"] = sign * (price - mid) / mid * 10_000
    if fill.commission_asset.upper() == "USDT":
        row["fee_bps"] = float(fill.commission) / (float(fill.qty) * price) * 10_000
    else:
        row["fee_note"] = f"FEE_ASSET_{fill.commission_asset.upper()}_NOT_CONVERTED"
    for h in HORIZONS_S:
        later = _last(window, max(fill_s, fill_s + h - MAX_QUOTE_AGE_S), fill_s + h)
        if later is not None:
            row["markout_bps"][str(h)] = sign * (_mid(later) - price) / price * 10_000
    return row


def _median(values: Iterable[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return statistics.median(present) if present else None


def _side_summary(rows: list[Mapping[str, Any]]) -> dict[str, Any]:
    return {"measured": len(rows),
            "half_spread_bps_median": _median(r["half_spread_bps"] for r in rows),
            "slippage_vs_touch_bps_median": _median(r["slippage_vs_touch_bps"] for r in rows),
            "cost_vs_mid_bps_median": _median(r["cost_vs_mid_bps"] for r in rows),
            "fee_bps_median": _median(r["fee_bps"] for r in rows),
            "markout_bps_median": {str(h): _median(r["markout_bps"][str(h)] for r in rows) for h in HORIZONS_S}}


def summarize(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    rows = list(rows)
    ok = [r for r in rows if r["status"] == STATUS_OK]
    return {"fills": len(rows), "by_status": dict(Counter(r["status"] for r in rows)),
            "taker": _side_summary([r for r in ok if not r["maker"]]),
            "maker": _side_summary([r for r in ok if r["maker"]])}
