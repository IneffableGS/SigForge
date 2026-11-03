from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.intelligence.news_features import BULL_WORDS, BEAR_WORDS, extract_news_event_features


@dataclass
class NewsIntelligenceResult:
    news_signal: float
    urgency: float
    engine: str
    headline_count: int
    news_available: bool = False


def score_headlines(news: list[NewsItem], *, limit: int = 8) -> float:
    """Keyword headline score for research layer plugins (-1..1 per headline density)."""
    if not news:
        return 0.0
    raw = 0.0
    for item in news[:limit]:
        title = item.title.lower()
        if any(w in title for w in BULL_WORDS):
            raw += 1.0
        if any(w in title for w in BEAR_WORDS):
            raw -= 1.0
    count = min(len(news), limit)
    return max(min(raw / count, 1.0), -1.0) if count else 0.0


class NewsIntelligence:
    """Unified data-enrichment layer news enrichment for forecast layer features and research layer research."""

    def __init__(self, *, llm_enabled: bool = True) -> None:
        self._llm_enabled = llm_enabled
        # Lazy import: breaks a pre-existing module-level circular import
        # (news_llm -> intelligence.llm_client -> intelligence/__init__ ->
        # news_intelligence -> news_llm) that broke isolated collection.
        from sigforge.intelligence.news_llm import NewsLLMScorer

        self._scorer = NewsLLMScorer()

    async def enrich(self, snapshot: MarketSnapshot) -> NewsIntelligenceResult:
        if self._llm_enabled and snapshot.news:
            llm = await self._scorer.score(snapshot)
            if llm is not None:
                snapshot.metadata["llm_news_signal"] = llm.news_signal
                snapshot.metadata["llm_news_urgency"] = llm.urgency

        feats = extract_news_event_features(snapshot)
        result = NewsIntelligenceResult(
            news_signal=feats.news_signal,
            urgency=feats.urgency,
            engine=feats.engine,
            headline_count=feats.headline_count,
            news_available=feats.news_available,
        )
        snapshot.metadata["news_intelligence"] = {
            "news_signal": result.news_signal,
            "urgency": result.urgency,
            "engine": result.engine,
            "headline_count": result.headline_count,
            "news_available": result.news_available,
        }
        return result
