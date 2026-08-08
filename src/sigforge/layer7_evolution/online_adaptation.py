"""Online Adaptation Phase 1 (F2) - controlled, rule-based adaptation pipeline.

Deliberately NOT reinforcement learning. The tick is a deterministic audit +
signal pipeline that runs over already-persisted market outcomes and bandit
rewards:

  market feedback (EvaluationLedger paper_alpha)   (read-only)
  -> calibrated rewards (bandit_outcome_reward)    (written by the reward hook)
  -> alpha decay detection                          (IC fn or mean-reward proxy)
  -> refresh_candidate                              (NEVER auto-retrains /
                                                     auto-deploys / auto-trades)

The tick never mutates trading state; its only write is an audit record
(``online_adaptation_tick``) in the EvaluationLedger.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any


@dataclass(frozen=True)
class OnlineAdaptationConfig:
    """Tunable adaptation window / thresholds (Phase 1)."""

    window_days: int = 7
    min_outcomes: int = 20
    decay_threshold_ic: float = 0.0
    mean_reward_threshold: float = 0.0
    refresh_cooldown_hours: int = 24
    enabled: bool = True


@dataclass(frozen=True)
class AdaptationTickResult:
    window_outcomes: int
    window_rewards: int
    mean_reward: float | None
    information_coefficient: float | None
    decay_detected: bool
    scorecard_updated: bool = False
    refresh_candidate: bool = False
    reasons: tuple[str, ...] = field(default_factory=tuple)


def _records_since(ledger: Any, kind: str, since: datetime) -> list[dict]:
    out: list[dict] = []
    try:
        records = ledger.by_kind(kind) or []
    except Exception:  # noqa: BLE001 - a ledger read must never break the tick
        return out
    since_iso = since.isoformat()
    for rec in records:
        created = str(rec.get("created_at") or "")
        if created and created >= since_iso:
            out.append(rec)
    return out


def _reward_float(rec: dict) -> float | None:
    payload = rec.get("payload") or {}
    value = payload.get("reward")
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def run_adaptation_tick(
    *,
    ledger: Any,
    config: OnlineAdaptationConfig | None = None,
    information_coefficient_fn: Callable[[], float | None] | None = None,
    scorecard: Any | None = None,
    now: datetime | None = None,
    tick_kind: str = "online_adaptation_tick",
) -> AdaptationTickResult:
    """One adaptation tick: feedback -> decay -> refresh-candidate (read-only)."""

    config = config or OnlineAdaptationConfig()
    now = now or datetime.now(timezone.utc)
    window_start = now - timedelta(days=config.window_days)

    outcomes = _records_since(ledger, "paper_alpha", window_start)
    rewards = _records_since(ledger, "bandit_outcome_reward", window_start)
    reward_vals = [
        r for r in (_reward_float(x) for x in rewards) if r is not None
    ]
    mean_reward = (
        sum(reward_vals) / len(reward_vals) if reward_vals else None
    )
    ic = information_coefficient_fn() if information_coefficient_fn else None

    reasons: list[str] = []
    decay = False
    if len(outcomes) >= config.min_outcomes:
        if ic is not None:
            decay = ic < config.decay_threshold_ic
            reasons.append(
                f"ic={ic:.4f} (threshold {config.decay_threshold_ic})"
            )
        elif mean_reward is not None:
            decay = mean_reward < config.mean_reward_threshold
            reasons.append(
                f"mean_reward={mean_reward:.4f} "
                f"(threshold {config.mean_reward_threshold})"
            )
        else:
            reasons.append(
                f"no reward/ic signal with {len(outcomes)} outcomes"
            )
    else:
        reasons.append(
            f"insufficient outcomes {len(outcomes)} < {config.min_outcomes}"
        )

    cooldown_start = now - timedelta(hours=config.refresh_cooldown_hours)
    recent_ticks = _records_since(ledger, tick_kind, cooldown_start)
    refresh_candidate = bool(config.enabled and decay and not recent_ticks)
    if refresh_candidate:
        reasons.append("refresh_candidate=true (cooldown ok)")

    # Audit record (only write). Never auto-retrains / auto-deploys / trades.
    try:
        ledger.append(
            trace_id="online_adaptation",
            symbol="",
            kind=tick_kind,
            payload={
                "window_outcomes": len(outcomes),
                "window_rewards": len(rewards),
                "mean_reward": mean_reward,
                "information_coefficient": ic,
                "decay_detected": decay,
                "refresh_candidate": refresh_candidate,
                "reasons": list(reasons),
                "created_at": now.isoformat(),
            },
        )
    except Exception:  # noqa: BLE001 - audit failure must not break the tick
        reasons.append("audit_append_failed")

    return AdaptationTickResult(
        window_outcomes=len(outcomes),
        window_rewards=len(rewards),
        mean_reward=mean_reward,
        information_coefficient=ic,
        decay_detected=decay,
        scorecard_updated=False,
        refresh_candidate=refresh_candidate,
        reasons=tuple(reasons),
    )
