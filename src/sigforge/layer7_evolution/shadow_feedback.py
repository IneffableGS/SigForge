"""Shadow portfolio -> reward feedback integration (Phase AL-2 C).

Feeds ShadowPortfolio results into the existing EvaluationLedger reward hook
and bandit scorecard update chain. Idempotent per (family, day). Never touches
OMS / truth / safety / execution; policy update is optional and only applied
when the caller provides an explicit arm mapping and context.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sigforge.layer7_evolution.bandit.outcome_replay import (
    has_applied_settlement,
)
from sigforge.layer7_evolution.bandit.reward import (
    EvaluationLedgerRewardHook,
    RewardConfig,
)


@dataclass(frozen=True)
class ShadowRewardFeedbackConfig:
    source_kind: str = "shadow_alpha"
    # True keeps the AL-3.3 settle-visibility behavior (writes bandit_settled).
    # Observation loops (Alpha Feedback Closed Loop) set False so no settle
    # record is produced.
    write_settled: bool = True


class ShadowRewardFeedback:
    """Orchestrator: shadow portfolio metrics -> ledger -> reward -> scorecard."""

    def __init__(
        self,
        ledger: Any,
        reward_config: RewardConfig | None = None,
        config: ShadowRewardFeedbackConfig | None = None,
    ) -> None:
        self._ledger = ledger
        cfg = config or ShadowRewardFeedbackConfig()
        self._config = cfg
        self._source_kind = cfg.source_kind
        self._hook = EvaluationLedgerRewardHook(
            ledger,
            reward_config=reward_config,
            source_kind=self._source_kind,
        )

    def feedback_from_metrics(
        self,
        metrics: Any,
        *,
        family_arm_map: dict[str, str] | None = None,
        scorecard: Any | None = None,
        policy: Any | None = None,
        context: Any | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Write shadow outcomes, compute rewards, update scorecard (idempotent)."""

        now = now or datetime.now(timezone.utc)
        day_key = now.strftime("%Y%m%d")
        applied: list[dict[str, Any]] = []
        skipped: list[str] = []
        rewards: dict[str, float] = {}

        for family, stats in metrics.strategies.items():
            trace_id = f"shadow-feedback-{family}-{day_key}"
            if has_applied_settlement(self._ledger, trace_id):
                skipped.append(family)
                continue
            if any(
                rec["kind"] == "bandit_outcome_reward"
                for rec in self._ledger.by_trace(trace_id)
            ):
                skipped.append(family)
                continue

            self._ensure_outcome(trace_id, family, stats, now=now)
            reward = self._hook.reward_from_outcome(trace_id)
            if reward is None:
                continue
            rewards[family] = float(reward)

            arm = (family_arm_map or {}).get(family)
            if arm is None or scorecard is None:
                continue
            scorecard.update(arm, float(reward))
            if policy is not None and context is not None:
                policy.update(arm, context, float(reward))
            if self._config.write_settled:
                self._ledger.append(
                    trace_id=trace_id,
                    symbol="",
                    kind="bandit_settled",
                    payload={
                        "trace_id": trace_id,
                        "family": family,
                        "arm": arm,
                        "reward": float(reward),
                        "return_source": self._source_kind,
                        "applied": True,
                    },
                )
            applied.append(
                {"family": family, "arm": arm, "reward": float(reward)}
            )

        return {
            "applied": applied,
            "skipped": skipped,
            "rewards": rewards,
            "scorecard_snapshot": (
                scorecard.snapshot() if scorecard is not None else None
            ),
        }

    def verify_scorecard_link(
        self,
        scorecard: Any,
        family_arm_map: dict[str, str],
        metrics: Any,
    ) -> dict[str, Any]:
        """Verify each family/arm has scorecard samples after feedback."""

        snapshot = scorecard.snapshot()
        out: dict[str, Any] = {}
        for family, arm in family_arm_map.items():
            if family not in metrics.strategies:
                continue
            arm_stat = snapshot.get(arm)
            out[family] = {
                "arm": arm,
                "samples": arm_stat["samples"] if arm_stat else 0,
                "reward_mean": arm_stat["reward_mean"] if arm_stat else None,
                "ok": bool(arm_stat and arm_stat["samples"] > 0),
            }
        return out

    def _ensure_outcome(
        self,
        trace_id: str,
        family: str,
        stats: Any,
        *,
        now: datetime,
    ) -> None:
        if any(
            rec["kind"] == self._source_kind
            for rec in self._ledger.by_trace(trace_id)
        ):
            return
        self._ledger.append(
            trace_id=trace_id,
            symbol="",
            kind=self._source_kind,
            payload={
                "symbol": "",
                "family": family,
                "return_pct": stats.return_pct,
                "pnl": stats.pnl,
                "drawdown": stats.max_drawdown,
                "volatility": stats.volatility,
                "execution_cost": 0.0,
                "records": stats.records,
                "created_at": now.isoformat(),
            },
        )
