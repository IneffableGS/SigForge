"""Research point-in-time universe membership (HG-EVOLVE-1103 D4).

For historical research only: each month's members are the ``top_n`` eligible USDT
spot pairs by quote volume of the *previous* month, so a coin that later collapsed
or was delisted is still a member while it was large. The governed universe
contracts (``data/universe/binance_spot_v1.json`` / ``v2``) are fixed whitelists
and stay the only universes of the claim plane and the prospective units.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

STABLE_BASES = frozenset({"USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP", "PAX", "UST", "USTC", "SUSD", "EUR",
                          "GBP", "AUD", "TRY", "BRL", "AEUR", "EURI", "USDE", "XUSD", "BFUSD", "USD1", "RLUSD",
                          "PYUSD", "PAXG", "WBTC", "WBETH", "BETH"})
LEVERAGED_SUFFIXES = ("UP", "DOWN", "BULL", "BEAR")


def eligible_symbol(symbol: str) -> bool:
    """USDT-quoted, not a stablecoin / fiat / wrapped asset, not a leveraged token."""
    if not symbol.endswith("USDT"):
        return False
    base = symbol[: -len("USDT")]
    return bool(base) and base not in STABLE_BASES and not base.endswith(LEVERAGED_SUFFIXES)


def _previous_month(month: str) -> str:
    year, mon = int(month[:4]), int(month[5:7])
    return f"{year - 1}-12" if mon == 1 else f"{year}-{mon - 1:02d}"


def monthly_membership(
    volumes: Mapping[str, Mapping[str, float]], *, months: Sequence[str], top_n: int,
) -> dict[str, list[str]]:
    """month ("YYYY-MM") -> sorted members ranked on the previous month's quote volume."""
    out: dict[str, list[str]] = {}
    for month in months:
        prior = _previous_month(month)
        ranked = sorted(((vol[prior], sym) for sym, vol in volumes.items()
                         if eligible_symbol(sym) and vol.get(prior)), reverse=True)
        out[month] = sorted(sym for _, sym in ranked[:top_n])
    return out
