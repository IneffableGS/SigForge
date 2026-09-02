"""LEGACY regime engine (AR-01 Stage 4): ENGINE_FROZEN.

Compatibility / historical-evidence surface only. NOT a production authority:
production regime truth is RegimeEngineV3 (single canonical source). This
module is intentionally retained for historical parity tests and legacy
dataset/label provenance; it is not developed further and must not be
re-connected as a production regime selector.
"""

from __future__ import annotations

import math

from pydantic import BaseModel, Field

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts

REGIME_CLASSES: tuple[str, ...] = (
    "trending",
    "ranging",
    "high_volatility",
    "event_risk",
)

# Legacy inflection points (see plan).
_VOL_THRESHOLD = 0.035
_TREND_THRESHOLD = 0.02
_FG_EXTREME_DELTA = 35.0  # |fg-50| >= 35  => 15 or 85


def _sigmoid(x: float) -> float:
    if x < -60:
        return 0.0
    if x > 60:
        return 1.0
    return 1.0 / (1.0 + math.exp(-x))


class RegimeAssessment(BaseModel):
    regime_probability: dict[str, float]
    dominant_regime: str
    confidence: float
    scores: dict[str, float] = Field(default_factory=dict)


class RegimeEngineV2:
    """LEGACY (deprecated): 4-class scoring incl. news/FGI event_risk.

    Runtime regime is state-only via ``RegimeEngineV3`` since Node 2; this
    class is kept only for historical parity tests and must not be used by
    production paths.
    """

    def __init__(self, *, k1: float = 0.12, k2: float = 200.0, k3: float = 350.0) -> None:
        # k1: sentiment slope; k2: volatility slope; k3: trend-gap slope.
        self._k1 = k1
        self._k2 = k2
        self._k3 = k3

    def assess(self, snapshot: MarketSnapshot) -> RegimeAssessment:
        if not snapshot.ohlcv:
            return RegimeAssessment(
                regime_probability={"ranging": 1.0},
                dominant_regime="ranging",
                confidence=1.0,
                scores={},
            )
        ind = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
        vol = ind.get("volatility") or 0.0
        ma20 = ind.get("ma20")
        ma50 = ind.get("ma50")
        trend_gap = 0.0
        if ma20 is not None and ma50 not in (None, 0):
            trend_gap = abs(ma20 - ma50) / abs(ma50)

        fg = snapshot.fear_greed_index
        fg_extreme = 0.0
        if fg is not None:
            fg_extreme = _sigmoid(self._k1 * (abs(float(fg) - 50.0) - _FG_EXTREME_DELTA))
        meta = snapshot.metadata or {}
        news = meta.get("news_intelligence")
        urgency = news.get("urgency") if news else None
        # P1-B: fail-closed ONLY when the news pipeline is actually attached
        # and reports no news (or the source explicitly failed/placeholder).
        # Offline bars-only labeling (no news_intelligence attached) keeps the
        # legacy market-structure semantics.
        news_attached = news is not None
        news_available = (
            bool(news.get("news_available", False)) if news_attached else True
        )
        quality_blocks = (meta.get("data_quality") or {}).get("blocks", {})
        news_block = quality_blocks.get("news") or {}
        news_failed = str(news_block.get("status", "")).lower() in {
            "fetch_failed",
            "placeholder",
            "stale",
        }
        urgency_score = 0.0
        if urgency is not None:
            urgency_score = max(0.0, min(1.0, float(urgency)))

        event_risk = max(fg_extreme, urgency_score)
        if (news_attached and not news_available) or news_failed:
            # P1-B fail-closed: an unavailable news provider must never silently
            # clear event risk (which would allow a degraded-data OPEN).
            event_risk = max(event_risk, 0.6)
        high_vol = _sigmoid(self._k2 * (vol - _VOL_THRESHOLD))
        trending = _sigmoid(self._k3 * (trend_gap - _TREND_THRESHOLD))
        ranging = max(0.0, 1.0 - max(high_vol, trending, event_risk))

        scores = {
            "trending": trending,
            "ranging": ranging,
            "high_volatility": high_vol,
            "event_risk": event_risk,
        }
        total = sum(scores.values())
        if total <= 0:
            prob = {"ranging": 1.0}
        else:
            prob = {k: v / total for k, v in scores.items() if v > 0}
        dominant = max(prob, key=prob.get)
        return RegimeAssessment(
            regime_probability=prob,
            dominant_regime=dominant,
            confidence=max(prob.values()),
            scores=scores,
        )


def detect_regime(snapshot: MarketSnapshot) -> str:
    """Regime label -- state-only (news/FGI-free) since Node 2."""
    from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3

    return RegimeEngineV3().assess(snapshot).dominant


def detect_regime_with_probability(snapshot: MarketSnapshot) -> RegimeAssessment:
    """State-only RegimeAssessment with probability distribution."""
    from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3

    return RegimeEngineV3().assess(snapshot)


def detect_training_regime(bars: list[OHLCVBar]) -> str:
    """State-only regime tag for training evaluation (news/FGI-free)."""
    from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3

    if not bars:
        snapshot = MarketSnapshot(symbol="SYNTHETIC", ohlcv=[])
    else:
        snapshot = MarketSnapshot(symbol="SYNTHETIC", ohlcv=bars)
    return RegimeEngineV3().assess(snapshot).dominant
