from __future__ import annotations

from sigforge.intelligence.news_intelligence import score_headlines
from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.schema import KeyEvent, PartialResearch


class NewsDigestPlugin:
    """Lightweight news digest → PartialResearch (ValueCell-inspired news agent, CLI-first)."""

    plugin_id = "news_digest"

    async def analyze(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        news: list[NewsItem],
        rag_context: str = "",
    ) -> PartialResearch:
        del rag_context
        items = news or list(snapshot.news or [])
        ni = (snapshot.metadata or {}).get("news_intelligence") or {}
        headline_score = score_headlines(items)
        signal = float(ni.get("news_signal", headline_score))
        urgency = float(ni.get("urgency", 0.0))
        events: list[KeyEvent] = []
        for item in items[:8]:
            title = (item.title or "").strip()
            if not title:
                continue
            impact = 0.05 if score_headlines([item]) >= 0 else -0.05
            events.append(
                KeyEvent(title=title[:120], impact=impact, source=item.source or "rss")
            )
        if not events and not items:
            summary = f"{symbol}: 无新闻条目可摘要"
            return PartialResearch(
                sentiment_score=0.0,
                confidence=0.2,
                key_events=[],
                event_impact={},
                market_summary=summary,
                plugin_id=self.plugin_id,
            )
        conf = min(0.85, 0.35 + 0.05 * len(events) + 0.2 * abs(signal))
        if urgency > 0.5:
            conf = min(0.9, conf + 0.1)
        summary = (
            f"{symbol}: news_digest n={len(items)} signal={signal:+.2f} "
            f"urgency={urgency:.2f}"
        )
        if events:
            summary += " | " + "; ".join(e.title for e in events[:3])
        return PartialResearch(
            sentiment_score=max(-1.0, min(1.0, signal)),
            confidence=conf,
            key_events=events,
            event_impact={e.title: e.impact for e in events},
            market_summary=summary,
            plugin_id=self.plugin_id,
        )


def format_news_digest_text(symbol: str, partial: PartialResearch) -> str:
    lines = [partial.market_summary, f"sentiment={partial.sentiment_score:+.2f} conf={partial.confidence:.0%}"]
    for ev in partial.key_events[:10]:
        lines.append(f"  • [{ev.source}] {ev.title} ({ev.impact:+.2f})")
    return "\n".join(lines)
