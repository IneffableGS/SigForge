from __future__ import annotations

from decimal import Decimal

from sigforge.contracts.execution import OrderResult, RiskContext
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.layer5_execution.risk.sizing import compute_order_amount


class OrderManagementSystem:
    def __init__(self, exchange: ExchangeClient, risk_engine: RiskEngine) -> None:
        self.exchange = exchange
        self.risk_engine = risk_engine

    def execute_intent(
        self,
        intent: TradeIntent,
        context: RiskContext,
        confirm_price: Decimal | None = None,
        *,
        close_position: Position | None = None,
    ) -> OrderResult:
        if requires_approval(intent.intent_type):
            check = self.risk_engine.post_check(intent, context, confirm_price)
        else:
            check = self.risk_engine.pre_check(intent, context)
        if not check.passed:
            return OrderResult(success=False, message="; ".join(check.reasons))

        if intent.intent_type == IntentType.CLOSE:
            return self._execute_close(intent, context, close_position)

        if intent.entry is None:
            return OrderResult(success=False, message="缺少 entry 配置")

        side = self._entry_side(intent.intent_type)
        if side is None:
            return OrderResult(success=False, message=f"暂不支持的意图: {intent.intent_type}")

        price = confirm_price or context.current_price
        if intent.entry.price is not None:
            price = intent.entry.price

        amount = compute_order_amount(
            context.equity_usdt, intent.entry.size_pct_equity, price, intent.leverage
        )
        amount = self.exchange.amount_to_precision(intent.symbol, amount)
        price = self.exchange.price_to_precision(intent.symbol, price)

        if intent.leverage > 1:
            self.exchange.set_leverage(intent.symbol, intent.leverage)

        client_order_id = f"{intent.intent_id}_entry"
        try:
            order = self.exchange.create_entry_order(
                symbol=intent.symbol,
                side=side,
                order_type=intent.entry.type,
                amount=amount,
                price=price if intent.entry.type == "limit" else None,
                client_order_id=client_order_id,
            )
        except Exception as exc:  # noqa: BLE001
            return OrderResult(success=False, message=f"下单失败: {exc}")

        fill_price = Decimal(str(order.get("average") or order.get("price") or price))
        protection = self._place_protection(intent, side, amount, fill_price)
        liquidation_price = self._liquidation_price(side, fill_price, intent.leverage, intent.symbol)

        return OrderResult(
            success=True,
            order_id=str(order.get("id")),
            client_order_id=client_order_id,
            message="订单已提交",
            fill_price=fill_price,
            amount=amount,
            stop_loss_order_id=protection.get("stop_loss_order_id"),
            take_profit_order_id=protection.get("take_profit_order_id"),
            stop_loss_price=protection.get("stop_loss_price"),
            take_profit_price=protection.get("take_profit_price"),
            position_id=f"pos-{intent.intent_id[-10:]}",
            leverage=intent.leverage,
            liquidation_price=liquidation_price,
        )

    def _entry_side(self, intent_type: IntentType) -> str | None:
        if intent_type in (IntentType.OPEN_LONG, IntentType.ADD):
            return "buy"
        if intent_type == IntentType.OPEN_SHORT:
            return "sell"
        return None

    def _execute_close(
        self,
        intent: TradeIntent,
        context: RiskContext,
        position: Position | None,
    ) -> OrderResult:
        if position is None:
            return OrderResult(success=False, message="无可平仓位")
        if position.symbol != intent.symbol:
            return OrderResult(success=False, message="平仓品种与持仓不一致")

        exit_side = "sell" if position.side == "long" else "buy"
        amount = self.exchange.amount_to_precision(intent.symbol, position.size)
        self._cancel_position_protection(position)

        client_order_id = f"{intent.intent_id}_close"
        try:
            order = self.exchange.create_entry_order(
                symbol=intent.symbol,
                side=exit_side,
                order_type="market",
                amount=amount,
                price=None,
                client_order_id=client_order_id,
            )
        except Exception as exc:  # noqa: BLE001
            return OrderResult(success=False, message=f"平仓失败: {exc}")

        fill_price = Decimal(str(order.get("average") or order.get("price") or context.current_price))
        return OrderResult(
            success=True,
            order_id=str(order.get("id")),
            client_order_id=client_order_id,
            message="平仓订单已提交",
            fill_price=fill_price,
            amount=amount,
            position_id=position.position_id,
        )

    def _cancel_position_protection(self, position: Position) -> None:
        for order_id in [position.stop_loss_order_id, *position.take_profit_order_ids]:
            if not order_id:
                continue
            if self.exchange.order_is_open(order_id, position.symbol):
                try:
                    self.exchange.cancel_order(order_id, position.symbol)
                except Exception:  # noqa: BLE001
                    pass

    def _place_protection(
        self, intent: TradeIntent, entry_side: str, amount: Decimal, fill_price: Decimal
    ) -> dict:
        exit_side = "sell" if entry_side == "buy" else "buy"
        stop_pct = intent.exit.stop_loss_pct
        tp_pct = intent.exit.take_profit_pct
        if entry_side == "buy":
            stop_price = fill_price * (Decimal("1") - stop_pct)
            tp_price = fill_price * (Decimal("1") + tp_pct)
        else:
            stop_price = fill_price * (Decimal("1") + stop_pct)
            tp_price = fill_price * (Decimal("1") - tp_pct)
        stop_price = self.exchange.price_to_precision(intent.symbol, stop_price)
        tp_price = self.exchange.price_to_precision(intent.symbol, tp_price)
        result: dict = {"stop_loss_price": stop_price, "take_profit_price": tp_price}
        try:
            sl = self.exchange.create_stop_loss(intent.symbol, exit_side, amount, stop_price)
            result["stop_loss_order_id"] = str(sl.get("id"))
        except Exception:  # noqa: BLE001
            result["stop_loss_order_id"] = None
        try:
            tp = self.exchange.create_take_profit(intent.symbol, exit_side, amount, tp_price)
            result["take_profit_order_id"] = str(tp.get("id"))
        except Exception:  # noqa: BLE001
            result["take_profit_order_id"] = None
        return result

    def _liquidation_price(
        self, entry_side: str, fill_price: Decimal, leverage: int, symbol: str
    ) -> Decimal | None:
        if leverage <= 1:
            return None
        move = fill_price / Decimal(leverage)
        liq = fill_price - move if entry_side == "buy" else fill_price + move
        return self.exchange.price_to_precision(symbol, liq)
