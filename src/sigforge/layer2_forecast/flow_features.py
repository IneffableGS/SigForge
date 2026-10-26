from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer1_data.models import MarketSnapshot


@dataclass
class FlowFeatures:
    """Decision layer taker flow + execution layer whale-flow features from snapshot.orderflow."""

    taker_buy_usd: float = 0.0
    taker_sell_usd: float = 0.0
    taker_imbalance: float = 0.0
    cvd_volume: float = 0.0
    whale_trade_count: int = 0
    whale_buy_usd: float = 0.0
    whale_sell_usd: float = 0.0
    whale_imbalance: float = 0.0
    flow_available: bool = False
    source: str = ""


def extract_flow_features(snapshot: MarketSnapshot) -> FlowFeatures:
    feats = FlowFeatures()
    flow = snapshot.orderflow
    if not isinstance(flow, dict) or not flow:
        return feats
    feats.flow_available = True
    feats.source = str(flow.get("source", ""))
    buy = float(flow.get("taker_buy_notional", 0.0) or 0.0)
    sell = float(flow.get("taker_sell_notional", 0.0) or 0.0)
    feats.taker_buy_usd = buy
    feats.taker_sell_usd = sell
    if buy + sell > 0:
        feats.taker_imbalance = (buy - sell) / (buy + sell)
    feats.cvd_volume = float(flow.get("cvd", 0.0) or 0.0)
    feats.whale_trade_count = int(flow.get("whale_trade_count", 0) or 0)
    feats.whale_buy_usd = float(flow.get("whale_buy_notional", 0.0) or 0.0)
    feats.whale_sell_usd = float(flow.get("whale_sell_notional", 0.0) or 0.0)
    feats.whale_imbalance = float(flow.get("whale_imbalance", 0.0) or 0.0)
    return feats
