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
        # A Binance delisting announcement for the symbol (or, in execution modes,
        # unknown announcement data) vetoes new positions; fail-safe, see
        # application.exchange_events.
        events = exchange_events or {}
        delisting = events.get("delisting") or []
        blocked = bool(events.get("block_new_positions")) or bool(delisting)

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
        if blocked:
            approved = False
            risk_score = 1.0
            if delisting:
                notes.append(f"交易所下架公告 → 不开新仓：{delisting[0].get('title', '')[:120]}")
            else:
                notes.append(f"公告数据不可用 → 执行模式下不开新仓（{events.get('block_reason')}）")

        return RiskAssessment(risk_score=min(risk_score, 1.0), approved=approved, notes=notes)
