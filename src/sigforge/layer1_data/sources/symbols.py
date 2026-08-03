from __future__ import annotations


def binance_futures_symbol(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.replace("/", "").upper()
