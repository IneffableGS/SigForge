from __future__ import annotations

import os

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.schema import DebateConclusion, TradeDecision

NARRATIVE_TIMEOUT_S = 30.0


def build_cio_narrative(
    research: Research | None,
    debate: DebateConclusion | None,
    decision: TradeDecision | None,
    snapshot: MarketSnapshot,
) -> str:
    """Hybrid LLM CIO narrative — template when no API key."""
    api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
    if api_key:
        try:
            return _llm_narrative(research, debate, decision, snapshot, api_key)
        except Exception:
            pass
    return _template_narrative(research, debate, decision, snapshot)


def _template_narrative(
    research: Research | None,
    debate: DebateConclusion | None,
    decision: TradeDecision | None,
    snapshot: MarketSnapshot,
) -> str:
    parts: list[str] = []
    if research:
        parts.append(research.market_summary)
    if debate:
        parts.append(f"多空辩论倾向 {debate.bias}（{debate.confidence:.0%}）。")
    if decision:
        parts.append(f"组合经理建议 {decision.action}，仓位 {decision.position_size:.0%}。")
    if snapshot.fear_greed_index is not None:
        parts.append(f"FGI={snapshot.fear_greed_index}。")
    return " ".join(parts) if parts else "暂无叙事。"


def _llm_narrative(
    research: Research | None,
    debate: DebateConclusion | None,
    decision: TradeDecision | None,
    snapshot: MarketSnapshot,
    api_key: str,
) -> str:
    from openai import OpenAI

    prompt = f"""Write 2-3 sentences CIO market narrative for {snapshot.symbol}.
Research: {research.market_summary if research else 'n/a'}
Debate: {debate.summary if debate else 'n/a'}
Decision: {decision.rationale if decision else 'hold'}
FGI: {snapshot.fear_greed_index}, funding: {snapshot.funding_rate}
Chinese, concise, no JSON."""

    # Bounded: the SDK default (600 s, retries) could hold an analyze for minutes;
    # on timeout build_cio_narrative falls back to the template.
    import openai

    from sigforge.layer1_data.http_client import shared_ssl_context

    # The shared SSL context avoids reloading the CA bundle per client (OI-14).
    client = OpenAI(
        api_key=api_key, timeout=NARRATIVE_TIMEOUT_S, max_retries=0,
        http_client=openai.DefaultHttpxClient(verify=shared_ssl_context()),
    )
    resp = client.chat.completions.create(
        model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        messages=[{"role": "user", "content": prompt}],
        max_tokens=200,
        temperature=0.3,
    )
    return (resp.choices[0].message.content or "").strip()
