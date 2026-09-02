"""OI-only unit: minimal Gate OI pagination helper tests."""

from __future__ import annotations

import asyncio


class _Resp:
    def __init__(self, rows):
        self._rows = rows

    def raise_for_status(self):
        return None

    def json(self):
        return self._rows


class _FakeClient:
    def __init__(self, pages):
        self._pages = pages
        self._calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, *, params):
        idx = min(self._calls, len(self._pages) - 1)
        self._calls += 1
        return _Resp(self._pages[idx])


def _page(rows):
    return [{"time": t, "open_interest": v} for t, v in rows]


def test_paginated_oi_dedup_sorted_and_bounded():
    from sigforge.layer1_data.sources.funding_history import (
        fetch_open_interest_history_paginated,
    )

    # two windows with an overlapping duplicate timestamp + older rows
    day = 86400
    win_a = _page([(1_700_000_000, 100.0), (1_700_086_400, 101.0)])  # newest
    win_b = _page([(1_699_913_600, 99.0), (1_700_000_000, 100.0)])  # overlap dup

    async def run():
        def factory():
            class _C(_FakeClient):
                async def get(self, url, *, params):
                    if params.get("to", 0) >= 1_700_000_000:
                        return _Resp(win_a)
                    return _Resp(win_b)

            return _C([])

        rows, source = await fetch_open_interest_history_paginated(
            "BTC/USDT",
            period="1d",
            start_utc_ms=1_699_913_600 * 1000,
            end_utc_ms=1_700_086_400 * 1000,
            page_limit=100,
            pause_s=0,
            client_factory=factory,
        )
        return rows, source

    rows, source = asyncio.run(run())
    assert source == "gate"
    ts = [t for t, _ in rows]
    assert ts == sorted(ts)
    assert len(ts) == len(set(ts))  # duplicate ts removed
    assert (1_700_000_000_000, 100.0) in rows
    assert len(rows) == 3


def test_paginated_oi_max_pages_guard():
    from sigforge.layer1_data.sources.funding_history import (
        fetch_open_interest_history_paginated,
    )

    # server keeps returning the same window -> cursor stalls -> bounded pages
    day = 86400
    same = _page([(1_700_000_000, 100.0), (1_700_086_400, 101.0)])

    async def run():
        rows, source = await fetch_open_interest_history_paginated(
            "BTC/USDT",
            period="1d",
            start_utc_ms=1_600_000_000 * 1000,
            end_utc_ms=1_700_086_400 * 1000,
            page_limit=100,
            max_pages=5,
            pause_s=0,
            client_factory=lambda: _FakeClient([same]),
        )
        return len(rows), source

    n, source = asyncio.run(run())
    assert source == "gate"
    assert n == 2  # deduped; loop terminated by max_pages (no infinite loop)
