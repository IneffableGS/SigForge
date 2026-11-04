"""Symbol whitelist + universe version contract (ADR-0513 D3 / R0-1 / R0-5).

The hand-picked candidate lists below generate universe v1 / v2, which the claim plane and the
amended derivative units still use; they are historical constants (symbol standard,
CHG-2026-11-013). New research and every collector read the rule-based crypto 20 index
(``layer0_universe.crypto_index``, ``data/universe/binance_index20_v1.json``).

Fixed, auditable, reproducible Binance whitelist + universe version.
B-2 fail-fast: testnet and market_type MUST be explicitly provided by any
caller - ccxt defaults (testnet=True / spot) are never silently used.
Availability preflight (R0-5) verifies every candidate symbol against the
real Binance API via load_markets(); unavailable symbols are explicitly
recorded and excluded - never silently swallowed.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

# Fixed, auditable candidate list (major USDT pairs). Availability is verified
# against the real Binance API before a whitelist is finalized (R0-5).
BINANCE_SPOT_USDT_CANDIDATES: tuple[str, ...] = (
    "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
    "ADA/USDT", "DOGE/USDT", "AVAX/USDT", "LINK/USDT", "DOT/USDT",
    "MATIC/USDT", "UNI/USDT", "ATOM/USDT", "LTC/USDT", "BCH/USDT",
    "NEAR/USDT", "APT/USDT", "ARB/USDT", "OP/USDT", "SUI/USDT",
)

# v2 (HG-AUDIT-1025-12): MATIC/USDT was renamed POL/USDT on Binance; the v1 list is
# kept unchanged so universe v1 stays reproducible.
BINANCE_SPOT_USDT_CANDIDATES_V2: tuple[str, ...] = tuple(
    "POL/USDT" if s == "MATIC/USDT" else s for s in BINANCE_SPOT_USDT_CANDIDATES
)

# Default contract for NEW research and candidate selection (OI-17). Evidence
# already bound to binance_spot_v1 keeps naming v1 explicitly.
CURRENT_UNIVERSE_VERSION = "binance_spot_v2"

UNIVERSE_DIR = Path("data/universe")
MIN_WHITELIST_SYMBOLS = 10
DEFAULT_TIMEOUT_MS = 30000


def create_binance_exchange_strict(*, market_type: str, testnet: bool):
    """B-2 fail-fast: both params are REQUIRED; ccxt defaults are never used.

    Raises TypeError/ValueError when either param is omitted/invalid instead
    of silently falling back to ccxt default spot/testnet.
    """
    from sigforge.core.exchange.ccxt_factory import create_binance_exchange

    if not isinstance(testnet, bool):
        raise TypeError("testnet must be explicitly True/False (B-2)")
    if market_type not in ("spot", "future"):
        raise ValueError("market_type must be explicitly 'spot' or 'future' (B-2)")
    return create_binance_exchange(testnet=testnet, market_type=market_type)


def load_markets_availability(
    exchange, symbols: tuple[str, ...], *, require_active: bool = False
) -> dict[str, bool]:
    """Per-symbol availability against the real Binance API (R0-5).

    ``require_active`` also rejects listed-but-inactive markets (a delisted pair
    such as MATIC/USDT stays in load_markets with active=False); v1 was built
    without it and keeps that meaning.
    """
    markets = exchange.load_markets()
    return {
        symbol: symbol in markets and (not require_active or markets[symbol].get("active") is not False)
        for symbol in symbols
    }


def build_universe(
    *,
    market_type: str,
    testnet: bool,
    candidates: tuple[str, ...] = BINANCE_SPOT_USDT_CANDIDATES,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    version: int = 1,
    require_active: bool = False,
) -> dict:
    """Build the universe contract: availability preflight + versioned whitelist.

    Unavailable candidates are explicitly recorded (never silently dropped).
    The contract carries exchange / testnet / market_type / generated_at and a
    content fingerprint so I2/I3/R0/R1/R2 can reproduce this exact universe.
    """
    exchange = create_binance_exchange_strict(market_type=market_type, testnet=testnet)
    exchange.timeout = timeout_ms
    availability = load_markets_availability(exchange, candidates, require_active=require_active)
    available = [s for s in candidates if availability[s]]
    unavailable = [s for s in candidates if not availability[s]]
    now = datetime.now(timezone.utc).isoformat()
    fingerprint = hashlib.sha256(
        json.dumps(
            {
                "exchange": "binance",
                "market_type": market_type,
                "testnet": testnet,
                "candidates": list(candidates),
                "available": available,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:12]
    version_id = f"binance_{market_type}_v{int(version)}"
    return {
        "universe_version": version_id,
        "fingerprint": fingerprint,
        "exchange": "binance",
        "testnet": testnet,
        "market_type": market_type,
        "generated_at": now,
        "candidates": list(candidates),
        "symbols": available,
        "unavailable": unavailable,
        "constraints": {
            "min_symbols": MIN_WHITELIST_SYMBOLS,
            "timeframe": "4h",
            "note": (
                "whitelist fixed + versioned; availability verified via ccxt "
                "load_markets (R0-5); unavailable symbols recorded, never silent"
            ),
        },
    }

