"""Sprint 2B: offline bandit strategy-selection evaluation + guardrails.

Replays the observe-only bandit ledger into a DiscountedLinUCB policy,
compares the bandit-recommended arm vs a greedy mean-reward baseline, and
reports selection metrics. Read-only + dry-run: never mutates the ledger and
never touches execution (ADR-0306 observe-only semantics).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from sigforge.layer7_evolution.bandit.outcome_replay import (
    rebuild_policy_from_ledger,
)
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB


@dataclass(frozen=True)
class BanditSelectionEvaluation:
    """Offline selection evidence (advisory only)."""

    arms: tuple[str, ...]
    sample_counts: dict[str, int]
    mean_rewards: dict[str, float]
    bandit_selected: str
    baseline_selected: str
    regret_proxy: float
    guardrails: dict[str, bool]
    recommendation_only: bool = True


def evaluate_offline_selection(
    ledger: Any,
    *,
    arms: tuple[str, ...],
    dim: int,
    seed: int = 42,
) -> BanditSelectionEvaluation:
    """Evaluate bandit-vs-baseline selection on settled ledger records."""
    template = DiscountedLinUCB(arms=arms, dim=dim)
    state = rebuild_policy_from_ledger(ledger, policy=template)
    policy = template.from_state(state)

    settled = ledger.by_kind("bandit_settled") or []
    rewards: dict[str, list[float]] = {a: [] for a in arms}
    for rec in settled:
        payload = rec.get("payload") or {}
        arm = payload.get("arm")
        reward = payload.get("reward")
        if arm in rewards and isinstance(reward, (int, float)):
            rewards[arm].append(float(reward))
    sample_counts = {a: len(rewards[a]) for a in arms}
    mean_rewards = {
        a: (sum(v) / len(v) if v else 0.0) for a, v in rewards.items()
    }

    rng = np.random.default_rng(seed)
    context = rng.normal(size=dim) * 0.1
    rec = policy.recommend(context)
    bandit_selected = rec.arm
    baseline_selected = max(mean_rewards, key=mean_rewards.get) if any(mean_rewards.values()) else arms[0]

    best_baseline = max(mean_rewards.values()) if mean_rewards else 0.0
    bandit_reward = mean_rewards.get(bandit_selected, 0.0)
    regret_proxy = best_baseline - bandit_reward
    return BanditSelectionEvaluation(
        arms=tuple(arms),
        sample_counts=sample_counts,
        mean_rewards=mean_rewards,
        bandit_selected=bandit_selected,
        baseline_selected=baseline_selected,
        regret_proxy=float(regret_proxy),
        guardrails={
            "observation_only": True,
            "never_auto_apply": True,
            "read_only_ledger": True,
        },
    )
