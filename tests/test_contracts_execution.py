from decimal import Decimal

from sigforge.contracts.execution import (
    OrderResult,
    PendingApproval,
    RiskCheckResult,
    RiskContext,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


def _intent():
    from datetime import datetime, timezone

    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def test_risk_context_defaults():
    ctx = RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100"))
    assert ctx.open_position_count == 0
    assert ctx.daily_pnl_pct == Decimal("0")
    assert ctx.pending_approval_symbols == set()
    assert ctx.trading_halted is False
    assert ctx.live_trading is False


def test_risk_check_result_defaults_to_pre():
    result = RiskCheckResult(passed=True)
    assert result.phase == "pre"
    assert result.reasons == []


def test_pending_approval_holds_intent():
    from datetime import datetime, timezone

    approval = PendingApproval(
        approval_id="a1", intent=_intent(), created_at=datetime.now(timezone.utc)
    )
    assert approval.status == "pending"
    assert approval.intent.symbol == "BTC/USDT"


def test_order_result_optional_fields():
    result = OrderResult(success=True, order_id="o1")
    assert result.success is True
    assert result.stop_loss_order_id is None
