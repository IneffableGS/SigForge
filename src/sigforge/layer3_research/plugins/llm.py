from __future__ import annotations

import json
import os

from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.plugins.rule_based import RuleBasedCognitionPlugin
from sigforge.layer3_research.schema import KeyEvent, PartialResearch


class LLMCognitionPlugin:
    """OpenAI/Anthropic financial cognition — falls back to rule-based when unconfigured."""

    plugin_id = "llm"

    def __init__(
        self,
        *,
        provider: str = "openai",
        model: str = "gpt-4o-mini",
        api_key: str = "",
        temperature: float = 0.2,
        fallback: RuleBasedCognitionPlugin | None = None,
    ) -> None:
        self._provider = provider
        self._model = model
        self._api_key = api_key or self._resolve_key(provider)
        self._temperature = temperature
        self._fallback = fallback or RuleBasedCognitionPlugin()

    @staticmethod
    def _resolve_key(provider: str) -> str:
        if provider == "anthropic":
            return os.getenv("ANTHROPIC_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        return os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")

    async def analyze(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        news: list[NewsItem],
        rag_context: str = "",
    ) -> PartialResearch:
        if not self._api_key:
            partial = await self._fallback.analyze(symbol, snapshot, news, rag_context)
            return partial.model_copy(
                update={
                    "plugin_id": self.plugin_id,
                    "market_summary": partial.market_summary + " (LLM fallback: no API key)",
                }
            )

        headlines = "\n".join(f"- {n.title}" for n in news[:5]) or "- (no headlines)"
        prompt = f"""Analyze market cognition for {symbol}.
Fear & Greed Index: {snapshot.fear_greed_index}
Funding rate: {snapshot.funding_rate}
News:
{headlines}
{rag_context}

Return JSON with keys: sentiment_score (-1..1), confidence (0..1), key_events (list of {{title, impact, source}}), event_impact (dict), market_summary (string)."""

        try:
            content = await self._call_llm(prompt)
            data = json.loads(content)
            events = [KeyEvent(**e) for e in data.get("key_events", [])]
            return PartialResearch(
                sentiment_score=float(data.get("sentiment_score", 0.0)),
                confidence=float(data.get("confidence", 0.5)),
                key_events=events,
                event_impact={k: float(v) for k, v in data.get("event_impact", {}).items()},
                market_summary=str(data.get("market_summary", "")),
                plugin_id=self.plugin_id,
            )
        except Exception:
            return await self._fallback.analyze(symbol, snapshot, news, rag_context)

    async def _call_llm(self, prompt: str) -> str:
        from sigforge.intelligence.llm_client import create_chat_client, llm_configured
        from sigforge.core.config.settings import LLMSettings, load_sigforge_settings

        settings = load_sigforge_settings()
        llm_settings = LLMSettings(
            provider=self._provider if self._provider in {"openai", "anthropic", "ollama"} else settings.llm.provider,
            model=self._model,
            base_url=settings.llm.base_url,
        )
        if not llm_configured(llm_settings) and self._provider != "ollama":
            raise RuntimeError("LLM not configured")
        client = create_chat_client(llm_settings, temperature=self._temperature)
        if client is None:
            raise RuntimeError("LLM client unavailable")
        return await client.chat(
            system="You are a financial research analyst. Reply with JSON only.",
            user=prompt,
        )
