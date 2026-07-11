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


def netflow_proxy_from_whale(whale: str | None) -> float | None:
    """Signed [-1, 1] scale from whale_activity — not USD netflow."""
    if whale == WHALE_ACCUMULATING:
        return 0.5
    if whale == WHALE_DISTRIBUTING:
        return -0.5
    return None


def netflow_proxy_from_mempool_fees(fastest_fee_sat_vb: float | None, *, hot: float = 50.0) -> float | None:
    """Signed proxy from fee pressure; uses same hot threshold as whale_from_mempool_fees."""
    if fastest_fee_sat_vb is None:
        return None
    if fastest_fee_sat_vb >= hot:
        return 0.5
    return None


def base_asset(symbol: str) -> str:
    return symbol.split(":")[0].split("/")[0].upper()
