from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from datetime import datetime

from sigforge.contracts.execution import OrderResult, RiskContext
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.order_command import OrderCommand
from sigforge.contracts.order_lifecycle import OrderStatus, can_transition
from sigforge.contracts.policy import PortfolioSizingResult
from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.layer5_execution.exchange.binance import IdempotencyCollisionError
from sigforge.layer5_execution.position_ops import (
    REDUCE_FRACTION,
    entry_side_for_intent,
    exit_side_for,
    reduce_amount,
)
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.layer5_execution.risk.rules import is_dynamic_weekly_intent
from sigforge.layer5_execution.risk.sizing import compute_order_amount

if TYPE_CHECKING:
    from sigforge.persistence.repository import Repository


_MIN_SIZE_PCT = Decimal("0.01")
_MAX_SIZE_PCT = Decimal("0.10")


class ExchangeFailureKind(StrEnum):
    """Venue failure classification for OMS state mapping (WP-08)."""

    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    DISCONNECT = "disconnect"
    HARD_REJECT = "hard_reject"


class ProtectionPlacementError(RuntimeError):
    """Required position protection could not be placed (fail-closed).

    Raised when stop-loss or take-profit placement fails or returns no venue
    order id. An entry that filled without protection must never be reported
    as a successful protected execution.
    """


_RETRYABLE_FAILURES = frozenset(
    {
        ExchangeFailureKind.TIMEOUT,
        ExchangeFailureKind.RATE_LIMIT,
        ExchangeFailureKind.DISCONNECT,
    }
)


def classify_exchange_failure(exc: BaseException | str) -> ExchangeFailureKind:
    """Map exception / message heuristics to ExchangeFailureKind."""
    text = str(exc).lower()
    name = type(exc).__name__.lower() if isinstance(exc, BaseException) else ""
    if isinstance(exc, TimeoutError) or "timeout" in text or "timed out" in text:
        return ExchangeFailureKind.TIMEOUT
    if "429" in text or "rate limit" in text or "ratelimit" in text:
        return ExchangeFailureKind.RATE_LIMIT
    if (
        isinstance(exc, ConnectionError)
        or "disconnect" in text
        or "connection" in text
        or "connection" in name
    ):
        return ExchangeFailureKind.DISCONNECT
    return ExchangeFailureKind.HARD_REJECT


class OrderManagementSystem:
    """OMS = Order / Fill / Position sole truth (ADR-0206).

    Adapter/Bridge accept or enqueue success is not a fill. Persist fills via
    ``record_fill`` (Repository behind this facade). ``execute_command`` consumes
    authorized_* from OrderCommand before placement.
    """

    def __init__(
        self,
        exchange: ExchangeClient,
        risk_engine: RiskEngine,
        repository: Repository | None = None,
        *,
        oms_lifecycle_v0: bool = False,
        fill_immutable_v0: bool = False,
    ) -> None:
        self.exchange = exchange
        self.risk_engine = risk_engine
        self.repository = repository
        self.oms_lifecycle_v0 = bool(oms_lifecycle_v0)
        self.fill_immutable_v0 = bool(fill_immutable_v0)

    @staticmethod
    def _resolve_fee_usdt(order: dict) -> Decimal | None:
        """Resolve a venue fee value (scalar or ccxt fee dict with ``cost``).

        Mirrors the dict-fee/cost semantics used by the real adapter
        (``BinanceExchange.resolve_fill``): a fee dict is read via ``cost``.
        Returns ``None`` when the venue provides no usable fee (UNKNOWN is
        preserved; never coerced to 0).
        """
        fee = order.get("fee")
        if fee is None:
            return None
        if isinstance(fee, dict):
            cost = fee.get("cost")
            if cost is None:
                return None
            return Decimal(str(cost))
        return Decimal(str(fee))

    def record_fill(
        self,
        *,
        fill_id: str,
        symbol: str,
        side: str,
        amount: Decimal,
        price: Decimal,
        fee_usdt: Decimal | None = None,
        intent_type: str,
        trace_id: str | None = None,
        realized_pnl: Decimal | None = None,
        filled_at: datetime | None = None,
        venue_trade_id: str | None = None,
        venue_filled_at: str | None = None,
        fee_source: str = "",
        arrival_bbo_observation_id: str = "",
        arrival_bbo_received_at: str = "",
        arrival_slippage_bps: Decimal | None = None,
    ) -> bool:
        """Named OMS-plane writer for fill truth (wraps Repository.record_fill).

        When ``fill_immutable_v0`` is ON, duplicate ``fill_id`` is an idempotent
        no-op. Returns whether a new fill row was written.

        HG12-C-LIVE-EXECUTION-TRUTH: the optional provenance arguments are
        passed through unchanged. They never influence order authorization,
        routing, risk or HITL semantics, and a missing value is persisted as
        NULL rather than zero.
        """
        if self.repository is None:
            raise RuntimeError("OMS.record_fill requires repository")
        wrote = self.repository.record_fill(
            fill_id=fill_id,
            symbol=symbol,
            side=side,
            amount=amount,
            price=price,
            fee_usdt=fee_usdt,
            intent_type=intent_type,
            trace_id=trace_id,
            realized_pnl=realized_pnl,
            filled_at=filled_at,
            immutable=self.fill_immutable_v0,
            venue_trade_id=venue_trade_id,
            venue_filled_at=venue_filled_at,
            fee_source=fee_source,
            arrival_bbo_observation_id=arrival_bbo_observation_id,
            arrival_bbo_received_at=arrival_bbo_received_at,
            arrival_slippage_bps=arrival_slippage_bps,
        )
        if wrote and (self.oms_lifecycle_v0 or self.fill_immutable_v0):
            self.recompute_position(symbol)
        return wrote

    def recompute_position(self, symbol: str) -> Position | None:
        """Project Position from fills (source of truth when lifecycle flags ON)."""
        if self.repository is None:
            raise RuntimeError("OMS.recompute_position requires repository")
        return self.repository.recompute_position(symbol)

    def record_execution(
        self,
        *,
        symbol: str,
        side: str,
        amount: Decimal,
        price: Decimal,
        client_order_id: str,
        exchange_order_id: str,
        intent_type: str = "close",
        filled_at: datetime | None = None,
        trace_id: str | None = None,
        internal_order_id: str | None = None,
        fill_id: str | None = None,
        fee_usdt: Decimal | None = None,
        venue_trade_id: str | None = None,
        venue_filled_at: str | None = None,
        fee_source: str = "",
        arrival_bbo_observation_id: str = "",
        arrival_bbo_received_at: str = "",
        arrival_slippage_bps: Decimal | None = None,
    ) -> dict:
        """Record a venue execution that changed position outside the intent path.

        Execution ownership contract: any adapter-level execution that mutates a
        venue position MUST be recorded here (or via ``execute_reduce_only_close``)
        so "exchange succeeded" is never "ledger unaware". Uses the standard
        repository writers (order row + fill + position projection) and is
        idempotent: a duplicate ``exchange_order_id`` / ``fill_id`` is a no-op.
        """
        if self.repository is None:
            raise RuntimeError("OMS.record_execution requires repository")
        if amount is None or amount <= 0:
            raise ValueError("record_execution requires amount > 0")
        if price is None or price <= 0:
            raise ValueError("record_execution requires a known fill price")
        if not exchange_order_id:
            raise ValueError("record_execution requires exchange_order_id")
        internal = internal_order_id or f"oms-ext-{client_order_id or exchange_order_id}"
        self.repository.save_order_status(
            order_id=internal,
            symbol=symbol,
            status=OrderStatus.FILLED,
            client_order_id=client_order_id,
            internal_order_id=internal,
            exchange_order_id=exchange_order_id,
            updated_at=filled_at,
        )
        fid = fill_id or f"{exchange_order_id}:1"
        wrote = self.record_fill(
            fill_id=fid,
            symbol=symbol,
            side=side,
            amount=amount,
            price=price,
            fee_usdt=fee_usdt,
            intent_type=intent_type,
            trace_id=trace_id or internal,
            filled_at=filled_at,
            venue_trade_id=venue_trade_id,
            venue_filled_at=venue_filled_at,
            fee_source=fee_source,
            arrival_bbo_observation_id=arrival_bbo_observation_id,
            arrival_bbo_received_at=arrival_bbo_received_at,
            arrival_slippage_bps=arrival_slippage_bps,
        )
        self.recompute_position(symbol)
        return {
            "fill_id": fid,
            "fill_written": bool(wrote),
            "order_id": internal,
            "exchange_order_id": exchange_order_id,
        }

    def execute_reduce_only_close(
        self,
        *,
        symbol: str,
        amount: Decimal,
        client_order_id: str,
        intent_type: str = "close",
        reason: str = "operational_reduce_only_close",
    ) -> OrderResult:
        """Sanctioned operational reduce-only close with full ledger provenance.

        The only sanctioned way for non-intent operational paths (drill cleanup,
        emergency flatten, protector force-close) to reduce a venue position.
        G6 hardening: success requires the venue position to have DECREASED
        (``venue_after < venue_before``). A historical clientOrderId collision,
        a stale idempotency hit, or "order filled" without an actual position
        reduction returns failure, records NO fill, does not touch the OMS
        position and leaves the order row REJECTED (never recoverable).
        ``close_execution_verified`` reflects the verification result.
        """
        if self.repository is None:
            raise RuntimeError("OMS.execute_reduce_only_close requires repository")
        venue_before = Decimal(str(self.exchange.fetch_position_size(symbol)))
        if venue_before == 0:
            return OrderResult(
                success=True,
                order_id=None,
                amount=Decimal("0"),
                message="no_venue_position_to_close",
                close_execution_verified=True,
            )
        side = "sell" if venue_before > 0 else "buy"
        qty = min(abs(amount), abs(venue_before))
        qty = Decimal(str(self.exchange.amount_to_precision(symbol, qty)))
        if qty <= 0:
            return OrderResult(
                success=False,
                message="invalid_reduce_amount",
                close_execution_verified=False,
            )
        internal_order_id = f"oms-ext-{client_order_id}"
        # Order-row + status writes are unconditional: the operational close
        # contract requires ledger visibility regardless of lifecycle flags.
        self.create_order(
            order_id=internal_order_id,
            symbol=symbol,
            client_order_id=client_order_id,
            internal_order_id=internal_order_id,
        )
        self.transition_order(internal_order_id, OrderStatus.ACCEPTED)
        try:
            order = self.exchange.create_entry_order(
                symbol,
                side,
                "market",
                qty,
                None,
                client_order_id=client_order_id,
                reduce_only=True,
                position_side="LONG" if venue_before > 0 else "SHORT",
            )
        except IdempotencyCollisionError as exc:
            if self.oms_lifecycle_v0:
                try:
                    self.apply_exchange_failure(
                        internal_order_id, ExchangeFailureKind.HARD_REJECT, finalize=True
                    )
                except Exception:  # noqa: BLE001
                    pass
            return OrderResult(
                success=False,
                message=f"close_collision: {exc}",
                close_execution_verified=False,
            )
        except Exception as exc:  # noqa: BLE001
            if self.oms_lifecycle_v0:
                try:
                    self.apply_exchange_failure(
                        internal_order_id, ExchangeFailureKind.HARD_REJECT, finalize=True
                    )
                except Exception:  # noqa: BLE001
                    pass
            return OrderResult(
                success=False,
                message=f"reduce_only_close_failed: {exc}",
                close_execution_verified=False,
            )
        exchange_order_id = str(order.get("id") or "")
        if not exchange_order_id:
            return OrderResult(
                success=False,
                message="no_exchange_order_id",
                amount=qty,
                close_execution_verified=False,
            )
        self.bind_exchange_order_id(internal_order_id, exchange_order_id)
        self.transition_order(internal_order_id, OrderStatus.SUBMITTED)

        # G6 mandatory verification: the venue position must have decreased.
        venue_after = Decimal(str(self.exchange.fetch_position_size(symbol)))
        if venue_after >= venue_before:
            if self.oms_lifecycle_v0:
                try:
                    self.apply_exchange_failure(
                        internal_order_id, ExchangeFailureKind.HARD_REJECT, finalize=True
                    )
                except Exception:  # noqa: BLE001
                    pass
            return OrderResult(
                success=False,
                message=(
                    "close_unverified: venue position not reduced "
                    f"(before={venue_before} after={venue_after})"
                ),
                amount=qty,
                close_execution_verified=False,
            )
        reduced = venue_before - venue_after
        cleanup_ok = self._cancel_residual_conditional_orders(symbol)
        cleanup_note = (
            ""
            if cleanup_ok
            else " [ALGO_CLEANUP_FAILED residual conditional orders may remain]"
        )
        fill_price: Decimal | None = None
        close_fee: Decimal | None = None
        venue: dict | None = None
        try:
            venue = self.exchange.fetch_order(exchange_order_id, symbol)
            if venue:
                avg = venue.get("average") or venue.get("price")
                if avg is not None:
                    fill_price = Decimal(str(avg))
        except Exception:  # noqa: BLE001
            pass
        # Fee resolution is decoupled from fill-truth resolution: a fee parse
        # failure must never degrade fill recovery (UNKNOWN fee stays None).
        if venue:
            try:
                close_fee = self._resolve_fee_usdt(venue)
            except Exception:  # noqa: BLE001 - UNKNOWN fee stays None
                close_fee = None
        if fill_price is not None and fill_price > 0 and reduced > 0:
            self.record_execution(
                symbol=symbol,
                side=side,
                amount=reduced,
                price=fill_price,
                client_order_id=client_order_id,
                exchange_order_id=exchange_order_id,
                intent_type=intent_type,
                internal_order_id=internal_order_id,
                fee_usdt=close_fee,
            )
            return OrderResult(
                success=True,
                order_id=exchange_order_id,
                client_order_id=client_order_id,
                internal_order_id=internal_order_id,
                exchange_order_id=exchange_order_id,
                fill_price=fill_price,
                fee_usdt=close_fee,
                amount=reduced,
                message=f"{reason}{cleanup_note}",
                close_execution_verified=True,
            )
        # Verified reduction but no fill price in the response: the order row
        # stays SUBMITTED (a REAL execution) so startup FillRecovery records
        # the actual fill -- never a fabricated one.
        return OrderResult(
            success=True,
            order_id=exchange_order_id,
            client_order_id=client_order_id,
            internal_order_id=internal_order_id,
            exchange_order_id=exchange_order_id,
            message=f"{reason}:awaiting_fill_recovery{cleanup_note}",
            amount=reduced,
            close_execution_verified=True,
        )

    def _cancel_residual_conditional_orders(self, symbol: str) -> bool:
        """Cancel residual algo protections after a close.

        Returns False (and never fabricates flat) when any cancellation fails;
        the caller surfaces ``ALGO_CLEANUP_FAILED`` so the residual conditional
        orders remain visible to verification.
        """
        try:
            residual = self.exchange.fetch_open_conditional_orders(symbol)
        except Exception:  # noqa: BLE001
            return False
        ok = True
        for algo in residual or []:
            algo_id = algo.get("algoId")
            if algo_id is None:
                continue
            try:
                self.exchange.cancel_conditional_order(symbol, algo_id)
            except Exception:  # noqa: BLE001
                ok = False
        return ok

    def create_order(
        self,
        *,
        order_id: str,
        symbol: str,
        client_order_id: str | None = None,
        internal_order_id: str | None = None,
    ) -> OrderStatus:
        if self.repository is None:
            raise RuntimeError("OMS.create_order requires repository")
        iid = internal_order_id or order_id
        self.repository.save_order_status(
            order_id=order_id,
            symbol=symbol,
            status=OrderStatus.CREATED,
            client_order_id=client_order_id,
            internal_order_id=iid,
        )
        return OrderStatus.CREATED

    def transition_order(self, order_id: str, target: OrderStatus) -> OrderStatus:
        if self.repository is None:
            raise RuntimeError("OMS.transition_order requires repository")
        row = self.repository.get_order(order_id)
        if row is None:
            raise ValueError(f"unknown order_id={order_id!r}")
        current = OrderStatus(row["status"])
        if not can_transition(current, target):
            raise ValueError(
                f"illegal order transition: {current.value} -> {target.value}"
            )
        self.repository.save_order_status(
            order_id=order_id,
            symbol=row["symbol"],
            status=target,
            client_order_id=row.get("client_order_id"),
            internal_order_id=row.get("internal_order_id") or order_id,
            exchange_order_id=row.get("exchange_order_id"),
        )
        return target

    def bind_exchange_order_id(self, order_id: str, exchange_order_id: str) -> None:
        """Attach venue order id without changing OMS lifecycle PK (order_id)."""
        if self.repository is None:
            raise RuntimeError("OMS.bind_exchange_order_id requires repository")
        self.repository.bind_exchange_order_id(order_id, exchange_order_id)

    def apply_exchange_failure(
        self,
        order_id: str,
        kind: ExchangeFailureKind,
        *,
        finalize: bool = False,
    ) -> OrderStatus:
        """Map exchange failure to OMS terminal/exception states (WP-08).

        Retryable (timeout / rate-limit / disconnect): keep Submitted or
        PartialFilled until ``finalize=True`` then Failed. Hard reject →
        Rejected (or Failed from PartialFilled, which cannot transition to
        Rejected).
        """
        if not self.oms_lifecycle_v0:
            raise RuntimeError("apply_exchange_failure requires oms_lifecycle_v0")
        if self.repository is None:
            raise RuntimeError("OMS.apply_exchange_failure requires repository")
        row = self.repository.get_order(order_id)
        if row is None:
            raise ValueError(f"unknown order_id={order_id!r}")
        current = OrderStatus(row["status"])

        if kind in _RETRYABLE_FAILURES:
            if not finalize and current in {
                OrderStatus.SUBMITTED,
                OrderStatus.PARTIAL_FILLED,
            }:
                return current
            target = OrderStatus.FAILED
            if current == target:
                return current
            return self.transition_order(order_id, target)

        # Hard reject
        if current == OrderStatus.PARTIAL_FILLED:
            target = OrderStatus.FAILED
        elif current in {
            OrderStatus.CREATED,
            OrderStatus.PENDING_APPROVAL,
            OrderStatus.ACCEPTED,
            OrderStatus.SUBMITTED,
        }:
            target = OrderStatus.REJECTED
        else:
            target = OrderStatus.FAILED
        if current == target:
            return current
        return self.transition_order(order_id, target)

    def execute_intent(
        self,
        intent: TradeIntent,
        context: RiskContext,
        confirm_price: Decimal | None = None,
        *,
        open_position: Position | None = None,
        sizing: PortfolioSizingResult | None = None,
        trading_context: object | None = None,
    ) -> OrderResult:
        # Phase 2B-2: Safety Gate hard stop — cannot bypass via OMS-only path.
        if self.repository is not None:
            from sigforge.contracts.trading_context import TradingContext
            from sigforge.layer5_execution.safety.gate import TradingSafetyGate

            ctx = trading_context if isinstance(trading_context, TradingContext) else None
            decision = TradingSafetyGate(self.repository).evaluate(
                intent, trading_context=ctx
            )
            if decision.denied:
                return OrderResult(
                    success=False,
                    message="; ".join(decision.reasons) or "[SAFETY_GATE] DENY",
                )

        if requires_approval(intent.intent_type):
            check = self.risk_engine.post_check(
                intent, context, confirm_price, sizing=sizing
            )
        else:
            check = self.risk_engine.pre_check(intent, context)
        if not check.passed:
            return OrderResult(success=False, message="; ".join(check.reasons))

        if intent.intent_type == IntentType.CLOSE:
            return self._execute_close(intent, context, open_position)
        if intent.intent_type == IntentType.FORCE_REDUCE:
            return self._execute_reduce(intent, context, open_position)
        if intent.intent_type == IntentType.REVERSE:
            return self._execute_reverse(intent, context, open_position)

        if intent.entry is None:
            return OrderResult(success=False, message="缺少 entry 配置")

        side = entry_side_for_intent(intent.intent_type, open_position)
        if side is None:
            return OrderResult(success=False, message=f"暂不支持的意图: {intent.intent_type}")

        price = confirm_price or context.current_price
        if intent.entry.price is not None:
            price = intent.entry.price

        if (
            sizing is not None
            and sizing.authorized_quantity is not None
            and sizing.authorized_quantity > 0
            and intent.entry.risk_budget_pct is not None
        ):
            amount = sizing.authorized_quantity
        else:
            amount = compute_order_amount(
                context.equity_usdt,
                intent.entry.size_pct_equity,
                price,
                intent.leverage,
                notional_usdt=intent.entry.notional_usdt,
            )
        if intent.entry.notional_usdt is not None:
            # Fixed-notional pilot orders: round UP to the venue step so
            # precision truncation never drops the order below minNotional.
            amount = self.exchange.amount_to_precision_ceil(intent.symbol, amount)
        else:
            amount = self.exchange.amount_to_precision(intent.symbol, amount)
        price = self.exchange.price_to_precision(intent.symbol, price)

        if intent.leverage > 1 or is_dynamic_weekly_intent(intent):
            self.exchange.set_leverage(intent.symbol, intent.leverage)

        client_order_id = f"{intent.intent_id}_entry"
        internal_order_id = f"oms-{intent.intent_id}-entry"
        if self.oms_lifecycle_v0:
            self.create_order(
                order_id=internal_order_id,
                symbol=intent.symbol,
                client_order_id=client_order_id,
                internal_order_id=internal_order_id,
            )
            self.transition_order(internal_order_id, OrderStatus.ACCEPTED)
        try:
            order = self.exchange.create_entry_order(
                symbol=intent.symbol,
                side=side,
                order_type=intent.entry.type,
                amount=amount,
                price=price if intent.entry.type == "limit" else None,
                client_order_id=client_order_id,
                position_side="LONG" if side == "buy" else "SHORT",
            )
        except Exception as exc:  # noqa: BLE001
            if self.oms_lifecycle_v0:
                try:
                    self.apply_exchange_failure(
                        internal_order_id, ExchangeFailureKind.HARD_REJECT, finalize=True
                    )
                except Exception:  # noqa: BLE001
                    pass
            return OrderResult(success=False, message=f"下单失败: {exc}")

        exchange_order_id = str(order.get("id")) if order.get("id") is not None else None
        if self.oms_lifecycle_v0 and exchange_order_id:
            self.bind_exchange_order_id(internal_order_id, exchange_order_id)
            self.transition_order(internal_order_id, OrderStatus.SUBMITTED)

        fill_price: Decimal | None = None
        fee_usdt: Decimal | None = None
        raw_avg = order.get("average") or order.get("price")
        if raw_avg is not None:
            try:
                candidate = Decimal(str(raw_avg))
                if candidate > 0:
                    fill_price = candidate
            except Exception:  # noqa: BLE001
                pass
        if intent.entry.type == "market" or fill_price is None:
            try:
                resolved = self.exchange.resolve_fill(
                    intent.symbol, exchange_order_id
                )
                if resolved is not None:
                    resolved_price, resolved_fee = resolved
                    if resolved_price is not None and resolved_price > 0:
                        fill_price = resolved_price
                    fee_usdt = resolved_fee
            except Exception:  # noqa: BLE001 - treated as unresolved below
                pass

        if fill_price is None:
            # Fail closed: venue fill truth is unavailable. Never substitute
            # confirm_price/ticker as execution truth; leave the order pending
            # fill recovery instead.
            return OrderResult(
                success=True,
                order_id=exchange_order_id,
                client_order_id=client_order_id,
                internal_order_id=internal_order_id if self.oms_lifecycle_v0 else None,
                exchange_order_id=exchange_order_id if self.oms_lifecycle_v0 else None,
                message="订单已提交，成交价待确认",
                fill_price=None,
                amount=amount,
                fee_usdt=None,
                position_id=f"pos-{intent.intent_id[-10:]}",
                leverage=intent.leverage,
            )

        try:
            protection = self._place_protection(intent, side, amount, fill_price)
        except ProtectionPlacementError as exc:
            # Entry filled on the venue but protection failed: fail-closed.
            # The pipeline will not record a protected position; the venue
            # position mismatch forces reconciliation/recovery (NO_NEW_ORDER).
            return OrderResult(
                success=False,
                message=f"PROTECTION_FAILED after entry fill: {exc}",
                order_id=exchange_order_id,
                client_order_id=client_order_id,
                internal_order_id=internal_order_id if self.oms_lifecycle_v0 else None,
                exchange_order_id=exchange_order_id if self.oms_lifecycle_v0 else None,
                fill_price=fill_price,
                amount=amount,
                fee_usdt=fee_usdt,
                position_id=f"pos-{intent.intent_id[-10:]}",
                leverage=intent.leverage,
            )
        liquidation_price = self._liquidation_price(side, fill_price, intent.leverage, intent.symbol)

        return OrderResult(
            success=True,
            order_id=exchange_order_id,
            client_order_id=client_order_id,
            internal_order_id=internal_order_id if self.oms_lifecycle_v0 else None,
            exchange_order_id=exchange_order_id if self.oms_lifecycle_v0 else None,
            message="订单已提交",
            fill_price=fill_price,
            amount=amount,
            fee_usdt=fee_usdt,
            stop_loss_order_id=protection.get("stop_loss_order_id"),
            take_profit_order_id=protection.get("take_profit_order_id"),
            stop_loss_price=protection.get("stop_loss_price"),
            take_profit_price=protection.get("take_profit_price"),
            position_id=f"pos-{intent.intent_id[-10:]}",
            leverage=intent.leverage,
            liquidation_price=liquidation_price,
        )

    def execute_command(
        self,
        command: OrderCommand,
        context: RiskContext,
        *,
        confirm_price: Decimal | None = None,
        open_position: Position | None = None,
        intent: TradeIntent | None = None,
        trading_context: object | None = None,
    ) -> OrderResult:
        """Execute an authorized OrderCommand (M1: delegates to execute_intent).

        M1 keeps a single execution path (execute_intent) so risk checks are never
        bypassed. The command's authorized size overrides the intent's requested size,
        clamped to EntrySpec bounds, before reusing the existing exchange placement logic.
        Hard Risk post_check receives sizing built from the command's authorized fields.
        """
        if intent is None:
            return OrderResult(success=False, message="execute_command 缺少源 TradeIntent（M1 必需）")

        exec_intent = intent
        size_pct = command.authorized_size_pct
        if intent.entry is not None and size_pct is not None:
            clamped = max(_MIN_SIZE_PCT, min(_MAX_SIZE_PCT, size_pct))
            if clamped != intent.entry.size_pct_equity:
                new_entry = intent.entry.model_copy(update={"size_pct_equity": clamped})
                exec_intent = intent.model_copy(update={"entry": new_entry})

        sizing = PortfolioSizingResult(
            target_size_pct=command.authorized_size_pct,
            authorized_quantity=command.authorized_quantity,
            method="order_command",
        )
        return self.execute_intent(
            exec_intent,
            context,
            confirm_price,
            open_position=open_position,
            sizing=sizing,
            trading_context=trading_context,
        )

    def _execute_close(
        self,
        intent: TradeIntent,
        context: RiskContext,
        position: Position | None,
    ) -> OrderResult:
        if position is None:
            return OrderResult(success=False, message="无可平仓位")
        return self._submit_exit_order(
            intent,
            context,
            position,
            amount=position.size,
            client_suffix="close",
            message="平仓订单已提交",
        )

    def _execute_reduce(
        self,
        intent: TradeIntent,
        context: RiskContext,
        position: Position | None,
    ) -> OrderResult:
        if position is None:
            return OrderResult(success=False, message="无可减仓仓位")
        src = intent.strategy_source if isinstance(intent.strategy_source, dict) else {}
        explicit_qty = src.get("reduce_quantity")
        if explicit_qty is not None and Decimal(str(explicit_qty)) > 0:
            raw_amount = min(position.size, Decimal(str(explicit_qty)))
        else:
            raw_amount = reduce_amount(position)
        amount = self.exchange.amount_to_precision(intent.symbol, raw_amount)
        if amount <= 0:
            return OrderResult(success=False, message="减仓数量无效")
        return self._submit_exit_order(
            intent,
            context,
            position,
            amount=amount,
            client_suffix="reduce",
            message="减仓订单已提交",
        )

    def _execute_reverse(
        self,
        intent: TradeIntent,
        context: RiskContext,
        position: Position | None,
    ) -> OrderResult:
        if position is None:
            return OrderResult(success=False, message="无可反手仓位")
        close_result = self._submit_exit_order(
            intent,
            context,
            position,
            amount=position.size,
            client_suffix="reverse_close",
            message="反手平仓已提交",
        )
        if not close_result.success:
            return close_result

        entry_side = entry_side_for_intent(IntentType.REVERSE, position)
        if entry_side is None:
            return OrderResult(success=False, message="反手方向无效")
        amount = self.exchange.amount_to_precision(intent.symbol, position.size)
        client_order_id = f"{intent.intent_id}_reverse_open"
        internal_order_id = f"oms-{intent.intent_id}-reverse_open"
        if self.oms_lifecycle_v0:
            self.create_order(
                order_id=internal_order_id,
                symbol=intent.symbol,
                client_order_id=client_order_id,
                internal_order_id=internal_order_id,
            )
            self.transition_order(internal_order_id, OrderStatus.ACCEPTED)
        try:
            order = self.exchange.create_entry_order(
                symbol=intent.symbol,
                side=entry_side,
                order_type="market",
                amount=amount,
                price=None,
                client_order_id=client_order_id,
                position_side="LONG" if entry_side == "buy" else "SHORT",
            )
        except Exception as exc:  # noqa: BLE001
            if self.oms_lifecycle_v0:
                try:
                    self.apply_exchange_failure(
                        internal_order_id, ExchangeFailureKind.HARD_REJECT, finalize=True
                    )
                except Exception:  # noqa: BLE001
                    pass
            return OrderResult(success=False, message=f"反手开仓失败: {exc}")

        exchange_order_id = str(order.get("id")) if order.get("id") is not None else None
        if self.oms_lifecycle_v0 and exchange_order_id:
            self.bind_exchange_order_id(internal_order_id, exchange_order_id)
            self.transition_order(internal_order_id, OrderStatus.SUBMITTED)

        fill_price = Decimal(str(order.get("average") or order.get("price") or context.current_price))
        try:
            protection = self._place_protection(intent, entry_side, amount, fill_price)
        except ProtectionPlacementError as exc:
            # Reverse entry filled without protection: fail-closed (same
            # semantics as execute_intent protection failure).
            return OrderResult(
                success=False,
                message=f"PROTECTION_FAILED after reverse fill: {exc}",
                order_id=exchange_order_id,
                client_order_id=client_order_id,
                internal_order_id=internal_order_id if self.oms_lifecycle_v0 else None,
                exchange_order_id=exchange_order_id if self.oms_lifecycle_v0 else None,
                fill_price=fill_price,
                amount=amount,
                position_id=f"pos-{intent.intent_id[-10:]}",
                leverage=intent.leverage,
            )
        return OrderResult(
            success=True,
            order_id=exchange_order_id,
            client_order_id=client_order_id,
            internal_order_id=internal_order_id if self.oms_lifecycle_v0 else None,
            exchange_order_id=exchange_order_id if self.oms_lifecycle_v0 else None,
            message="反手订单已提交",
            fill_price=fill_price,
            amount=amount,
            stop_loss_order_id=protection.get("stop_loss_order_id"),
            take_profit_order_id=protection.get("take_profit_order_id"),
            stop_loss_price=protection.get("stop_loss_price"),
            take_profit_price=protection.get("take_profit_price"),
            position_id=f"pos-{intent.intent_id[-10:]}",
            leverage=intent.leverage,
            liquidation_price=self._liquidation_price(
                entry_side, fill_price, intent.leverage, intent.symbol
            ),
        )

    def _submit_exit_order(
        self,
        intent: TradeIntent,
        context: RiskContext,
        position: Position,
        *,
        amount: Decimal,
        client_suffix: str,
        message: str,
    ) -> OrderResult:
        if position.symbol != intent.symbol:
            return OrderResult(success=False, message="平仓品种与持仓不一致")

        exit_side = exit_side_for(position)
        amount = self.exchange.amount_to_precision(intent.symbol, amount)
        self._cancel_position_protection(position)

        client_order_id = f"{intent.intent_id}_{client_suffix}"
        internal_order_id = f"oms-{intent.intent_id}-{client_suffix}"
        if self.oms_lifecycle_v0:
            self.create_order(
                order_id=internal_order_id,
                symbol=intent.symbol,
                client_order_id=client_order_id,
                internal_order_id=internal_order_id,
            )
            self.transition_order(internal_order_id, OrderStatus.ACCEPTED)
        try:
            order = self.exchange.create_entry_order(
                symbol=intent.symbol,
                side=exit_side,
                order_type="market",
                amount=amount,
                price=None,
                client_order_id=client_order_id,
                position_side="LONG" if position.side == "long" else "SHORT",
            )
        except Exception as exc:  # noqa: BLE001
            if self.oms_lifecycle_v0:
                try:
                    self.apply_exchange_failure(
                        internal_order_id, ExchangeFailureKind.HARD_REJECT, finalize=True
                    )
                except Exception:  # noqa: BLE001
                    pass
            return OrderResult(success=False, message=f"平仓失败: {exc}")

        exchange_order_id = str(order.get("id")) if order.get("id") is not None else None
        if self.oms_lifecycle_v0 and exchange_order_id:
            self.bind_exchange_order_id(internal_order_id, exchange_order_id)
            self.transition_order(internal_order_id, OrderStatus.SUBMITTED)

        fill_price = Decimal(str(order.get("average") or order.get("price") or context.current_price))
        return OrderResult(
            success=True,
            order_id=exchange_order_id,
            client_order_id=client_order_id,
            internal_order_id=internal_order_id if self.oms_lifecycle_v0 else None,
            exchange_order_id=exchange_order_id if self.oms_lifecycle_v0 else None,
            message=message,
            fill_price=fill_price,
            amount=amount,
            position_id=position.position_id,
        )

    def _cancel_position_protection(self, position: Position) -> None:
        for order_id in [position.stop_loss_order_id, *position.take_profit_order_ids]:
            if not order_id:
                continue
            try:
                # STOP_MARKET / TAKE_PROFIT_MARKET protections are conditional
                # (algo) orders; cancel in the algo namespace first.
                self.exchange.cancel_conditional_order(position.symbol, order_id)
            except Exception:  # noqa: BLE001
                try:
                    if self.exchange.order_is_open(order_id, position.symbol):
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
            sl_id = str(sl.get("id")) if sl is not None else None
            if not sl_id:
                raise ProtectionPlacementError("stop-loss order id missing")
            if not self._verify_conditional_order(
                intent.symbol,
                sl_id,
                expected_type="STOP_MARKET",
                expected_trigger=stop_price,
                expected_side=exit_side,
            ):
                raise ProtectionPlacementError(
                    "stop-loss algo verification failed "
                    "(not present or fields mismatch in conditional namespace)"
                )
            result["stop_loss_order_id"] = sl_id
        except ProtectionPlacementError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProtectionPlacementError(
                f"stop-loss placement failed: {exc}"
            ) from exc
        try:
            tp = self.exchange.create_take_profit(intent.symbol, exit_side, amount, tp_price)
            tp_id = str(tp.get("id")) if tp is not None else None
            if not tp_id:
                raise ProtectionPlacementError("take-profit order id missing")
            if not self._verify_conditional_order(
                intent.symbol,
                tp_id,
                expected_type="TAKE_PROFIT_MARKET",
                expected_trigger=tp_price,
                expected_side=exit_side,
            ):
                raise ProtectionPlacementError(
                    "take-profit algo verification failed "
                    "(not present or fields mismatch in conditional namespace)"
                )
            result["take_profit_order_id"] = tp_id
        except ProtectionPlacementError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProtectionPlacementError(
                f"take-profit placement failed: {exc}"
            ) from exc
        return result

    def _verify_conditional_order(
        self,
        symbol: str,
        algo_id: str,
        *,
        expected_type: str,
        expected_trigger: Decimal,
        expected_side: str,
    ) -> bool:
        """Verify a protection algo order exists in the conditional namespace."""
        try:
            open_algos = self.exchange.fetch_open_conditional_orders(symbol)
        except Exception as exc:  # noqa: BLE001
            raise ProtectionPlacementError(
                f"conditional order query failed: {exc}"
            ) from exc
        for order in open_algos or []:
            if str(order.get("algoId")) != str(algo_id):
                continue
            type_ok = str(order.get("orderType") or "").upper() == expected_type.upper()
            side_ok = str(order.get("side") or "").upper() == expected_side.upper()
            try:
                trigger_ok = (
                    abs(
                        float(order.get("triggerPrice") or 0)
                        - float(expected_trigger)
                    )
                    < 1e-6
                )
            except (TypeError, ValueError):
                trigger_ok = False
            if getattr(self.exchange, "hedge_mode", False):
                fields_ok = bool(order.get("positionSide"))
            else:
                fields_ok = bool(order.get("reduceOnly"))
            return bool(type_ok and side_ok and trigger_ok and fields_ok)
        return False

    def _liquidation_price(
        self, entry_side: str, fill_price: Decimal, leverage: int, symbol: str
    ) -> Decimal | None:
        if leverage <= 1:
            return None
        move = fill_price / Decimal(leverage)
        liq = fill_price - move if entry_side == "buy" else fill_price + move
        return self.exchange.price_to_precision(symbol, liq)
