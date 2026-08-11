"""Wave M Phase 3 - Regime / Weight wiring for Multi-Alpha Combination.

Weight priority: explicit > regime routing (``route_alpha_by_regime``) > safe
equal default. Fail-closed: invalid explicit weights are reported as
``invalid_explicit`` (no silent fallback); unavailable regime routing falls
back to the safe equal default. Pure; no expected_edge_bps; no I/O.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class WeightResolution:
    """Resolved combination weights + provenance source."""

    weights: dict[str, float] | None
    source: str  # explicit | regime | none | invalid_explicit
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "weights": dict(self.weights) if self.weights else None,
            "source": self.source,
            "reasons": list(self.reasons),
        }


def _valid_explicit(refs: list[str], weights: dict[str, float]) -> tuple[bool, str]:
    if set(weights) != set(refs):
        return (
            False,
            "explicit weights must cover every signal exactly (fail-closed): "
            f"missing={sorted(set(refs) - set(weights))} "
            f"unknown={sorted(set(weights) - set(refs))}",
        )
    for ref, weight in weights.items():
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            return False, f"invalid weight for {ref} (fail-closed)"
        value = float(weight)
        if not math.isfinite(value) or value <= 0.0:
            return (
                False,
                f"weight for {ref} must be finite and positive (fail-closed)",
            )
    return True, ""


def resolve_combination_weights(
    *,
    signals: list[Any] | tuple[Any, ...],
    regime: str = "",
    explicit_weights: dict[str, float] | None = None,
    alpha_scores: dict[str, Any] | None = None,
    route_config: Any | None = None,
    alpha_ref_family: Callable[[str], str | None] | None = None,
) -> WeightResolution:
    """Resolve combination weights with explicit > regime > equal priority."""

    def _ref(signal: Any) -> str:
        if isinstance(signal, dict):
            return str(signal.get("alpha_ref", ""))
        return str(getattr(signal, "alpha_ref", ""))

    refs = [_ref(s) for s in signals]

    # 1) Explicit weights are authoritative.
    if explicit_weights is not None and explicit_weights:
        ok, reason = _valid_explicit(refs, explicit_weights)
        if not ok:
            return WeightResolution(None, "invalid_explicit", (reason,))
        return WeightResolution(dict(explicit_weights), "explicit", ())

    # 2) Regime routing (best-effort; safe fallback when unavailable).
    if regime and alpha_scores and alpha_ref_family is not None:
        try:
            from sigforge.layer7_evolution.alpha.regime_routing import (
                route_alpha_by_regime,
            )

            routing = route_alpha_by_regime(
                regime=regime,
                alpha_scores=alpha_scores,
                config=route_config,
            )
        except Exception:  # noqa: BLE001 - fail-closed, safe default
            return WeightResolution(
                None,
                "none",
                ("regime routing unavailable (safe equal default)",),
            )
        family_weights = getattr(routing, "family_weights", None) or {}
        mapped: dict[str, float] = {}
        for ref in refs:
            family = alpha_ref_family(ref)
            weight = family_weights.get(family) if family else None
            if family and weight is not None and float(weight) > 0.0:
                mapped[ref] = float(weight)
        if mapped and set(mapped) == set(refs):
            return WeightResolution(mapped, "regime", ())
        return WeightResolution(
            None,
            "none",
            ("regime weights do not cover every signal (safe equal default)",),
        )

    # 3) Safe default: equal weights.
    return WeightResolution(None, "none", ())
