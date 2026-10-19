"""H03 research market profile (Tier-1 derived only).

Pure, side-effect free mapping derived EXACTLY from the approved
H03-SOL-1H-V1 Tier-1 admission boundary. No Tier-2, no window dates,
no LOCK, no ResearchRun, no Evidence, no Qualification semantics.

Purpose: bridge the admission canonical symbol form (SOLUSDT) and the
ccxt market-data convention (SOL/USDT) without guessing, without
modifying existing validators, and without inventing dataset identity.
"""
from __future__ import annotations

H03_RESEARCH_UNIT_ID = "H03-SOL-1H-V1"
H03_SYMBOL_CANONICAL = "SOLUSDT"
H03_SYMBOL_CCXT = "SOL/USDT"
H03_VENUE = "binance"
H03_MARKET = "usdt-m-futures"
H03_SYMBOL_SCOPE = "single-symbol"
H03_TIMEFRAME_INTENT = "1h"
H03_BAR_SEMANTICS = "closed-candle"
H03_TIMEZONE = "UTC"
H03_SOURCE_POLICY = "real-binance-market-data-path"
H03_WINDOW_POLICY = "NEW-explicit-[start,end)"


class H03MarketProfileError(ValueError):
    """Unknown or ambiguous H03 market symbol (fail-closed)."""


def h03_ccxt_symbol(canonical: str) -> str:
    """Admission canonical symbol -> ccxt convention (exact, no guessing)."""
    text = str(canonical or "").strip()
    if text == H03_SYMBOL_CANONICAL:
        return H03_SYMBOL_CCXT
    raise H03MarketProfileError(f"H03_UNKNOWN_CANONICAL_SYMBOL:{canonical!r}")


def h03_canonical_symbol(ccxt_symbol: str) -> str:
    """ccxt convention -> admission canonical symbol (exact, no guessing)."""
    text = str(ccxt_symbol or "").strip()
    if text == H03_SYMBOL_CCXT:
        return H03_SYMBOL_CANONICAL
    raise H03MarketProfileError(f"H03_UNKNOWN_CCXT_SYMBOL:{ccxt_symbol!r}")


def assert_h03_symbol(value: str) -> str:
    """Accept either approved form, return canonical; reject everything else."""
    text = str(value or "").strip()
    if text == H03_SYMBOL_CANONICAL:
        return H03_SYMBOL_CANONICAL
    if text == H03_SYMBOL_CCXT:
        return H03_SYMBOL_CANONICAL
    raise H03MarketProfileError(f"H03_SYMBOL_MISMATCH:{value!r}")


def h03_market_profile() -> dict[str, str]:
    """Frozen Tier-1 market copy (no window dates, no Tier-2)."""
    return {
        "research_unit_id": H03_RESEARCH_UNIT_ID,
        "symbol_canonical": H03_SYMBOL_CANONICAL,
        "symbol_ccxt": H03_SYMBOL_CCXT,
        "venue": H03_VENUE,
        "market": H03_MARKET,
        "symbol_scope": H03_SYMBOL_SCOPE,
        "bar_timeframe_intent": H03_TIMEFRAME_INTENT,
        "bar_semantics": H03_BAR_SEMANTICS,
        "timezone": H03_TIMEZONE,
        "source_policy": H03_SOURCE_POLICY,
        "window_policy": H03_WINDOW_POLICY,
    }


__all__ = [
    "H03_BAR_SEMANTICS",
    "H03_MARKET",
    "H03_RESEARCH_UNIT_ID",
    "H03_SOURCE_POLICY",
    "H03_SYMBOL_CANONICAL",
    "H03_SYMBOL_CCXT",
    "H03_SYMBOL_SCOPE",
    "H03_TIMEFRAME_INTENT",
    "H03_TIMEZONE",
    "H03_VENUE",
    "H03_WINDOW_POLICY",
    "H03MarketProfileError",
    "assert_h03_symbol",
    "h03_canonical_symbol",
    "h03_ccxt_symbol",
    "h03_market_profile",
]
