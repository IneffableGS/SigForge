from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sigforge.layer1_data.models import MarketSnapshot


class NewsLLMScorer:
    """FinGPT-style headline scoring for L2 — OpenAI JSON when configured, else None."""

    def __init__(
        self,
        *,
        api_key: str = "",
        model: str = "gpt-4o-mini",
        temperature: float = 0.1,
    ) -> None:
        self._api_key = api_key or os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        self._model = model
        self._temperature = temperature

    async def score(self, snapshot: MarketSnapshot) -> float | None:
        if not self._api_key or not snapshot.news:
            return None

        headlines = "\n".join(f"- {n.title}" for n in snapshot.news[:8])
        prompt = f"""Score crypto market impact for {snapshot.symbol} from headlines only.
Return JSON: {{"news_signal": float between -1 (very bearish) and 1 (very bullish), "urgency": float 0..1}}

Headlines:
{headlines}
"""
        try:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=self._api_key)
            resp = await client.chat.completions.create(
                model=self._model,
                temperature=self._temperature,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a crypto market news analyst. Reply with JSON only.",
                    },
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content or "{}"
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
