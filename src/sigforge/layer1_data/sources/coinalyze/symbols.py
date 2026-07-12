from __future__ import annotations

from sigforge.layer1_data.sources.symbols import binance_futures_symbol


def coinalyze_binance_symbol(trading_symbol: str, *, exchange_code: str = "A") -> str:
    """Map SigForge symbol to Coinalyze futures symbol, e.g. BTC/USDT -> BTCUSDT_PERP.A."""
    base = binance_futures_symbol(trading_symbol)
    return f"{base}_PERP.{exchange_code}"
