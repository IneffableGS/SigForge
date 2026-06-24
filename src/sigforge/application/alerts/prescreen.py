from __future__ import annotations

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts


def lite_prescreen_passes(
    bars: list[OHLCVBar] | list[dict],
    *,
    min_bars: int = 30,
) -> bool:
    """Lightweight MA20+RSI trend filter — skip full analyze when neutral."""
    dicts = ohlcv_bars_to_dicts(bars)
    if len(dicts) < min_bars:
        return True
    ind = compute_indicators(dicts)
    price = ind.get("price") or 0.0
    ma20 = ind.get("ma20")
    rsi = ind.get("rsi")
    if ma20 is None or rsi is None:
        return False
    if price > ma20 and rsi < 70:
        return True
    if price < ma20 and rsi > 30:
        return True
    return False
