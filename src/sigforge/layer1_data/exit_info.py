"""Daily aggregates for H-EXITINFO-1 (强平与主动成交的每日汇总; owner 2026-11-06 "通过H-EXITINFO 研究假设的审批",
CHG-2026-11-052; preregistration ``docs/research/2026-11-06-h-exitinfo-preregistration.md``). Data only.

Per contract and UTC day:

- Binance forceOrder events (``data/market_streams/liquidations.db``): a forced BUY closes a short, so
  ``short_liq_usd`` is the BUY notional and ``long_liq_usd`` the SELL notional (the stream pushes at most one
  event per contract and second: a sample, not every liquidation);
- Bybit allLiquidation events (``liquidations_bybit.db``) by their raw ``side`` (not mapped to long or short);
- the per-second stream (``stream_1s.db``): taker buy and sell quantity valued at that second's mid.

``day_rows`` keeps only days before ``before`` (complete days); missing sources are 0 with their own count, never
estimated.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from typing import Any

COLUMNS = ("symbol", "day", "short_liq_usd", "long_liq_usd", "liq_events", "bybit_buy_usd", "bybit_sell_usd",
           "bybit_events", "taker_buy_usd", "taker_sell_usd", "seconds")


def _day_ms(ms: int) -> str:
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).date().isoformat()


def liquidation_days(rows: Iterable[tuple[str, str, float, int]]) -> dict[tuple[str, str], dict[str, float]]:
    """(symbol, side, notional_usd, event_ms) -> {(symbol, day): short / long liquidated notional, events}."""
    out: dict[tuple[str, str], dict[str, float]] = {}
    for sym, side, notional, ms in rows:
        d = out.setdefault((sym, _day_ms(ms)), {"short_liq_usd": 0.0, "long_liq_usd": 0.0, "liq_events": 0})
        d["short_liq_usd" if str(side).upper() == "BUY" else "long_liq_usd"] += float(notional or 0.0)
        d["liq_events"] += 1
    return out


def bybit_days(rows: Iterable[tuple[str, str, float, int]]) -> dict[tuple[str, str], dict[str, float]]:
    out: dict[tuple[str, str], dict[str, float]] = {}
    for sym, side, notional, ms in rows:
        d = out.setdefault((sym, _day_ms(ms)), {"bybit_buy_usd": 0.0, "bybit_sell_usd": 0.0, "bybit_events": 0})
        d["bybit_buy_usd" if str(side).upper() == "BUY" else "bybit_sell_usd"] += float(notional or 0.0)
        d["bybit_events"] += 1
    return out


def taker_days(rows: Iterable[tuple]) -> dict[tuple[str, str], dict[str, float]]:
    """(symbol, ts_s, bid, bid_qty, ask, ask_qty, buy_qty, sell_qty) -> taker buy / sell USD at the mid."""
    out: dict[tuple[str, str], dict[str, float]] = {}
    for sym, ts, bid, _bq, ask, _aq, buy, sell in rows:
        day = datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat()
        d = out.setdefault((sym, day), {"taker_buy_usd": 0.0, "taker_sell_usd": 0.0, "seconds": 0})
        if bid and ask:
            mid = (float(bid) + float(ask)) / 2
            d["taker_buy_usd"] += float(buy or 0.0) * mid
            d["taker_sell_usd"] += float(sell or 0.0) * mid
        d["seconds"] += 1
    return out


def day_rows(liq: Mapping, bybit: Mapping, taker: Mapping, *, before: str) -> list[dict[str, Any]]:
    keys = sorted(k for k in set(liq) | set(bybit) | set(taker) if k[1] < before)
    zero = {c: 0 for c in COLUMNS[2:]}
    return [{"symbol": s, "day": d, **zero, **liq.get((s, d), {}), **bybit.get((s, d), {}), **taker.get((s, d), {})}
            for s, d in keys]
