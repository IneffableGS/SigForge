from __future__ import annotations

import logging
from collections.abc import Callable

from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.application.outcome import build_outcome, ensure_outcome_published
from sigforge.application.schema import AnalyzeResult, TradeResult
from sigforge.contracts.adapters.forecast_to_prediction import to_prediction
from sigforge.contracts.adapters.trade_outcome_to_outcome import to_outcome
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer5_execution.approval_policy import should_auto_confirm
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.persistence.decision_ledger import DecisionLedger


logger = logging.getLogger(__name__)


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
) -> TradeIntent | None:
    if ledger is None:
        return intent

    prediction = None
    try:
        prediction = (
            to_prediction(forecast, regime=regime, regime_probability=regime_probability)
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
            _ledger_append(
                ledger,
                correlation_id=correlation_id,
                stage="OUTCOME",
                ref_id=outcome.outcome_id,
                payload=outcome.model_dump(mode="json"),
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
    ) -> TradeResult:
        self._app.metrics.inc("trade_requests", {"symbol": symbol.replace("/", "_")})
        open_pos = self._app.pipeline.repo.get_open_position_for_symbol(symbol)
        resolved_has_position = (open_pos is not None) or has_position
        position_side = open_pos.side if open_pos else ("long" if has_position else None)
        settings = self._app.settings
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
        )
        result.intent = intent
        proposal = None
        order = None
        message = ""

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
        if proposal is None and result.state.get("ops_gate_block"):
            message = str(result.state["ops_gate_block"])
            pipeline = self._app.pipeline
            if result.intent is not None and pipeline is not None:
                from sigforge.application.first_live_bootstrap import (
                    BootstrapDenied,
                    FirstLiveBootstrap,
                )

                bootstrap = FirstLiveBootstrap(
                    pipeline.repo,
                    audit_dir=getattr(pipeline, "data_dir", "data") / "audit",
                )
                if bootstrap.allows_open(result.intent.symbol):
                    claimed = bootstrap.claim(
                        result.intent.symbol, correlation_id=result.trace_id
                    )
                    if claimed is not None:
                        stamped = FirstLiveBootstrap.stamp_intent(
                            result.intent, claimed["auth_id"]
                        )
                        try:
                            proposed = pipeline.propose(stamped, trace_id=result.trace_id)
                        except Exception:  # noqa: BLE001
                            proposed = None
                        if (
                            proposed is not None
                            and (proposed.approval is not None or proposed.risk_passed)
                        ):
                            proposal = proposed
                            message = proposed.message
                        elif proposed is None:
                            # propose raised: cannot prove no approval/order -> fail closed
                            message = (
                                f"bootstrap in_flight (propose raised; manual "
                                f"bootstrap-status/release required): {message}"
                            )
                        else:
                            try:
                                bootstrap.release(
                                    claimed["auth_id"],
                                    reason=(
                                        "propose rejected without approval/order; "
                                        "no fill provable"
                                    ),
                                )
                                message = f"bootstrap claim released (propose failed): {message}"
                            except (BootstrapDenied, ValueError):
                                message = (
                                    f"bootstrap in_flight (release failed; manual "
                                    f"bootstrap-status/release required): {message}"
                                )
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
