"""Task 1: WS bookTicker payload -> Tardis-compatible CSV row mapping."""

from __future__ import annotations

from sigforge.layer1_data.sources.bookticker.rows import (
    CSV_HEADER,
    payload_event_time_ms,
    payload_update_id,
    ws_to_csv_row,
)


def _msg(
    s: str = "BTCUSDT",
    b: str = "42283.58",
    a: str = "42283.59",
    B: str = "9.07",
    A: str = "2.79",
    E: int = 1787325893916,
    T: int = 1787325893915,
    u: int = 11345587594363,
) -> dict:
    return {
        "stream": f"{s.lower()}@bookTicker",
        "data": {
            "e": "bookTicker",
            "u": u,
            "s": s,
            "ps": s,
            "b": b,
            "B": B,
            "a": a,
            "A": A,
            "T": T,
            "E": E,
            "st": 1,
        },
    }


def test_header_matches_tardis_schema() -> None:
    assert CSV_HEADER == (
        "symbol",
        "timestamp",
        "local_timestamp",
        "ask_amount",
        "ask_price",
        "bid_price",
        "bid_amount",
    )


def test_ws_to_csv_row_maps_exchange_time_to_us() -> None:
    row = ws_to_csv_row(_msg(E=1_787_325_893_916), local_receive_us=1_787_325_894_000_123)
    assert row is not None
    assert row[0] == "BTCUSDT"
    assert row[1] == str(1_787_325_893_916 * 1000)
    assert row[2] == str(1_787_325_894_000_123)
    assert row[3] == "2.79"  # ask_amount
    assert row[4] == "42283.59"  # ask_price
    assert row[5] == "42283.58"  # bid_price
    assert row[6] == "9.07"  # bid_amount


def test_ws_to_csv_row_returns_none_when_quote_incomplete() -> None:
    assert ws_to_csv_row(_msg(b="", a="42283.59"), local_receive_us=1) is None
    assert ws_to_csv_row(_msg(s=""), local_receive_us=1) is None
    assert ws_to_csv_row(_msg(E=0), local_receive_us=1) is None


def test_payload_helpers() -> None:
    m = _msg()
    assert payload_update_id(m) == 11345587594363
    assert payload_event_time_ms(m) == 1787325893916
