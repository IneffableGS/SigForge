from __future__ import annotations

import math

ORDERBOOK_FACTOR_IDS: list[str] = [
    "ob_imbalance",
    "ob_spread_bps",
    "ob_microprice_dev",
    "ob_depth_slope",
    "ob_tob_concentration",
]

_NEAR_LEVELS = 5


def _notional(levels: list) -> float:
    total = 0.0
    for level in levels:
        try:
            price, qty = float(level[0]), float(level[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        total += price * qty
    return total


def compute_orderbook(ob: dict | None) -> dict[str, float]:
    """Single-snapshot orderbook factors. Never raises; missing -> {}."""
    if not ob:
        return {}
    bids = ob.get("bids") or []
    asks = ob.get("asks") or []
    if not bids or not asks:
        return {}
    try:
        best_bid = float(ob.get("best_bid") or bids[0][0])
        best_ask = float(ob.get("best_ask") or asks[0][0])
        bid_qty0 = float(bids[0][1])
        ask_qty0 = float(asks[0][1])
    except (TypeError, ValueError, IndexError, KeyError):
        return {}
    if not (math.isfinite(best_bid) and math.isfinite(best_ask)):
        return {}
    if best_bid <= 0 or best_ask <= 0:
        return {}
    mid = (best_bid + best_ask) / 2.0
    if mid <= 0:
        return {}

    out: dict[str, float] = {}

    imbalance = ob.get("imbalance")
    if imbalance is None:
        bid_notional = _notional(bids)
        ask_notional = _notional(asks)
        total = bid_notional + ask_notional
        if total > 0:
            out["ob_imbalance"] = (bid_notional - ask_notional) / total
    else:
        try:
            out["ob_imbalance"] = float(imbalance)
        except (TypeError, ValueError):
            pass

    spread_bps = ob.get("spread_bps")
    if spread_bps is None:
        spread_bps = (best_ask - best_bid) / mid * 10000.0
    try:
        out["ob_spread_bps"] = -float(spread_bps)
    except (TypeError, ValueError):
        pass

    denom = bid_qty0 + ask_qty0
    if denom > 0:
        microprice = (best_bid * ask_qty0 + best_ask * bid_qty0) / denom
        out["ob_microprice_dev"] = (microprice - mid) / mid * 10000.0

    bid_notional = _notional(bids)
    ask_notional = _notional(asks)
    total_notional = bid_notional + ask_notional
    if total_notional > 0:
        near_notional = _notional(bids[:_NEAR_LEVELS]) + _notional(asks[:_NEAR_LEVELS])
        out["ob_depth_slope"] = near_notional / total_notional
        tob_notional = best_bid * bid_qty0 + best_ask * ask_qty0
        out["ob_tob_concentration"] = tob_notional / total_notional

    return out
