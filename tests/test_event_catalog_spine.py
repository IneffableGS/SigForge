from sigforge.core.events.catalog import EventType

SPINE = [
    "prediction_published",
    "trade_intent_submitted",  # 可与 trade_intent 并存或作别名策略见实现注记
    "policy_verdict_recorded",
    "order_command_issued",
    "outcome_recorded",
    "risk_pre_passed",
    "risk_pre_rejected",
    "portfolio_sized",
    "risk_post_passed",
    "risk_post_rejected",
    "approval_approved",
    "approval_denied",
]


def test_spine_event_types_exist():
    values = {e.value for e in EventType}
    for name in SPINE:
        assert name in values or name.replace("_", "") in {v.replace("_", "") for v in values}


def test_legacy_trade_intent_and_outcome_preserved():
    values = {e.value for e in EventType}
    assert "trade_intent" in values
    assert "outcome" in values
