from __future__ import annotations

import os

from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_scenario.schema import ScenarioForecast
from sigforge.layer4_decision.schema import AnalystReport, DebateConclusion, DebateRound


async def llm_debate_conclude(
    reports: list[AnalystReport],
    *,
    forecast: Forecast | None = None,
    scenario: ScenarioForecast | None = None,
    max_rounds: int = 2,
    model: str = "gpt-4o-mini",
) -> DebateConclusion | None:
    api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
    if not api_key:
        return None

    votes = "\n".join(f"- {r.agent_id}: {r.bias} ({r.confidence:.0%}) {r.thesis[:80]}" for r in reports)
    l2 = ""
    if forecast:
        l2 = (
            f"L2 trend={forecast.trend} return={forecast.forecast_return:.2%} "
            f"P(up)={forecast.direction_prob}"
        )
    l35 = ""
    if scenario:
        l35 = f"L3.5 P(bull)={scenario.scenario_bull_prob:.0%} consensus={scenario.agent_consensus}"

    prompt = f"""You are a crypto investment committee moderator.
Council votes:
{votes}
{l2}
{l35}

Return JSON with keys: bias (long|short|neutral), confidence (0-1), summary, bull_thesis, bear_thesis"""

    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=api_key)
        resp = await client.chat.completions.create(
            model=model,
            temperature=0.2,
            messages=[
                {"role": "system", "content": "Debate moderator. JSON only."},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
        )
        import json

        data = json.loads(resp.choices[0].message.content or "{}")
        bias = data.get("bias", "neutral")
        if bias not in {"long", "short", "neutral"}:
            bias = "neutral"
        confidence = float(data.get("confidence", 0.5))
        rounds = [
            DebateRound(
                round_num=1,
                bull_thesis=str(data.get("bull_thesis", "")),
                bear_thesis=str(data.get("bear_thesis", "")),
                bull_confidence=confidence,
                bear_confidence=1.0 - confidence,
            )
        ]
        for r in range(2, max_rounds + 1):
            rounds.append(rounds[0].model_copy(update={"round_num": r}))
        return DebateConclusion(
            bias=bias,  # type: ignore[arg-type]
            confidence=max(min(confidence, 1.0), 0.0),
            summary=str(data.get("summary", "LLM debate")),
            rounds=rounds,
        )
    except Exception:
        return None
