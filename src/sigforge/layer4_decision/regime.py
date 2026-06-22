from __future__ import annotations

from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.schema import AnalystReport
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer3_research.schema import Research


def detect_regime(snapshot: MarketSnapshot, reports: list[AnalystReport]) -> str:
    if snapshot.fear_greed_index is not None and (
        snapshot.fear_greed_index >= 85 or snapshot.fear_greed_index <= 10
    ):
        return "event_risk"
    if any(r.metadata.get("event_risk") for r in reports):
        return "event_risk"

    ohlcv = ohlcv_bars_to_dicts(snapshot.ohlcv)
    if not ohlcv:
        return "ranging"

    indicators = compute_indicators(ohlcv)
    volatility = indicators.get("volatility") or 0.0
    ma20, ma50 = indicators.get("ma20"), indicators.get("ma50")

    if volatility > 0.035:
        return "high_volatility"
    if ma20 is not None and ma50 is not None and abs(ma20 - ma50) / ma50 > 0.02:
        return "trending"
    return "ranging"
