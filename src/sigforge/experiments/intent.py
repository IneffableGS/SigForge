"""Single EXPERIMENTAL TradeIntent producer.

Maps an ExperimentalStrategyDecision through the existing
strategy_decision_to_intent adapter, then enriches strategy_source with
experiment provenance. Sole producer for Experiment intents.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import StrategyAction, StrategyDecision
from sigforge.application.strategy_engine.intent_adapter import (
    strategy_decision_to_intent,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.experiments.contracts import (
    ExperimentalDecisionLike,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.sizing import VenueAlignedSizing

# Frozen Experiment 0 (MA-cross) intent risk contract. Signal-driven decisions
# supply their own derived values through the ExperimentalDecisionLike seam;
# these constants keep the legacy path byte-identical.
LEGACY_EXPERIMENT_CONFIDENCE = Decimal("0.6")
LEGACY_EXPERIMENT_SIZE_PCT_EQUITY = Decimal("0.05")
LEGACY_EXPERIMENT_RISK_BUDGET_PCT = Decimal("0.001")


def build_experimental_trade_intent(
    *,
    decision: ExperimentalDecisionLike,
    definition: ExperimentalStrategyDefinition,
    now: datetime | None = None,
    sizing: VenueAlignedSizing | None = None,
) -> TradeIntent | None:
    """Build one TradeIntent(EXPERIMENTAL) for LONG/SHORT decisions.

    Risk/confidence come from the decision when it carries a derived contract
    (the signal-driven chain), otherwise from the frozen Experiment 0
    constants. Alpha/signal/prediction refs stay None by construction.

    ``sizing`` (venue step-aligned, see ``experiments/sizing.py``) freezes the
    layer5 sizing price in ``EntrySpec.price`` and carries the step-aligned
    pre-leverage notional, so the executable quantity cannot exceed the declared
    Experiment 0 notional cap. Without it the static declared value is used.
    """
    now = now or datetime.now(timezone.utc)
    action = (
        StrategyAction.OPEN_LONG
        if decision.action == "LONG"
        else StrategyAction.OPEN_SHORT
    )
    expiry = now + timedelta(seconds=definition.max_holding_seconds)
    confidence = decision.intent_confidence
    size_pct_equity = decision.intent_size_pct_equity
    risk_budget_pct = decision.intent_risk_budget_pct
    strategy_decision = StrategyDecision(
        action=action,
        direction="long" if decision.action == "LONG" else "short",
        position_size=(
            size_pct_equity
            if size_pct_equity is not None
            else LEGACY_EXPERIMENT_SIZE_PCT_EQUITY
        ),
        risk_budget_pct=(
            risk_budget_pct
            if risk_budget_pct is not None
            else LEGACY_EXPERIMENT_RISK_BUDGET_PCT
        ),
        stop_distance_pct=definition.sl_pct,
        take_profit_pct=definition.tp_pct,
        # Dimensional contract (Sprint fix): EntrySpec.notional_usdt is the
        # PRE-LEVERAGE amount for the frozen layer5 sizing, so the executed
        # venue notional equals the declared cap exactly
        # (10 * 5 = 50 USDT notional, 10 USDT margin at 5x).
        notional_usdt=(
            sizing.pre_leverage_notional
            if sizing is not None
            else definition.pre_leverage_notional_usdt
        ),
        leverage=definition.leverage,
        confidence=(
            confidence if confidence is not None else LEGACY_EXPERIMENT_CONFIDENCE
        ),
        expiry=expiry,
        decision_reason=decision.reason,
        entry_reason=decision.reason,
    )
    intent = strategy_decision_to_intent(
        strategy_decision,
        symbol=definition.symbol,
        intent_source=IntentSource.EXPERIMENTAL,
    )
    if intent is None:
        return None
    if sizing is not None and intent.entry is not None:
        # Freeze the sizing price: the frozen OMS uses EntrySpec.price when set
        # (the order stays MARKET), which makes the quantity deterministic at
        # execution time instead of confirm-price dependent.
        intent = intent.model_copy(
            update={
                "entry": intent.entry.model_copy(
                    update={
                        "price": sizing.reference_price,
                        "notional_usdt": sizing.pre_leverage_notional,
                    }
                )
            }
        )
    return intent.model_copy(
        update={
            "strategy_source": {
                **(intent.strategy_source or {}),
                **dict(decision.intent_provenance),
                "experiment_id": decision.experiment_id,
                "strategy_fingerprint": decision.strategy_fingerprint,
                "decision_fingerprint": decision.decision_fingerprint,
                "market_data_fingerprint": decision.market_data_fingerprint,
                "signal_identity": decision.signal_identity,
                "max_holding_seconds": definition.max_holding_seconds,
                "horizon": None,
                **(
                    {"venue_sizing": sizing.manifest()}
                    if sizing is not None
                    else {}
                ),
            }
        }
    )


EXPERIMENT_EXIT_REASON = "experiment_one_shot_exit"


def build_experimental_exit_intent(
    *,
    definition: ExperimentalStrategyDefinition,
    reason: str = EXPERIMENT_EXIT_REASON,
    now: datetime | None = None,
) -> TradeIntent:
    """Build the one EXPERIMENTAL CLOSE intent for this experiment.

    The exit reuses the SINGLE execution seam: it is only ever *proposed*
    (``pipeline.propose`` -> PendingApproval -> human confirm), never executed
    here and never sent to the venue directly. It carries no alpha/signal/
    prediction reference and no certified semantics, so it can never be
    mistaken for a production strategy intent.
    """
    now = now or datetime.now(timezone.utc)
    return TradeIntent(
        intent_id=f"experiment0-exit-{definition.experiment_id}",
        symbol=definition.symbol,
        intent_type=IntentType.CLOSE,
        intent_source=IntentSource.EXPERIMENTAL,
        confidence=1.0,
        # EntrySpec carries provenance only; the frozen OMS closes the whole
        # open position (``_execute_close`` uses ``position.size``) and never
        # sizes from this field.
        entry=EntrySpec(
            type="market",
            size_pct_equity=LEGACY_EXPERIMENT_SIZE_PCT_EQUITY,
            risk_budget_pct=LEGACY_EXPERIMENT_RISK_BUDGET_PCT,
        ),
        exit=ExitSpec(
            stop_loss_pct=definition.sl_pct,
            take_profit_pct=definition.tp_pct,
        ),
        valid_until=now + timedelta(seconds=definition.max_holding_seconds),
        agent_votes={},
        dissent=[],
        thesis_summary=f"EXPERIMENT0 reduce-only exit ({reason})",
        leverage=definition.leverage,
        margin_mode="isolated",
        strategy_source={
            "experiment_id": definition.experiment_id,
            "strategy_id": definition.strategy_id,
            "strategy_version": definition.strategy_version,
            "strategy_fingerprint": definition.fingerprint(),
            "exit_reason": reason,
            "max_holding_seconds": definition.max_holding_seconds,
            "horizon": None,
        },
    )
