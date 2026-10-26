"""Keyless Binance USDS-M Futures ``bookTicker`` collector (combined stream).

Subscribes to ``wss://fstream.binance.com/public/stream?streams=<sym>@bookTicker``
(the only routed URL valid since Binance's 2026-04-23 WebSocket migration),
captures every event, and writes per-symbol per-UTC-day WORM files:

- raw JSONL.gz (authoritative, full payload incl. per-symbol update id ``u``)
- normalized Tardis-compatible CSV.gz (consumed by ``book_ticker_acquisition``)

Fail-closed semantics: silence longer than ``WATCHDOG_EMPTY_S`` forces a
reconnect (bounded by ``MAX_RECONNECT_ATTEMPTS``); exhaustion raises. A day
that is already sealed refuses to start; a partial (current) UTC day is never
sealed -- only the previous, complete UTC day is sealed at rollover.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

import websockets

from sigforge.layer1_data.sources.bookticker.gap import UpdateIdTracker
from sigforge.layer1_data.sources.bookticker.disk_watermark import (
    StorageWatermarkError,
    assert_writable,
)
from sigforge.layer1_data.sources.bookticker.heartbeat import (
    heartbeat_file_sizes,
    write_heartbeat,
)
from sigforge.layer1_data.sources.bookticker.utc_drift import run_clock_check
from sigforge.layer1_data.sources.bookticker.manifest import (
    build_day_manifest,
    day_manifest_path,
)
from sigforge.layer1_data.sources.bookticker.rows import (
    exchange_symbol,
    payload_event_time_ms,
    payload_update_id,
    ws_to_csv_row,
)
from sigforge.layer1_data.sources.bookticker.worm import (
    DayWriter,
    normalized_csv_path,
    raw_jsonl_path,
    utc_day_of,
)

STREAM_BASE = "wss://fstream.binance.com/public/stream"
WATCHDOG_EMPTY_S = 60.0
MAX_RECONNECT_ATTEMPTS = 5
FLUSH_INTERVAL_S = 5.0
COLLECTOR_VERSION = "0.1.0"


def build_stream_url(symbols: list[str]) -> str:
    streams = "/".join(f"{s.lower()}@bookTicker" for s in sorted(set(symbols)))
    return f"{STREAM_BASE}?streams={streams}"


def backoff_seconds(attempt: int) -> float:
    """Exponential backoff capped at 60s plus small jitter."""
    base = min(60.0, 1.0 * (2 ** max(0, attempt)))
    return base + random.uniform(0, 0.5)


async def run_collector(
    *,
    symbols: list[str],
    root: str | Path,
    max_seconds: float | None = None,
    ws_factory: Callable[[], Awaitable[Any]] | None = None,
    recv_timeout_s: float = 10.0,
    stop_event: asyncio.Event | None = None,
    heartbeat_interval_s: float = FLUSH_INTERVAL_S,
    capacity_gb: float | None = None,
    watermark_check_interval_s: float = 60.0,
    utc_clock_check: bool = False,
    storage_guard: bool = False,
) -> dict[str, Any]:
    """Collect bookTicker events until ``max_seconds`` elapses or interrupted.

    ``ws_factory`` is a test seam returning an async context manager whose
    ``__aenter__`` yields an object with an async ``recv()`` (mirrors
    ``websockets.connect``). ``recv_timeout_s`` bounds each ``recv`` wait so the
    watchdog and ``max_seconds`` checks stay live. ``stop_event`` enables a
    Ctrl+C-equivalent graceful stop (``_GracefulStop`` -> summary returned,
    writers closed, data flushed). A heartbeat file is written periodically
    (``heartbeat_interval_s``) and once more on exit, so external monitors can
    distinguish "collecting into memory buffers" from a real stall without
    relying on external file-size stat.
    """
    root = Path(root)
    today = utc_day_of(int(time.time() * 1000))
    if day_manifest_path(root, today).exists():
        raise RuntimeError(
            f"day already sealed: {today.date()} (WORM: refusing overwrite)"
        )
    existing_today = sorted(
        symbol
        for symbol in symbols
        if raw_jsonl_path(root, today, symbol).exists()
        or normalized_csv_path(root, today, symbol).exists()
    )
    if existing_today:
        raise RuntimeError(
            "today's WORM files already exist for: "
            f"{existing_today} (refusing start before any connection)"
        )
    if storage_guard:
        assert_writable(root, capacity_gb)
    if utc_clock_check:
        clock = run_clock_check()
        if clock.get("status") != "PASS":
            raise RuntimeError(
                "collector UTC clock check failed: "
                f"status={clock.get('status')} "
                f"drift_s={clock.get('observed_drift_s')}"
            )
    url = build_stream_url(symbols)
    tracker = UpdateIdTracker()
    writers: dict[str, DayWriter] = {}
    last_csv_ts_by_symbol: dict[str, int] = {}
    active_day: datetime | None = None
    summary: dict[str, Any] = {
        "messages_seen": 0,
        "malformed": 0,
        "duplicates": 0,
        "u_skips": {},
        "symbols": sorted(set(symbols)),
        "days_sealed": 0,
        "day_seal_failures": [],
        "partial_day": None,
    }
    factory = ws_factory or (
        lambda: websockets.connect(url, ping_interval=20, max_size=2 ** 22)
    )
    start = time.monotonic()
    start_ts_iso = datetime.now(timezone.utc).isoformat()
    reconnect_attempt = 0
    recv_timeout = min(recv_timeout_s, WATCHDOG_EMPTY_S)
    last_flush_at = start
    last_heartbeat_at = start
    last_watermark_at = start
    hb_stop = asyncio.Event()

    def seal_active_day() -> None:
        """Close and seal the previous, complete UTC day (fail-closed on error)."""
        nonlocal active_day
        if active_day is None or not writers:
            return
        for w in writers.values():
            w.close()
        writers.clear()
        try:
            build_day_manifest(
                root=root,
                day=active_day,
                symbols=list(summary["symbols"]),
                run_id=f"run-{int(start)}",
                collector_version=COLLECTOR_VERSION,
            )
            summary["days_sealed"] += 1
        except (FileNotFoundError, FileExistsError) as exc:
            summary["day_seal_failures"].append(
                {"day": active_day.strftime("%Y-%m-%d"), "error": str(exc)}
            )
        active_day = None

    def _write_hb(*, running: bool) -> None:
        write_heartbeat(
            root=root,
            pid=os.getpid(),
            start_ts=start_ts_iso,
            ts=datetime.now(timezone.utc).isoformat(),
            messages_seen=summary["messages_seen"],
            malformed=summary["malformed"],
            duplicates=tracker.duplicates,
            u_skip_count=sum(
                rec["count"] for rec in tracker.u_skips.values()
            ),
            reconnect_attempts=reconnect_attempt,
            active_day=active_day.strftime("%Y-%m-%d") if active_day else None,
            partial_day=summary.get("partial_day"),
            symbols=summary["symbols"],
            file_sizes=heartbeat_file_sizes(writers),
            running=running,
            collector_version=COLLECTOR_VERSION,
        )

    async def _heartbeat_loop() -> None:
        while True:
            _write_hb(running=True)
            try:
                await asyncio.wait_for(hb_stop.wait(), timeout=heartbeat_interval_s)
                return
            except TimeoutError:
                continue

    hb_task = asyncio.create_task(_heartbeat_loop())

    try:
        while True:
            if stop_event is not None and stop_event.is_set():
                break
            if max_seconds is not None and time.monotonic() - start >= max_seconds:
                break
            try:
                async with factory() as ws:
                    got_message = False
                    while True:
                        if stop_event is not None and stop_event.is_set():
                            raise _GracefulStop
                        if max_seconds is not None and time.monotonic() - start >= max_seconds:
                            raise _GracefulStop
                        try:
                            # ``asyncio.timeout`` (3.11+) instead of
                            # ``asyncio.wait_for``: on Windows/Proactor,
                            # ``wait_for`` can swallow an outer task
                            # cancellation when the inner future completes in
                            # the same instant (``except CancelledError: if
                            # fut.done(): return fut.result()``), so an
                            # unbounded collector would never stop on Ctrl+C.
                            async with asyncio.timeout(recv_timeout):
                                raw = await ws.recv()
                        except TimeoutError:
                            if max_seconds is not None and time.monotonic() - start >= max_seconds:
                                raise _GracefulStop from None
                            raise _WatchdogTimeout(
                                f"watchdog: no message for {recv_timeout:.1f}s"
                            ) from None
                        reconnect_attempt = 0
                        summary["messages_seen"] += 1
                        # RG-05 fix: reset reconnect budget after first successful message
                        if not got_message:
                            reconnect_attempt = 0
                            got_message = True
                        msg = json.loads(raw)
                        symbol = exchange_symbol(msg)
                        e_ms = payload_event_time_ms(msg)
                        local_us = time.time_ns() // 1000
                        if symbol is None or e_ms is None:
                            summary["malformed"] += 1
                            continue
                        day = utc_day_of(e_ms)
                        if active_day is None:
                            active_day = day
                        elif day != active_day:
                            seal_active_day()
                            active_day = day
                        writer = writers.get(symbol)
                        if writer is None or writer.day != day:
                            if writer is not None:
                                writer.close()
                            writer = DayWriter(root, day, symbol)
                            writers[symbol] = writer
                            last_csv_ts_by_symbol[symbol] = -1
                        u = payload_update_id(msg)
                        if u is not None:
                            tracker.observe(symbol, u, e_ms, local_us // 1000)
                        writer.write_raw_line(json.dumps(msg, sort_keys=True))
                        row = ws_to_csv_row(msg, local_us)
                        if row is None:
                            summary["malformed"] += 1
                        else:
                            # Normalized CSV is a ms-resolution view (one row per
                            # symbol per ms, last event wins); raw keeps every
                            # event. Prevents same-ms events from tripping the
                            # coverage duplicate_ts check.
                            ts_us = int(row[1])
                            if ts_us != last_csv_ts_by_symbol.get(symbol):
                                writer.write_csv_row(row)
                                last_csv_ts_by_symbol[symbol] = ts_us
                        now = time.monotonic()
                        if now - last_flush_at >= FLUSH_INTERVAL_S:
                            for w in writers.values():
                                w.flush()
                            last_flush_at = now
                        if now - last_heartbeat_at >= heartbeat_interval_s:
                            _write_hb(running=True)
                            last_heartbeat_at = now
                        if (
                            storage_guard
                            and now - last_watermark_at >= watermark_check_interval_s
                        ):
                            assert_writable(root, capacity_gb)
                            last_watermark_at = now
            except _GracefulStop:
                break
            except StorageWatermarkError:
                raise
            except _WatchdogTimeout:
                reconnect_attempt += 1
                if reconnect_attempt > MAX_RECONNECT_ATTEMPTS:
                    raise RuntimeError(
                        "collector watchdog: no message for "
                        f"{recv_timeout:.1f}s after {MAX_RECONNECT_ATTEMPTS} "
                        "consecutive reconnect attempts"
                    ) from None
                await _interruptible_sleep(
                    backoff_seconds(reconnect_attempt - 1), stop_event
                )
            except Exception:
                reconnect_attempt += 1
                if reconnect_attempt > MAX_RECONNECT_ATTEMPTS:
                    raise RuntimeError(
                        "collector reconnect failed after "
                        f"{MAX_RECONNECT_ATTEMPTS} attempts"
                    ) from None
                await _interruptible_sleep(
                    backoff_seconds(reconnect_attempt - 1), stop_event
                )
    finally:
        hb_stop.set()
        await asyncio.gather(hb_task, return_exceptions=True)
        for w in writers.values():
            w.close()
        writers.clear()
        if active_day is not None:
            summary["partial_day"] = active_day.strftime("%Y-%m-%d")
        summary["u_skips"] = tracker.u_skips
        summary["duplicates"] = tracker.duplicates
        _write_hb(running=False)
    return summary


async def _interruptible_sleep(
    seconds: float, stop_event: asyncio.Event | None
) -> None:
    """Sleep that ends early when a graceful stop is requested."""
    if stop_event is None:
        await asyncio.sleep(seconds)
        return
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=seconds)
    except TimeoutError:
        pass


class _GracefulStop(Exception):
    """Internal signal: max_seconds reached; stop without sealing partial day."""


class _WatchdogTimeout(RuntimeError):
    """Hard fail-closed signal: stream silent beyond the watchdog window."""
