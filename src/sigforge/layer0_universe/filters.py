from __future__ import annotations

import re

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
) -> list[str]:
    """Filter and rank symbols by 24h quote volume (descending)."""
    volumes = volumes or {}
    exclude = {s.upper() for s in filters.exclude_symbols}

    kept: list[tuple[str, float]] = []
    for sym in symbols:
        if sym.upper() in exclude:
            continue
        if filters.exclude_leverage_tokens and is_leverage_token(sym):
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
