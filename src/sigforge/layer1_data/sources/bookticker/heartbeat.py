"""Collector heartbeat / liveness observability.

The heartbeat is the authoritative liveness signal for a running collector.
Operators must NEVER infer "stalled" from external file sizes alone: gzip
buffers may not be visible on disk until the writer is closed, so a 0-byte
external stat does not mean the collector is idle. The heartbeat carries
process-side counters and per-symbol file sizes as seen by the collector
itself, plus reconnect state and the active UTC day.

Written atomically (temp file + ``os.replace``) so external monitors always
see a complete JSON document. ``running=false`` is written on graceful exit.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def heartbeat_path(root: str | Path) -> Path:
    return Path(root) / "heartbeat.json"


def write_heartbeat(
    *,
    root: str | Path,
    pid: int,
    start_ts: str,
    ts: str,
    messages_seen: int,
    malformed: int,
    duplicates: int,
    u_skip_count: int,
    reconnect_attempts: int,
    active_day: str | None,
    partial_day: str | None = None,
    symbols: list[str],
    file_sizes: dict[str, dict[str, int]],
    running: bool,
    collector_version: str,
) -> dict[str, Any]:
    """Write the current heartbeat atomically; returns the written body."""
    body: dict[str, Any] = {
        "protocol": "bookticker-collector-heartbeat-v1",
        "pid": pid,
        "start_ts": start_ts,
        "ts": ts,
        "running": running,
        "messages_seen": messages_seen,
        "malformed": malformed,
        "duplicates": duplicates,
        "u_skip_count": u_skip_count,
        "reconnect_attempts": reconnect_attempts,
        "active_day": active_day,
        "partial_day": partial_day,
        "symbols": sorted(set(symbols)),
        "file_sizes": file_sizes,
        "collector_version": collector_version,
    }
    target = heartbeat_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(body, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, target)
    return body


def heartbeat_file_sizes(writers: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Per-symbol raw/csv sizes as seen by the collector process.

    Uses ``os.path.getsize`` on the open writer paths. A nonzero value proves
    bytes have reached the filesystem from the process's own view, even when an
    external stat appears stale; a zero value means the gzip buffer has not yet
    been persisted (normal mid-run, not a stall).
    """
    sizes: dict[str, dict[str, int]] = {}
    for symbol, writer in sorted(writers.items()):
        try:
            raw_bytes = os.path.getsize(writer.raw_path)
            csv_bytes = os.path.getsize(writer.csv_path)
        except OSError:
            raw_bytes = -1
            csv_bytes = -1
        sizes[symbol] = {"raw_bytes": raw_bytes, "csv_bytes": csv_bytes}
    return sizes
