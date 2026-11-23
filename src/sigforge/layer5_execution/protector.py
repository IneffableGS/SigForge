from __future__ import annotations

import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from sigforge.contracts.position import Position
from sigforge.layer5_execution.bridge.schema import EngineTarget
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.layer5_execution.position_ops import REDUCE_FRACTION
from sigforge.layer5_execution.protector_escalation import (
    ProtectorFailure,
    escalate_protector_failures,
)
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
        *,
        signal_bridge: SignalBridge | None = None,
        execution_backend: str = "native",
        resolve_engine_target: Callable[[], str] | None = None,
        kill_switch=None,
        emergency_flatten=None,
        protector_stops_v0: bool = False,
        escalate_after_misses: int = 3,
        oms: Any | None = None,
        lifecycle_observer=None,
    ) -> None:
        self.exchange = exchange
        self.repo = repository
        self.liquidation_warn_pct = Decimal(str(liquidation_warn_pct))
        self.signal_bridge = signal_bridge
        self.execution_backend = execution_backend
        self._resolve_engine_target = resolve_engine_target
        self.kill_switch = kill_switch
        self.emergency_flatten = emergency_flatten
        self.protector_stops_v0 = bool(protector_stops_v0)
        self.escalate_after_misses = int(escalate_after_misses)
        self._pending_liquidation_failures: list[ProtectorFailure] = []
        # Optional application bridge (position_id, trigger, protection_executed):
        # the protector stays an execution-only trigger; lifecycle state stays in
        # PositionManager.
        self.lifecycle_observer = lifecycle_observer
        # OMS makes protector-initiated closes ledger-visible (order row +
        # fill + position projection); legacy paths still record via repo.
        self.oms = oms

    def _uses_bridge_monitoring(self) -> bool:
        return self.execution_backend == "freqtrade" and self.signal_bridge is not None

    def _engine_target(self) -> str:
        if self._resolve_engine_target is not None:
            return self._resolve_engine_target()
        return EngineTarget.FREQTRADE

    def _insert_bridge_force_reduce(self, position: Position, *, reason: str) -> None:
        if self.signal_bridge is None:
            return
        self.signal_bridge.insert_intent(
            trace_id=f"protector-{position.position_id}",
            symbol=position.symbol,
            intent_type="force_reduce",
            side=position.side,
            size_pct_equity=float(REDUCE_FRACTION),
            confidence=1.0,
            regime="protector",
            expected_edge_bps=0.0,
            engine_target=self._engine_target(),
            metadata={"reason": reason, "position_id": position.position_id},
        )

    def _load_protector_state(self) -> dict:
        try:
            return json.loads(self.repo.get_state("protector_state", "{}"))
        except (ValueError, TypeError):
            return {}

    def _save_protector_state(self, state: dict) -> None:
        self.repo.set_state("protector_state", json.dumps(state))

    def _truth_trusted(self) -> bool:
        raw = self.repo.load_execution_truth_state()
        return bool(raw) and raw.get("truth_verified") is True

    def run_once(self) -> dict:
        report = _empty_report()
        report["escalations"] = []
        report["skipped_untrusted"] = False
        report["miss_counts"] = {}

        escalation_enabled = (
            self.protector_stops_v0
            and self.kill_switch is not None
            and self.execution_backend == "native"
        )

        if escalation_enabled and not self._truth_trusted():
            report["skipped_untrusted"] = True
            return report

        positions = self.repo.list_open_positions()
        report["checked"] = len(positions)
        state = self._load_protector_state() if escalation_enabled else {}
        self._pending_liquidation_failures = []
        open_ids = {p.position_id for p in positions}

        for position in positions:
            protection_failed = False
            failure_reason = "orphan_protection"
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
                failure_reason = str(exc)
                report["errors"].append(f"{position.position_id}: {exc}")
                protection_failed = True

            if not escalation_enabled:
                continue
            entry = state.get(position.position_id, {"miss_count": 0})
            if protection_failed:
                entry["miss_count"] = int(entry.get("miss_count", 0)) + 1
                entry["last_reason"] = failure_reason
            else:
                entry["miss_count"] = 0
            state[position.position_id] = entry
            report["miss_counts"][position.position_id] = entry["miss_count"]

        if escalation_enabled:
            for stale in [pid for pid in state if pid not in open_ids]:
                del state[stale]

            failures: list[ProtectorFailure] = list(self._pending_liquidation_failures)
            for pid, entry in state.items():
                if int(entry.get("miss_count", 0)) >= self.escalate_after_misses:
                    failures.append(
                        ProtectorFailure(
                            position_id=pid,
                            kind="orphan_protection",
                            reason=str(entry.get("last_reason", "orphan_protection")),
                        )
                    )
            self._save_protector_state(state)
            if failures:
                result = escalate_protector_failures(
                    failures,
                    kill_switch=self.kill_switch,
                    emergency_flatten=self.emergency_flatten,
                )
                report["escalations"] = result.to_report()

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
            self._notify_lifecycle(
                position.position_id,
                "stop_loss" if sl_filled else "take_profit",
                protection_executed=True,
            )
            if self.oms is not None:
                try:
                    self._record_protection_close(
                        position, sl_filled=sl_filled, tp_filled=tp_filled
                    )
                except Exception as exc:  # noqa: BLE001 - fail visible, never silent
                    report["errors"].append(
                        f"{position.position_id}: protection_close_ledger_record_failed: {exc}"
                    )
            self.repo.close_position(position.position_id)
            position.status = "closed"
            report["closed_positions"].append(position.position_id)

    def _notify_lifecycle(
        self, position_id: str, trigger: str, *, protection_executed: bool
    ) -> None:
        if self.lifecycle_observer is None:
            return
        try:
            self.lifecycle_observer(position_id, trigger, protection_executed)
        except Exception:  # noqa: BLE001 - observer failure must not break protection
            pass

    def _record_protection_close(
        self, position: Position, *, sl_filled: bool, tp_filled: bool
    ) -> None:
        """Record a real SL/TP venue execution in the OMS ledger (no blind spot)."""
        oid = position.stop_loss_order_id if sl_filled else None
        if not oid and tp_filled and position.take_profit_order_ids:
            oid = position.take_profit_order_ids[0]
        if not oid:
            return
        side = "sell" if position.side == "long" else "buy"
        price = position.stop_loss_price if sl_filled else position.take_profit_price
        try:
            venue = self.exchange.fetch_order(oid, position.symbol)
            avg = (venue or {}).get("average") or (venue or {}).get("price")
            if avg is not None:
                price = Decimal(str(avg))
        except Exception:  # noqa: BLE001
            pass
        if price is None or price <= 0:
            raise ValueError("protection close price unknown; cannot record ledger truth")
        cid = (
            f"protector-sl-{position.position_id}"
            if sl_filled
            else f"protector-tp-{position.position_id}"
        )
        self.oms.record_execution(
            symbol=position.symbol,
            side=side,
            amount=position.size,
            price=price,
            client_order_id=cid,
            exchange_order_id=oid,
            intent_type="close",
            trace_id=f"protector-{position.position_id}",
        )

    def _check_liquidation(self, position: Position, report: dict) -> bool:
        if not position.liquidation_price or position.leverage <= 1:
            return False
        price = self.exchange.fetch_ticker_price(position.symbol)
        liq = position.liquidation_price
        eff_warn = min(
            self.liquidation_warn_pct,
            Decimal("0.20") / Decimal(max(1, position.leverage)),
        )
        danger = (
            price <= liq * (Decimal("1") + eff_warn)
            if position.side == "long"
            else price >= liq * (Decimal("1") - eff_warn)
        )
        if not danger:
            return False
        if self._uses_bridge_monitoring() and self._engine_target() == EngineTarget.FREQTRADE:
            self._insert_bridge_force_reduce(position, reason="liquidation_proximity")
            report["force_reduced"].append(position.position_id)
            return True
        self._cancel_protection(position)
        if self.oms is not None:
            result = self.oms.execute_reduce_only_close(
                symbol=position.symbol,
                amount=position.size,
                client_order_id=f"protector-liq-{position.position_id}",
                reason="liquidation_proximity",
            )
            if not result.success:
                if self.protector_stops_v0 and self.kill_switch is not None:
                    self._pending_liquidation_failures.append(
                        ProtectorFailure(
                            position_id=position.position_id,
                            kind="liquidation_unrecoverable",
                            reason="force_reduce_failed",
                        )
                    )
                    report["errors"].append(
                        f"{position.position_id}: force_reduce_failed"
                    )
                return True
        else:
            exit_side = "sell" if position.side == "long" else "buy"
            try:
                order = self.exchange.create_entry_order(
                    position.symbol, exit_side, "market", position.size
                )
            except Exception:  # noqa: BLE001
                if self.protector_stops_v0 and self.kill_switch is not None:
                    self._pending_liquidation_failures.append(
                        ProtectorFailure(
                            position_id=position.position_id,
                            kind="liquidation_unrecoverable",
                            reason="force_reduce_failed",
                        )
                    )
                    report["errors"].append(
                        f"{position.position_id}: force_reduce_failed"
                    )
                return True
            self._record_legacy_force_close(order, position, exit_side)
        self.repo.close_position(position.position_id)
        position.status = "closed"
        report["force_reduced"].append(position.position_id)
        return True

    def _record_legacy_force_close(
        self, order: dict, position: Position, side: str
    ) -> None:
        """Record a protector force-close in the ledger when no OMS is wired."""
        oid = str(order.get("id") or "")
        if not oid:
            return
        avg = order.get("average") or order.get("price")
        if avg is None:
            try:
                venue = self.exchange.fetch_order(oid, position.symbol)
                avg = (venue or {}).get("average") or (venue or {}).get("price")
            except Exception:  # noqa: BLE001
                avg = None
        if avg is None or Decimal(str(avg)) <= 0:
            return
        cid = str(order.get("clientOrderId") or f"protector-liq-{position.position_id}")
        internal = f"oms-ext-{cid}"
        self.repo.save_order_status(
            order_id=internal,
            symbol=position.symbol,
            status="filled",
            client_order_id=cid,
            internal_order_id=internal,
            exchange_order_id=oid,
        )
        self.repo.record_fill(
            fill_id=f"{oid}:1",
            symbol=position.symbol,
            side=side,
            amount=position.size,
            price=Decimal(str(avg)),
            intent_type="close",
            trace_id=internal,
        )
        self.repo.recompute_position(position.symbol)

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
        if self._uses_bridge_monitoring():
            self._insert_bridge_force_reduce(position, reason="orphan_sl")
            report["force_reduced"].append(position.position_id)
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
        if self._uses_bridge_monitoring():
            return
        exit_side = "sell" if position.side == "long" else "buy"
        order = self.exchange.create_take_profit(
            position.symbol, exit_side, position.size, position.take_profit_price
        )
        position.take_profit_order_ids = [str(order.get("id"))]
        self.repo.save_position(position)
        report["replenished_tp"].append(position.position_id)

    def _update_trailing(self, position: Position, report: dict) -> None:
        if not position.trailing_pct or self._uses_bridge_monitoring():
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
