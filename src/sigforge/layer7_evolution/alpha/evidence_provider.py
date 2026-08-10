"""Wave J1: AlphaEvidenceProvider - read-only evidence assembly (fail-closed).

Assembles validation / runtime attribution / decay evidence for an alpha_ref
bound through the H1 lifecycle registry. NEVER invents values: missing sources
are None with reasons; nothing available -> NO_DATA. Timing/coverage checks are
added in J2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class AlphaEvidenceBundle:
    alpha_ref: str
    validation: dict[str, Any] | None
    runtime: dict[str, Any] | None
    decay: float | None
    coverage_ratio: float | None
    as_of: str | None
    sources: tuple[str, ...]
    no_data: bool
    stale: bool = False
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "validation": dict(self.validation) if self.validation else None,
            "runtime": dict(self.runtime) if self.runtime else None,
            "decay": self.decay,
            "coverage_ratio": self.coverage_ratio,
            "as_of": self.as_of,
            "sources": list(self.sources),
            "no_data": self.no_data,
            "stale": self.stale,
            "reasons": list(self.reasons),
        }


class AlphaEvidenceProvider:
    def __init__(
        self,
        *,
        registry: Any,
        validation_provider: Callable[[str], dict[str, Any] | None],
        runtime_provider: Callable[[str], dict[str, Any] | None],
        decay_provider: Callable[[str], float | None],
        as_of_provider: Callable[[str], str | None] | None = None,
    ) -> None:
        self._registry = registry
        self._validation_provider = validation_provider
        self._runtime_provider = runtime_provider
        self._decay_provider = decay_provider
        self._as_of_provider = as_of_provider

    def resolve(
        self,
        alpha_ref: str,
        *,
        window_days: int = 0,
        min_coverage: float = 0.0,
        now: str | None = None,
    ) -> AlphaEvidenceBundle:
        records = self._registry.history(alpha_ref)
        if not records:
            return AlphaEvidenceBundle(
                alpha_ref=alpha_ref,
                validation=None,
                runtime=None,
                decay=None,
                coverage_ratio=None,
                as_of=None,
                sources=(),
                no_data=True,
                reasons=("alpha not registered (fail-closed)",),
            )
        validation = self._validation_provider(alpha_ref)
        runtime = self._runtime_provider(alpha_ref)
        decay = self._decay_provider(alpha_ref)
        as_of = (
            self._as_of_provider(alpha_ref) if self._as_of_provider is not None else None
        )
        sources: list[str] = []
        if validation:
            sources.append("validation")
        if runtime:
            sources.append("runtime")
        if decay is not None:
            sources.append("decay")
        reasons: list[str] = []
        if not sources:
            reasons.append("no evidence sources (fail-closed)")
        coverage_ratio = (
            runtime.get("coverage_ratio")
            if isinstance(runtime, dict) and runtime.get("coverage_ratio") is not None
            else None
        )
        if (
            isinstance(runtime, dict)
            and coverage_ratio is not None
            and coverage_ratio < min_coverage
        ):
            reasons.append(f"coverage below threshold: {coverage_ratio} < {min_coverage}")
            runtime = None
            if "runtime" in sources:
                sources.remove("runtime")
        stale = False
        if as_of and window_days > 0:
            try:
                from datetime import datetime, timezone

                as_of_dt = datetime.fromisoformat(as_of)
                now_dt = datetime.fromisoformat(now) if now else datetime.now(timezone.utc)
                if (now_dt - as_of_dt).days > window_days:
                    stale = True
                    reasons.append(
                        f"evidence stale: as_of {as_of} older than {window_days} days"
                    )
            except Exception:  # noqa: BLE001 - unparseable as_of is not stale
                pass
        return AlphaEvidenceBundle(
            alpha_ref=alpha_ref,
            validation=dict(validation) if validation else None,
            runtime=dict(runtime) if runtime else None,
            decay=decay,
            coverage_ratio=coverage_ratio,
            as_of=as_of,
            sources=tuple(sources),
            no_data=not sources,
            stale=stale,
            reasons=tuple(reasons),
        )
