"""Sync Universe builder — ETAS §2.2b."""

from __future__ import annotations

from collections.abc import Iterable


def build_sync_universe(
    *,
    local_open_symbols: Iterable[str],
    recoverable_order_symbols: Iterable[str],
    configured_universe: Iterable[str],
) -> list[str]:
    """Union of local opens, recoverable orders, and configured trade universe."""
    symbols: set[str] = set()
    for group in (local_open_symbols, recoverable_order_symbols, configured_universe):
        for raw in group:
            symbol = str(raw).strip()
            if symbol:
                symbols.add(symbol)
    return sorted(symbols)
