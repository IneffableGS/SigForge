from __future__ import annotations

import logging
from collections.abc import Callable

from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.application.candidate_authorization_adapter import (
    evaluate_authorization_with_candidate,
)
from sigforge.application.candidate_first_order_preflight import (
    first_order_preflight_from_candidate,
)
from sigforge.application.candidate_lifecycle import (
    bind_trade_candidate_for_symbol,
    bind_trade_candidates,
    candidate_mainline_blocks_execution,
    normal_live_requires_candidate_selection,
    recommend_first_order_candidate,
)
from sigforge.application.opportunity_service import (
    candidate_selection_enabled,
    run_candidate_selection,
)
from sigforge.application.outcome import build_outcome, ensure_outcome_published
from sigforge.application.schema import AnalyzeResult, TradeResult
from sigforge.contracts.adapters.forecast_to_prediction import to_prediction
from sigforge.contracts.adapters.trade_outcome_to_outcome import to_outcome
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
from sigforge.layer5_execution.approval_policy import should_auto_confirm
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.persistence.decision_ledger import DecisionLedger


logger = logging.getLogger(__name__)


def _force_open_intent(symbol: str) -> TradeIntent:
    """Minimal LONG market intent for the explicit Demo soak driver (S1).

    Direction is fixed LONG and size is a fixed 2% of equity (1% can fall below
    the venue min notional after precision floor at realistic BTC prices);
    both go through the existing risk/precision checks unchanged. This intent still
    requires HITL approval (testnet OPEN_LONG is in the must-HITL matrix) and
    flows through SafetyGate / Risk / Ledger / OMS exactly like any other open.
    """

    from datetime import datetime, timedelta, timezone
    from decimal import Decimal
    from uuid import uuid4

    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType

    return TradeIntent(
        intent_id=f"soak-force-{uuid4().hex[:12]}",
        symbol=symbol,
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="wp08f-f5-force-open",
    )


def _ledger_append(
    ledger: DecisionLedger,
    *,
    correlation_id: str,
    stage: str,
    payload: dict,
    ref_id: str | None,
) -> None:
    try:
        ledger.append(
            correlation_id=correlation_id,
            stage=stage,
            payload=payload,
            ref_id=ref_id,
        )
    except Exception:
        # The ledger is an observational projection and must never block trading.
        logger.exception("decision ledger append failed trace=%s stage=%s", correlation_id, stage)


def _record_analysis_decisions(
    ledger: DecisionLedger | None,
    *,
    correlation_id: str,
    forecast: Forecast | None,
    intent: TradeIntent | None,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
    sentiment: dict | None = None,
    event_shock: dict | None = None,
) -> TradeIntent | None:
    if ledger is None:
        return intent

    prediction = None
    try:
        prediction = (
            to_prediction(
                forecast,
                regime=regime,
                regime_probability=regime_probability,
                sentiment=sentiment,
                event_shock=event_shock,
            )
            if forecast is not None
            else None
        )
        if prediction is not None:
            _ledger_append(
                ledger,
                correlation_id=correlation_id,
                stage="PREDICTION",
                ref_id=prediction.prediction_id,
                payload=prediction.model_dump(mode="json"),
            )
    except Exception:
        logger.exception("decision ledger prediction projection failed trace=%s", correlation_id)

    if intent is not None:
        try:
            updates = {}
            if intent.correlation_id is None:
                updates["correlation_id"] = correlation_id
            if intent.prediction_ref is None and prediction is not None:
                updates["prediction_ref"] = prediction.prediction_id
            if updates:
                intent = intent.model_copy(update=updates)
            _ledger_append(
                ledger,
                correlation_id=correlation_id,
                stage="TRADE_INTENT",
                ref_id=intent.intent_id,
                payload=intent.model_dump(mode="json"),
            )
        except Exception:
            logger.exception("decision ledger intent projection failed trace=%s", correlation_id)
    return intent


def _record_event_shock_ledger(app, result) -> None:
    """Persist the EventShockVerdict per decision trace (Node 4)."""
    if result.snapshot is None or not isinstance(result.snapshot.metadata, dict):
        return
    verdict = result.snapshot.metadata.get("event_shock")
    if verdict is None:
        return
    try:
        from datetime import datetime, timezone
        from pathlib import Path

        from sigforge.persistence.event_shock_ledger import EventShockLedger

        EventShockLedger(
            Path(getattr(app, "data_dir", "data")) / "event_shock_ledger.db"
        ).record(
            trace_id=result.trace_id,
            symbol=result.symbol,
            verdict=verdict,
            ts=datetime.now(timezone.utc).isoformat(),
        )
    except Exception:  # noqa: BLE001 - ledger must never break trading
        logger.exception("event_shock ledger write failed trace=%s", result.trace_id)


def _record_order_decisions(
    ledger: DecisionLedger | None,
    *,
    correlation_id: str,
    intent: TradeIntent,
    order: OrderResult | None,
    regime: str,
    outcome_present: bool,
) -> None:
    if ledger is None or order is None:
        return
    _ledger_append(
        ledger,
        correlation_id=correlation_id,
        stage="ORDER_RESULT",
        ref_id=order.order_id,
        payload=order.model_dump(mode="json"),
    )
    if outcome_present:
        try:
            outcome = to_outcome(build_outcome(correlation_id, intent, order, regime=regime))
            outcome = outcome.model_copy(
                update={
                    "intent_id": intent.intent_id,
                    "order_id": order.order_id,
                    "prediction_ref": intent.prediction_ref,
                }
            )
            payload = outcome.model_dump(mode="json")
            payload["alpha_ref"] = intent.alpha_ref
            provenance = intent.decision_provenance
            payload["decision_id"] = (
                provenance.decision_id if provenance is not None else None
            )
            _ledger_append(
                ledger,
                correlation_id=correlation_id,
                stage="OUTCOME",
                ref_id=outcome.outcome_id,
                payload=payload,
            )
        except Exception:
            logger.exception("decision ledger outcome projection failed trace=%s", correlation_id)


def _as_trade_result(
    result: AnalyzeResult,
    *,
    proposal=None,
    order=None,
    message: str = "",
) -> TradeResult:
    return TradeResult(
        trace_id=result.trace_id,
        symbol=result.symbol,
        snapshot=result.snapshot,
        forecast=result.forecast,
        research=result.research,
        decision=result.decision,
        intent=result.intent,
        regime=result.regime,
        reasoning_steps=result.reasoning_steps,
        event_count=result.event_count,
        proposal=proposal,
        order=order,
        message=message,
    )


class TradeService:
    """L1→L4 cognition, then L5 gated execution — separate from analyze-only flow."""

    def __init__(self, app: SigForgeApp) -> None:
        if app.intent_handler is None or app.pipeline is None:
            raise RuntimeError("TradeService requires an app built with with_execution=True")
        self._app = app
        self._analyze = AnalyzeService(app)

    async def trade(
        self,
        symbol: str,
        *,
        trace_id: str | None = None,
        has_position: bool = False,
        auto_confirm: bool = False,
        dry_run: bool = False,
        horizon: int = 6,
        profile: str = "live_credible",
        progress: Callable[[str], None] | None = None,
        force_open: bool = False,
        evidence_provider: Callable[[str], AlphaEvidence | None] | None = None,
        operational_checks: dict | None = None,
    ) -> TradeResult:
        self._app.metrics.inc("trade_requests", {"symbol": symbol.replace("/", "_")})
        open_pos = self._app.pipeline.repo.get_open_position_for_symbol(symbol)
        resolved_has_position = (open_pos is not None) or has_position
        position_side = open_pos.side if open_pos else ("long" if has_position else None)
        settings = self._app.settings
        # P0-C production wiring (flag-gated): universe -> CandidateSelection ->
        # analyze decision path. Degrades gracefully (audit log, no candidate)
        # on selection errors; P0-H will enforce candidate presence.
        candidate_selection = None
        try:
            if candidate_selection_enabled(settings, profile):
                candidate_selection = run_candidate_selection(
                    settings,
                    self._app.data_dir,
                    profile_name=profile,
                    exchange="binance",
                    timeframe="4h",
                )
        except Exception:  # noqa: BLE001 - selection must never block trading
            logger.exception(
                "candidate selection failed trace=%s symbol=%s", symbol, symbol
            )
            candidate_selection = None
        explicit_auto_confirm = auto_confirm
        result = await self._analyze.analyze(
            symbol,
            trace_id=trace_id,
            has_position=resolved_has_position,
            position_side=position_side,
            horizon=horizon,
            profile=profile,
            progress=progress,
            data_gate_path="trade_open",
            candidate_selection=candidate_selection,
        )
        if normal_live_requires_candidate_selection(
            mode=str(getattr(self._app, "mode", "") or ""),
            force_open=bool(force_open),
            has_candidate_selection=candidate_selection is not None,
        ):
            result.state["candidate_mainline_block"] = (
                "normal live requires candidate selection"
            )
            return _as_trade_result(
                result,
                message="normal live requires candidate selection",
            )
        if candidate_selection is not None:
            direction = None
            if result.intent is not None:
                raw_intent = getattr(result.intent, "intent_type", None)
                intent_value = getattr(raw_intent, "value", raw_intent)
                intent_str = str(intent_value or "").lower()
                if "short" in intent_str:
                    direction = "short"
                elif "long" in intent_str:
                    direction = "long"
            evidence_lookup = evidence_provider or (lambda _symbol: None)
            bound_candidate = bind_trade_candidate_for_symbol(
                candidate_selection,
                symbol,
                evidence_lookup=evidence_lookup,
                horizon=horizon,
                direction=direction,
            )
            if bound_candidate is not None:
                result.state["candidate_binding"] = bound_candidate.model_dump(
                    mode="json"
                )

            candidates = bind_trade_candidates(
                candidate_selection,
                evidence_lookup=evidence_lookup,
                horizon=horizon,
                direction=direction,
            )
            recommendation = recommend_first_order_candidate(
                candidates,
                min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
            )
            preflight = first_order_preflight_from_candidate(
                recommendation,
                min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
            )
            authorization = evaluate_authorization_with_candidate(
                recommendation,
                min_edge_bps=PRODUCTION_MIN_EDGE_BPS,
                operational_checks=operational_checks or {},
            )
            result.state["candidate_recommendation"] = (
                recommendation.model_dump(mode="json")
                if recommendation is not None
                else None
            )
            result.state["candidate_preflight"] = {
                "passed": preflight.passed,
                "reason": preflight.reason,
            }
            result.state["candidate_authorization"] = {
                "verdict": authorization.verdict,
                "reasons": list(authorization.reasons),
            }
            if candidate_mainline_blocks_execution(
                mode=str(getattr(self._app, "mode", "") or ""),
                force_open=bool(force_open),
                has_candidate_selection=True,
                authorization_verdict=authorization.verdict,
            ):
                result.state["candidate_mainline_block"] = (
                    "candidate first-order authorization blocked"
                )
                return _as_trade_result(
                    result,
                    message="candidate first-order authorization blocked",
                )
        decision_ledger = getattr(self._app, "decision_ledger", None)
        intent = _record_analysis_decisions(
            decision_ledger,
            correlation_id=result.trace_id,
            forecast=result.forecast,
            intent=result.intent,
            regime=result.regime,
            regime_probability=(
                result.snapshot.metadata.get("regime_v2")
                if result.snapshot is not None and isinstance(result.snapshot.metadata, dict)
                else None
            ),
            sentiment=(
                result.snapshot.metadata.get("sentiment_assessment")
                if result.snapshot is not None and isinstance(result.snapshot.metadata, dict)
                else None
            ),
            event_shock=(
                result.snapshot.metadata.get("event_shock")
                if result.snapshot is not None and isinstance(result.snapshot.metadata, dict)
                else None
            ),
        )
        result.intent = intent
        _record_event_shock_ledger(self._app, result)
        proposal = None
        order = None
        message = ""

        if intent is None and force_open:
            # S1 explicit sample driver: turn a hold decision into a minimal
            # LONG intent, then proceed through the SAME propose -> approval
            # (HITL) -> SafetyGate -> Risk -> Ledger -> OMS chain.
            intent = _force_open_intent(result.symbol)
            result.intent = intent
            proposal = self._app.pipeline.propose(intent, trace_id=result.trace_id)
            self._app.intent_handler.last_proposal = proposal

        if intent is None:
            rationale = ""
            if result.decision is not None:
                rationale = (result.decision.rationale or "").strip()
            dg = None
            if result.snapshot is not None and isinstance(result.snapshot.metadata, dict):
                dg = result.snapshot.metadata.get("data_gate")
            parts = ["无交易意图，未提交 L5"]
            if result.decision is not None:
                parts.append(f"decision={result.decision.action}")
            if rationale:
                parts.append(f"reason={rationale}")
            if isinstance(dg, dict) and dg.get("verdict") and dg.get("verdict") != "allow":
                parts.append(
                    f"data_gate={dg.get('verdict')} reasons={dg.get('reasons') or []}"
                )
            message = " | ".join(parts)
            return _as_trade_result(result, message=message)

        if intent is not None:
            from sigforge.application.venue_gate import evaluate_intent_venue_gate

            gate = await evaluate_intent_venue_gate(
                self._app, intent, dry_run=dry_run
            )
            if gate is not None:
                return _as_trade_result(result, message=gate.message)

        if dry_run:
            context = self._app.pipeline._context(intent)
            pre = self._app.pipeline.risk_engine.pre_check(intent, context)
            if pre.passed:
                if settings and settings.execution.approval_expired_v0:
                    approval = requires_approval(
                        intent.intent_type,
                        mode=self._app.mode,
                        approval_expired_v0=True,
                        auto_close_reduce=settings.execution.auto_close_reduce,
                        auto_confirm_modes=settings.execution.auto_confirm_modes,
                    )
                else:
                    approval = requires_approval(intent.intent_type)
                message = f"dry-run: 风控通过; requires_approval={approval}"
            else:
                message = f"dry-run: 风控未通过 — {', '.join(pre.reasons)}"
            return _as_trade_result(result, message=message)

        if not explicit_auto_confirm and settings:
            auto_confirm = should_auto_confirm(
                intent.intent_type,
                mode=self._app.mode,
                auto_confirm_modes=settings.execution.auto_confirm_modes,
                approval_expired_v0=settings.execution.approval_expired_v0,
            )
        else:
            auto_confirm = explicit_auto_confirm

        proposal = self._app.intent_handler.last_proposal
        if proposal is not None:
            _ledger_append(
                decision_ledger,
                correlation_id=result.trace_id,
                stage="PROPOSAL_AUTHORIZED",
                payload={
                    "intent_id": intent.intent_id,
                    "symbol": intent.symbol,
                    "intent_type": getattr(intent.intent_type, "value", str(intent.intent_type)),
                    "alpha_ref": intent.alpha_ref,
                    "risk_passed": bool(proposal.risk_passed),
                    "approval_id": (
                        proposal.approval.approval_id
                        if proposal.approval is not None
                        else None
                    ),
                },
                ref_id=intent.intent_id,
            )
        if proposal is None and result.state.get("ops_gate_block"):
            message = str(result.state["ops_gate_block"])
        elif proposal is None and result.state.get("data_gate_block"):
            message = str(result.state["data_gate_block"])
        elif proposal is None:
            message = "未收到 TRADE_INTENT 执行提案"
        elif not proposal.risk_passed:
            message = proposal.message or "风控拒绝"
        elif proposal.approval and auto_confirm:
            order = self._app.pipeline.confirm_and_execute(
                proposal.approval.approval_id,
                trace_id=result.trace_id,
            )
            message = order.message
            if order.success:
                pew_v1 = bool(
                    self._app.settings
                    and self._app.settings.event.production_event_wiring_v1
                )
                regime_probability = (
                    result.snapshot.metadata.get("regime_v2")
                    if result.snapshot is not None
                    and isinstance(result.snapshot.metadata, dict)
                    else None
                )
                await ensure_outcome_published(
                    self._app.bus,
                    result.trace_id,
                    intent,
                    order,
                    regime=result.regime,
                    regime_probability=regime_probability,
                    event_envelope_v2=bool(
                        self._app.settings
                        and self._app.settings.event.event_envelope_v2
                    ),
                    decision_ledger=self._app.decision_ledger if pew_v1 else None,
                    event_store=self._app.event_store if pew_v1 else None,
                    compensation_queue=getattr(
                        getattr(self._app, "pipeline", None),
                        "compensation_queue",
                        None,
                    ),
                )
        elif proposal.approval:
            aid = proposal.approval.approval_id
            message = f"{proposal.message or '等待人工确认'} (approval_id={aid})"
        elif proposal.auto_result:
            order = proposal.auto_result
            message = proposal.message

        _record_order_decisions(
            decision_ledger,
            correlation_id=result.trace_id,
            intent=intent,
            order=order,
            regime=result.regime,
            outcome_present=bool(order and order.success and proposal and proposal.approval),
        )
        return _as_trade_result(result, proposal=proposal, order=order, message=message)
