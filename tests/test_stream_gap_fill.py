"""Stream gap fill: gap detection, aggTrade paging, per-second aggregation, report."""

from __future__ import annotations

import asyncio
from pathlib import Path

from sigforge.layer1_data.stream_accumulation import MarketStreamStore
from sigforge.layer1_data.stream_gap_fill import (
    FILL_SOURCE,
    GapFillStore,
    aggregate_trades,
    fetch_gap_trades,
    fill_all,
    find_gaps,
    gap_report,
)

BASE = 1_792_900_000  # a second


def _seed(db: Path, seconds: list[int]) -> None:
    store = MarketStreamStore(db)
    store.upsert([
        {"symbol": "BTCUSDT", "ts_s": s, "bid": 1.0, "bid_qty": 1.0, "ask": 1.1, "ask_qty": 1.0,
         "buy_qty": 0.0, "sell_qty": 0.0, "trades": 0, "high": None, "low": None}
        for s in seconds
    ])


def _trade(a: int, ms: int, price: float, qty: float, maker: bool) -> dict:
    return {"a": a, "T": ms, "p": str(price), "q": str(qty), "m": maker}


def test_find_gaps_only_between_recorded_rows(tmp_path: Path) -> None:
    db = tmp_path / "s.db"
    _seed(db, [BASE, BASE + 1, BASE + 100, BASE + 101, BASE + 130])
    assert find_gaps(db, "BTCUSDT") == [(BASE + 1, BASE + 100)]  # 29 s gap is below the threshold
    assert find_gaps(db, "ETHUSDT") == []
    assert find_gaps(tmp_path / "missing.db", "BTCUSDT") == []


def test_fetch_pages_by_id_and_keeps_only_the_gap() -> None:
    gap = (BASE, BASE + 3)  # missing seconds BASE+1, BASE+2
    start_ms = (BASE + 1) * 1000
    first = [_trade(i, start_ms + i, 100 + i, 1.0, i % 2 == 0) for i in range(1000)]
    second = [_trade(1000, start_ms + 1500, 99.0, 2.0, False),
              _trade(1001, (BASE + 3) * 1000, 120.0, 5.0, False)]  # end_s itself is excluded
    calls: list[dict] = []

    async def fetch(path: str, params: dict) -> list[dict]:
        calls.append(params)
        return first if "startTime" in params else second

    events = asyncio.run(fetch_gap_trades(fetch, "BTCUSDT", gap))
    assert calls[0]["startTime"] == start_ms and calls[1]["fromId"] == 1000
    assert len(events) == 1001
    rows = aggregate_trades(events)
    assert [r["ts_s"] for r in rows] == [BASE + 1, BASE + 2]
    second_row = rows[1]
    assert second_row["trades"] == 1 and second_row["buy_qty"] == 2.0 and second_row["low"] == 99.0
    first_row = rows[0]
    assert first_row["trades"] == 1000
    assert first_row["sell_qty"] == 500.0 and first_row["buy_qty"] == 500.0  # m=True: aggressor sold


def test_fill_all_is_idempotent_and_kept_apart_from_live_rows(tmp_path: Path) -> None:
    db, fill_db = tmp_path / "s.db", tmp_path / "fill.db"
    _seed(db, [BASE, BASE + 200])
    calls: list[dict] = []

    async def fetch(path: str, params: dict) -> list[dict]:
        calls.append(params)
        return [_trade(1, (BASE + 50) * 1000, 100.0, 1.0, True)]

    [result] = asyncio.run(fill_all(stream_db=db, fill_db=fill_db, symbols=["BTCUSDT"], fetch_json=fetch))
    assert result["gaps_filled"] == 1 and result["trades"] == 1
    [again] = asyncio.run(fill_all(stream_db=db, fill_db=fill_db, symbols=["BTCUSDT"], fetch_json=fetch))
    assert again["gaps_filled"] == 0 and len(calls) == 1  # a filled gap is never fetched again

    store = GapFillStore(fill_db)
    [row] = store.load("BTCUSDT", start_s=BASE, end_s=BASE + 200)
    assert row["source"] == FILL_SOURCE and row["sell_qty"] == 1.0
    assert MarketStreamStore(db).count("BTCUSDT") == 2  # live store untouched

    report = gap_report(db, store, ["BTCUSDT"])
    [sym] = report["symbols"]
    assert sym["gaps"] == 1 and sym["trade_gaps_filled"] == 1 and sym["quotes_recoverable"] is False
    assert sym["missing_minutes"] == round(199 / 60, 1)
