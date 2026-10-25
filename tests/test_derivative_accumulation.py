"""Daily accumulation of Binance derivatives series that the exchange keeps only ~30 days."""

import asyncio

import pytest

from sigforge.layer1_data.derivative_accumulation import (
    FIVE_MIN_MS,
    PERISHABLE_SERIES,
    REQUEST_WINDOW_MS,
    DerivativeHistoryStore,
    accumulate_symbol,
)

DAY_MS = 24 * 3_600_000
NOW_MS = 1_792_800_000_000  # a 5m boundary


class FakeExchange:
    """Serves every 5m point inside the retention window, honouring startTime/endTime/limit."""

    def __init__(self, *, retention_days: int = 30, fail_paths: tuple[str, ...] = ()) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.retention_start = NOW_MS - retention_days * DAY_MS
        self.fail_paths = fail_paths

    async def __call__(self, path: str, params: dict) -> list[dict]:
        self.calls.append((path, dict(params)))
        if path in self.fail_paths:
            raise RuntimeError(f"HTTP 451 {path}")
        limit = int(params["limit"])
        if path == "/fapi/v1/fundingRate":
            start = int(params["startTime"])
            first = ((start + 8 * 3_600_000 - 1) // (8 * 3_600_000)) * 8 * 3_600_000
            times = range(first, NOW_MS + 1, 8 * 3_600_000)
            return [{"symbol": params["symbol"], "fundingTime": t, "fundingRate": "0.0001",
                     "markPrice": "100.0"} for t in list(times)[:limit]]
        if int(params["startTime"]) <= self.retention_start:
            raise RuntimeError("HTTP 400 parameter 'startTime' is invalid (-1130)")
        start = int(params["startTime"])
        end = min(int(params["endTime"]), NOW_MS)
        first = ((start + FIVE_MIN_MS - 1) // FIVE_MIN_MS) * FIVE_MIN_MS
        rows = [{"symbol": params["symbol"], "timestamp": t, "value": str(t % 97)}
                for t in range(first, end + 1, FIVE_MIN_MS)]
        return rows[:limit]


def _run(coro):
    return asyncio.run(coro)


def test_first_run_collects_the_whole_retention_window(tmp_path):
    store = DerivativeHistoryStore(tmp_path / "deriv.db")
    fake = FakeExchange()
    summary = _run(accumulate_symbol("BTCUSDT", store=store, fetch_json=fake, now_ms=NOW_MS))

    expected = REQUEST_WINDOW_MS // FIVE_MIN_MS + 1
    for series in PERISHABLE_SERIES:
        assert store.count(series, "BTCUSDT") == expected, series
        assert summary["series"][series]["ok"] is True
    assert store.funding_count("BTCUSDT") > 0


def test_rerun_is_idempotent_and_only_fetches_new_points(tmp_path):
    store = DerivativeHistoryStore(tmp_path / "deriv.db")
    _run(accumulate_symbol("BTCUSDT", store=store, fetch_json=FakeExchange(), now_ms=NOW_MS))
    before = {s: store.count(s, "BTCUSDT") for s in PERISHABLE_SERIES}

    fake = FakeExchange()
    _run(accumulate_symbol("BTCUSDT", store=store, fetch_json=fake, now_ms=NOW_MS))
    assert {s: store.count(s, "BTCUSDT") for s in PERISHABLE_SERIES} == before
    for path, params in fake.calls:
        if path != "/fapi/v1/fundingRate":
            # Resumes after the newest stored point instead of re-reading 30 days.
            assert int(params["startTime"]) > NOW_MS - FIVE_MIN_MS


def test_one_failing_series_does_not_stop_the_others(tmp_path):
    store = DerivativeHistoryStore(tmp_path / "deriv.db")
    failing = PERISHABLE_SERIES["open_interest"]
    fake = FakeExchange(fail_paths=(failing,))
    summary = _run(accumulate_symbol("BTCUSDT", store=store, fetch_json=fake, now_ms=NOW_MS))

    assert summary["series"]["open_interest"]["ok"] is False
    assert "451" in summary["series"]["open_interest"]["error"]
    assert store.count("open_interest", "BTCUSDT") == 0
    assert store.count("taker_ratio", "BTCUSDT") > 0


def test_gaps_are_reported_not_filled(tmp_path):
    store = DerivativeHistoryStore(tmp_path / "deriv.db")
    store.upsert_points("open_interest", "BTCUSDT", "5m",
                        [{"timestamp": t} for t in (0, FIVE_MIN_MS, 3 * FIVE_MIN_MS)])
    assert store.gaps("open_interest", "BTCUSDT", "5m") == [(FIVE_MIN_MS, 3 * FIVE_MIN_MS)]


@pytest.mark.parametrize("bad", [{"symbol": "BTCUSDT"}, {"timestamp": "abc"}])
def test_rows_without_a_valid_timestamp_are_rejected(tmp_path, bad):
    store = DerivativeHistoryStore(tmp_path / "deriv.db")
    with pytest.raises(ValueError):
        store.upsert_points("open_interest", "BTCUSDT", "5m", [bad])
