"""Wave H2: alpha health score (validation + runtime + decay, advisory)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaHealthScore:
    alpha_ref: str
    validation: dict[str, Any]
    runtime: dict[str, Any]
    decay: float | None
    decay_breach: bool
    score: float | None
    state: str
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "validation": dict(self.validation),
            "runtime": dict(self.runtime),
            "decay": self.decay,
            "decay_breach": self.decay_breach,
            "score": self.score,
            "state": self.state,
            "reasons": list(self.reasons),
        }


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def build_alpha_health(
    *,
    alpha_ref: str,
    validation: dict[str, Any] | None = None,
    runtime: dict[str, Any] | None = None,
    decay: float | None = None,
    decay_threshold: float = 0.5,
) -> AlphaHealthScore:
    validation = dict(validation or {})
    runtime = dict(runtime or {})
    reasons: list[str] = []
    decay_breach = decay is not None and decay > decay_threshold
    if not validation and not runtime:
        return AlphaHealthScore(
            alpha_ref=alpha_ref,
            validation={},
            runtime={},
            decay=decay,
            decay_breach=decay_breach,
            score=None,
            state="not_scored",
            reasons=("missing validation and runtime evidence (fail-closed)",),
        )

    components: list[float] = []
    if validation:
        ic_mean = validation.get("ic_mean")
        if isinstance(ic_mean, (int, float)):
            components.append(_clamp((float(ic_mean) + 0.05) / 0.10))
        ic_ir = validation.get("ic_ir")
        if isinstance(ic_ir, (int, float)):
            components.append(_clamp(float(ic_ir) / 1.0))
        stability = validation.get("stability")
        if isinstance(stability, (int, float)):
            components.append(_clamp(float(stability)))
        if validation.get("walk_forward_passed") is True:
            components.append(1.0)
        elif validation.get("walk_forward_passed") is False:
            components.append(0.0)
    if runtime:
        win_rate = runtime.get("win_rate")
        if isinstance(win_rate, (int, float)):
            components.append(_clamp(float(win_rate)))
        coverage = runtime.get("coverage_ratio")
        if isinstance(coverage, (int, float)):
            components.append(_clamp(float(coverage)))
    if not components:
        return AlphaHealthScore(
            alpha_ref=alpha_ref,
            validation=validation,
            runtime=runtime,
            decay=decay,
            decay_breach=decay_breach,
            score=None,
            state="not_scored",
            reasons=("no scorable metrics (fail-closed)",),
        )

    raw_score = (sum(components) / len(components)) * 100.0
    if decay_breach:
        raw_score = min(raw_score, 55.0)
        reasons.append(f"decay {decay} above threshold {decay_threshold}")
    if raw_score >= 70.0:
        state = "healthy"
    elif raw_score >= 40.0:
        state = "marginal"
    else:
        state = "unhealthy"
    return AlphaHealthScore(
        alpha_ref=alpha_ref,
        validation=validation,
        runtime=runtime,
        decay=decay,
        decay_breach=decay_breach,
        score=round(raw_score, 2),
        state=state,
        reasons=tuple(reasons),
    )
