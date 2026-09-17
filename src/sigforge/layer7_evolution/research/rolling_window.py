"""Rolling 1H / 30D production research window (Gate 1 mainline, 2026-09-16).

Pure research-plane functions: assemble
``latest closed 1H bar + preceding rolling 30D context`` from an OHLCV bar
sequence with closed-only, continuity, provenance and fail-closed semantics.

This is the *production research window*: it is NOT the H-BBO-CD Discovery
window (``discovery_window_days``) and it is NOT a "collect 30 days before you
may start" timer. Every new closed 1H bar yields a new window whose ``as_of``
is that bar's close boundary.

No IO, no runtime, no registry, no CLI; never imports execution / OMS /
certification / candidate modules, and never places orders.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.governance import dataset_fingerprint

TIMEFRAME = "1h"
INTERVAL_MS = 3_600_000
DEFAULT_WINDOW_BARS = 30 * 24  # 30 rolling days of 1H bars
# Freshness: an hourly decision cycle runs right after a bar closes, so the
# natural bound is one interval. It is an explicit parameter, not a magic TTL;
# ``max_staleness_ms=0`` enforces the strictest rule (as_of == bar close).
DEFAULT_MAX_STALENESS_MS = INTERVAL_MS

REASON_NO_BARS = "NO_BARS"
REASON_DUPLICATE_OR_OUT_OF_ORDER = "DUPLICATE_OR_OUT_OF_ORDER_TIMESTAMP"
REASON_WRONG_TIMEFRAME_OR_GAP = "WRONG_TIMEFRAME_OR_GAP"
REASON_NO_CLOSED_BAR = "NO_CLOSED_BAR"
REASON_INSUFFICIENT_BARS = "INSUFFICIENT_BARS"
REASON_STALE_DATA = "STALE_DATA"


class RollingWindowError(ValueError):
    """Fail-closed rolling-window construction failure (carries a reason code)."""

    def __init__(self, reason: str, detail: str = "") -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}{': ' + detail if detail else ''}")


@dataclass(frozen=True)
class RollingWindow:
    """One immutable rolling research window with full provenance."""

    symbol: str
    timeframe: str
    as_of_ms: int
    window_start_ms: int
    window_end_ms: int
    latest_closed_open_time_ms: int
    latest_closed_close_time_ms: int
    bar_count: int
    source: str
    source_identity: str
    fingerprint: str
    bars: tuple[OHLCVBar, ...]
    dropped_unclosed_bars: int = 0

    def manifest(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "source": self.source,
            "source_identity": self.source_identity,
            "bar_count": self.bar_count,
            "as_of_ms": self.as_of_ms,
            "window_start_ms": self.window_start_ms,
            "window_end_ms": self.window_end_ms,
            "bars": [
                [
                    int(bar.timestamp),
                    float(bar.open),
                    float(bar.high),
                    float(bar.low),
                    float(bar.close),
                    float(bar.volume),
                ]
                for bar in self.bars
            ],
        }


def build_rolling_window(
    bars: Sequence[OHLCVBar],
    *,
    symbol: str,
    as_of_ms: int,
    source: str,
    source_identity: str = "",
    window_bars: int = DEFAULT_WINDOW_BARS,
    max_staleness_ms: int = DEFAULT_MAX_STALENESS_MS,
) -> RollingWindow:
    """Build ``latest closed 1H + preceding window_bars-1``; fail-closed.

    ``as_of_ms`` is the single frozen observation boundary: any bar whose close
    time is after it is in-progress and is dropped (closed-only guard, mirroring
    the approved Experiment-0 semantic). Gaps, duplicates, out-of-order or
    non-1H spacing are rejected — missing bars are never filled.
    """
    if not symbol or not symbol.strip():
        raise RollingWindowError(REASON_NO_BARS, "symbol is required")
    if not isinstance(as_of_ms, int) or as_of_ms <= 0:
        raise RollingWindowError(REASON_NO_BARS, f"invalid as_of_ms={as_of_ms!r}")
    if window_bars < 1:
        raise RollingWindowError(REASON_INSUFFICIENT_BARS, f"window_bars={window_bars}")
    if max_staleness_ms < 0:
        raise RollingWindowError(REASON_STALE_DATA, f"max_staleness_ms={max_staleness_ms}")
    if not bars:
        raise RollingWindowError(REASON_NO_BARS, "empty bar sequence")

    # Pass 1: ordering (duplicate / out-of-order), so a swapped pair is always
    # reported as an ordering failure rather than as a forward "gap".
    prev: int | None = None
    for bar in bars:
        ts = int(bar.timestamp)
        if prev is not None and ts <= prev:
            raise RollingWindowError(
                REASON_DUPLICATE_OR_OUT_OF_ORDER,
                f"timestamp {ts} after {prev}",
            )
        prev = ts
    # Pass 2: spacing (wrong timeframe / gap). Missing bars are never filled.
    prev = None
    for bar in bars:
        ts = int(bar.timestamp)
        if prev is not None and ts - prev != INTERVAL_MS:
            raise RollingWindowError(
                REASON_WRONG_TIMEFRAME_OR_GAP,
                f"spacing {ts - prev}ms (expected {INTERVAL_MS}ms) at {ts}",
            )
        prev = ts

    closed = [bar for bar in bars if int(bar.timestamp) + INTERVAL_MS <= as_of_ms]
    dropped = len(bars) - len(closed)
    if not closed:
        raise RollingWindowError(REASON_NO_CLOSED_BAR, f"as_of_ms={as_of_ms}")

    if len(closed) < window_bars:
        raise RollingWindowError(
            REASON_INSUFFICIENT_BARS,
            f"{len(closed)} closed bars < {window_bars}",
        )
    selected = closed[-window_bars:]

    latest_open = int(selected[-1].timestamp)
    latest_close = latest_open + INTERVAL_MS
    staleness = as_of_ms - latest_close
    if staleness > max_staleness_ms:
        raise RollingWindowError(
            REASON_STALE_DATA,
            f"latest closed bar is {staleness}ms old (> {max_staleness_ms}ms)",
        )

    window = RollingWindow(
        symbol=symbol,
        timeframe=TIMEFRAME,
        as_of_ms=int(as_of_ms),
        window_start_ms=int(selected[0].timestamp),
        window_end_ms=latest_close,
        latest_closed_open_time_ms=latest_open,
        latest_closed_close_time_ms=latest_close,
        bar_count=len(selected),
        source=source,
        source_identity=source_identity,
        fingerprint="",
        bars=tuple(selected),
        dropped_unclosed_bars=dropped,
    )
    return RollingWindow(
        **{**window.__dict__, "fingerprint": dataset_fingerprint(window.manifest())}
    )
