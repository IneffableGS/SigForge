"""SigForge app assembly ? L7 alpha assembly helpers (D020 behavior-neutral split)."""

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


def _build_bandit_recorder(
    settings: SigForgeSettings,
    evaluation_ledger: EvaluationLedger | None,
):
    """Build an observe-only bandit recorder (never settles in runtime)."""

    if evaluation_ledger is None:
        return None
    from sigforge.layer7_evolution.bandit.arms import ARM_IDS
    from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
    from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
    from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
    from sigforge.layer7_evolution.bandit.reward import RewardConfig
    from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard

    policy = DiscountedLinUCB(
        arms=ARM_IDS,
        dim=CONTEXT_DIM,
        alpha=settings.forecast.bandit_alpha,
        gamma=settings.forecast.bandit_gamma,
    )
    scorecard = StrategyScorecard(
        decay=settings.forecast.bandit_scorecard_decay
    )
    reward_config = RewardConfig(
        lambda_return=settings.forecast.bandit_lambda_return,
        lambda_drawdown=settings.forecast.bandit_lambda_drawdown,
        lambda_volatility=settings.forecast.bandit_lambda_volatility,
        lambda_cost=settings.forecast.bandit_lambda_cost,
    )
    return BanditRecorder(
        ledger=evaluation_ledger,
        policy=policy,
        scorecard=scorecard,
        reward_config=reward_config,
    )


def _build_alpha_feedback_loop(
    evaluation_ledger: EvaluationLedger | None,
    bandit_recorder: Any | None,
):
    """Build the explicitly-invoked observation feedback loop (never auto-runs)."""

    if evaluation_ledger is None:
        return None
    from sigforge.layer7_evolution.alpha_feedback_loop import (
        AlphaFeedbackLoop,
    )

    scorecard = (
        bandit_recorder.scorecard if bandit_recorder is not None else None
    )
    return AlphaFeedbackLoop(evaluation_ledger, scorecard=scorecard)
