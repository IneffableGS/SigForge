from __future__ import annotations

from enum import StrEnum

DATA_TOPIC = "data_topic"


class EventType(StrEnum):
    """Canonical event types published on the EventBus (design doc 02 §11).

    Spine past-tense types (M2 §10.3) coexist with legacy strings:
    - trade_intent → trade_intent_submitted (dual-publish during transition)
    - outcome → outcome_recorded (dual-publish during transition)
    """

    MARKET_DATA = "market_data"
    FORECAST = "forecast"
    RESEARCH = "research"
    ANALYST_REPORT = "analyst_report"
    DEBATE = "debate"
    DEBATE_CONCLUSION = "debate_conclusion"
    RISK_ASSESSMENT = "risk_assessment"
    PORTFOLIO_DECISION = "portfolio_decision"
    PREDICTION_PUBLISHED = "prediction_published"
    TRADE_INTENT = "trade_intent"
    TRADE_INTENT_SUBMITTED = "trade_intent_submitted"
    POLICY_VERDICT_RECORDED = "policy_verdict_recorded"
    RISK_PRE_PASSED = "risk_pre_passed"
    RISK_PRE_REJECTED = "risk_pre_rejected"
    PORTFOLIO_SIZED = "portfolio_sized"
    RISK_POST_PASSED = "risk_post_passed"
    RISK_POST_REJECTED = "risk_post_rejected"
    APPROVAL_APPROVED = "approval_approved"
    APPROVAL_DENIED = "approval_denied"
    ORDER = "order"
    ORDER_COMMAND_ISSUED = "order_command_issued"
    OUTCOME = "outcome"
    OUTCOME_RECORDED = "outcome_recorded"
    REFLECTION = "reflection"
    ALERT = "alert"
    # M5 cognitive events (L4-d) — for Replay narrative; ≠ TradeIntent
    AI_L3_CANDIDATE = "ai_l3_candidate"
    AI_SUPERVISOR_RESULT = "ai_supervisor_result"
    DATA_TOPIC = DATA_TOPIC
