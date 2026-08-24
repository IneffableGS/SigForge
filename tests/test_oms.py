from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits


def _limits(**o):
    base = dict(
        max_position_pct=0.08, max_risk_per_trade_pct=0.015, max_daily_loss_pct=0.03,
        max_open_positions=3, approval_timeout_sec=90, price_drift_pct=0.005,
        max_leverage=3, liquidation_buffer_pct=0.2,
    )
    base.update(o)
    return RiskLimits(**base)


def _intent(**o):
    base = dict(
        intent_id="i1", symbol="BTC/USDT", intent_type=IntentType.OPEN_LONG, confidence=0.7,
        entry=EntrySpec(type="market", price=None, size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={}, dissent=[], thesis_summary="t",
    )
    base.update(o)
    return TradeIntent(**base)


def _ctx():
    return RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100"))


def _oms():
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    return OrderManagementSystem(ex, RiskEngine(_limits())), ex


def test_market_open_long_executes_with_protection():
    oms, ex = _oms()
    result = oms.execute_intent(_intent(), _ctx())
    assert result.success is True
    assert result.fill_price == Decimal("100.00")
    assert result.stop_loss_order_id is not None
    assert result.take_profit_order_id is not None
    assert result.stop_loss_price == Decimal("98.00")
    assert result.take_profit_price == Decimal("106.00")


def test_fixed_notional_intent_uses_absolute_notional_not_live_equity():
    """A fixed 5.6 USDT notional must survive live-equity drift at confirm."""
    oms, ex = _oms()
    intent = _intent(
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.028"),
            notional_usdt=Decimal("5.6"),
        )
    )
    ctx = RiskContext(
        equity_usdt=Decimal("119.97"), current_price=Decimal("93.88")
    )
    result = oms.execute_intent(intent, ctx)
    assert result.success is True
    expected = (Decimal("5.6") / Decimal("93.88")).quantize(Decimal("0.00001"))
    submitted = result.amount
    assert submitted == ex.amount_to_precision_ceil("BTC/USDT", expected)
    # min-notional preserved at the execution price (would have been -4164
    # under the legacy live-equity sizing: 119.97*0.028 = 3.36 < 5)
    assert Decimal(str(submitted)) * Decimal("93.88") >= Decimal("5")


class _StepFake(FakeExchange):
    """Fake with a realistic 0.01 SOL step (ccxt truncates down to 0.05)."""

    def amount_to_precision(self, symbol, amount):
        return amount.quantize(Decimal("0.01"))

    def amount_to_precision_ceil(self, symbol, amount):
        from decimal import ROUND_CEILING

        return amount.quantize(Decimal("0.01"), rounding=ROUND_CEILING)


def test_fixed_notional_ceil_keeps_min_notional_with_realistic_step():
    """5.6/94.06 = 0.05954: truncation -> 0.05 (4.70 < 5, -4164); ceil -> 0.06."""
    ex = _StepFake(
        balance=Decimal("119.97"), prices={"BTC/USDT": Decimal("94.06")}
    )
    oms = OrderManagementSystem(ex, RiskEngine(_limits()))
    intent = _intent(
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.028"),
            notional_usdt=Decimal("5.6"),
        )
    )
    ctx = RiskContext(
        equity_usdt=Decimal("119.97"), current_price=Decimal("94.06")
    )
    result = oms.execute_intent(intent, ctx)
    assert result.success is True
    assert result.amount == Decimal("0.06")
    assert Decimal(str(result.amount)) * Decimal("94.06") >= Decimal("5")
    # truncation would have been 0.05 -> notional 4.70 < 5 (the -4164 path)
    assert Decimal("0.05") * Decimal("94.06") < Decimal("5")


def test_leverage_is_set_and_sized():
    oms, ex = _oms()
    # 0.02 * 3 = 6% notional <= 8% max_position_pct (leverage-aware cap)
    result = oms.execute_intent(
        _intent(
            entry=EntrySpec(
                type="market", price=None, size_pct_equity=Decimal("0.02")
            ),
            leverage=3,
        ),
        _ctx(),
    )
    assert ("BTC/USDT", 3) in ex.leverage_calls
    assert result.amount == Decimal("0.18000")
    assert result.leverage == 3
    assert result.liquidation_price == Decimal("66.67")


def test_spot_has_no_liquidation_price():
    oms, ex = _oms()
    result = oms.execute_intent(_intent(), _ctx())
    assert result.liquidation_price is None


def test_risk_rejection_returns_failure_using_reasons():
    oms, ex = _oms()
    ctx = RiskContext(
        equity_usdt=Decimal("300"), current_price=Decimal("100"), daily_pnl_pct=Decimal("-0.05")
    )
    result = oms.execute_intent(_intent(), ctx)
    assert result.success is False
    assert "日亏损" in result.message


def test_close_long_uses_sell_side():
    from datetime import datetime, timezone

    from sigforge.contracts.position import Position

    oms, ex = _oms()
    position = Position(
        position_id="pos-short-test",
        symbol="BTC/USDT",
        side="long",
        size=Decimal("0.2"),
        entry_price=Decimal("100"),
        stop_loss_order_id="sl-1",
        take_profit_order_ids=["tp-1"],
        stop_loss_price=Decimal("98"),
        take_profit_price=Decimal("106"),
        trailing_pct=None,
        trailing_anchor=None,
        signal_id="sig-1",
        status="open",
        opened_at=datetime.now(timezone.utc),
        leverage=1,
        liquidation_price=None,
    )
    ex.create_stop_loss("BTC/USDT", "sell", Decimal("0.2"), Decimal("98"))
    ex.create_take_profit("BTC/USDT", "sell", Decimal("0.2"), Decimal("106"))
    result = oms.execute_intent(
        _intent(intent_type=IntentType.CLOSE),
        _ctx(),
        open_position=position,
    )
    assert result.success is True
    order = ex.fetch_order(result.order_id, "BTC/USDT")
    assert order["side"] == "sell"
    assert result.amount == Decimal("0.20000")


def test_close_short_uses_buy_side():
    from datetime import datetime, timezone

    from sigforge.contracts.position import Position

    oms, ex = _oms()
    position = Position(
        position_id="pos-short-test",
        symbol="BTC/USDT",
        side="short",
        size=Decimal("0.15"),
        entry_price=Decimal("100"),
        stop_loss_order_id="sl-2",
        take_profit_order_ids=["tp-2"],
        stop_loss_price=Decimal("102"),
        take_profit_price=Decimal("94"),
        trailing_pct=None,
        trailing_anchor=None,
        signal_id="sig-2",
        status="open",
        opened_at=datetime.now(timezone.utc),
        leverage=1,
        liquidation_price=None,
    )
    ex.create_stop_loss("BTC/USDT", "buy", Decimal("0.15"), Decimal("102"))
    ex.create_take_profit("BTC/USDT", "buy", Decimal("0.15"), Decimal("94"))
    result = oms.execute_intent(
        _intent(intent_type=IntentType.CLOSE),
        _ctx(),
        open_position=position,
    )
    assert result.success is True
    order = ex.fetch_order(result.order_id, "BTC/USDT")
    assert order["side"] == "buy"
    assert result.amount == Decimal("0.15000")


def test_add_to_short_uses_sell_side():
    from datetime import datetime, timezone

    from sigforge.contracts.position import Position

    oms, ex = _oms()
    position = Position(
        position_id="pos-short-add",
        symbol="BTC/USDT",
        side="short",
        size=Decimal("0.1"),
        entry_price=Decimal("100"),
        stop_loss_order_id=None,
        take_profit_order_ids=[],
        stop_loss_price=None,
        take_profit_price=None,
        trailing_pct=None,
        trailing_anchor=None,
        signal_id="sig-3",
        status="open",
        opened_at=datetime.now(timezone.utc),
        leverage=1,
        liquidation_price=None,
    )
    result = oms.execute_intent(
        _intent(intent_type=IntentType.ADD),
        _ctx(),
        open_position=position,
    )
    assert result.success is True
    order = ex.fetch_order(result.order_id, "BTC/USDT")
    assert order["side"] == "sell"


def test_force_reduce_long_sells_half():
    from datetime import datetime, timezone

    from sigforge.contracts.position import Position

    oms, ex = _oms()
    position = Position(
        position_id="pos-reduce",
        symbol="BTC/USDT",
        side="long",
        size=Decimal("0.4"),
        entry_price=Decimal("100"),
        stop_loss_order_id="sl-r",
        take_profit_order_ids=["tp-r"],
        stop_loss_price=Decimal("98"),
        take_profit_price=Decimal("106"),
        trailing_pct=None,
        trailing_anchor=None,
        signal_id="sig-r",
        status="open",
        opened_at=datetime.now(timezone.utc),
        leverage=1,
        liquidation_price=None,
    )
    ex.create_stop_loss("BTC/USDT", "sell", Decimal("0.4"), Decimal("98"))
    result = oms.execute_intent(
        _intent(intent_type=IntentType.FORCE_REDUCE),
        _ctx(),
        open_position=position,
    )
    assert result.success is True
    order = ex.fetch_order(result.order_id, "BTC/USDT")
    assert order["side"] == "sell"
    assert result.amount == Decimal("0.20000")


def test_reverse_short_opens_long_with_buy():
    from datetime import datetime, timezone

    from sigforge.contracts.position import Position

    oms, ex = _oms()
    position = Position(
        position_id="pos-rev",
        symbol="BTC/USDT",
        side="short",
        size=Decimal("0.2"),
        entry_price=Decimal("100"),
        stop_loss_order_id="sl-rev",
        take_profit_order_ids=["tp-rev"],
        stop_loss_price=Decimal("102"),
        take_profit_price=Decimal("94"),
        trailing_pct=None,
        trailing_anchor=None,
        signal_id="sig-rev",
        status="open",
        opened_at=datetime.now(timezone.utc),
        leverage=1,
        liquidation_price=None,
    )
    ex.create_stop_loss("BTC/USDT", "buy", Decimal("0.2"), Decimal("102"))
    result = oms.execute_intent(
        _intent(intent_type=IntentType.REVERSE, entry=EntrySpec(type="market", price=None, size_pct_equity=Decimal("0.05"))),
        _ctx(),
        open_position=position,
    )
    assert result.success is True
    order = ex.fetch_order(result.order_id, "BTC/USDT")
    assert order["side"] == "buy"
