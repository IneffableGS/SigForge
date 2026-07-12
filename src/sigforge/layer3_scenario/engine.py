from __future__ import annotations

import json
import os

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer3_scenario.schema import ScenarioForecast

_ROLES = (
    "bull_kol",
    "bear_analyst",
    "retail_trader",
    "market_maker",
    "regulator_watch",
)


_ENTITY_KEYWORDS = (
    "etf",
    "sec",
    "fed",
    "whale",
    "hack",
    "regulation",
    "liquidation",
    "inflow",
    "outflow",
    "halving",
)


class ScenarioEngine:
    """MiroFish-lite: structured sentiment simulation from news/macro seeds."""

    def __init__(
        self,
        *,
        max_agents: int = 24,
        simulation_rounds: int = 3,
        run_only_when_news: bool = True,
        llm_model: str = "gpt-4o-mini",
        extract_entities: bool = True,
    ) -> None:
        self._max_agents = max_agents
        self._rounds = simulation_rounds
        self._run_only_when_news = run_only_when_news
        self._llm_model = llm_model
        self._extract_entities_enabled = extract_entities

    def extract_entities(self, snapshot: MarketSnapshot) -> list[str]:
        found: list[str] = []
        text_parts = [n.title.lower() for n in snapshot.news[:12]]
        blob = " ".join(text_parts)
        for kw in _ENTITY_KEYWORDS:
            if kw in blob and kw.upper() not in found:
                found.append(kw.upper())
        macro = snapshot.macro or {}
        if macro.get("treasury_10y_yield_pct") is not None:
            found.append("MACRO_RATES")
        return found[:8]

    async def simulate(self, symbol: str, snapshot: MarketSnapshot) -> ScenarioForecast | None:
        if self._run_only_when_news and not snapshot.news:
            return self._rules_simulate(symbol, snapshot)

        llm = await self._llm_simulate(symbol, snapshot)
        if llm is not None:
            return llm
        return self._rules_simulate(symbol, snapshot)

    def _rules_simulate(self, symbol: str, snapshot: MarketSnapshot) -> ScenarioForecast:
        intel = snapshot.metadata.get("news_intelligence") or {}
        news_signal = float(intel.get("news_signal", 0.0))
        macro = snapshot.macro or {}
        mcap = macro.get("market_cap_change_24h_pct")
        macro_adj = 0.0
        if mcap is not None:
            macro_adj = max(min(float(mcap) / 20.0, 0.15), -0.15)

        composite = max(min(news_signal * 0.7 + macro_adj, 1.0), -1.0)
        bull = max(min(0.5 + composite / 2.0, 0.92), 0.08)
        bear = 1.0 - bull
        path = [bull]
        for r in range(1, self._rounds):
            drift = composite * 0.05 * (r + 1)
            path.append(max(min(path[-1] + drift, 0.95), 0.05))

        consensus = "bullish" if bull >= 0.6 else "bearish" if bull <= 0.4 else "divided"
        triggers: list[str] = []
        if snapshot.news:
            triggers.append(f"头条数量 {len(snapshot.news)} — 关注叙事发酵")
        if mcap is not None and abs(mcap) > 2:
            triggers.append(f"全市场市值 24h {mcap:+.1f}%")

        entities = self.extract_entities(snapshot) if self._extract_entities_enabled else []

        return ScenarioForecast(
            symbol=symbol,
            scenario_bull_prob=bull,
            scenario_bear_prob=bear,
            sentiment_path=path,
            key_triggers=triggers,
            agent_consensus=consensus,
            entities=entities,
            engine="mirofish-lite-rules",
            rounds=self._rounds,
        )

    async def _llm_simulate(self, symbol: str, snapshot: MarketSnapshot) -> ScenarioForecast | None:
        from sigforge.intelligence.llm_client import create_chat_client, llm_configured
        from sigforge.core.config.settings import load_sigforge_settings

        settings = load_sigforge_settings()
        if not llm_configured(settings.llm) or not snapshot.news:
            return None
        client = create_chat_client(settings.llm)
        if client is None:
            return None
        client.model = self._llm_model
        headlines = "\n".join(f"- {n.title}" for n in snapshot.news[:8])
        roles = ", ".join(_ROLES[: min(len(_ROLES), self._max_agents // 5)])
        prompt = f"""Simulate {self._rounds} rounds of crypto market narrative for {symbol}.
Roles present: {roles}
Headlines:
{headlines}

Return JSON:
{{
  "scenario_bull_prob": 0.0-1.0,
  "scenario_bear_prob": 0.0-1.0,
  "sentiment_path": [float per round],
  "key_triggers": ["..."],
  "agent_consensus": "divided|bullish|bearish"
}}"""
        try:
            content = await client.chat(
                system="Crypto scenario simulator. JSON only.",
                user=prompt,
            )
            data = json.loads(content)
            bull = float(data.get("scenario_bull_prob", 0.5))
            bear = float(data.get("scenario_bear_prob", 1.0 - bull))
            return ScenarioForecast(
                symbol=symbol,
                scenario_bull_prob=max(min(bull, 1.0), 0.0),
                scenario_bear_prob=max(min(bear, 1.0), 0.0),
                sentiment_path=[float(x) for x in data.get("sentiment_path", [bull])],
                key_triggers=[str(x) for x in data.get("key_triggers", [])],
                agent_consensus=str(data.get("agent_consensus", "divided")),
                entities=[str(x) for x in data.get("entities", [])] or self.extract_entities(snapshot),
                engine="mirofish-lite-llm",
                rounds=self._rounds,
            )
        except Exception:
            return None
