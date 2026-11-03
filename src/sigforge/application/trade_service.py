from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any
from datetime import datetime, timezone
from decimal import Decimal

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
    recommend_first_order_candidate,
)
from sigforge.application.strategy_engine.contract import ExitPlan
from sigforge.application.opportunity_service import run_candidate_selection
from sigforge.application.outcome import build_outcome, ensure_outcome_published
from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.application.schema import AnalyzeResult, TradeResult
from sigforge.application.adapters.forecast_to_prediction import to_prediction
from sigforge.application.adapters.trade_outcome_to_outcome import to_outcome
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
from sigforge.layer5_execution.approval_policy import should_auto_confirm
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.application.production_execution_authority import (
    authority_for_app,
    production_auto_confirm_forbidden,
)
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    CanonicalTradeIntentError,
)
from sigforge.application.production_execution_eligibility import (
    current_production_execution_eligibility,
)


logger = logging.getLogger(__name__)


def resolve_canonical_production_intent(
    app: SigForgeApp,
    *,
    strategy_decision_id: str | None,
    symbol: str,
    correlation_id: str | None,
) -> TradeIntent:
    """Resolve the only permitted StrategyDecision -> TradeIntent production seam."""

    decision_id = str(strategy_decision_id or "").strip()
    if not decision_id:
        raise CanonicalTradeIntentError("STRATEGY_DECISION_ID_REQUIRED")
    adapter = getattr(app, "strategy_decision_adapter", None)
    if adapter is None or not hasattr(adapter, "adapt"):
        raise CanonicalTradeIntentError("STRATEGY_DECISION_ADAPTER_MISSING")
    try:
        intent = adapter.adapt(
            decision_id,
            symbol=symbol,
            correlation_id=correlation_id,
        )
    except CanonicalTradeIntentError:
        raise
    except Exception as exc:  # noqa: BLE001 - production boundary fails closed
        raise CanonicalTradeIntentError(
            "STRATEGY_DECISION_TO_INTENT_FAILED"
        ) from exc
    if not isinstance(intent, TradeIntent):
        raise CanonicalTradeIntentError("TRADE_INTENT_NON_CANONICAL")
    return intent


def _decision_reference_valid(candidate, decision_store=None) -> bool:
    """Certified candidate binding must carry VERIFIABLE decision provenance.

    DEC-CERTAUTH-2026-09-16 (CHG-2026-09-015): format validity alone is not
    sufficient. Delegates to the canonical provenance verifier. The store is
    resolved from the app (``app.certification_decision_store``) with the
    production default (repo certification glob) as fallback.
    """
    from sigforge.application.certification_provenance import (
        verify_certification_provenance,
    )
    from sigforge.application.decision_store import DecisionStore

    store = decision_store if decision_store is not None else DecisionStore.default()
    verdict = verify_certification_provenance(candidate, store)
    return verdict.ok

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
    certification_ref: str = "",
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
            logger.exception(
                "decision ledger intent projection failed trace=%s", correlation_id
            )
        try:
            strategy_source = intent.strategy_source or {}
            _ledger_append(
                ledger,
                correlation_id=correlation_id,
                stage="STRATEGY_DECISION",
                ref_id=intent.intent_id,
                payload={
                    "intent_id": intent.intent_id,
                    "candidate_id": strategy_source.get("candidate_id"),
                    "evidence_id": strategy_source.get("evidence_id"),
                    "certification_decision_ref": certification_ref,
                    "trace_id": correlation_id,
                },
            )
        except Exception:
            logger.exception(
                "decision ledger strategy-decision projection failed trace=%s",
                correlation_id,
            )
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
                    # T1-PnL: realized pnl is never fabricated at the evidence
                    # boundary. Until a canonical PnLRecord supplies COMPLETE
                    # realized pnl (funding source EVIDENCE MISSING -> PARTIAL),
                    # OUTCOME rows carry pnl_pct=None with an explicit status.
                    "pnl_pct": None,
                }
            )
            payload = outcome.model_dump(mode="json")
            payload["pnl_status"] = "UNKNOWN"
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
    """Analysis pipeline cognition, then execution layer gated execution — separate from analyze-only flow."""

    def __init__(self, app: SigForgeApp) -> None:
        if app.intent_handler is None or app.pipeline is None:
            raise RuntimeError("TradeService requires an app built with with_execution=True")
        self._app = app
        self._analyze = AnalyzeService(app)
        from sigforge.application.strategy_engine.exit_controller import ExitController
        from sigforge.application.strategy_engine.exit_triggers import LifecycleBridge

        self._lifecycle = ExitController(oms=getattr(app.pipeline, "oms", None))
        self._lifecycle_bridge = LifecycleBridge(self._lifecycle)
        protector = getattr(app.pipeline, "protector", None)
        if protector is not None:
            protector.lifecycle_observer = self._lifecycle_bridge.notify
            ef = getattr(protector, "emergency_flatten", None)
            if ef is not None:
                ef.lifecycle_observer = self._lifecycle_bridge.notify

    async def _trade_from_canonical_production_decision(
        self,
        symbol: str,
        *,
        strategy_decision_id: str | None,
        trace_id: str | None,
        has_position: bool,
        position_side: str | None,
        auto_confirm: bool,
        dry_run: bool,
        horizon: int,
        profile: str,
        progress: Callable[[str], None] | None,
    ) -> TradeResult:
        result = await self._analyze.analyze(
            symbol,
            trace_id=trace_id,
            has_position=has_position,
            position_side=position_side,
            horizon=horizon,
            profile=profile,
            progress=progress,
            data_gate_path="trade_open",
            publish_trade_intent=False,
            candidate_selection=None,
        )
        try:
            intent = resolve_canonical_production_intent(
                self._app,
                strategy_decision_id=strategy_decision_id,
                symbol=symbol,
                correlation_id=result.trace_id,
            )
        except CanonicalTradeIntentError as exc:
            reason = str(exc)
            result.state["canonical_production_block"] = reason
            return _as_trade_result(
                result,
                message=f"CANONICAL_PRODUCTION_BLOCKED: {reason}",
            )
        result.intent = intent

        # DEV-12: composite production execution eligibility gate (pre-OMS, fail-closed).
        # All eight conditions default to False; any False blocks before OMS.
        # Predicates 1-4 and 7 are sourced from checks already completed above.
        # Predicates 5 (risk) and 6 (HITL) are checked downstream by the existing
        # Policy/Risk/HITL chain; at this gate point they have not been evaluated
        # yet, so they default to False (fail-closed). Predicate 8 (venue_valid)
        # requires run_venue_readiness() which needs a real exchange connection.
        from sigforge.application.production_execution_eligibility import (
            current_production_execution_eligibility as _d8_evaluate,
        )
        from sigforge.application.cross_state_invariant import (
            evaluate_cross_state_invariants,
            snapshot_from_app,
        )

        # Predicate 1: authorization_valid -- decision→intent adapter already verified production authorization
        _auth_valid = not result.state.get('canonical_production_block')

        # Predicate 3: canonical_production_provenance_valid -- decision→intent adapter verified
        _prov_valid = not result.state.get('canonical_production_block')

        # Predicate 4: trade_intent_valid -- decision→intent adapter produced a canonical TradeIntent
        _intent_valid = isinstance(intent, TradeIntent)

        # Predicate 2: runtime_readiness_valid -- from the readiness evaluator
        from sigforge.application.readiness.small_live_readiness import (
        current_readiness_verdict,
        )
        _readiness = current_readiness_verdict()
        _readiness_valid = _readiness.eligible

        # Predicate 7: cross_state_invariant_valid -- from cross-state evaluator
        _invariant_ok = False
        try:
            from sigforge.application.cross_state_invariant import (
                evaluate_cross_state_invariants,
                snapshot_from_app,
            )
            _inv = evaluate_cross_state_invariants(snapshot_from_app(self._app))
            _invariant_ok = _inv.ok
        except Exception:
            _invariant_ok = False

        # Predicates 5 (risk_valid) and 6 (hitl_valid) are evaluated downstream
        # by the Policy/Risk/HITL chain and cannot be pre-checked here.
        # Predicate 8 (venue_valid) requires run_venue_readiness() which needs
        # a real exchange connection (HD-04c pending).

        # HD-04c: venue_valid sourced from run_venue_readiness() when exchange
        # is available.  In test/paper mode without a real exchange, this
        # defaults to False (fail-closed).
        _venue_valid = False
        _exchange = getattr(self._app.pipeline, 'exchange', None)
        if _exchange is not None:
            try:
                from sigforge.application.venue_readiness import run_venue_readiness
                _vr = run_venue_readiness(_exchange, [intent.symbol if hasattr(intent, 'symbol') else symbol])
                _venue_valid = _vr.ready
            except Exception:
                _venue_valid = False  # fail-closed on any probe error

        # Decision→intent adapter internally verifies production authorization and rejects invalid
        # authority through `canonical_production_block`.  Using that fail-
        # closed outcome keeps production eligibility's authorization predicate bound to the same
        # verifier path rather than to an app-level convenience flag.
        d8_verdict = _d8_evaluate(
            authorization_valid=_auth_valid,
            canonical_production_provenance_valid=_prov_valid,
            trade_intent_valid=isinstance(intent, TradeIntent),
            venue_valid=_venue_valid,
            app=self._app,
        )
        if not d8_verdict.eligible:
                    result.state['d8_block'] = d8_verdict.blockers
                    return _as_trade_result(
                    result,
                    message='D8_EXECUTION_ADMISSION_BLOCKED: ' + ', '.join(d8_verdict.blockers),
                    )
        if dry_run:
            return _as_trade_result(
                    result,
                    message="dry-run: canonical StrategyDecision resolved; execution not submitted",
            )
        from sigforge.application.venue_gate import evaluate_intent_venue_gate

        venue_gate = await evaluate_intent_venue_gate(
            self._app,
            intent,
            dry_run=False,
        )
        if venue_gate is not None:
            return _as_trade_result(result, message=venue_gate.message)
        publish_key, publish_reason = await self._analyze._publish_trade_intent(
            result.trace_id,
            intent,
            data_gate=(
                result.snapshot.metadata.get("data_gate")
                if result.snapshot is not None
                and isinstance(result.snapshot.metadata, dict)
                else None
            ),
        )
        if publish_key and publish_reason:
            result.state[publish_key] = publish_reason
            return _as_trade_result(result, message=publish_reason)
        proposal = self._app.intent_handler.last_proposal
        published_intent = getattr(self._app.intent_handler, "last_intent", None)
        if proposal is not None and (
            published_intent is None
            or published_intent.intent_id != intent.intent_id
        ):
            reason = "PROPOSAL_INTENT_MISMATCH"
            result.state["canonical_production_block"] = reason
            return _as_trade_result(result, proposal=proposal, message=reason)
        if proposal is None:
            return _as_trade_result(
                result,
                message="未收到 canonical TRADE_INTENT 执行提案",
            )
        if not proposal.risk_passed:
            return _as_trade_result(
                result,
                proposal=proposal,
                message=proposal.message or "风控拒绝",
            )
        if proposal.approval and auto_confirm:
            if production_auto_confirm_forbidden(
                mode=self._app.mode,
                intent_type=intent.intent_type,
            ):
                return _as_trade_result(
                    result,
                    proposal=proposal,
                    message="C08_HITL_REQUIRED: production strategy intent requires human confirmation",
                )
            order = authority_for_app(self._app).confirm_and_execute(
                proposal.approval.approval_id,
                trace_id=result.trace_id,
            )
            return _as_trade_result(
                result,
                proposal=proposal,
                order=order,
                message=order.message,
            )
        if proposal.approval:
            return _as_trade_result(
                result,
                proposal=proposal,
                message=(
                    f"{proposal.message or '等待人工确认'} "
                    f"(approval_id={proposal.approval.approval_id})"
                ),
            )
        return _as_trade_result(
            result,
            proposal=proposal,
            order=proposal.auto_result,
            message=proposal.message,
        )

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
        evidence_provider: Callable[[str], AlphaEvidence | None] | None = None,
        operational_checks: dict | None = None,
        exit_plan: ExitPlan | None = None,
        strategy_decision_id: str | None = None,
        execution_feasible: Any | None = None,
    ) -> TradeResult:
        self._app.metrics.inc("trade_requests", {"symbol": symbol.replace("/", "_")})
        open_pos = self._app.pipeline.repo.get_open_position_for_symbol(symbol)
        resolved_has_position = (open_pos is not None) or has_position
        position_side = open_pos.side if open_pos else ("long" if has_position else None)
        # A-contract convergence (DEV-11): any trade carrying a persisted
        # strategy_decision_id consumes the canonical persisted-ID seam in
        # every mode; the legacy candidate/resolver path only serves trades
        # without one.
        if self._app.mode in {"live", "testnet"} or strategy_decision_id:
            return await self._trade_from_canonical_production_decision(
                symbol,
                strategy_decision_id=strategy_decision_id,
                trace_id=trace_id,
                has_position=resolved_has_position,
                position_side=position_side,
                auto_confirm=auto_confirm,
                dry_run=dry_run,
                horizon=horizon,
                profile=profile,
                progress=progress,
            )
        settings = self._app.settings
        # Candidate authority is UNCONDITIONAL: candidate resolution always runs
        # and its result is always required. Selection failure fails closed with
        # NO_CERTIFIED_CANDIDATE (never a legacy decision layer fallback).
        candidate_selection = None
        try:
            candidate_selection = run_candidate_selection(
                settings,
                self._app.data_dir,
                profile_name=profile,
                exchange="binance",
                timeframe="4h",
            )
        except Exception:  # noqa: BLE001 - selection failure fails closed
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
            # P3 (ARCH-RESET Option A): the trade mainline must never publish
            # the advisory decision layer intent. The ONLY executable intent in this flow
            # is the Strategy TradeIntent published below via the same
            # sanctioned gate+publish path.
            publish_trade_intent=False,
            candidate_selection=candidate_selection,
        )
        if candidate_selection is None:
            result.state["candidate_mainline_block"] = (
                "NO_CERTIFIED_CANDIDATE: candidate selection unavailable"
            )
            return _as_trade_result(
                result,
                message="NO_CERTIFIED_CANDIDATE: candidate selection unavailable",
            )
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
            execution_feasible=execution_feasible,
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
            authorization_verdict=authorization.verdict,
        ):
            result.state["candidate_mainline_block"] = (
                "NO_CERTIFIED_CANDIDATE: candidate first-order authorization blocked"
            )
            return _as_trade_result(
                result,
                message="NO_CERTIFIED_CANDIDATE: candidate first-order authorization blocked",
            )
        if (
            bound_candidate is None
            or not bool(bound_candidate.certified)
            or not _decision_reference_valid(
                bound_candidate,
                getattr(self._app, "certification_decision_store", None),
            )
        ):
            # Defense in depth: even a READY authorization must be backed by a
            # certified candidate binding with a valid CertificationDecision ref
            # before any decision layer/legacy intent may proceed.
            result.state["candidate_mainline_block"] = (
                "NO_CERTIFIED_CANDIDATE: no certified candidate binding "
                "with valid certification decision ref"
            )
            return _as_trade_result(
                result,
                message="NO_CERTIFIED_CANDIDATE: no certified candidate binding",
            )
        # With a certified candidate, the StrategyEngine is the SOLE
        # executable intent producer. The legacy decision layer/PM intent (result.intent at
        # this point) is advisory only and is replaced below; it can never reach
        # OMS.
        from sigforge.application.strategy_engine.contract import (
            MarketContext as StrategyMarketContext,
        )
        from sigforge.application.strategy_engine.strategy_intent_resolver import (
            EvidenceMeta,
            StrategyIntentResolver,
        )

        if exit_plan is None or not exit_plan.validate()[0]:
            result.state["candidate_mainline_block"] = (
                "NO_CERTIFIED_CANDIDATE: missing exit plan for certified candidate"
            )
            return _as_trade_result(
                result,
                message="NO_CERTIFIED_CANDIDATE: missing exit plan for certified candidate",
            )
        ev = None
        if evidence_provider is not None:
            raw = evidence_provider(symbol)
            if raw is not None:
                ev = EvidenceMeta(
                    evidence_id=(
                        getattr(raw, "evidence_fingerprint", None)
                        or getattr(raw, "hypothesis_id", None)
                    ),
                    model_version=getattr(raw, "model_version", None),
                    feature_version=getattr(raw, "feature_version", None),
                    sample_count=getattr(raw, "sample_count", None),
                    confidence=getattr(raw, "confidence", None),
                )
        equity = await self._account_equity()
        captured_at = (
            result.snapshot.captured_at
            if result.snapshot is not None and result.snapshot.captured_at is not None
            else datetime.now(timezone.utc)
        )
        strategy_market = StrategyMarketContext(
            symbol=symbol,
            timestamp=captured_at,
            regime=result.regime or "ranging",
        )
        resolved = StrategyIntentResolver().resolve(
            candidate=bound_candidate,
            market=strategy_market,
            equity_usdt=equity,
            exit_plan=exit_plan,
            evidence=ev,
            decision_store=getattr(
                self._app, "certification_decision_store", None
            ),
            strategy_registry=getattr(
                self._app, "production_strategy_registry", None
            ),
        )
        if resolved is None:
            result.state["candidate_mainline_block"] = (
                "NO_CERTIFIED_CANDIDATE: strategy engine rejected intent"
            )
            return _as_trade_result(
                result,
                message="NO_CERTIFIED_CANDIDATE: strategy engine rejected intent",
            )
        intent = resolved
        if intent.correlation_id is None:
            intent = intent.model_copy(update={"correlation_id": result.trace_id})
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

        if intent is not None:
            from sigforge.application.venue_gate import evaluate_intent_venue_gate

            gate = await evaluate_intent_venue_gate(
                self._app, intent, dry_run=dry_run
            )
            if gate is not None:
                return _as_trade_result(result, message=gate.message)

        if dry_run:
            decision_ledger = getattr(self._app, "decision_ledger", None)
            intent = _record_analysis_decisions(
                decision_ledger,
                correlation_id=result.trace_id,
                forecast=result.forecast,
                intent=result.intent,
                certification_ref=(
                    bound_candidate.certification_decision_ref
                    if bound_candidate is not None
                    else ""
                ),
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

        # P3 (ARCH-RESET Option A): submit the Strategy TradeIntent through the
        # sanctioned gate+publish path (cross-state invariants, ops gate, data
        # gate, structural provenance) and the sole execution seam
        # (ExecutionIntentHandler -> ExecutionPipeline.propose). last_proposal
        # is no longer trusted: it must be the proposal of THIS intent.
        publish_key, publish_reason = await self._analyze._publish_trade_intent(
            result.trace_id,
            intent,
            data_gate=(
                result.snapshot.metadata.get("data_gate")
                if result.snapshot is not None and isinstance(result.snapshot.metadata, dict)
                else None
            ),
        )
        if publish_key and publish_reason:
            result.state[publish_key] = publish_reason
            return _as_trade_result(result, message=publish_reason)

        decision_ledger = getattr(self._app, "decision_ledger", None)
        intent = _record_analysis_decisions(
            decision_ledger,
            correlation_id=result.trace_id,
            forecast=result.forecast,
            intent=result.intent,
            certification_ref=(
                bound_candidate.certification_decision_ref
                if bound_candidate is not None
                else ""
            ),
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

        proposal = self._app.intent_handler.last_proposal
        published_intent = getattr(self._app.intent_handler, "last_intent", None)
        if proposal is not None and (
            published_intent is None or published_intent.intent_id != intent.intent_id
        ):
            result.state["candidate_mainline_block"] = (
                "PROPOSAL_INTENT_MISMATCH: executed proposal does not match "
                "the Strategy TradeIntent (fail-closed)"
            )
            return _as_trade_result(
                result,
                message="PROPOSAL_INTENT_MISMATCH: executed proposal does not "
                "match the Strategy TradeIntent (fail-closed)",
            )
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
            if production_auto_confirm_forbidden(
                mode=self._app.mode,
                intent_type=intent.intent_type,
            ):
                message = "C08_HITL_REQUIRED: production strategy intent requires human confirmation"
                return _as_trade_result(
                    result,
                    proposal=proposal,
                    message=message,
                )
            order = authority_for_app(self._app).confirm_and_execute(
                proposal.approval.approval_id,
                trace_id=result.trace_id,
            )
            message = order.message
            if order.success:
                intent_type = getattr(intent.intent_type, "value", str(intent.intent_type))
                if (
                    intent_type in ("open_long", "open_short")
                    and order.position_id is not None
                ):
                    side = "long" if intent_type == "open_long" else "short"
                    ok, lifecycle_msg = self._lifecycle.register_open_from_fill(
                        position_id=order.position_id,
                        symbol=intent.symbol,
                        side=side,
                        intent=intent,
                        order_result=order,
                    )
                    result.state["position_lifecycle"] = {
                        "registered": ok,
                        "message": lifecycle_msg,
                    }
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
                record_post_trade_closure(
                    self._app,
                    correlation_id=result.trace_id,
                    intent=intent,
                    order=order,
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

    async def _account_equity(self) -> Decimal | None:
        """Account equity for strategy decisions; UNKNOWN fails closed."""
        try:
            exchange = getattr(self._app.pipeline, "exchange", None)
            if exchange is None or not hasattr(exchange, "fetch_balance_usdt"):
                return None
            return Decimal(str(exchange.fetch_balance_usdt()))
        except Exception:  # noqa: BLE001 - fail closed
            return None


