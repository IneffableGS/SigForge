from __future__ import annotations

import logging
from types import SimpleNamespace

from sigforge.contracts.intent import TradeIntent
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer5_execution.pipeline import ExecutionPipeline, ProposalResult
from sigforge.application.outcome import ensure_outcome_published
from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.application.production_execution_authority import (
    ProductionExecutionAuthority,
    build_production_execution_authority,
)

logger = logging.getLogger(__name__)


class ExecutionIntentHandler:
    """Execution layer subscriber — executes TradeIntentEvent via hard-coded risk + approval routing."""

    def __init__(
        self,
        pipeline: ExecutionPipeline,
        bus=None,
        *,
        event_envelope_v2: bool = False,
        production_event_wiring_v1: bool = False,
        decision_ledger=None,
        event_store=None,
        production_canonical_gate=None,
        execution_authority: ProductionExecutionAuthority | None = None,
        evaluation_ledger=None,
        data_dir=None,
        authorization_store=None,
        attempt_ledger=None,
    ) -> None:
        self._pipeline = pipeline
        self._execution_authority = execution_authority or build_production_execution_authority(
            pipeline,
            mode=getattr(pipeline, "mode", None),
            canonical_gate=production_canonical_gate,
        )
        self._bus = bus
        self._event_envelope_v2 = event_envelope_v2
        self._production_event_wiring_v1 = production_event_wiring_v1
        self._decision_ledger = decision_ledger
        self._event_store = event_store
        self._evaluation_ledger = evaluation_ledger
        self._data_dir = data_dir
        self._authorization_store = authorization_store
        self._attempt_ledger = attempt_ledger
        self.last_proposal: ProposalResult | None = None
        self.last_trace_id: str | None = None
        self.last_intent: TradeIntent | None = None
        self.last_authorization_verdict: object | None = None
        self.last_attempt_id: str | None = None

    async def handle(self, event: Event) -> None:
        if event.event_type != EventType.TRADE_INTENT:
            return
        intent = TradeIntent.model_validate(event.payload)
        self.last_trace_id = event.trace_id
        self.last_intent = intent
        authorization_verdict = self._reserve_and_verify_authorization(intent)
        self.last_authorization_verdict = authorization_verdict
        if authorization_verdict is not None and not authorization_verdict.ok:
            # Production authorization T2: execution-time authorization failure = FAIL CLOSED / NO ORDER.
            logger.warning(
                "production execution authorization blocked trace=%s reasons=%s",
                event.trace_id,
                list(authorization_verdict.reasons),
            )
            return
        self.last_proposal = self._execution_authority.propose(
            intent, trace_id=event.trace_id
        )
        auto_result = getattr(self.last_proposal, "auto_result", None)
        if auto_result is not None:
            self._record_attempt_outcome(auto_result)
        if self._bus and auto_result and auto_result.success:
            pew = self._production_event_wiring_v1
            await ensure_outcome_published(
                self._bus,
                event.trace_id,
                intent,
                auto_result,
                event_envelope_v2=self._event_envelope_v2,
                decision_ledger=self._decision_ledger if pew else None,
                event_store=self._event_store if pew else None,
            )
        if auto_result and auto_result.success:
            self._record_post_trade_closure(event.trace_id, intent, auto_result)

    def _reserve_and_verify_authorization(self, intent: TradeIntent):
        """T2: reserve the attempt and re-verify the authorization fresh.

        Returns ``None`` when the authorization plane is not wired (paper /
        legacy compositions — the canonical production gate still enforces the
        binding in live/testnet). Any verification failure returns a failing
        verdict and the caller must not submit an order.
        """

        if self._authorization_store is None:
            return None
        from sigforge.application.production_execution_authorization_verifier import (
            verify_authorization_for_intent,
        )

        authorization_id = str(getattr(intent, "authorization_id", "") or "")
        if authorization_id and self._attempt_ledger is not None:
            try:
                record = self._authorization_store.latest(authorization_id)
                attempt = self._attempt_ledger.reserve(
                    authorization_id=authorization_id,
                    strategy_decision_id=str(
                        getattr(getattr(intent, "decision_provenance", None), "strategy_decision_id", "")
                        or ""
                    ),
                    attempt_cap=int(record.attempt_cap),
                    trade_intent_id=intent.intent_id,
                )
                self.last_attempt_id = attempt.attempt_id
            except Exception as exc:  # noqa: BLE001 - reservation failure fails closed
                from sigforge.application.production_execution_authorization_verifier import (
                    AuthorizationVerdict,
                )

                return AuthorizationVerdict(
                    ok=False, reasons=("AUTHORIZATION_ATTEMPT_NOT_AVAILABLE", str(exc))
                )
        return verify_authorization_for_intent(
            intent,
            authorization_store=self._authorization_store,
            attempt_ledger=self._attempt_ledger,
        )

    def _record_attempt_outcome(self, order) -> None:
        if self._attempt_ledger is None or not self.last_attempt_id:
            return
        try:
            if getattr(order, "success", False):
                self._attempt_ledger.mark(
                    self.last_attempt_id,
                    "SUBMITTED",
                    exchange_order_id=str(getattr(order, "exchange_order_id", "") or ""),
                )
            else:
                self._attempt_ledger.mark(
                    self.last_attempt_id,
                    "ABORTED",
                    reason=str(getattr(order, "message", "") or "")[:200],
                )
        except Exception:  # noqa: BLE001 - ledger bookkeeping never blocks trading here
            logger.exception("attempt ledger update failed trace=%s", self.last_trace_id)

    def _record_post_trade_closure(self, trace_id: str, intent: TradeIntent, order) -> None:
        """Close the executed round trip on the canonical execution authority ingress.

        The legacy seam (``trade_service``) always wrote the RECONCILIATION
        stage plus the ``strategy_outcome`` ledger row after a successful fill;
        the canonical ingress must produce the same artifacts, otherwise no
        canonical round trip can satisfy ``validate_first_strategy_round_trip``.
        Best-effort only: the writer never blocks trading on a ledger failure.
        """
        if self._decision_ledger is None and self._evaluation_ledger is None:
            return
        try:
            record_post_trade_closure(
                SimpleNamespace(
                    decision_ledger=self._decision_ledger,
                    data_dir=self._data_dir,
                ),
                correlation_id=trace_id,
                intent=intent,
                order=order,
                evaluation_ledger=self._evaluation_ledger,
            )
        except Exception:  # noqa: BLE001 - closure must never break execution
            logger.exception("post trade closure failed trace=%s", trace_id)

    def register(self, bus) -> None:
        self._bus = bus
        bus.subscribe(EventType.TRADE_INTENT, self.handle)
