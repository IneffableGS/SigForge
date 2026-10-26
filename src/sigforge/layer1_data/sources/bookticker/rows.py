"""WS bookTicker payload -> Tardis-compatible CSV row (pure functions).

The collector captures Binance USDS-M Futures ``bookTicker`` events and writes
them both as raw JSONL (authoritative) and as a normalized CSV whose schema
matches the Tardis CSV datasets used by ``book_ticker_acquisition``:
``symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount``.
``timestamp`` / ``local_timestamp`` are microseconds since epoch (UTC).
"""

from __future__ import annotations

from typing import Any

CSV_HEADER: tuple[str, ...] = (
    "symbol",
    "timestamp",
    "local_timestamp",
    "ask_amount",
    "ask_price",
    "bid_price",
    "bid_amount",
)


def _data(msg: dict[str, Any]) -> dict[str, Any]:
    data = msg.get("data")
    return data if isinstance(data, dict) else msg


def payload_update_id(msg: dict[str, Any]) -> int | None:
    """Per-symbol update id (``u``) from a bookTicker payload; None if absent."""
    u = _data(msg).get("u")
    return int(u) if u is not None else None


def payload_event_time_ms(msg: dict[str, Any]) -> int | None:
    """Exchange event time (``E``, ms) from a bookTicker payload; None if absent."""
    e = _data(msg).get("E")
    return int(e) if e is not None else None


def exchange_symbol(msg: dict[str, Any]) -> str | None:
    """Exchange symbol (``s``, e.g. ``BTCUSDT``); None if absent."""
    s = _data(msg).get("s")
    return str(s) if s else None


def ws_to_csv_row(msg: dict[str, Any], local_receive_us: int) -> list[str] | None:
    """Map one bookTicker payload to a 7-column Tardis-compatible CSV row.

    ``timestamp`` = exchange event time in microseconds (``E`` ms * 1000);
    ``local_timestamp`` = local receive time in microseconds. Returns None when
    the quote is incomplete (caller must count it as malformed, never drop it
    silently).
    """
    data = _data(msg)
    symbol = data.get("s")
    bid = data.get("b")
    ask = data.get("a")
    e_ms = payload_event_time_ms(msg)
    if not symbol or bid in (None, "") or ask in (None, "") or e_ms is None or e_ms <= 0:
        return None
    return [
        str(symbol),
        str(e_ms * 1000),
        str(int(local_receive_us)),
        str(data.get("A", "")),
        str(ask),
        str(bid),
        str(data.get("B", "")),
    ]
