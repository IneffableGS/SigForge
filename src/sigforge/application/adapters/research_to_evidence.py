from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sigforge.contracts.research import ResearchEvidence
from sigforge.layer3_research.schema import Research


def to_research_evidence(research: Research) -> ResearchEvidence:
    """Map layer-three research into an evidence contract."""
    return ResearchEvidence(
        evidence_id=str(uuid4()),
        symbol=research.symbol,
        asof=datetime.now(timezone.utc),
        summary=research.market_summary,
        sources=list(
            dict.fromkeys(event.source for event in research.key_events if event.source)
        ),
        confidence=research.confidence,
        extensions={
            "sentiment_score": research.sentiment_score,
            "key_events": [
                event.model_dump(mode="json") for event in research.key_events
            ],
            "event_impact": research.event_impact.copy(),
            "news_signal": research.news_signal,
            "news_headline_count": research.news_headline_count,
        },
    )
