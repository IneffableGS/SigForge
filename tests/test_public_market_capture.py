"""No network. Venue sequence bridges, typed observations, and pressure limits."""
import asyncio
import json
from pathlib import Path

import pytest

from tools.ops import public_market_capture as cap


def snapshot():
    return dict(lastUpdateId=50, bids=[[str(i), "3"] for i in range(100, 89, -1)],
                asks=[[str(i), "2"] for i in range(101, 112)])


def tick(first=45, last=57, prev=40, bids=None):
    return dict(U=first, u=last, pu=prev, b=bids or [], a=[], E=1700000000000 + last)


def test_native_bridge_and_sparse_global_ids_become_top_ten_diff():
    book = cap.Book(snapshot())
    assert book.update(tick(21, 44, 20)) is None
    start = book.update(tick())
    assert start["bids"][0] == ["100", "3"]
    assert book.update(tick()) is None
    # Futures pu is continuous, U need not equal pu + 1.
    view = book.update(tick(63, 80, 57, [["100", "0"], ["99", "4"]]))
    assert view["bids"][0] == ["99", "4"]
    patch = cap.tape_book("BTCUSDT", view, start)
    assert (patch["pu"], patch["U"], patch["u"]) == (57, 58, 80)
    assert patch["b"] == [["100", "0"], ["99", "4"], ["90", "3"]]
    with pytest.raises(ValueError, match="sequence"):
        book.update(tick(85, 89, 83))


@pytest.mark.parametrize("bad", [tick(55, 74, 51), tick(bids=[["101", "1"]]),
                                 tick(bids=[["90", "3"], ["90.00", "1"]]),
                                 tick(bids=[["100", "0"], ["99", "0"], ["85", "2"]])])
def test_refuse_unbridged_crossed_duplicate_or_uncovered_book(bad):
    with pytest.raises(ValueError):
        cap.Book(snapshot()).update(bad)


def test_raw_trade_holes_and_aggregate_trade_identity(tmp_path):
    c, s = cap.Capture(tmp_path / "market"), "ETHUSDT"
    try:
        def raw(i):
            return dict(id=i, price="2", qty="1", time=1700000000000, isBuyerMaker=False)

        c.poll(s, "trades", [raw(1), raw(2)])
        c.poll(s, "trades", [raw(2), raw(5)])
        assert c.metrics[s]["trade_unique"] == 3
        assert c.metrics[s]["trade_overlap"] == 1
        assert c.metrics[s]["trade_missing_ids"] == 2
        assert [p["t"] for p in c.state[s]["raw_trades"]] == [5]
        c.poll(s, "trades", [raw(i) for i in range(6, 18)])
        assert [p["t"] for p in c.state[s]["raw_trades"]] == list(range(17, 7, -1))
        with pytest.raises(ValueError, match="regression"):
            c.poll(s, "trades", [dict(raw(18), time=1600000000000)])
        assert c.trade_id[s] == 17
        for a in (1, 1, 2, 6):
            c.market(s, dict(e="aggTrade", E=1700000000000+a, a=a, p="1", q="3", m=False))
        assert c.metrics[s]["agg_duplicate"] == c.metrics[s]["agg_break"] == 1
        assert s in c.closed and c.state[s]["trades"][0]["a"] == 6
        c.total = cap.MAX_BYTES
        with pytest.raises(cap.StopCapture):
            c.record(s, "depthUpdate", {})
    finally:
        c.raw.close()


def test_isolated_run_stops_and_preserves_event_time(tmp_path, monkeypatch):
    c = cap.Capture(tmp_path / "run")
    s = "BTCUSDT"
    c.sample(s, {"E": 2})
    c.sample(s, {"E": 1})

    async def idle(*args):
        await asyncio.sleep(5)

    monkeypatch.setattr(c, "collect", idle)
    asyncio.run(c.run(.02))
    assert json.loads((c.root / "live.json").read_bytes())["status"] == "STOPPED"
    assert [json.loads(row)["E"] for row in (c.root / (s + ".jsonl")).read_bytes().splitlines()] == [1, 2]
    with pytest.raises(FileExistsError):
        cap.Capture(c.root)


def test_deadline_prevents_reentry_if_transport_swallows_cancellation(tmp_path, monkeypatch):
    from contextlib import nullcontext

    # TLS trust store initialization can consume the entire transport deadline.
    monkeypatch.setattr(cap.httpx, "AsyncClient", lambda **kwargs: nullcontext())
    c = cap.Capture(tmp_path / "deadline")
    calls = []

    async def receive(s, route):
        calls.append((s, route))
        if calls.count((s, route)) > 1:
            raise AssertionError("retried beyond deadline")
        try:
            await asyncio.sleep(1)
        except asyncio.CancelledError:
            return

    async def no_rest(*args):
        await asyncio.sleep(1)

    monkeypatch.setattr(c, "stream", receive)
    monkeypatch.setattr(cap, "rest", no_rest)
    asyncio.run(c.run(.25))
    assert len(calls) == 4

def test_bounded_segments_restore_order_book_and_keep_original_edges(tmp_path, monkeypatch):
    monkeypatch.setattr(cap, "SEGMENT_BYTES", 2048)
    monkeypatch.setattr(cap, "SEGMENTS", 2)
    c, symbol = cap.Capture(tmp_path / "market", rolling=True), "BTCUSDT"
    try:
        b = c.books[symbol] = cap.Book(snapshot())
        b.update(tick(bids=[["90", "0"]]))
        for i in range(9):
            c.record(symbol, "trades", "x"*1200)
        assert len(list(c.root.glob("raw-*.jsonl"))) == 2
        c.raw.flush()
        raw = Path(c.raw.name).read_bytes()
        assert len(raw) <= 2048
        header, checkpoint, _ = map(json.loads,raw.splitlines())
        assert header["segment"] == c.segment >= 7
        replay = cap.Book.from_checkpoint(checkpoint["data"])
        assert replay.synced and replay.floor == b.floor == 90
        assert replay.update(tick(58, 67, 57)) == b.update(tick(58, 67, 57))
        c.observe(symbol, replay.update(tick(68, 79, 67)))
        c.observe(symbol, replay.update(tick(80, 90, 79)))
        assert len(c.window[symbol]) == 1
    finally:
        c.raw.close()


def test_resync_clears_old_depth_and_metric_history(tmp_path, monkeypatch):
    c, symbol = cap.Capture(tmp_path / "market"), "ETHUSDT"

    async def broken(s, route):
        c.deadline = 0
        c.books[s] = cap.Book(snapshot())
        c.window[s].append([1, 2, 3])
        c.state[s].update(book={"E": 1}, status="SYNCED")
        raise ValueError("sequence")

    async def idle(_):
        pass

    monkeypatch.setattr(c, "stream", broken)
    monkeypatch.setattr(asyncio, "sleep", idle)
    c.deadline = float("inf")
    try:
        asyncio.run(c.collect(symbol, "depth"))
        assert not c.window[symbol] and symbol not in c.books and symbol in c.closed
        assert "book" not in c.state[symbol] and c.state[symbol]["status"] == "SYNCING"
        assert c.metrics[symbol]["depth_retry"] == 1
    finally:
        c.raw.close()


def test_disk_preflight_and_operator_stop(tmp_path, monkeypatch):
    c = cap.Capture(tmp_path / "run")
    try:
        (c.root / "STOP").touch()
        with pytest.raises(cap.StopCapture):
            c.publish("RUNNING")
    finally:
        c.raw.close()
    monkeypatch.setattr(cap,"MIN_FREE_BYTES",10**20)
    with pytest.raises(cap.StopCapture):
        cap.Capture(tmp_path / "full")
    assert not (tmp_path / "full").exists()
