"""Independent fixtures for strict import and exact funding reconciliation. No market data."""
import io
import json
import zipfile
from decimal import Decimal

import numpy as np
import pytest

from scripts.research import normalize_mapt_data as n

T = 1761523200000
S = "AAVEUSDT"
P = "2025-10-27"
HEADER = "open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore"


def fixture(*, change=None, length=1440, header=HEADER):
    lines = [header]
    for i in range(length):
        t = T + i * 60000
        row = [t, 10, 10, 10, 10, 7, t + 59999, 70, 3, 4, 40, 0]
        if i == 1 and change:
            for index, value in change.items():
                row[index] = value
        lines.append(",".join(map(str, row)))
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("AAVEUSDT-1m-2025-10-27.csv", "\n".join(lines))
    return data.getvalue()


def test_strict_daily_reconstruction_keeps_signed_inputs_separate():
    table = n.read_minute_zip(fixture(), S, P)
    assert len(table) == 1440
    assert table["ts"][0].as_py() == T
    assert table["exchange_close_ms"][-1].as_py() == T + 86400000 - 1
    assert table["trades"][1].as_py() == 3
    assert table["taker_buy_volume"][1].as_py() == 4
    assert table["taker_buy_quote_volume"][1].as_py() == 40
    assert table["symbol"][0].as_py() == S
    day = n.checked_days(table)
    assert day == [(P, 10, 10, 10, 10, 10080, 100800, 4320, 5760, 57600)]
    hourly = n.as_series(table, 60)
    assert len(hourly) == 24
    assert hourly.taker_buy_volume.tolist() == [240] * 24


@pytest.mark.parametrize("change", [
    {0: T}, {0: T + 60001}, {6: T + 120000}, {1: 20}, {3: -1},
    {7: "NaN"}, {8: "1.2"}, {8: -1}, {9: ""}, {9: "NaN"}, {9: -1}, {9: 7.01},
    {10: 70.01}, {10: ""}, {5: 0, 9: 0}, {8: 0}, {9: 0, 10: 40},
])
def test_reject_bad_ticks_counts_aggressor_fields_and_duplicates(change):
    with pytest.raises(ValueError):
        n.read_minute_zip(fixture(change=change), S, P)


def test_member_header_and_utc_span_are_not_interchangeable():
    for args in ((fixture(), "BTCUSDT", P), (fixture(length=1439), S, P),
                 (fixture(header=HEADER.replace("taker_buy_volume", "taker_sell_volume")), S, P)):
        with pytest.raises(ValueError):
            n.read_minute_zip(*args)


def test_zero_trading_minute_kept_for_audit_but_no_strict_bucket():
    table = n.read_minute_zip(fixture(change={5: 0, 7: 0, 8: 0, 9: 0, 10: 0}), S, P)
    assert len(table) == 1440
    assert len(n.as_series(table, 60)) == 23
    assert n.as_series(table, 60).ts[0] == T + 3600000
    assert len(n.as_series(table, 1440)) == 0


def test_bar_identity_and_metadata_cannot_hide_corrupt_persisted_fields(tmp_path):
    table = n.read_minute_zip(fixture(), S, P)
    path = tmp_path / "m.parquet"
    rec = n.persist(path, table)
    assert n.load_checked(path, rec).equals(table)
    with pytest.raises(FileExistsError):
        n.persist(path, table)
    path.write_bytes(path.read_bytes() + b"X")
    with pytest.raises(ValueError, match="fingerprint"):
        n.load_checked(path, rec)


def original_minutes():
    for i in range(1440):
        yield T + i * 60000, 10, 10, 10, 10, 7, 70, None


DAY = (P, 10, 10, 10, 10, 10080, 100800, 4320, 5760, 57600)


def test_only_absent_aggressor_volume_can_be_repaired():
    table = n.read_minute_zip(fixture(), S, P)
    stats = n.check_sources(table, original_minutes(), [DAY])
    assert stats["recovered_taker"] == 1440
    assert stats["daily_ok"] == 1 and stats["excluded_open_ms"] == []
    assert stats["complete_buckets"] == {"15m": 96, "1h": 24, "4h": 6, "1d": 1}
    assert stats["fields_verified"] == {"trades": 1440, "taker_buy_volume": 1440, "taker_buy_quote_volume": 1440}
    for at, val in [(0, T + 1), (2, 11), (6, None), (7, 3.9), (7, float("inf"))]:
        items = list(original_minutes())
        row = list(items[0])
        row[at] = val
        items[0] = tuple(row)
        with pytest.raises(ValueError):
            n.check_sources(table, iter(items), [DAY])


def test_crosscheck_stops_at_wrong_count_volume_or_unmatched_day():
    table = n.read_minute_zip(fixture(), S, P)
    for at, value in [(0, "2025-10-26"), (1, 9.999999999), (6, 100800.0001), (7, 4321),
                      (8, None), (9, 57599.9)]:
        daily = list(DAY)
        daily[at] = value
        with pytest.raises(ValueError, match="daily"):
            n.check_sources(table, original_minutes(), [tuple(daily)])
    with pytest.raises(ValueError):
        n.check_sources(table, iter(list(original_minutes())[:-1]), [DAY])
    with pytest.raises(ValueError):
        n.check_sources(table, original_minutes(), [])


def test_pinned_input_and_external_destination_required(tmp_path):
    with pytest.raises(ValueError, match="scope"):
        n.build_minutes(tmp_path, tmp_path, tmp_path / "external", {"files": []})
    assert not (tmp_path / "external").exists()
