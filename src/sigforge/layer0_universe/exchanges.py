from __future__ import annotations

from typing import Literal

MarketType = Literal["spot", "swap"]

SUPPORTED_EXCHANGES: dict[str, dict[str, object]] = {
    "binance": {
        "label": "Binance",
        "market_types": ["swap", "spot"],
        "ccxt_id": "binance",
        "default_quote": "USDT",
    },
    # phase 2
    "okx": {
        "label": "OKX",
        "market_types": ["swap", "spot"],
        "ccxt_id": "okx",
        "default_quote": "USDT",
        "enabled": False,
    },
    "bybit": {
        "label": "Bybit",
        "market_types": ["swap", "spot"],
        "ccxt_id": "bybit",
        "default_quote": "USDT",
        "enabled": False,
    },
}


def list_enabled_exchanges() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for ex_id, meta in SUPPORTED_EXCHANGES.items():
        if meta.get("enabled") is False:
            continue
        out.append(
            {
                "id": ex_id,
                "label": meta["label"],
                "market_types": list(meta["market_types"]),
                "default_quote": meta["default_quote"],
            }
        )
    return out


def resolve_ccxt_market_type(exchange_id: str, market_type: str) -> str:
    """Map universe market_type to ccxt defaultType."""
    if market_type == "swap":
        return "future" if exchange_id == "binance" else "swap"
    return "spot"
