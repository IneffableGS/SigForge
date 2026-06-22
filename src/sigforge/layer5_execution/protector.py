from __future__ import annotations

from decimal import Decimal

from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.persistence.repository import Repository


def _empty_report() -> dict:
    return {
        "checked": 0,
        "replenished_sl": [],
        "replenished_tp": [],
        "trailing_updates": [],
        "closed_positions": [],
        "force_reduced": [],
        "errors": [],
    }


class Protector:
    def __init__(
        self,
        exchange: ExchangeClient,
        repository: Repository,
        liquidation_warn_pct: float = 0.05,
    ) -> None:
        self.exchange = exchange
        self.repo = repository
        self.liquidation_warn_pct = Decimal(str(liquidation_warn_pct))

    def run_once(self) -> dict:
        report = _empty_report()
        positions = self.repo.list_open_positions()
        report["checked"] = len(positions)
        for position in positions:
            try:
                self._sync_closed(position, report)
                if position.status == "closed":
                    continue
                if self._check_liquidation(position, report):
                    continue
                self._ensure_stop_loss(position, report)
                self._ensure_take_profit(position, report)
                self._update_trailing(position, report)
            except Exception as exc:  # noqa: BLE001
                report["errors"].append(f"{position.position_id}: {exc}")
        return report

    def _sync_closed(self, position: Position, report: dict) -> None:
        sl_filled = bool(position.stop_loss_order_id) and self.exchange.order_is_filled(
            position.stop_loss_order_id, position.symbol
        )
        tp_filled = any(
            self.exchange.order_is_filled(oid, position.symbol)
            for oid in position.take_profit_order_ids
            if oid
        )
        if sl_filled or tp_filled:
            self.repo.close_position(position.position_id)
            position.status = "closed"
            report["closed_positions"].append(position.position_id)

    def _check_liquidation(self, position: Position, report: dict) -> bool:
        if not position.liquidation_price or position.leverage <= 1:
            return False
        price = self.exchange.fetch_ticker_price(position.symbol)
        liq = position.liquidation_price
        warn = self.liquidation_warn_pct
        danger = (
            price <= liq * (Decimal("1") + warn)
            if position.side == "long"
            else price >= liq * (Decimal("1") - warn)
        )
        if not danger:
            return False
        self._cancel_protection(position)
        exit_side = "sell" if position.side == "long" else "buy"
        try:
            self.exchange.create_entry_order(position.symbol, exit_side, "market", position.size)
        except Exception:  # noqa: BLE001
            pass
        self.repo.close_position(position.position_id)
        position.status = "closed"
        report["force_reduced"].append(position.position_id)
        return True

    def _cancel_protection(self, position: Position) -> None:
        for oid in [position.stop_loss_order_id, *position.take_profit_order_ids]:
            if oid and self.exchange.order_is_open(oid, position.symbol):
                try:
                    self.exchange.cancel_order(oid, position.symbol)
                except Exception:  # noqa: BLE001
                    pass

    def _ensure_stop_loss(self, position: Position, report: dict) -> None:
        if not position.stop_loss_price:
            return
        needs = not position.stop_loss_order_id
        if position.stop_loss_order_id:
            needs = not self.exchange.order_is_open(
                position.stop_loss_order_id, position.symbol
            ) and not self.exchange.order_is_filled(position.stop_loss_order_id, position.symbol)
        if not needs:
            return
        exit_side = "sell" if position.side == "long" else "buy"
        order = self.exchange.create_stop_loss(
            position.symbol, exit_side, position.size, position.stop_loss_price
        )
        position.stop_loss_order_id = str(order.get("id"))
        self.repo.save_position(position)
        report["replenished_sl"].append(position.position_id)

    def _ensure_take_profit(self, position: Position, report: dict) -> None:
        if not position.take_profit_price:
            return
        tp_id = position.take_profit_order_ids[0] if position.take_profit_order_ids else None
        needs = not tp_id
        if tp_id:
            needs = not self.exchange.order_is_open(
                tp_id, position.symbol
            ) and not self.exchange.order_is_filled(tp_id, position.symbol)
        if not needs:
            return
        exit_side = "sell" if position.side == "long" else "buy"
        order = self.exchange.create_take_profit(
            position.symbol, exit_side, position.size, position.take_profit_price
        )
        position.take_profit_order_ids = [str(order.get("id"))]
        self.repo.save_position(position)
        report["replenished_tp"].append(position.position_id)

    def _update_trailing(self, position: Position, report: dict) -> None:
        if not position.trailing_pct:
            return
        price = self.exchange.fetch_ticker_price(position.symbol)
        anchor = position.trailing_anchor or position.entry_price
        if position.side == "long":
            anchor = max(anchor, price)
            new_stop = anchor * (Decimal("1") - position.trailing_pct)
            if position.stop_loss_price and new_stop <= position.stop_loss_price:
                return
        else:
            anchor = min(anchor, price)
            new_stop = anchor * (Decimal("1") + position.trailing_pct)
            if position.stop_loss_price and new_stop >= position.stop_loss_price:
                return
        new_stop = self.exchange.price_to_precision(position.symbol, new_stop)
        if position.stop_loss_order_id and self.exchange.order_is_open(
            position.stop_loss_order_id, position.symbol
        ):
            try:
                self.exchange.cancel_order(position.stop_loss_order_id, position.symbol)
            except Exception:  # noqa: BLE001
                pass
        exit_side = "sell" if position.side == "long" else "buy"
        order = self.exchange.create_stop_loss(position.symbol, exit_side, position.size, new_stop)
        position.trailing_anchor = anchor
        position.stop_loss_price = new_stop
        position.stop_loss_order_id = str(order.get("id"))
        self.repo.save_position(position)
        report["trailing_updates"].append(position.position_id)
