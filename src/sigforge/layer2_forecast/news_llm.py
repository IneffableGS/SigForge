from __future__ import annotations

import json
from typing import TYPE_CHECKING

from sigforge.intelligence.llm_client import create_chat_client, llm_configured
from sigforge.core.config.settings import load_sigforge_settings

if TYPE_CHECKING:    from sigforge.layer1_data.models import MarketSnapshot


class NewsLLMScorer:
    """FinGPT-style headline scoring for L2 — OpenAI JSON when configured, else None."""

    def __init__(
        self,
        *,
        model: str | None = None,
        temperature: float = 0.1,
    ) -> None:
        settings = load_sigforge_settings()
        self._settings = settings.llm
        self._model = model or settings.llm.model
        self._temperature = temperature

    async def score(self, snapshot: MarketSnapshot) -> float | None:
        if not llm_configured(self._settings) or not snapshot.news:
            return None

        client = create_chat_client(self._settings, temperature=self._temperature)
        if client is None:
            return None
        client.model = self._model

        headlines = "\n".join(f"- {n.title}" for n in snapshot.news[:8])
        prompt = f"""Score crypto market impact for {snapshot.symbol} from headlines only.
Return JSON: {{"news_signal": float between -1 (very bearish) and 1 (very bullish), "urgency": float 0..1}}

Headlines:
{headlines}
"""
        try:
            content = await client.chat(
                system="You are a crypto market news analyst. Reply with JSON only.",
                user=prompt,
            )
            data = json.loads(content)
            signal = float(data.get("news_signal", 0.0))
            return max(min(signal, 1.0), -1.0)
        except Exception:
            return None


async def enrich_snapshot_news_signal(snapshot: MarketSnapshot) -> None:
    """Write blended LLM news signal into snapshot.metadata for L2 feature builder."""
    scorer = NewsLLMScorer()
    llm_signal = await scorer.score(snapshot)
    if llm_signal is not None:
        snapshot.metadata["llm_news_signal"] = llm_signal
