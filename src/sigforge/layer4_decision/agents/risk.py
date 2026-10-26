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
        exchange_events: dict | None = None,
    ) -> RiskAssessment:
        notes: list[str] = []
        risk_score = 0.3
        # A Binance delisting announcement for the symbol vetoes new positions
        # (fail-safe; application.exchange_events attaches the recent ones).
        delisting = (exchange_events or {}).get("delisting") or []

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
        if delisting:
            approved = False
            risk_score = 1.0
            notes.append(f"交易所下架公告 → 不开新仓：{delisting[0].get('title', '')[:120]}")

        return RiskAssessment(risk_score=min(risk_score, 1.0), approved=approved, notes=notes)
