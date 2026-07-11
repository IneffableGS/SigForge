from __future__ import annotations

from enum import StrEnum

DATA_TOPIC = "data_topic"


class EventType(StrEnum):
    """Canonical event types published on the EventBus (design doc 02 §11)."""

    MARKET_DATA = "market_data"
    FORECAST = "forecast"
    RESEARCH = "research"
    ANALYST_REPORT = "analyst_report"
    DEBATE = "debate"
    DEBATE_CONCLUSION = "debate_conclusion"
    RISK_ASSESSMENT = "risk_assessment"
    PORTFOLIO_DECISION = "portfolio_decision"
    TRADE_INTENT = "trade_intent"
    ORDER = "order"
    OUTCOME = "outcome"
    REFLECTION = "reflection"
    ALERT = "alert"
    DATA_TOPIC = DATA_TOPIC
