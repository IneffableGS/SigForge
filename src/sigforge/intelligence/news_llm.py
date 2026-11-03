from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sigforge.intelligence.llm_client import create_chat_client, llm_configured
from sigforge.core.config.settings import load_sigforge_settings

if TYPE_CHECKING:    from sigforge.layer1_data.models import MarketSnapshot


@dataclass(frozen=True)
class NewsLLMScore:
    """LLM headline verdict: direction signal AND event urgency (0..1)."""

    news_signal: float
    urgency: float


class NewsLLMScorer:
    """FinGPT-style headline scoring for forecast layer — OpenAI JSON when configured, else None."""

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

    async def score(self, snapshot: MarketSnapshot) -> NewsLLMScore | None:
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
            urgency = float(data.get("urgency", 0.0))
            return NewsLLMScore(
                news_signal=max(min(signal, 1.0), -1.0),
                urgency=max(0.0, min(urgency, 1.0)),
            )
        except Exception:
            return None
