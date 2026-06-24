from __future__ import annotations


def base_symbol(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.split("/")[0].upper()


def binance_futures_symbol(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.replace("/", "").upper()
