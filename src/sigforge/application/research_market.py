"""Binance Spot vs Futures market profile for the canonical research data-path.

Generic, H03-agnostic adapter. An explicit market selection maps to the
dataset_ref prefix, venue, provider, manifest market_type, and CCXT market
type. Spot is the historical default (backward compatible). Futures means
Binance Futures USDT-M perpetual via a real CCXT futures configuration --
never a string-label rename of spot bytes.

Invalid, ambiguous, or conflicting market configuration fails closed.
"""

from __future__ import annotations

from typing import Any

MARKET_SPOT = "spot"
MARKET_FUTURES = "futures"

REASON_MARKET_UNKNOWN = "MARKET_UNKNOWN"
REASON_MARKET_SOURCE_CONFLICT = "MARKET_SOURCE_CONFLICT"


class MarketProfileError(ValueError):
    """Unknown, ambiguous, or conflicting market configuration (fail-closed)."""


_DATASET_PREFIX = {
    MARKET_SPOT: "binance-spot",
    MARKET_FUTURES: "binance-futures",
}

_VENUE = {
    MARKET_SPOT: "binance_spot_public",
    MARKET_FUTURES: "binance_futures_public",
}

_PROVIDER = {
    MARKET_SPOT: "ccxt-binance-spot-public",
    MARKET_FUTURES: "ccxt-binance-futures-public",
}

#: Manifest-level market_type. Singular "future" matches the existing
#: h03-v1b fetch_provenance precedent (market_type="future").
_MANIFEST_MARKET_TYPE = {
    MARKET_SPOT: "spot",
    MARKET_FUTURES: "future",
}

#: CCXT-level market type passed to create_binance_exchange.
_CCXT_MARKET_TYPE = {
    MARKET_SPOT: "spot",
    MARKET_FUTURES: "future",
}

#: CCXT-flavoured aliases that unambiguously mean futures-lineage markets.
_CCXT_FUTURES_ALIASES = frozenset({"future", "futures", "swap", "linear", "perpetual"})


def normalize_market(value: Any) -> str:
    """Normalize an explicit market label to "spot" | "futures" (fail-closed)."""
    if isinstance(value, str) and value.strip().lower() == MARKET_SPOT:
        return MARKET_SPOT
    if isinstance(value, str) and value.strip().lower() in ("futures", "future"):
        return MARKET_FUTURES
    raise MarketProfileError(f"{REASON_MARKET_UNKNOWN}:{value!r}")


def _market_from_ccxt(raw: Any) -> str | None:
    """Map a CCXT market_type to the canonical label (None if unrecognized)."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    token = raw.strip().lower()
    if token == MARKET_SPOT:
        return MARKET_SPOT
    if token in _CCXT_FUTURES_ALIASES:
        return MARKET_FUTURES
    return None


def _market_from_source(source: Any) -> str | None:
    """Derive the canonical market from a source's market_type attribute.

    Returns None when the source carries no market_type (e.g. static/stub
    test sources). Raises when a present-but-unrecognized market_type would
    otherwise be silently mislabelled.
    """
    if source is None:
        return None
    raw = getattr(source, "market_type", None)
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    mapped = _market_from_ccxt(raw)
    if mapped is None:
        raise MarketProfileError(f"{REASON_MARKET_UNKNOWN}:source:{raw!r}")
    return mapped


def resolve_market(explicit: Any = None, *, source: Any = None,
                   default: Any = MARKET_SPOT) -> str:
    """Resolve the effective market: explicit > source-derived > default.

    An explicit label conflicting with a recognizable source market_type
    fails closed (no silent relabelling in either direction).
    """
    if explicit is not None:
        normalized = normalize_market(explicit)
        derived = _market_from_source(source)
        if derived is not None and derived != normalized:
            raise MarketProfileError(
                f"{REASON_MARKET_SOURCE_CONFLICT}:explicit={normalized!r}"
                f"!=source={derived!r}"
            )
        return normalized
    derived = _market_from_source(source)
    if derived is not None:
        return derived
    if default is None:
        raise MarketProfileError(f"{REASON_MARKET_UNKNOWN}:no-market-configured")
    return normalize_market(default)


def ccxt_market_type_for(market: Any) -> str:
    """CCXT market_type for exchange construction (real futures config)."""
    return _CCXT_MARKET_TYPE[normalize_market(market)]


def dataset_prefix_for(market: Any) -> str:
    return _DATASET_PREFIX[normalize_market(market)]


def venue_for(market: Any) -> str:
    return _VENUE[normalize_market(market)]


def provider_for(market: Any) -> str:
    return _PROVIDER[normalize_market(market)]


def manifest_market_type_for(market: Any) -> str:
    return _MANIFEST_MARKET_TYPE[normalize_market(market)]


def build_dataset_ref(*, market: Any, symbol: str, timeframe: str,
                      first_ts_ms: int, last_ts_ms: int) -> str:
    """Build the dataset_ref with a truthful market prefix (no spot fakery)."""
    prefix = dataset_prefix_for(market)
    compact = str(symbol).replace("/", "").lower()
    return f"{prefix}-{compact}-{timeframe}-{int(first_ts_ms)}-{int(last_ts_ms)}"


def make_ohlcv_source(market: Any, *, testnet: bool = False,
                      api_key: str = "", api_secret: str = "") -> Any:
    """Construct a real CCXT OHLCV source for the requested market.

    Futures returns a source wired to a real CCXT futures configuration
    (defaultType "future"); spot preserves the historical configuration.
    Unknown markets fail closed before any exchange object is constructed.
    """
    from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource

    normalized = normalize_market(market)
    return CcxtOHLCVSource(
        testnet=testnet,
        default_type=ccxt_market_type_for(normalized),
        api_key=api_key,
        api_secret=api_secret,
    )


__all__ = [
    "MARKET_FUTURES",
    "MARKET_SPOT",
    "MarketProfileError",
    "REASON_MARKET_SOURCE_CONFLICT",
    "REASON_MARKET_UNKNOWN",
    "build_dataset_ref",
    "ccxt_market_type_for",
    "dataset_prefix_for",
    "make_ohlcv_source",
    "manifest_market_type_for",
    "normalize_market",
    "provider_for",
    "resolve_market",
    "venue_for",
]
