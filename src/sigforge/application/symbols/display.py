"""User-facing symbol display (shared by the CLI and application services)."""

from __future__ import annotations


def display_symbol(symbol: str) -> str:
    """SOL/USDT:USDT -> SOL/USDT for user-facing output."""
    if ":" in symbol:
        return symbol.split(":", 1)[0]
    return symbol
