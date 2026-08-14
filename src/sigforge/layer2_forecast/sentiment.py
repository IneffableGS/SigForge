"""Sentiment contract -- direction and strength of market sentiment.

Independent from market-state regime and from EventShock. Missing sources
degrade to neutral; sentiment never vetoes (soft input only).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sigforge.layer1_data.models import MarketSnapshot


@dataclass(frozen=True)
class SentimentAssessment:
    symbol: str
    ts: str
    direction: str = "neutral"
    score: float = 0.0
    magnitude: float = 0.0
    fgi: int | None = None
    news_signal: float | None = None
    available: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "ts": self.ts,
            "direction": self.direction,
            "score": self.score,
            "magnitude": self.magnitude,
            "fgi": self.fgi,
            "news_signal": self.news_signal,
            "available": self.available,
        }


def assess_sentiment(snapshot: MarketSnapshot) -> SentimentAssessment:
    """Blend FGI (normalized) and news_signal into a single direction/score."""

    ts = datetime.now(timezone.utc).isoformat()
    fgi = snapshot.fear_greed_index
    ni = (snapshot.metadata or {}).get("news_intelligence") or {}
    news_signal = ni.get("news_signal")

    fgi_score = (float(fgi) - 50.0) / 50.0 if fgi is not None else None
    parts: list[float] = []
    if fgi_score is not None:
        parts.append(fgi_score)
    if isinstance(news_signal, (int, float)):
        parts.append(float(news_signal))

    available = bool(parts)
    score = max(-1.0, min(1.0, sum(parts) / len(parts))) if parts else 0.0
    direction = "long" if score > 0.1 else ("short" if score < -0.1 else "neutral")
    return SentimentAssessment(
        symbol=snapshot.symbol,
        ts=ts,
        direction=direction,
        score=round(score, 6),
        magnitude=round(min(1.0, abs(score)), 6),
        fgi=fgi,
        news_signal=news_signal if isinstance(news_signal, (int, float)) else None,
        available=available,
    )
