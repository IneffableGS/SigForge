"""P1-P4: PilotHarness - manual execution-test orchestration.

The only path used is:

    Human CLI -> PilotHarness -> TradeIntent(IntentSource.HUMAN)
      -> ExecutionPipeline.propose -> PendingApproval (HITL)
      -> ExecutionPipeline.confirm_and_execute -> OMS -> Binance

This harness NEVER imports or calls TradeService / StrategyEngine /
candidate selection / first_order_authorization / small_live_readiness /
the certification pipeline or the registry domain.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.position_lifecycle import ExitReason
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.evidence import PilotEvidenceStore
from sigforge.pilot.intent import (
    PilotIntentError,
    build_pilot_intent,
    validate_pilot_intent,
)
from sigforge.pilot.readiness import PilotReadinessGate, PilotReadinessReport
from sigforge.pilot.state import PilotStateMachine


class PilotExecutionGuard(RuntimeError):
    """Pilot execution blocked (fail-closed)."""


@dataclass(frozen=True)
class PilotRuntime:
    """Thin adapter over the app/pipeline objects used by the pilot."""

    pipeline: Any
    repository: Any = None
    settings: Any = None
    data_dir: Path | None = None
    mode: str = "paper"
    config_dir: Path | None = None
    exchange: Any = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.exchange is None and self.pipeline is not None:
            object.__setattr__(
                self, "exchange", getattr(self.pipeline, "exchange", None)
            )

    @classmethod
    def from_app(cls, app: Any) -> "PilotRuntime":
        return cls(
            pipeline=getattr(app, "pipeline", None),
            repository=getattr(app, "repository", None),
            settings=getattr(app, "settings", None),
            data_dir=Path(getattr(app, "data_dir", "data")),
            mode=str(getattr(app, "mode", "paper")),
            config_dir=Path(getattr(app, "config_dir", "config")),
        )


def _cert_none_fields() -> dict[str, None]:
    return {
        "candidate_id": None,
        "evidence_id": None,
        "dataset_fingerprint": None,
        "snapshot_manifest_id": None,
        "certification_status": None,
    }


class PilotHarness:
    """Manual, HITL-gated execution-test harness (never auto-orders)."""

    def __init__(
        self,
        config: PilotConfig,
        runtime: PilotRuntime,
        *,
        consent: bool = False,
        state: PilotStateMachine | None = None,
        evidence: PilotEvidenceStore | None = None,
    ) -> None:
        self._config = config
        self._runtime = runtime
        self._consent = bool(consent)
        self._state = state or PilotStateMachine(initial=config.phase)
        evidence_root = (
            evidence.root
            if evidence is not None
            else Path(getattr(runtime, "data_dir", "data"))
        )
        self._evidence = evidence or PilotEvidenceStore(evidence_root)
        self._lifecycle = ExitController(oms=runtime.pipeline.oms)
        self._gate = PilotReadinessGate(
            config_dir=(
                runtime.config_dir
                if runtime.config_dir is not None
                else Path("config/pilot")
            ),
            data_dir=(
                runtime.data_dir
                if runtime.data_dir is not None
                else Path("data/pilot")
            ),
        )

    @property
    def config(self) -> PilotConfig:
        return self._config

    @property
    def runtime(self) -> PilotRuntime:
        return self._runtime

    @property
    def state(self) -> PilotStateMachine:
        return self._state

    def readiness(
        self, *, runtime_truth: dict[str, Any] | None = None
    ) -> PilotReadinessReport:
        return self._gate.evaluate(
            self._config,
            settings=self._runtime.settings,
            runtime=self._runtime,
            runtime_truth=runtime_truth,
        )

    def build_intent(
        self,
        *,
        symbol: str,
        side: Literal["long", "short"],
        equity_usdt: Decimal,
        notional_target_usdt: Decimal | None = None,
        leverage: int = 1,
    ) -> TradeIntent:
        self._assert_active()
        return build_pilot_intent(
            self._config,
            symbol=symbol,
            side=side,
            equity_usdt=equity_usdt,
            notional_target_usdt=notional_target_usdt,
            leverage=leverage,
        )

    def propose(self, intent: TradeIntent) -> Any:
        self._assert_active()
        self._guard_real_execution()
        reasons = validate_pilot_intent(intent, self._config)
        if reasons:
            raise PilotIntentError("pilot intent invalid: " + "; ".join(reasons))
        equity, notional_usdt = self._assert_notional_cap(intent)
        proposal = self._runtime.pipeline.propose(intent)
        if (
            intent.intent_type in {IntentType.OPEN_LONG, IntentType.OPEN_SHORT}
            and proposal.risk_passed
            and proposal.approval is None
        ):
            raise PilotExecutionGuard(
                "OPEN intent requires a PendingApproval (HITL) before execution"
            )
        self._append_evidence(
            "proposal",
            {
                "symbol": intent.symbol,
                "side": "long" if intent.intent_type == IntentType.OPEN_LONG else "short",
                "requested_notional": str(notional_usdt),
                "actual_notional": str(notional_usdt),
                "equity_usdt": str(equity),
                "intent_source": (
                    intent.intent_source.value
                    if intent.intent_source is not None
                    else "UNKNOWN"
                ),
                "execution_truth": {},
                "fill_truth": {},
                "reconciliation_result": {"results": []},
                "tca": {"cost_complete": False},
                "approval_state": (
                    "pending"
                    if proposal.approval is not None
                    else "not_required"
                ),
                "stop_reason": None,
            },
        )
        return proposal

    def confirm(self, approval_id: str) -> OrderResult:
        self._assert_active()
        self._guard_real_execution()
        order = self._runtime.pipeline.confirm_and_execute(approval_id)
        if order.success and order.fill_price is not None and order.amount is not None:
            intent = self._intent_for_approval(approval_id)
            if intent is not None and intent.intent_type in {
                IntentType.OPEN_LONG,
                IntentType.OPEN_SHORT,
            }:
                side = "long" if intent.intent_type == IntentType.OPEN_LONG else "short"
                self._lifecycle.register_open_from_fill(
                    position_id=order.position_id,
                    symbol=intent.symbol,
                    side=side,
                    intent=intent,
                    order_result=order,
                )
                self._mirror_paper_venue_position(intent, order)
        self._append_confirm_evidence(approval_id, order)
        return order

    def reject(self, approval_id: str, reason: str = "operator rejected") -> None:
        self._assert_active()
        self._runtime.pipeline.reject(approval_id, reason=reason)

    def exit(
        self,
        *,
        position_id: str,
        symbol: str,
        reason: ExitReason = ExitReason.RISK_EXIT,
    ) -> Any:
        self._assert_active()
        outcome = self._lifecycle.handle_exit_trigger(
            position_id=position_id,
            trigger=reason,
        )
        self._append_exit_evidence(outcome, symbol, reason, kind="exit")
        return outcome

    def exit_replay(
        self,
        *,
        symbol: str,
        reason: ExitReason = ExitReason.RISK_EXIT,
    ) -> Any:
        """Reconstruct lifecycle from persisted artifacts, then request exit.

        Enables stateless CLI flows: a fresh harness can replay the entry from
        the repository open position + fill truth and still exit through the
        existing ExitController/PositionManager authority.

        Venue-only recovery: when the OMS has no open position but the venue
        truth shows one (e.g. a fail-closed entry that filled without
        protection), the missing entry fill is recovered through the existing
        FillRecovery (OMS.record_fill only) and the position is then closed
        through the same sanctioned reduce-only exit path. Fail-closed on any
        venue/OMS mismatch, reconciliation failure or unverified close.
        """
        self._assert_active()
        repo = self._runtime.repository
        if repo is None:
            raise PilotExecutionGuard("exit_replay requires repository")
        pipeline = self._runtime.pipeline
        exchange = getattr(pipeline, "exchange", None)
        if exchange is None or not hasattr(exchange, "fetch_position_size"):
            raise PilotExecutionGuard("exchange position truth unavailable")
        try:
            venue_qty = Decimal(str(exchange.fetch_position_size(symbol)))
        except Exception as exc:  # noqa: BLE001 - fail-closed
            raise PilotExecutionGuard(f"venue position fetch failed: {exc}") from exc
        position = repo.get_open_position_for_symbol(symbol)
        if position is None and venue_qty == 0:
            raise PilotExecutionGuard(
                f"no open position for {symbol} on venue or OMS"
            )
        if position is None and venue_qty != 0:
            position = self._recover_venue_only_position(symbol)
        mode = str(self._runtime.mode or "paper").lower()
        if (
            mode != "paper"
            and position is not None
            and abs(Decimal(position.size)) != abs(venue_qty)
        ):
            raise PilotExecutionGuard(
                f"position sync mismatch: venue={venue_qty} OMS={position.size}"
            )
        self._assert_reconciliation_ok()
        fills = repo.list_fills_for_symbol(symbol)
        if not fills:
            raise PilotExecutionGuard(
                f"no fills for {symbol}; cannot reconstruct entry truth"
            )
        fill = fills[-1]
        quantity = Decimal(str(fill["amount"]))
        entry_price = Decimal(str(fill["price"]))
        if quantity <= 0 or entry_price <= 0:
            raise PilotExecutionGuard("cannot reconstruct fill truth")
        manager = self._lifecycle.manager
        ok, msg = manager.begin_entry(
            position.position_id,
            position.symbol,
            position.side,
            entry_reason="exit_replay",
            leverage=int(position.leverage or 1),
        )
        if not ok:
            raise PilotExecutionGuard(f"exit replay begin_entry failed: {msg}")
        ok2, msg2 = manager.register_open(
            position.position_id,
            protection_registered=True,
            fill_ref=str(fill["fill_id"]),
            quantity=quantity,
            entry_price=entry_price,
        )
        if not ok2:
            raise PilotExecutionGuard(f"exit replay register_open failed: {msg2}")
        outcome = self._lifecycle.handle_exit_trigger(
            position_id=position.position_id,
            trigger=reason,
        )
        self._append_exit_evidence(outcome, symbol, reason, kind="exit_replay")
        if not outcome.accepted or outcome.action != "closed":
            raise PilotExecutionGuard(
                "exit failed: "
                f"accepted={outcome.accepted} action={outcome.action} "
                f"reason={outcome.reason}"
            )
        try:
            venue_after = Decimal(str(exchange.fetch_position_size(symbol)))
        except Exception as exc:  # noqa: BLE001 - fail-closed
            raise PilotExecutionGuard(
                f"close verification failed (venue read error): {exc}"
            ) from exc
        if venue_after != 0:
            raise PilotExecutionGuard(
                f"close verification failed: venue position={venue_after} after exit"
            )
        return outcome

    def _recover_venue_only_position(self, symbol: str) -> Any:
        """Recover a venue-only entry fill via the existing FillRecovery."""
        pipeline = self._runtime.pipeline
        fill_recovery = getattr(pipeline, "fill_recovery", None)
        if fill_recovery is None:
            raise PilotExecutionGuard(
                "fill recovery not wired; cannot recover venue-only position"
            )
        try:
            fill_recovery.recover_open_orders()
        except Exception as exc:  # noqa: BLE001 - fail-closed
            raise PilotExecutionGuard(f"fill recovery failed: {exc}") from exc
        position = self._runtime.repository.get_open_position_for_symbol(symbol)
        if position is None:
            raise PilotExecutionGuard(
                "venue position could not be reconciled into OMS (fail-closed)"
            )
        return position

    def _assert_reconciliation_ok(self) -> None:
        """Require reconciliation PASS before exit (paper soft, real strict)."""
        mode = str(self._runtime.mode or "paper").lower()
        if mode == "paper":
            return
        repo = self._runtime.repository
        if repo is None:
            raise PilotExecutionGuard("repository unavailable for reconciliation")
        truth = repo.load_execution_truth_state() or {}
        if truth.get("reconciliation_pass") is not True:
            raise PilotExecutionGuard(
                "reconciliation not verified (fail-closed)"
            )

    def halt(self, reason: str) -> None:
        self._state.halt(reason)

    def stop(self, reason: str) -> None:
        self._state.stop(reason)

    def evidence_records(self) -> list[dict[str, Any]]:
        return self._evidence.records(self._config.run_id)

    def _mirror_paper_venue_position(self, intent: TradeIntent, order: OrderResult) -> None:
        """Paper FakeExchange reflects the fill in venue position."""
        if self._runtime.mode != "paper":
            return
        exchange = getattr(self._runtime.pipeline, "exchange", None)
        if exchange is None or not hasattr(exchange, "set_position_size"):
            return
        if order.fill_price is None or order.amount is None:
            return
        exchange.set_position_size(intent.symbol, order.amount)

    def _append_exit_evidence(
        self,
        outcome: Any,
        symbol: str,
        reason: ExitReason,
        *,
        kind: str,
    ) -> None:
        self._append_evidence(
            kind,
            {
                "symbol": symbol,
                "side": "close",
                "requested_notional": None,
                "actual_notional": None,
                "intent_source": "HUMAN",
                "execution_truth": {
                    "accepted": outcome.accepted,
                    "action": outcome.action,
                    "reason": outcome.reason,
                },
                "fill_truth": (
                    {
                        "fill_price": str(outcome.order.fill_price),
                        "amount": str(outcome.order.amount),
                        "close_execution_verified": bool(
                            getattr(outcome.order, "close_execution_verified", False)
                        ),
                    }
                    if outcome.order is not None
                    else {}
                ),
                "reconciliation_result": {"results": []},
                "tca": {"cost_complete": False},
                "approval_state": "confirmed",
                "stop_reason": reason.value,
            },
        )
        return outcome

    def _assert_active(self) -> None:
        if self._state.current in {PilotPhase.HALTED, PilotPhase.STOPPED}:
            raise PilotExecutionGuard(
                f"pilot is terminal ({self._state.current.value})"
            )

    def _guard_real_execution(self) -> None:
        if not self._config.requires_consent():
            return
        if not self._consent:
            raise PilotExecutionGuard(
                "real-order-capable phase requires explicit human consent"
            )
        if not self._state.can_enter_real_orders():
            raise PilotExecutionGuard(
                f"state {self._state.current.value} cannot enter real orders"
            )
        if self._state.current != self._config.phase:
            raise PilotExecutionGuard(
                f"state {self._state.current.value} != config phase "
                f"{self._config.phase.value}"
            )

    def _assert_notional_cap(self, intent: TradeIntent) -> tuple[Decimal, Decimal]:
        context = self._runtime.pipeline._context(intent)
        if intent.entry is None:
            raise PilotIntentError("pilot intent requires entry")
        notional_pct = (
            Decimal(context.equity_usdt)
            * Decimal(intent.entry.size_pct_equity)
            * Decimal(intent.leverage)
        )
        if intent.entry.notional_usdt is not None:
            # Cap check must consider BOTH the fixed notional and the
            # equity-percentage expression: if either exceeds the cap, reject
            # (adversarial size_pct inflation stays caught; fixed-notional
            # pilot orders stay valid regardless of live-equity drift).
            notional = max(
                Decimal(intent.entry.notional_usdt) * Decimal(intent.leverage),
                notional_pct,
            )
        else:
            notional = notional_pct
        if notional > Decimal(self._config.notional_cap_usdt):
            raise PilotIntentError(
                f"notional {notional} exceeds pilot cap "
                f"{self._config.notional_cap_usdt} at execution time "
                f"(equity={context.equity_usdt})"
            )
        return Decimal(context.equity_usdt), notional

    def _intent_for_approval(self, approval_id: str) -> TradeIntent | None:
        store = getattr(
            getattr(self._runtime.pipeline, "approval_manager", None), "store", None
        )
        if store is None:
            return None
        approval = store.get_pending(approval_id)
        return approval.intent if approval is not None else None

    def _append_confirm_evidence(self, approval_id: str, order: OrderResult) -> None:
        intent = self._intent_for_approval(approval_id)
        symbol = intent.symbol if intent is not None else "unknown"
        notional = Decimal("0")
        if intent is not None and order.fill_price is not None and order.amount is not None:
            notional = order.fill_price * order.amount
        fee_bps = None
        if order.fee_usdt is not None and notional > 0:
            fee_bps = (order.fee_usdt / notional * Decimal("10000")).quantize(
                Decimal("0.01")
            )
        tca = self._tca_record(order, fee_bps)
        self._append_evidence(
            "confirm",
            {
                "symbol": symbol,
                "side": "long" if intent and intent.intent_type == IntentType.OPEN_LONG else "short",
                "requested_notional": str(notional),
                "actual_notional": str(notional),
                "intent_source": "HUMAN",
                "execution_truth": {
                    "order_id": order.order_id,
                    "client_order_id": order.client_order_id,
                    "exchange_order_id": order.exchange_order_id,
                    "success": bool(order.success),
                    "message": order.message,
                    "position_id": order.position_id,
                    "stop_loss_order_id": order.stop_loss_order_id,
                    "take_profit_order_id": order.take_profit_order_id,
                    "stop_loss_price": (
                        str(order.stop_loss_price)
                        if order.stop_loss_price is not None
                        else None
                    ),
                    "take_profit_price": (
                        str(order.take_profit_price)
                        if order.take_profit_price is not None
                        else None
                    ),
                },
                "fill_truth": {
                    "fill_price": str(order.fill_price) if order.fill_price is not None else None,
                    "amount": str(order.amount) if order.amount is not None else None,
                    "fee_usdt": str(order.fee_usdt) if order.fee_usdt is not None else None,
                },
                "reconciliation_result": self._reconciliation_result(intent),
                "tca": tca,
                "watchdog_state": self._watchdog_state(),
                "safety_state": self._safety_state(),
                "approval_state": (
                    "confirmed" if order.success else "rejected_or_failed"
                ),
                "stop_reason": None,
            },
        )

    def _tca_record(self, order: OrderResult, fee_bps: Decimal | None) -> dict[str, Any]:
        from sigforge.layer7_evolution.alpha.tca_record import build_tca_record

        try:
            rec = build_tca_record(
                trade_id=order.order_id or order.client_order_id or "pilot",
                gross_alpha_bps=Decimal("0"),
                expected_fee_bps=Decimal("5"),
                expected_spread_bps=None,
                expected_slippage_bps=Decimal("0"),
                expected_impact_bps=None,
                expected_funding_bps=Decimal("0"),
                expected_precision_bps=None,
                realized_fee_bps=fee_bps,
                realized_slippage_bps=None,
                realized_funding_bps=None,
            )
            return {
                "cost_complete": bool(rec.cost_complete),
                "net_alpha_bps": (
                    str(rec.net_alpha_bps) if rec.net_alpha_bps is not None else None
                ),
                "realized_fee_bps": (
                    str(fee_bps) if fee_bps is not None else None
                ),
                "spread_bps": None,
                "note": "pilot TCA reuses canonical record; spread UNKNOWN (no L1)",
            }
        except Exception:  # noqa: BLE001 - evidence never blocks execution
            return {"cost_complete": False, "net_alpha_bps": None, "error": "tca_build_failed"}

    def _reconciliation_result(self, intent: TradeIntent | None) -> dict[str, Any]:
        try:
            from sigforge.application.trading_runtime import run_ledger_recovery

            if intent is None:
                return {"results": [], "note": "intent unavailable"}
            results = run_ledger_recovery(
                self._runtime,
                intent_id=intent.intent_id,
                symbol=intent.symbol,
            )
            return {"results": results, "count": len(results)}
        except Exception as exc:  # noqa: BLE001 - evidence never blocks execution
            return {"error": str(exc), "results": []}

    def _watchdog_state(self) -> str:
        try:
            if self._runtime.data_dir is None:
                return "not_running"
            heartbeat = (
                Path(self._runtime.data_dir) / "health" / "sigforge_heartbeat.json"
            )
            if heartbeat.exists():
                return "heartbeat_present"
            return "not_running"
        except Exception:  # noqa: BLE001
            return "unknown"

    def _safety_state(self) -> str | None:
        try:
            if self._runtime.repository is None:
                return None
            raw = self._runtime.repository.load_safety_state()
            if isinstance(raw, dict):
                return str(raw.get("state"))
            return None
        except Exception:  # noqa: BLE001
            return "read_error"

    def _append_evidence(self, kind: str, payload: dict[str, Any]) -> None:
        record = {
            "pilot_run_id": self._config.run_id,
            "phase": self._config.phase.value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "kind": kind,
            **payload,
            **_cert_none_fields(),
        }
        self._evidence.append(self._config.run_id, record)
