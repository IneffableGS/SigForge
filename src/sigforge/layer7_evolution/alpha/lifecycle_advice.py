"""Alpha Lifecycle Management (Phase AL-2 D).

Outputs lifecycle suggestions per alpha family based on IC decay, stability,
composite score and sample evidence. Never auto-deletes or auto-deploys:
transitions are left to a human / explicit approval path.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class LifecycleAdviceConfig:
    min_samples: int = 10
    ic_floor: float = 0.0
    stability_floor: float = 0.55
    score_floor: float = 0.0
    deprecated_score_threshold: float = -0.05


@dataclass(frozen=True)
class LifecycleAdvice:
    """Advisory lifecycle suggestion for one alpha family."""

    family: str
    current_status: str = ""
    suggested_status: str = "candidate"
    reason_primary: str = "SAMPLE_INSUFFICIENT"
    evidence: dict[str, Any] = field(default_factory=dict)
    recommendation_only: bool = True
    source: str = "alpha_lifecycle_advisor"

    def to_dict(self) -> dict[str, Any]:
        return {
            "family": self.family,
            "current_status": self.current_status,
            "suggested_status": self.suggested_status,
            "reason_primary": self.reason_primary,
            "evidence": dict(self.evidence),
            "recommendation_only": self.recommendation_only,
            "source": self.source,
        }


class AlphaLifecycleAdvisor:
    """Pure advisor: AlphaScore evidence -> lifecycle suggestion (no writes)."""

    def __init__(self, config: LifecycleAdviceConfig | None = None) -> None:
        self._config = config or LifecycleAdviceConfig()

    def advise(
        self,
        alpha_scores: Any,
        *,
        registry: Any | None = None,
    ) -> list[LifecycleAdvice]:
        scores = self._family_scores(alpha_scores)
        current = self._current_statuses(registry)
        out: list[LifecycleAdvice] = []
        for family in sorted(scores):
            score = scores[family]
            samples = int(getattr(score, "samples", 0) or 0)
            ic = self._opt_float(getattr(score, "ic", None))
            stability = self._opt_float(getattr(score, "stability", None))
            composite = self._opt_float(getattr(score, "score", None))
            drawdown = self._opt_float(getattr(score, "drawdown", None))

            status = current.get(family, "")
            evidence: dict[str, Any] = {
                "samples": samples,
                "ic": ic,
                "stability": stability,
                "score": composite,
                "drawdown": drawdown,
            }

            if samples < self._config.min_samples:
                out.append(
                    self._advice(
                        family,
                        status,
                        "candidate",
                        "SAMPLE_INSUFFICIENT",
                        evidence,
                    )
                )
                continue
            if ic is not None and ic < self._config.ic_floor:
                out.append(
                    self._advice(
                        family,
                        status,
                        "deprecated",
                        "IC_BELOW_RANGE",
                        evidence,
                    )
                )
                continue
            if (
                stability is not None
                and stability < self._config.stability_floor
            ):
                suggested = (
                    "deprecated"
                    if composite is not None
                    and composite < self._config.deprecated_score_threshold
                    else "shadow"
                )
                out.append(
                    self._advice(
                        family,
                        status,
                        suggested,
                        "DECAY",
                        evidence,
                    )
                )
                continue
            if composite is not None and composite < self._config.score_floor:
                out.append(
                    self._advice(
                        family,
                        status,
                        "deprecated",
                        "PERFORMANCE_DEGRADED",
                        evidence,
                    )
                )
                continue
            out.append(
                self._advice(
                    family,
                    status,
                    "validated",
                    "GATE_PASSED",
                    evidence,
                )
            )
        return out

    def _advice(
        self,
        family: str,
        current: str,
        suggested: str,
        reason: str,
        evidence: dict[str, Any],
    ) -> LifecycleAdvice:
        return LifecycleAdvice(
            family=family,
            current_status=current,
            suggested_status=suggested,
            reason_primary=reason,
            evidence=evidence,
        )

    @staticmethod
    def _family_scores(alpha_scores: Any) -> dict[str, Any]:
        if alpha_scores is None:
            return {}
        if hasattr(alpha_scores, "scores"):
            alpha_scores = alpha_scores.scores
        return {str(k): v for k, v in dict(alpha_scores).items()}

    @staticmethod
    def _current_statuses(registry: Any | None) -> dict[str, str]:
        if registry is None:
            return {}
        try:
            candidates = registry.list()
        except Exception:  # noqa: BLE001 - advisor must never raise on registry read
            return {}
        return {c.family: c.status for c in candidates}

    @staticmethod
    def _opt_float(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
