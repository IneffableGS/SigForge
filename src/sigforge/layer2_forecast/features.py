from __future__ import annotations

import math
from dataclasses import dataclass

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.news_features import extract_news_event_features


@dataclass
class ForecastFeatures:
    momentum: float = 0.0
    volatility: float = 0.0
    funding_signal: float = 0.0
    derivatives_signal: float = 0.0
    orderflow_signal: float = 0.0
    onchain_signal: float = 0.0
    news_signal: float = 0.0
    last_close: float = 0.0
    feature_count: int = 0


def build_forecast_features(snapshot: MarketSnapshot) -> ForecastFeatures:
    feats = ForecastFeatures()
    if not snapshot.ohlcv:
        return feats

    closes = [bar.close for bar in snapshot.ohlcv]
    feats.last_close = closes[-1]
    window = closes[-min(len(closes), 20) :]
    if window[0]:
        feats.momentum = (window[-1] - window[0]) / window[0]
    mean = sum(window) / len(window)
    variance = sum((x - mean) ** 2 for x in window) / len(window)
    feats.volatility = math.sqrt(variance) / mean if mean else 0.0
    feats.feature_count += 1

    if snapshot.funding_rate is not None:
        feats.funding_signal = -max(min(snapshot.funding_rate / 0.001, 1.0), -1.0)
        feats.feature_count += 1

    deriv = snapshot.derivatives or {}
    ls = deriv.get("long_short_ratio")
    if ls is not None:
        feats.derivatives_signal = max(min(float(ls) - 1.0, 1.0), -1.0)
        feats.feature_count += 1
    heatmap = deriv.get("liquidation_heatmap_bias")
    if heatmap == "short_squeeze_risk":
        feats.derivatives_signal += 0.15
    elif heatmap == "long_cascade_risk":
        feats.derivatives_signal -= 0.15

    flow = snapshot.orderflow or {}
    cvd = flow.get("cvd")
    if cvd is not None and feats.last_close:
        feats.orderflow_signal = max(min(float(cvd) / max(feats.last_close, 1.0), 1.0), -1.0)
        feats.feature_count += 1

    oc = snapshot.onchain or {}
    netflow = oc.get("exchange_netflow_proxy")
    if netflow is not None:
        feats.onchain_signal = 0.2 if float(netflow) > 0 else -0.2 if float(netflow) < 0 else 0.0
        feats.feature_count += 1

    news = extract_news_event_features(snapshot)
    if news.headline_count > 0:
        feats.news_signal = news.news_signal
        feats.feature_count += 1

    return feats
