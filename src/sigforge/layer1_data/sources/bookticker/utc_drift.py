"""Minimal explicit UTC drift verification for the bookTicker collector.

Produces an auditable ``clock_check`` record comparing the local system UTC
clock against Binance Futures server time (``fapi/v1/time``).  The pure
``evaluate_drift`` function is fully testable without network; the network
fetch is only invoked at collector start when explicitly enabled.
"""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime, timezone
from typing import Callable

DRIFT_THRESHOLD_S = 1.0
SERVER_TIME_URL = "https://fapi.binance.com/fapi/v1/time"


def _iso(epoch_ms: float) -> str:
    return datetime.fromtimestamp(epoch_ms / 1000.0, tz=timezone.utc).isoformat()


def evaluate_drift(
    local_epoch_ms: float,
    reference_epoch_ms: float,
    threshold_s: float = DRIFT_THRESHOLD_S,
) -> dict:
    """Compare local UTC clock against a reference; threshold in seconds."""
    observed_s = (local_epoch_ms - reference_epoch_ms) / 1000.0
    status = "PASS" if abs(observed_s) <= threshold_s else "FAIL"
    return {
        "clock_check": "UTC_DRIFT_CHECK",
        "checked_at_utc": _iso(reference_epoch_ms),
        "local_utc": _iso(local_epoch_ms),
        "observed_drift_s": round(observed_s, 6),
        "threshold_s": threshold_s,
        "status": status,
    }


def fetch_binance_server_time_ms() -> int:
    """Fetch Binance Futures server time (keyless public endpoint)."""
    req = urllib.request.Request(
        SERVER_TIME_URL,
        headers={"User-Agent": "sigforge-bbo-collector/0.1"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # fail-closed on any transport/parse error
        raise RuntimeError(f"UTC clock check: server time fetch failed: {exc}") from exc
    server_time = body.get("serverTime")
    if not isinstance(server_time, int):
        raise RuntimeError(
            "UTC clock check: server time response missing serverTime"
        )
    return server_time


def run_clock_check(
    *,
    threshold_s: float = DRIFT_THRESHOLD_S,
    now_ms: int | None = None,
    fetch_ms: Callable[[], int] | None = None,
) -> dict:
    """Run one drift check; ``fetch_ms`` is injectable for tests.

    A transport failure propagates as RuntimeError (fail-closed: the caller
    must not start collection without a successful drift check).
    """
    local_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    try:
        reference_ms = (fetch_ms or fetch_binance_server_time_ms)()
    except Exception as exc:  # fail-closed: no collection without a check
        raise RuntimeError(f"UTC clock check failed: {exc}") from exc
    record = evaluate_drift(local_ms, reference_ms, threshold_s)
    record["source"] = "binance_fapi_server_time"
    return record
