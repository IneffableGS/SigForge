"""Market-state regime (news-free) -- canonical contract.

``RegimeEngineV3`` answers only "what is the market structure": trending /
ranging / high_volatility from OHLCV (and optionally funding/OI). It NEVER
consumes news or FGI; event risk and sentiment live in separate contracts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer1_data.indicators import compute_indicators, ohlcv_bars_to_dicts

_VOL_THRESHOLD = 0.035
_TREND_THRESHOLD = 0.02


def _sigmoid(x: float) -> float:
    if x < -60:
        return 0.0
    if x > 60:
        return 1.0
    import math

    return 1.0 / (1.0 + math.exp(-x))


@dataclass(frozen=True)
class RegimeAssessmentV3:
    symbol: str
    ts: str
    version: str = "state_v2"
    classes: dict[str, float] = field(default_factory=dict)
    dominant: str = "ranging"
    sources: tuple[str, ...] = ("ohlcv", "funding", "open_interest")

    # Aliases in the shape older callers read (dominant_regime / regime_probability).
    @property
    def dominant_regime(self) -> str:
        return self.dominant

    @property
    def regime_probability(self) -> dict[str, float]:
        return dict(self.classes)

    @property
    def confidence(self) -> float:
        return max(self.classes.values()) if self.classes else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "ts": self.ts,
            "version": self.version,
            "classes": dict(self.classes),
            "dominant": self.dominant,
            "sources": list(self.sources),
        }


class RegimeEngineV3:
    """Soft, explainable market-structure scoring over 3 classes (news-free)."""

    def __init__(self, *, k2: float = 200.0, k3: float = 350.0) -> None:
        self._k2 = k2
        self._k3 = k3

    def assess(self, snapshot: MarketSnapshot) -> RegimeAssessmentV3:
        ts = datetime.now(timezone.utc).isoformat()
        if not snapshot.ohlcv:
            return RegimeAssessmentV3(
                symbol=snapshot.symbol,
                ts=ts,
                classes={"ranging": 1.0},
                dominant="ranging",
            )
        ind = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
        vol = ind.get("volatility") or 0.0
        ma20 = ind.get("ma20")
        ma50 = ind.get("ma50")
        trend_gap = 0.0
        if ma20 is not None and ma50 not in (None, 0):
            trend_gap = abs(ma20 - ma50) / abs(ma50)

        high_vol = _sigmoid(self._k2 * (vol - _VOL_THRESHOLD))
        trending = _sigmoid(self._k3 * (trend_gap - _TREND_THRESHOLD))
        ranging = max(0.0, 1.0 - max(high_vol, trending))

        scores = {
            "trending": trending,
            "ranging": ranging,
            "high_volatility": high_vol,
        }
        total = sum(scores.values())
        prob = (
            {k: v / total for k, v in scores.items() if v > 0}
            if total > 0
            else {"ranging": 1.0}
        )
        dominant = max(prob, key=prob.get)
        return RegimeAssessmentV3(
            symbol=snapshot.symbol,
            ts=ts,
            classes=prob,
            dominant=dominant,
        )


WARMUP_BARS = 60  # MA50 and the 14-bar mean range need at least this much history


def invalidation_condition(
    dominant: str, *, trend_gap: float, volatility: float | None, direction: str | None
) -> dict[str, Any]:
    """The condition under which the engine would leave ``dominant``, from its own thresholds."""
    t, v = _TREND_THRESHOLD, _VOL_THRESHOLD
    if dominant == "trending":
        cross = "MA20 falls below MA50" if direction == "up" else "MA20 rises above MA50"
        return {"condition": f"|MA20-MA50|/MA50 drops below {t:.0%} or {cross}",
                "metric": "trend_gap", "value": round(trend_gap, 5), "threshold": t,
                "distance": round(trend_gap - t, 5)}
    if dominant == "high_volatility":
        return {"condition": f"14-bar mean range drops below {v:.1%}",
                "metric": "volatility", "value": None if volatility is None else round(volatility, 5),
                "threshold": v, "distance": None if volatility is None else round(volatility - v, 5)}
    gaps = {"trend_gap": t - trend_gap}
    if volatility is not None:
        gaps["volatility"] = v - volatility
    nearest = min(gaps, key=gaps.get)
    return {"condition": f"|MA20-MA50|/MA50 rises above {t:.0%} (trend) or 14-bar mean range rises above {v:.1%}",
            "metric": nearest, "value": round(trend_gap if nearest == "trend_gap" else volatility, 5),
            "threshold": t if nearest == "trend_gap" else v, "distance": round(gaps[nearest], 5)}


def describe_state(snapshot: MarketSnapshot) -> dict[str, Any] | None:
    """Dominant state with direction, indicators and invalidation; None while warming up.

    ``assess`` returns "ranging" for a short or empty window; that is not a
    finding, so fewer than ``WARMUP_BARS`` bars gives None here.
    """
    if len(snapshot.ohlcv) < WARMUP_BARS:
        return None
    assessment = RegimeEngineV3().assess(snapshot)
    ind = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
    ma20, ma50, vol = ind.get("ma20"), ind.get("ma50"), ind.get("volatility")
    trend_gap = abs(ma20 - ma50) / abs(ma50) if ma20 is not None and ma50 else 0.0
    direction = None
    if assessment.dominant == "trending" and ma20 is not None and ma50 is not None:
        direction = "up" if ma20 > ma50 else "down"
    return {
        "state": assessment.dominant,
        "direction": direction,
        "confidence": round(assessment.confidence, 4),
        "classes": {k: round(p, 4) for k, p in assessment.classes.items()},
        "indicators": {"close": ind.get("price"), "ma20": ma20, "ma50": ma50,
                       "trend_gap": round(trend_gap, 5),
                       "volatility": None if vol is None else round(vol, 5), "rsi": ind.get("rsi")},
        "invalidation": invalidation_condition(assessment.dominant, trend_gap=trend_gap,
                                               volatility=vol, direction=direction),
        "engine": assessment.version,
    }


def detect_regime(snapshot: MarketSnapshot) -> str:
    """Dominant market-state regime label (news/FGI-free)."""
    return RegimeEngineV3().assess(snapshot).dominant


def detect_regime_with_probability(snapshot: MarketSnapshot) -> RegimeAssessmentV3:
    """Market-state regime with its probability distribution (news/FGI-free)."""
    return RegimeEngineV3().assess(snapshot)


def detect_training_regime(bars: list[OHLCVBar]) -> str:
    """Training-regime adapter (news-free state label).

    New training dataset construction must use this adapter so regime tags are
    produced by the canonical RegimeEngineV3 authority. Historical V2-era rows
    remain immutable evidence.
    """
    if not bars:
        snapshot = MarketSnapshot(symbol="SYNTHETIC", ohlcv=[])
    else:
        snapshot = MarketSnapshot(symbol="SYNTHETIC", ohlcv=bars)
    return RegimeEngineV3().assess(snapshot).dominant
