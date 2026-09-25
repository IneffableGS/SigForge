"""Structural Experimental intent guard (advisory-guard pattern).

Fail-closed checks live at the application layer before
ExecutionPipeline.propose. This guard never proves certification or
production qualification.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource

# Frozen Experiment 0 caps (mirror ExperimentalStrategyDefinition defaults).
EXPERIMENT_LEVERAGE = 5
EXPERIMENT_MARGIN_CAP_USDT = Decimal("10")
EXPERIMENT_NOTIONAL_CAP_USDT = Decimal("50")
EXPERIMENT_ALLOWED_SYMBOL = "SOLUSDT"

# Dimensional contract (Sprint fix — Experiment 0 minimum live fix):
#
#   EntrySpec.notional_usdt = PRE-LEVERAGE amount (initial margin equivalent)
#   position notional       = EntrySpec.notional_usdt * leverage   <- venue order
#   margin                  = EntrySpec.notional_usdt
#
# This is the frozen layer5 semantics (``risk/sizing.py::compute_order_amount``
# and ``portfolio/engine.py::_size_fixed_notional`` multiply by leverage). The
# guard MUST use the same arithmetic, otherwise it authorizes a position that
# is ``leverage`` times larger than the declared Experiment 0 cap.


def guard_experimental_intent(
    intent: TradeIntent,
    admission: dict[str, Any] | None,
    *,
    signal_consumed: bool = False,
    completed: bool = False,
    expired: bool = False,
) -> list[str]:
    """Return structural guard violations; empty list means pass."""
    reasons: list[str] = []
    if intent.intent_source is not IntentSource.EXPERIMENTAL:
        reasons.append("intent_source must be EXPERIMENTAL")
    if intent.alpha_ref is not None or intent.signal_ref is not None:
        reasons.append("experimental intent must not carry alpha/signal refs")
    if intent.symbol != EXPERIMENT_ALLOWED_SYMBOL:
        reasons.append(
            f"symbol must be {EXPERIMENT_ALLOWED_SYMBOL} "
            f"(got {intent.symbol!r})"
        )
    if intent.entry is None or intent.exit is None:
        reasons.append("experimental intent requires entry and exit")
    if not (0.0 <= intent.confidence <= 1.0):
        reasons.append("confidence out of range")

    source = intent.strategy_source or {}
    required = (
        "experiment_id",
        "strategy_fingerprint",
        "decision_fingerprint",
        "market_data_fingerprint",
        "signal_identity",
        "max_holding_seconds",
    )
    for key in required:
        if not source.get(key):
            reasons.append(f"missing strategy_source.{key}")

    if admission is None:
        reasons.append("missing admission (store-backed admission required)")
    else:
        if admission.get("status") != "APPROVED":
            reasons.append("admission status must be APPROVED")
        if not admission.get("approver"):
            reasons.append("admission missing approver")
        if admission.get("experiment_id") != source.get("experiment_id"):
            reasons.append("admission experiment_id mismatch")
        if (
            admission.get("strategy_fingerprint")
            != source.get("strategy_fingerprint")
        ):
            reasons.append("admission strategy_fingerprint mismatch")

    if signal_consumed:
        reasons.append("signal already consumed")
    if completed:
        reasons.append("experiment already completed")
    if expired:
        reasons.append("experiment expired")

    leverage = int(intent.leverage or 0)
    pre_leverage = (
        Decimal(str(intent.entry.notional_usdt))
        if intent.entry is not None and intent.entry.notional_usdt is not None
        else Decimal("0")
    )
    effective_leverage = Decimal(leverage) if leverage > 0 else Decimal("0")
    # What the venue order will actually be, using the frozen layer5 formula.
    position_notional = pre_leverage * effective_leverage
    margin = pre_leverage
    if leverage != EXPERIMENT_LEVERAGE:
        reasons.append(f"leverage must be {EXPERIMENT_LEVERAGE}")
    if position_notional > EXPERIMENT_NOTIONAL_CAP_USDT:
        reasons.append(
            f"position notional {position_notional} exceeds "
            f"{EXPERIMENT_NOTIONAL_CAP_USDT} USDT"
        )
    if margin > EXPERIMENT_MARGIN_CAP_USDT:
        reasons.append(
            f"margin {margin} exceeds {EXPERIMENT_MARGIN_CAP_USDT} USDT"
        )
    return reasons


def guard_experimental_exit_intent(
    intent: TradeIntent,
    admission: dict[str, Any] | None,
    *,
    exit_consumed: bool = False,
    completed: bool = False,
) -> list[str]:
    """Return structural guard violations for the Experiment 0 exit; empty = pass.

    The exit is a reduce-only CLOSE that still travels the single execution
    seam (Pipeline -> Risk/Policy -> HITL -> OMS). It must never carry alpha /
    certified semantics and must never be a production intent.
    """
    reasons: list[str] = []
    if intent.intent_source is not IntentSource.EXPERIMENTAL:
        reasons.append("intent_source must be EXPERIMENTAL")
    if intent.intent_type is not IntentType.CLOSE:
        reasons.append(f"exit intent must be CLOSE, got {intent.intent_type!r}")
    if intent.alpha_ref is not None or intent.signal_ref is not None:
        reasons.append("experimental intent must not carry alpha/signal refs")
    if intent.prediction_ref is not None:
        reasons.append("experimental intent must not carry prediction_ref")
    if intent.symbol != EXPERIMENT_ALLOWED_SYMBOL:
        reasons.append(
            f"symbol must be {EXPERIMENT_ALLOWED_SYMBOL} (got {intent.symbol!r})"
        )
    if intent.exit is None:
        reasons.append("experimental exit intent requires an exit spec")

    source = intent.strategy_source or {}
    for key in ("experiment_id", "strategy_fingerprint", "exit_reason"):
        if not source.get(key):
            reasons.append(f"missing strategy_source.{key}")

    if admission is None:
        reasons.append("missing admission (store-backed admission required)")
    else:
        if admission.get("status") != "APPROVED":
            reasons.append("admission status must be APPROVED")
        if not admission.get("approver"):
            reasons.append("admission missing approver")
        if admission.get("experiment_id") != source.get("experiment_id"):
            reasons.append("admission experiment_id mismatch")
        if admission.get("strategy_fingerprint") != source.get(
            "strategy_fingerprint"
        ):
            reasons.append("admission strategy_fingerprint mismatch")

    if exit_consumed:
        reasons.append("exit already requested")
    if completed:
        reasons.append("experiment already completed")
    return reasons
