from __future__ import annotations

import re
from datetime import datetime, timezone

from sigforge.core.config.settings import UniverseFilterSettings

_LEVERAGE_RE = re.compile(
    r"(UP|DOWN|BULL|BEAR|2L|2S|3L|3S)(/USDT)$",
    re.IGNORECASE,
)


def is_leverage_token(symbol: str) -> bool:
    base = symbol.split("/")[0] if "/" in symbol else symbol
    if _LEVERAGE_RE.search(symbol):
        return True
    return any(
        base.endswith(suffix)
        for suffix in ("UP", "DOWN", "BULL", "BEAR", "2L", "2S", "3L", "3S")
    )


def apply_universe_filters(
    symbols: list[str],
    *,
    filters: UniverseFilterSettings,
    volumes: dict[str, float] | None = None,
    listing_dates: dict[str, float] | None = None,
) -> list[str]:
    """Filter and rank symbols by 24h quote volume (descending)."""
    volumes = volumes or {}
    listing_dates = listing_dates or {}
    exclude = {s.upper() for s in filters.exclude_symbols}
    cutoff_ms: float | None = None
    if filters.min_listing_days > 0:
        cutoff_ms = (
            datetime.now(timezone.utc).timestamp() * 1000.0
            - filters.min_listing_days * 86400_000.0
        )

    kept: list[tuple[str, float]] = []
    for sym in symbols:
        if sym.upper() in exclude:
            continue
        if filters.exclude_leverage_tokens and is_leverage_token(sym):
            continue
        if cutoff_ms is not None:
            onboard = listing_dates.get(sym)
            # Missing listing date -> keep (no false exclusion); a present
            # date strictly after the cutoff -> too new -> exclude.
            if onboard is not None and float(onboard) > cutoff_ms:
                continue
        vol = volumes.get(sym)
        if vol is not None and vol < filters.min_volume_24h_usdt:
            continue
        kept.append((sym, vol if vol is not None else 0.0))

    kept.sort(key=lambda x: x[1], reverse=True)
    out = [sym for sym, _ in kept]
    if filters.max_symbols > 0:
        out = out[: filters.max_symbols]
    return out
