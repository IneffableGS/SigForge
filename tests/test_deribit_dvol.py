"""OI-36: Deribit DVOL hourly candles (closed hours only, incremental, paginated)."""

from datetime import datetime, timezone

from sigforge.layer1_data.sources.deribit_dvol import DvolStore, closed_candles, sync

H = 3_600_000
NOW = datetime(2026, 10, 26, 7, 30, tzinfo=timezone.utc)
NOW_MS = int(NOW.timestamp() * 1000)
HOUR = NOW_MS - NOW_MS % H  # start of the still-open hour


def test_the_open_hour_is_not_stored():
    candles = [[HOUR - H, 1, 1, 1, 1], [HOUR, 2, 2, 2, 2]]
    assert closed_candles(candles, NOW_MS) == [[HOUR - H, 1, 1, 1, 1]]


def test_backfill_pages_back_then_continues_incrementally(tmp_path):
    calls = []

    def get(params):
        calls.append(params)
        if params["end_timestamp"] == NOW_MS:  # first page: the newest three hours (incl. the open one)
            return {"result": {"data": [[HOUR - 2 * H, 40, 41, 39, 40], [HOUR - H, 40, 42, 40, 41],
                                        [HOUR, 41, 41, 41, 41]], "continuation": HOUR - 2 * H}}
        return {"result": {"data": [[HOUR - 3 * H, 38, 39, 38, 39]], "continuation": None}}

    store = DvolStore(tmp_path / "dvol.db")
    report = sync(store, get=get, backfill_days=1, now=NOW, currencies=["BTC"])
    assert report == {"rows": {"BTC": 3}, "errors": []} and len(calls) == 2
    assert store.last_ts("BTC") == HOUR - H
    calls.clear()
    sync(store, get=get, now=NOW, currencies=["BTC"])
    assert calls[0]["start_timestamp"] == HOUR  # only after the last stored hour
