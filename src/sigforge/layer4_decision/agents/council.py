from __future__ import annotations

from sigforge.layer4_decision.agents.analysts import (
    DefiAgent,
    DerivativesAgent,
    MacroAgent,
    OnChainAgent,
    SentimentAgent,
    TechnicalAgent,
    _score_to_bias,
)
from sigforge.layer1_data.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.schema import AnalystReport
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer3_research.schema import Research
from sigforge.layer3_scenario.schema import ScenarioForecast


class FlowAgent:
    """Council agent — derivatives + onchain + DeFi flow."""

    agent_id = "flow"

    def __init__(self) -> None:
        self._derivatives = DerivativesAgent()
        self._onchain = OnChainAgent()
        self._defi = DefiAgent()

    def analyze(self, snapshot: MarketSnapshot) -> AnalystReport:
        reports = [
            self._derivatives.analyze(snapshot),
            self._onchain.analyze(snapshot),
            self._defi.analyze(snapshot),
        ]
        score = 0.0
        evidence: list[str] = []
        for r in reports:
            if r.bias == "long":
                score += r.confidence
            elif r.bias == "short":
                score -= r.confidence
            evidence.extend(r.evidence[:2])
        bias, confidence = _score_to_bias(score / max(len(reports), 1))
        return AnalystReport(
            agent_id=self.agent_id,
            bias=bias,
            confidence=max(confidence, 0.35),
            thesis=f"{snapshot.symbol} 资金流/衍生品/DeFi 综合",
            evidence=evidence[:6] or ["flow signals neutral"],
            metadata={"components": [r.agent_id for r in reports]},
        )


class CouncilSentimentAgent(SentimentAgent):
    """Sentiment + optional scenario layer scenario overlay."""

    def analyze(
        self,
        research: Research,
        scenario: ScenarioForecast | None = None,
    ) -> AnalystReport:
        base = super().analyze(research)
        if scenario is None:
            return base
        score = research.sentiment_score
        scenario_adj = (scenario.scenario_bull_prob - 0.5) * 0.5
        blended = max(min(score + scenario_adj, 1.0), -1.0)
        if blended > 0.2:
            bias, confidence = "long", min(0.5 + blended, 0.9)
        elif blended < -0.2:
            bias, confidence = "short", min(0.5 + abs(blended), 0.9)
        else:
            bias, confidence = "neutral", base.confidence
        evidence = list(base.evidence)
        if scenario.key_triggers:
            evidence.append(f"情景触发: {scenario.key_triggers[0]}")
        return base.model_copy(
            update={
                "bias": bias,
                "confidence": confidence,
                "thesis": f"{base.thesis} | 情景共识={scenario.agent_consensus}",
                "evidence": evidence,
                "metadata": {
                    **base.metadata,
                    "scenario_bull_prob": scenario.scenario_bull_prob,
                },
            }
        )


class CouncilTechnicalAgent(TechnicalAgent):
    """Technical + light mean-reversion overlay for council mode."""

    def analyze(self, snapshot, forecast=None):
        base = super().analyze(snapshot, forecast)
        ohlcv = ohlcv_bars_to_dicts(snapshot.ohlcv)
        ind = compute_indicators(ohlcv)
        rsi = ind.get("rsi")
        score = 0.0
        if base.bias == "long":
            score += base.confidence
        elif base.bias == "short":
            score -= base.confidence
        if rsi is not None:
            if rsi < 30:
                score += 0.15
            elif rsi > 70:
                score -= 0.15
        bias, confidence = _score_to_bias(score)
        return base.model_copy(
            update={
                "bias": bias,
                "confidence": max(confidence, base.confidence * 0.9),
                "thesis": f"{base.thesis} (council technical)",
            }
        )
