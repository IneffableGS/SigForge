from __future__ import annotations

WHALE_ACCUMULATING = "accumulating"
WHALE_DISTRIBUTING = "distributing"
WHALE_NEUTRAL = "neutral"


def whale_from_netflow(netflow: float | None) -> str:
    if netflow is None:
        return WHALE_NEUTRAL
    if netflow > 0:
        return WHALE_ACCUMULATING
    if netflow < 0:
        return WHALE_DISTRIBUTING
    return WHALE_NEUTRAL


def whale_from_mempool_fees(fastest_fee_sat_vb: float | None, *, hot: float = 50.0) -> str:
    if fastest_fee_sat_vb is None:
        return WHALE_NEUTRAL
    if fastest_fee_sat_vb >= hot:
        return WHALE_ACCUMULATING
    return WHALE_NEUTRAL


def base_asset(symbol: str) -> str:
    return symbol.split(":")[0].split("/")[0].upper()
