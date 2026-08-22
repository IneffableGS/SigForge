"""Task 5: collector — reconnect, watchdog, WORM day rotation, fail-closed."""

from __future__ import annotations

import asyncio
import gzip
import json
import os
import time
from datetime import datetime, timezone

import pytest

import sigforge.layer1_data.sources.bookticker.collector as collector_mod
from sigforge.layer1_data.sources.bookticker.collector import (
    backoff_seconds,
    build_stream_url,
    run_collector,
)
from sigforge.layer1_data.sources.bookticker.heartbeat import heartbeat_path
from sigforge.layer1_data.sources.bookticker.manifest import (
    day_manifest_path,
    load_day_manifest,
)
from sigforge.layer1_data.sources.bookticker.worm import (
    normalized_csv_path,
    raw_jsonl_path,
    utc_day_of,
)


DAY1 = datetime(2026, 8, 21, tzinfo=timezone.utc)
DAY2 = datetime(2026, 8, 22, tzinfo=timezone.utc)
T1 = int(DAY1.timestamp() * 1000)  # 2026-08-21 00:00:00 UTC
T2 = T1 + 86_400_000


def _payload(s: str, u: int, E: int) -> dict:
    return {
        "e": "bookTicker",
        "u": u,
        "s": s,
        "ps": s,
        "b": "100.0",
        "B": "1",
        "a": "100.1",
        "A": "1",
        "T": E,
        "E": E,
        "st": 1,
    }


class FakeWS:
    """Async context manager matching ``websockets.connect`` semantics."""

    def __init__(self, messages: list[str], keepalive_ms: float | None = None) -> None:
        self._messages = list(messages)
        self._keepalive_ms = keepalive_ms
        self._last_E: int | None = None
        self._u = 1000

    async def __aenter__(self) -> "FakeWS":
        return self

    async def __aexit__(self, *exc) -> bool:
        return False

    async def recv(self) -> str:
        if self._messages:
            raw = self._messages.pop(0)
            self._last_E = json.loads(raw)["data"]["E"]
            return raw
        if self._keepalive_ms is None:
            await asyncio.sleep(3600)  # hang until wait_for timeout fires
            raise AssertionError("unreachable")
        await asyncio.sleep(self._keepalive_ms / 1000)
        self._u += 1
        e = (self._last_E or 0) + 1000
        self._last_E = e
        return _msg("BTCUSDT", self._u, e)


def _msg(s: str, u: int, E: int) -> str:
    return json.dumps({"stream": f"{s.lower()}@bookTicker", "data": _payload(s, u, E)})


def test_build_stream_url_uses_lowercase_symbols() -> None:
    url = build_stream_url(["BTCUSDT", "ETHUSDT"])
    assert url == (
        "wss://fstream.binance.com/public/stream"
        "?streams=btcusdt@bookTicker/ethusdt@bookTicker"
    )


def test_backoff_grows_and_caps_at_60s() -> None:
    assert 1.0 <= backoff_seconds(0) < 1.5
    assert backoff_seconds(6) >= 60.0
    assert backoff_seconds(9) <= 60.5


async def test_run_collector_writes_files_but_never_seals_partial_day(tmp_path) -> None:
    messages = [_msg("BTCUSDT", 1, T1), _msg("BTCUSDT", 2, T1 + 1000)]

    result = await run_collector(
        symbols=["BTCUSDT"],
        root=str(tmp_path),
        max_seconds=1.0,
        recv_timeout_s=0.05,
        ws_factory=lambda: FakeWS(messages, keepalive_ms=10),
    )

    assert result["messages_seen"] >= 2
    assert result["days_sealed"] == 0
    assert result["partial_day"] == "2026-08-21"
    assert raw_jsonl_path(tmp_path, DAY1, "BTCUSDT").exists()
    assert normalized_csv_path(tmp_path, DAY1, "BTCUSDT").exists()
    # Partial day must NOT be sealed on normal exit.
    assert not day_manifest_path(tmp_path, DAY1).exists()


async def test_run_collector_fails_closed_after_reconnect_loop(
    tmp_path, monkeypatch
) -> None:
    class Broken:
        async def __aenter__(self):
            raise ConnectionError("boom")

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setattr(collector_mod, "MAX_RECONNECT_ATTEMPTS", 2)
    monkeypatch.setattr(collector_mod, "backoff_seconds", lambda attempt: 0.0)

    with pytest.raises(RuntimeError, match="reconnect"):
        await run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=20,
            ws_factory=lambda: Broken(),
        )


async def test_watchdog_silence_triggers_reconnect_then_fail_closed(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(collector_mod, "MAX_RECONNECT_ATTEMPTS", 1)
    monkeypatch.setattr(collector_mod, "backoff_seconds", lambda attempt: 0.0)

    with pytest.raises(RuntimeError, match="reconnect"):
        await run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=20,
            recv_timeout_s=0.05,  # watchdog window for this test
            ws_factory=lambda: FakeWS([]),  # never delivers -> exhausts
        )


async def test_watchdog_timeout_recovers_on_reconnect(tmp_path, monkeypatch) -> None:
    """A single 10s silence must reconnect, not kill the collector."""

    class HangOnceWS:
        def __init__(self, messages) -> None:
            self._messages = list(messages)
            self._hanged = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def recv(self):
            if self._messages:
                return self._messages.pop(0)
            if not self._hanged:
                self._hanged = True
                await asyncio.sleep(3600)  # hang -> watchdog timeout
            await asyncio.sleep(0.01)
            return _msg("BTCUSDT", 2000, T2)

    class ResumeWS:
        """Post-reconnect stream: delivers T2 messages then keepalive."""

        def __init__(self, after) -> None:
            self._after = list(after)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def recv(self):
            if self._after:
                return self._after.pop(0)
            await asyncio.sleep(0.01)
            return _msg("BTCUSDT", 3000, T2)

    connections = {"n": 0}

    def factory():
        connections["n"] += 1
        if connections["n"] == 1:
            return HangOnceWS([_msg("BTCUSDT", 1, T1)])
        return ResumeWS(
            after=[_msg("BTCUSDT", 2000, T2), _msg("BTCUSDT", 2001, T2)]
        )

    monkeypatch.setattr(collector_mod, "MAX_RECONNECT_ATTEMPTS", 5)
    monkeypatch.setattr(collector_mod, "backoff_seconds", lambda attempt: 0.0)

    result = await run_collector(
        symbols=["BTCUSDT"],
        root=str(tmp_path),
        max_seconds=2.0,
        recv_timeout_s=0.05,
        ws_factory=factory,
    )

    assert connections["n"] >= 2  # reconnected after the watchdog timeout
    assert result["messages_seen"] >= 2
    assert result["partial_day"] == "2026-08-22"


async def test_watchdog_timeout_exhausts_fail_closed(tmp_path, monkeypatch) -> None:
    """Repeated watchdog timeouts beyond the bound must raise fail-closed."""
    monkeypatch.setattr(collector_mod, "MAX_RECONNECT_ATTEMPTS", 1)
    monkeypatch.setattr(collector_mod, "backoff_seconds", lambda attempt: 0.0)

    with pytest.raises(RuntimeError, match="reconnect"):
        await run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=20,
            recv_timeout_s=0.05,
            ws_factory=lambda: FakeWS([]),
        )


async def test_rollover_seals_previous_complete_utc_day(tmp_path) -> None:
    messages = [
        _msg("BTCUSDT", 1, T1),
        _msg("ETHUSDT", 1, T1 + 500),
        _msg("BTCUSDT", 2, T2),  # first event of the next UTC day
    ]

    result = await run_collector(
        symbols=["BTCUSDT", "ETHUSDT"],
        root=str(tmp_path),
        max_seconds=1.0,
        recv_timeout_s=0.05,
        ws_factory=lambda: FakeWS(messages, keepalive_ms=10),
    )

    assert result["days_sealed"] == 1
    assert result["day_seal_failures"] == []
    assert result["partial_day"] == "2026-08-22"
    manifest = load_day_manifest(tmp_path, DAY1)
    assert manifest["day"] == "2026-08-21"
    assert set(manifest["symbols"]) == {"BTCUSDT", "ETHUSDT"}


async def test_same_ms_events_collapse_in_csv_but_kept_in_raw(tmp_path) -> None:
    messages = [
        _msg("BTCUSDT", 1, T1),        # E = T1 (ms)
        _msg("BTCUSDT", 2, T1),        # same ms: same timestamp in CSV
        _msg("BTCUSDT", 3, T1 + 1000),  # next ms
    ]

    await run_collector(
        symbols=["BTCUSDT"],
        root=str(tmp_path),
        max_seconds=1.0,
        recv_timeout_s=0.05,
        ws_factory=lambda: FakeWS(messages, keepalive_ms=10),
    )

    with gzip.open(normalized_csv_path(tmp_path, DAY1, "BTCUSDT"), "rt", encoding="utf-8") as f:
        csv_rows = [line for line in f if line.strip() and not line.startswith("symbol,")]
    with gzip.open(raw_jsonl_path(tmp_path, DAY1, "BTCUSDT"), "rt", encoding="utf-8") as f:
        raw_lines = [line for line in f if line.strip()]
    # CSV keeps one row per millisecond (last event wins), raw keeps every event.
    ts_t1 = str(T1 * 1000)
    ts_t1_next = str((T1 + 1000) * 1000)
    assert sum(1 for r in csv_rows if r.split(",")[1] == ts_t1) == 1
    assert sum(1 for r in csv_rows if r.split(",")[1] == ts_t1_next) == 1
    assert len(raw_lines) >= 3
    assert csv_rows[0].split(",")[1] == ts_t1
    assert csv_rows[1].split(",")[1] == ts_t1_next


async def test_collector_refuses_start_when_day_already_sealed(tmp_path) -> None:
    import time as _time

    today = utc_day_of(int(_time.time() * 1000))
    p = day_manifest_path(tmp_path, today)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{}", encoding="utf-8")

    with pytest.raises(RuntimeError, match="already sealed"):
        await run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=1.0,
            ws_factory=lambda: FakeWS([_msg("BTCUSDT", 1, T1)]),
        )


async def test_collector_fails_fast_when_today_files_exist(tmp_path) -> None:
    today = utc_day_of(int(time.time() * 1000))
    raw = raw_jsonl_path(tmp_path, today, "BTCUSDT")
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text("{}", encoding="utf-8")
    called = {"n": 0}

    async def factory():
        called["n"] += 1
        return FakeWS([])

    with pytest.raises(RuntimeError, match="today"):
        await run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=1.0,
            ws_factory=factory,
        )
    assert called["n"] == 0  # never even tried to connect


async def test_collector_flushes_periodically_mid_run(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(collector_mod, "FLUSH_INTERVAL_S", 0.05)
    messages = [_msg("BTCUSDT", 1, T1), _msg("BTCUSDT", 2, T1 + 1000)]
    task = asyncio.create_task(
        run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=2.0,
            recv_timeout_s=0.1,
            ws_factory=lambda: FakeWS(messages, keepalive_ms=10),
        )
    )
    await asyncio.sleep(0.5)
    raw_path = raw_jsonl_path(tmp_path, DAY1, "BTCUSDT")
    assert raw_path.exists()
    assert os.path.getsize(raw_path) > 0  # periodic flush hit the disk mid-run
    result = await task
    assert result["messages_seen"] > 0


async def test_collector_flushes_periodically_without_max_seconds(
    tmp_path, monkeypatch
) -> None:
    """Unbounded runs must flush mid-run exactly like bounded runs."""
    monkeypatch.setattr(collector_mod, "FLUSH_INTERVAL_S", 0.05)
    messages = [_msg("BTCUSDT", 1, T1), _msg("BTCUSDT", 2, T1 + 1000)]
    task = asyncio.create_task(
        run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=None,
            recv_timeout_s=0.1,
            ws_factory=lambda: FakeWS(messages, keepalive_ms=10),
        )
    )
    await asyncio.sleep(0.5)
    raw_path = raw_jsonl_path(tmp_path, DAY1, "BTCUSDT")
    assert raw_path.exists()
    assert os.path.getsize(raw_path) > 0  # periodic flush hit the disk mid-run
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


async def test_collector_writes_heartbeat_during_and_after_run(
    tmp_path, monkeypatch
) -> None:
    """Liveness: heartbeat is written during the run and finalized on exit."""
    monkeypatch.setattr(collector_mod, "FLUSH_INTERVAL_S", 0.05)
    messages = [_msg("BTCUSDT", 1, T1), _msg("BTCUSDT", 2, T1 + 1000)]
    task = asyncio.create_task(
        run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=2.0,
            recv_timeout_s=0.1,
            heartbeat_interval_s=0.05,
            ws_factory=lambda: FakeWS(messages, keepalive_ms=10),
        )
    )
    await asyncio.sleep(0.3)
    hb = json.loads(heartbeat_path(tmp_path).read_text(encoding="utf-8"))
    assert hb["running"] is True
    assert hb["messages_seen"] >= 1
    assert hb["active_day"] == "2026-08-21"
    assert hb["file_sizes"]["BTCUSDT"]["raw_bytes"] > 0  # process-side truth
    result = await task
    final = json.loads(heartbeat_path(tmp_path).read_text(encoding="utf-8"))
    assert final["running"] is False
    assert final["partial_day"] == "2026-08-21"
    assert final["messages_seen"] == result["messages_seen"]


async def test_stop_event_stops_gracefully_with_summary(tmp_path) -> None:
    """stop_event gives Ctrl+C-equivalent graceful stop that returns data."""
    stop_event = asyncio.Event()
    messages = [_msg("BTCUSDT", 1, T1), _msg("BTCUSDT", 2, T1 + 1000)]
    task = asyncio.create_task(
        run_collector(
            symbols=["BTCUSDT"],
            root=str(tmp_path),
            max_seconds=None,
            recv_timeout_s=0.1,
            stop_event=stop_event,
            ws_factory=lambda: FakeWS(messages, keepalive_ms=10),
        )
    )
    await asyncio.sleep(0.3)
    stop_event.set()
    result = await asyncio.wait_for(asyncio.shield(task), timeout=5)
    assert result["messages_seen"] >= 1
    assert result["partial_day"] == "2026-08-21"
    assert task.done() and not task.cancelled()
    # writers closed -> data flushed and readable
    raw_path = raw_jsonl_path(tmp_path, DAY1, "BTCUSDT")
    with gzip.open(raw_path, "rt", encoding="utf-8") as f:
        lines = [line for line in f if line.strip()]
    assert len(lines) >= 1
