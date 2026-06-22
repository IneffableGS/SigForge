from __future__ import annotations

from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer4_decision.schema import DebateConclusion, RiskAssessment


class RiskAgent:
    agent_id = "risk"

    def assess(
        self,
        debate: DebateConclusion,
        forecast: Forecast | None = None,
        *,
        max_risk_score: float = 0.75,
    ) -> RiskAssessment:
        notes: list[str] = []
        risk_score = 0.3

        if forecast:
            risk_score = max(risk_score, forecast.risk_score)
            notes.append(f"Forecast risk_score={forecast.risk_score:.2f}")

        if debate.bias == "neutral":
            notes.append("辩论中性，降低开仓意愿")
            risk_score += 0.1

        if debate.confidence < 0.5:
            risk_score += 0.15
            notes.append("辩论置信度偏低")

        approved = risk_score <= max_risk_score and debate.bias != "neutral"
        if not approved and debate.bias == "neutral":
            notes.append("中性辩论 → 不建议新开仓")

        return RiskAssessment(risk_score=min(risk_score, 1.0), approved=approved, notes=notes)
