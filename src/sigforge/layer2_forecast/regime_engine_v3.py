"""Market-state regime (news-free) -- Phase 0 canonical contract.

``RegimeEngineV3`` answers only "what is the market structure": trending /
ranging / high_volatility from OHLCV (and optionally funding/OI). It NEVER
consumes news or FGI; event risk and sentiment live in separate contracts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts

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

    # Legacy-compatible aliases so callers of RegimeEngineV2-shaped
    # assessments (dominant_regime / regime_probability) keep working.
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


def detect_training_regime_v3(bars: list[OHLCVBar]) -> str:
    """AR-01 Stage 3: explicit V3 training-regime adapter (news-free state label).

    New training dataset construction must use this adapter so regime tags are
    produced by the canonical RegimeEngineV3 authority. Historical V2-era rows
    remain immutable evidence.
    """
    if not bars:
        snapshot = MarketSnapshot(symbol="SYNTHETIC", ohlcv=[])
    else:
        snapshot = MarketSnapshot(symbol="SYNTHETIC", ohlcv=bars)
    return RegimeEngineV3().assess(snapshot).dominant
