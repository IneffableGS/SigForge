"""Per-symbol bookTicker update-id (``u``) tracking.

Validated on live data (2026-08-21): ``u`` is the order-book update id, not a
per-message counter. bookTicker emits only top-of-book changes, so forward
``u`` jumps are NORMAL and must never be treated as data loss. ``u`` is used
only to detect duplicates / out-of-order delivery (``u <= prev``) after a
reconnect; forward jumps are recorded as informational ``u_skips``.
"""

from __future__ import annotations


class UpdateIdTracker:
    def __init__(self) -> None:
        self.last_by_symbol: dict[str, int] = {}
        self.u_skips: dict[str, dict[str, int]] = {}
        self.duplicates = 0
        self.counts: dict[str, int] = {}

    def observe(
        self,
        symbol: str,
        update_id: int,
        event_time_ms: int,
        local_time_ms: int,
    ) -> None:
        self.counts[symbol] = self.counts.get(symbol, 0) + 1
        prev = self.last_by_symbol.get(symbol)
        if prev is None:
            self.last_by_symbol[symbol] = update_id
            return
        if update_id <= prev:
            self.duplicates += 1
        elif update_id > prev + 1:
            skip = update_id - prev - 1
            rec = self.u_skips.setdefault(symbol, {"count": 0, "max_skip": 0})
            rec["count"] += 1
            rec["max_skip"] = max(rec["max_skip"], skip)
        self.last_by_symbol[symbol] = max(prev, update_id)
