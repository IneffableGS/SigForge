"""SigForge app assembly — evolution-layer alpha assembly helpers."""

from __future__ import annotations

from typing import Any

from sigforge.core.config.settings import SigForgeSettings
from sigforge.layer7_evolution.alpha.decision_service import AlphaDecisionService
from sigforge.layer7_evolution.alpha.gate import AlphaGate
from sigforge.layer7_evolution.alpha.ops_gate import build_alpha_decay_monitor
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.signal_store import SignalStore


def _build_alpha_gate(
    settings: SigForgeSettings,
    signal_store: SignalStore | None = None,
) -> AlphaGate:
    decay_monitor = build_alpha_decay_monitor(settings.alpha, signal_store)
    return AlphaGate(settings.alpha, decay_monitor=decay_monitor)


def _build_alpha_decision_service(
    settings: SigForgeSettings,
    decision_ledger: DecisionLedger | None,
) -> AlphaDecisionService | None:
    """Build AlphaDecisionService with gateway thresholds from settings."""

    if decision_ledger is None:
        return None
    from sigforge.layer7_evolution.alpha.decision_gateway import (
        AlphaDecisionGateway,
        AlphaDecisionGatewayConfig,
    )

    decision_settings = getattr(settings.alpha, "decision", None)
    gateway_config = AlphaDecisionGatewayConfig(
        min_samples=(
            int(decision_settings.min_samples)
            if decision_settings is not None
            else 10
        ),
        min_alpha_score=(
            decision_settings.min_alpha_score
            if decision_settings is not None
            else None
        ),
    )
    return AlphaDecisionService(
        ledger=decision_ledger,
        gateway=AlphaDecisionGateway(config=gateway_config),
    )


def _build_alpha_feedback_loop(
    evaluation_ledger: EvaluationLedger | None,
    settings: SigForgeSettings,
):
    """Build the explicitly-invoked observation feedback loop (never auto-runs)."""

    if evaluation_ledger is None:
        return None
    from sigforge.layer7_evolution.alpha_feedback_loop import (
        AlphaFeedbackLoop,
    )
    from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard

    scorecard = StrategyScorecard(decay=settings.forecast.bandit_scorecard_decay)
    return AlphaFeedbackLoop(evaluation_ledger, scorecard=scorecard)
