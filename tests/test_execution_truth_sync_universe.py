"""Phase 1B — Sync Universe builder (ETAS §2.2b)."""

from __future__ import annotations

from sigforge.layer5_execution.truth.sync_universe import build_sync_universe


def test_sync_universe_is_union_sorted_unique() -> None:
    got = build_sync_universe(
        local_open_symbols=["ETH/USDT", "BTC/USDT"],
        recoverable_order_symbols=["BTC/USDT", "SOL/USDT"],
        configured_universe=["BTC/USDT", "XRP/USDT"],
    )
    assert got == ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT"]


def test_sync_universe_drops_empty_strings() -> None:
    got = build_sync_universe(
        local_open_symbols=["", "BTC/USDT"],
        recoverable_order_symbols=[],
        configured_universe=["  "],
    )
    assert got == ["BTC/USDT"]
