"""Wave H3: alpha decay detection (read-only recommender).

Advisory only: breach/trend/health produce suspend/retire recommendations that
a HUMAN executes via the lifecycle governance CLI. Never auto-suspends or
auto-retires. Fail-closed when no decay data is provided.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaDecayAssessment:
    alpha_ref: str
    decay: float | None
    threshold: float
    breach: bool
    trend: str | None
    recommend_suspend: bool
    recommend_retire: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "decay": self.decay,
            "threshold": self.threshold,
            "breach": self.breach,
            "trend": self.trend,
            "recommend_suspend": self.recommend_suspend,
            "recommend_retire": self.recommend_retire,
            "reasons": list(self.reasons),
        }


def assess_alpha_decay(
    *,
    alpha_ref: str,
    decay: float | None,
    threshold: float = 0.5,
    trend: str | None = None,
    health_state: str | None = None,
) -> AlphaDecayAssessment:
    reasons: list[str] = []
    breach = decay is not None and decay > threshold
    if decay is None:
        reasons.append("no decay data (fail-closed)")
    if breach:
        reasons.append(f"decay {decay} above threshold {threshold}")
    if trend == "rising" and breach:
        reasons.append("decay trend rising")
    recommend_suspend = breach or health_state in ("marginal", "unhealthy")
    if recommend_suspend and health_state:
        reasons.append(f"health state {health_state}")
    recommend_retire = breach and trend == "rising"
    if recommend_retire:
        reasons.append("retire recommended (persistent rising decay)")
    return AlphaDecayAssessment(
        alpha_ref=alpha_ref,
        decay=decay,
        threshold=threshold,
        breach=breach,
        trend=trend,
        recommend_suspend=recommend_suspend,
        recommend_retire=recommend_retire,
        reasons=tuple(reasons),
    )
