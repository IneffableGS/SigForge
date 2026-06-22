from __future__ import annotations

import json
import os

from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.plugins.rule_based import RuleBasedCognitionPlugin
from sigforge.layer3_research.schema import KeyEvent, PartialResearch


class CryptoSentimentPlugin:
    """FinGPT-style crypto sentiment — funding + FGI + headline keywords."""

    plugin_id = "crypto_sentiment"

    def __init__(self, fallback: RuleBasedCognitionPlugin | None = None) -> None:
        self._fallback = fallback or RuleBasedCognitionPlugin()

    _BULL_WORDS = ("surge", "rally", "etf", "inflow", "breakout", "上涨", "突破", "利好")
    _BEAR_WORDS = ("hack", "crash", "ban", "outflow", "liquidat", "下跌", "监管", "利空")

    async def analyze(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        news: list[NewsItem],
        rag_context: str = "",
    ) -> PartialResearch:
        base = await self._fallback.analyze(symbol, snapshot, news, rag_context)
        sentiment = base.sentiment_score
        events = list(base.key_events)

        funding = snapshot.funding_rate
        if funding is not None:
            if funding > 0.0003:
                sentiment -= 0.15
                events.append(KeyEvent(title="正资金费率偏高", impact=-0.15, source="derivatives"))
            elif funding < -0.0001:
                sentiment += 0.1
                events.append(KeyEvent(title="负资金费率", impact=0.1, source="derivatives"))

        headline_score = 0.0
        for item in news[:8]:
            title = item.title.lower()
            if any(w in title for w in self._BULL_WORDS):
                headline_score += 0.1
            if any(w in title for w in self._BEAR_WORDS):
                headline_score -= 0.1
        sentiment = max(-1.0, min(1.0, sentiment + headline_score))

        oi = snapshot.open_interest
        if oi is not None and oi > 0 and snapshot.ohlcv:
            vol_avg = sum(b.volume for b in snapshot.ohlcv[-10:]) / min(10, len(snapshot.ohlcv))
            if vol_avg > 0 and snapshot.ohlcv[-1].volume > vol_avg * 1.5:
                events.append(KeyEvent(title="放量", impact=0.05, source="volume"))

        summary = base.market_summary
        if funding is not None:
            summary += f" | funding={funding:.4%}"

        return PartialResearch(
            sentiment_score=sentiment,
            confidence=min(0.9, base.confidence + 0.05),
            key_events=events,
            event_impact={e.title: e.impact for e in events},
            market_summary=summary,
            plugin_id=self.plugin_id,
        )


class HybridCognitionStack:
    """Rule + crypto sentiment + optional LLM (finance-agent hybrid CIO)."""

    plugin_id = "hybrid"

    def __init__(self) -> None:
        self._crypto = CryptoSentimentPlugin()
        self._llm = None
        api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        if api_key:
            from sigforge.layer3_research.plugins.llm import LLMCognitionPlugin

            self._llm = LLMCognitionPlugin(api_key=api_key)

    async def analyze(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        news: list[NewsItem],
        rag_context: str = "",
    ) -> PartialResearch:
        crypto = await self._crypto.analyze(symbol, snapshot, news, rag_context)
        if self._llm is None:
            return crypto
        try:
            llm = await self._llm.analyze(symbol, snapshot, news, rag_context)
            blended = (crypto.sentiment_score * 0.4 + llm.sentiment_score * 0.6)
            return PartialResearch(
                sentiment_score=blended,
                confidence=max(crypto.confidence, llm.confidence),
                key_events=crypto.key_events + llm.key_events[:3],
                event_impact={**crypto.event_impact, **llm.event_impact},
                market_summary=llm.market_summary or crypto.market_summary,
                plugin_id=self.plugin_id,
            )
        except Exception:
            return crypto
