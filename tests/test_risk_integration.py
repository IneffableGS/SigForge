from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.center import ConfigCenter
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import load_risk_limits
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.layer5_execution.risk.sizing import compute_order_amount


def test_contract_intent_full_risk_flow(tmp_path):
    (tmp_path / "sigforge_risk.yaml").write_text(
        "max_position_pct: 0.08\n"
        "max_risk_per_trade_pct: 0.015\n"
        "max_daily_loss_pct: 0.03\n"
        "max_open_positions: 3\n"
        "approval_timeout_sec: 90\n"
        "price_drift_pct: 0.005\n"
        "max_leverage: 3\n"
        "liquidation_buffer_pct: 0.2\n",
        encoding="utf-8",
    )
    limits = load_risk_limits(ConfigCenter(tmp_path))
    engine = RiskEngine(limits)

    intent = TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="contract long",
        leverage=2,
    )
    ctx = RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100"), live_trading=False)

    # opening intent routes to manual approval
    assert requires_approval(intent.intent_type) is True

    # pre-check passes for a safe 2x contract intent
    pre = engine.pre_check(intent, ctx)
    assert pre.passed is True

    # leverage-aware sizing
    amount = compute_order_amount(ctx.equity_usdt, intent.entry.size_pct_equity, Decimal("100"), intent.leverage)
    assert amount == Decimal("0.30000")

    # post-check with acceptable price drift passes
    post = engine.post_check(intent, ctx, confirm_price=Decimal("100.2"))
    assert post.passed is True
    assert post.phase == "post"
