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
    # P1-A: feature names that are actually available (source present and not
    # degraded/failed). Missing sources must never masquerade as neutral 0.
    available: frozenset[str] = frozenset()


_BAD_QUALITY_STATUSES = frozenset(
    {"missing", "fetch_failed", "placeholder", "stale"}
)


def _quality_block_ok(blocks: dict, name: str) -> bool:
    """True when a source block is usable (absent block => presence-based)."""
    block = blocks.get(name)
    if block is None:
        return True
    status = str(block.get("status", "")).lower()
    if not status:
        return True
    return status not in _BAD_QUALITY_STATUSES


def build_forecast_features(snapshot: MarketSnapshot) -> ForecastFeatures:
    feats = ForecastFeatures()
    if not snapshot.ohlcv:
        return feats
    quality_blocks = (snapshot.metadata or {}).get("data_quality", {}).get("blocks", {})
    available: set[str] = set()

    closes = [bar.close for bar in snapshot.ohlcv]
    feats.last_close = closes[-1]
    window = closes[-min(len(closes), 20) :]
    if window[0]:
        feats.momentum = (window[-1] - window[0]) / window[0]
    mean = sum(window) / len(window)
    variance = sum((x - mean) ** 2 for x in window) / len(window)
    feats.volatility = math.sqrt(variance) / mean if mean else 0.0
    if _quality_block_ok(quality_blocks, "ohlcv"):
        feats.feature_count += 1
        available.update(("momentum", "volatility"))

    if snapshot.funding_rate is not None and _quality_block_ok(
        quality_blocks, "funding"
    ):
        feats.funding_signal = -max(min(snapshot.funding_rate / 0.001, 1.0), -1.0)
        feats.feature_count += 1
        available.add("funding")

    deriv = snapshot.derivatives or {}
    ls = deriv.get("long_short_ratio")
    if ls is not None and _quality_block_ok(quality_blocks, "derivatives"):
        feats.derivatives_signal = max(min(float(ls) - 1.0, 1.0), -1.0)
        feats.feature_count += 1
        available.add("derivatives")
    heatmap = deriv.get("liquidation_heatmap_bias")
    if heatmap == "short_squeeze_risk":
        feats.derivatives_signal += 0.15
    elif heatmap == "long_cascade_risk":
        feats.derivatives_signal -= 0.15

    flow = snapshot.orderflow or {}
    cvd = flow.get("cvd")
    if cvd is not None and feats.last_close and _quality_block_ok(
        quality_blocks, "orderflow"
    ):
        feats.orderflow_signal = max(min(float(cvd) / max(feats.last_close, 1.0), 1.0), -1.0)
        feats.feature_count += 1
        available.add("orderflow")

    oc = snapshot.onchain or {}
    netflow = oc.get("exchange_netflow_proxy")
    if netflow is not None and _quality_block_ok(quality_blocks, "onchain"):
        feats.onchain_signal = 0.2 if float(netflow) > 0 else -0.2 if float(netflow) < 0 else 0.0
        feats.feature_count += 1
        available.add("onchain")

    news = extract_news_event_features(snapshot)
    if news.headline_count > 0 and _quality_block_ok(quality_blocks, "news"):
        feats.news_signal = news.news_signal
        feats.feature_count += 1
        available.add("news")

    feats.available = frozenset(available)
    return feats
