from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.schema import KeyEvent, PartialResearch


class RuleBasedCognitionPlugin:
    """Offline cognition from FGI + headlines — default when LLM unavailable."""

    plugin_id = "rule_based"

    async def analyze(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        news: list[NewsItem],
        rag_context: str = "",
    ) -> PartialResearch:
        del rag_context
        fgi = snapshot.fear_greed_index or 50
        if fgi >= 75:
            sentiment = -0.6
            summary = f"{symbol}: 市场极度贪婪，警惕回调"
        elif fgi <= 25:
            sentiment = 0.6
            summary = f"{symbol}: 市场极度恐惧，可能存在反弹"
        elif fgi >= 60:
            sentiment = -0.2
            summary = f"{symbol}: 情绪偏贪婪"
        elif fgi <= 40:
            sentiment = 0.3
            summary = f"{symbol}: 情绪偏恐惧"
        else:
            sentiment = 0.0
            summary = f"{symbol}: 情绪中性"

        events = [
            KeyEvent(title=item.title, impact=sentiment * 0.3, source=item.source)
            for item in news[:3]
        ]
        if fgi >= 85 or fgi <= 10:
            events.append(KeyEvent(title="Extreme sentiment", impact=-0.5 if fgi >= 85 else 0.5))

        return PartialResearch(
            sentiment_score=sentiment,
            confidence=0.55,
            key_events=events,
            event_impact={e.title: e.impact for e in events},
            market_summary=summary,
            plugin_id=self.plugin_id,
        )
