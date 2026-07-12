from __future__ import annotations

from sigforge.intelligence.llm_client import create_chat_client, llm_configured
from sigforge.core.config.settings import load_sigforge_settings

from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_scenario.schema import ScenarioForecast
from sigforge.layer4_decision.schema import AnalystReport, DebateConclusion, DebateRound


async def llm_debate_conclude(
    reports: list[AnalystReport],
    *,
    forecast: Forecast | None = None,
    scenario: ScenarioForecast | None = None,
    max_rounds: int = 2,
    model: str | None = None,
) -> DebateConclusion | None:
    from sigforge.intelligence.llm_client import create_chat_client, llm_configured
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings()
    if not llm_configured(settings.llm):
        return None

    client = create_chat_client(settings.llm)
    if client is None:
        return None
    if model:
        client.model = model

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
        import json

        content = await client.chat(
            system="Debate moderator. JSON only.",
            user=prompt,
        )
        data = json.loads(content)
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
