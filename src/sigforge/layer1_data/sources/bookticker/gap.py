"""Per-symbol bookTicker update-id (``u``) continuity tracking.

The Binance ``bookTicker`` stream has no global sequence number; ``u`` is the
per-symbol update id. Overlaps after a reconnect are counted as duplicates and
forward jumps as gaps, so the 7-day audit can fail closed on real data loss.
"""

from __future__ import annotations


class UpdateIdTracker:
    def __init__(self) -> None:
        self.last_by_symbol: dict[str, int] = {}
        self.gaps: dict[str, list[dict[str, int]]] = {}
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
            self.gaps.setdefault(symbol, []).append(
                {
                    "from": prev,
                    "to": update_id,
                    "gap_events": update_id - prev - 1,
                    "event_time_ms": event_time_ms,
                    "local_time_ms": local_time_ms,
                }
            )
        self.last_by_symbol[symbol] = max(prev, update_id)
