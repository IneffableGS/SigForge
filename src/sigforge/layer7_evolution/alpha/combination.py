"""Wave M Phase 1 - Multi-Alpha Combination Core (pure, fail-closed).

Combines multiple resolver-eligible alpha signals into an advisory
``AlphaCombination`` (selected refs + normalized weights + combined score).

Hard boundaries:
  - NEVER produces or derives ``expected_edge_bps`` (combined score is an
    advisory selection metric, NOT an edge).
  - No AlphaGate / L5 / portfolio / execution / registry / ledger /
    persistence. Pure function only.
  - Fail-closed: empty signals, duplicate refs, symbol/regime/horizon
    mismatch, and invalid weights all reject without raising.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


def _sig_value(signal: Any, name: str, default: Any = None) -> Any:
    if isinstance(signal, dict):
        return signal.get(name, default)
    return getattr(signal, name, default)


@dataclass(frozen=True)
class AlphaCombination:
    """Advisory multi-alpha combination (never an expected edge)."""

    state: str
    selected_alpha_refs: tuple[str, ...]
    weights: dict[str, float]
    combined_score: float | None
    regime: str
    weight_source: str = "equal"
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        # Deliberately no expected_edge_bps / edge fields.
        return {
            "state": self.state,
            "selected_alpha_refs": list(self.selected_alpha_refs),
            "weights": dict(self.weights),
            "combined_score": self.combined_score,
            "regime": self.regime,
            "weight_source": self.weight_source,
            "reasons": list(self.reasons),
        }


def _blocked(reasons: list[str], regime: str) -> AlphaCombination:
    return AlphaCombination(
        state="blocked",
        selected_alpha_refs=(),
        weights={},
        combined_score=None,
        regime=regime,
        weight_source="none",
        reasons=tuple(reasons),
    )


def combine_alpha_signals(
    *,
    signals: list[Any] | tuple[Any, ...],
    regime: str = "",
    weights: dict[str, float] | None = None,
    weight_source: str = "equal",
) -> AlphaCombination:
    """Combine eligible alpha signals into an advisory combination."""
    signals = list(signals or [])
    if not signals:
        return AlphaCombination(
            state="no_alpha",
            selected_alpha_refs=(),
            weights={},
            combined_score=None,
            regime=regime,
            weight_source=weight_source,
            reasons=("no alpha signals (fail-closed)",),
        )

    refs = [_sig_value(s, "alpha_ref") for s in signals]
    if any(not ref for ref in refs):
        return _blocked(["alpha_ref missing (fail-closed)"], regime)
    if len(set(refs)) != len(refs):
        return _blocked(["duplicate alpha_ref (fail-closed)"], regime)

    # Consistency: symbol / regime / horizon.
    symbols = {_sig_value(s, "symbol") for s in signals}
    if len(symbols) != 1 or not symbols or None in symbols:
        return _blocked(["symbol mismatch or missing (fail-closed)"], regime)
    symbol = symbols.pop()
    if not symbol:
        return _blocked(["symbol missing (fail-closed)"], regime)
    horizons = {_sig_value(s, "horizon") for s in signals}
    if len(horizons) != 1 or None in horizons:
        return _blocked(["horizon mismatch or missing (fail-closed)"], regime)
    for signal in signals:
        signal_regime = _sig_value(signal, "regime", "") or ""
        if signal_regime and signal_regime != regime:
            return _blocked(
                [f"regime mismatch: {signal_regime} != {regime} (fail-closed)"],
                regime,
            )

    # Weights validation.
    if weights is None:
        weights = {}
    if weights:
        if set(weights) != set(refs):
            return _blocked(
                [
                    "weights must cover every signal exactly (fail-closed): "
                    f"missing={sorted(set(refs) - set(weights))} "
                    f"unknown={sorted(set(weights) - set(refs))}"
                ],
                regime,
            )
        for ref, weight in weights.items():
            if isinstance(weight, bool) or not isinstance(weight, (int, float)):
                return _blocked(
                    [f"invalid weight for {ref} (fail-closed)"],
                    regime,
                )
            value = float(weight)
            if not math.isfinite(value) or value <= 0.0:
                return _blocked(
                    [f"weight for {ref} must be finite and positive (fail-closed)"],
                    regime,
                )
        total = sum(float(w) for w in weights.values())
        normalized_raw = {
            ref: float(weight) / total for ref, weight in weights.items()
        }
    else:
        n = len(refs)
        normalized_raw = {ref: 1.0 / n for ref in refs}
    normalized = {ref: round(w, 6) for ref, w in normalized_raw.items()}

    # Advisory combined score: weighted mean of per-signal composite scores.
    scored: list[tuple[float, float]] = []
    for signal, ref in zip(signals, refs):
        score = _sig_value(signal, "composite_factor_score")
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            continue
        value = float(score)
        if math.isfinite(value):
            scored.append((normalized_raw[ref], value))
    reasons: list[str] = []
    if not scored:
        combined_score: float | None = None
        reasons.append("no scorable signals (combined_score unavailable)")
    else:
        combined_score = round(
            sum(w * value for w, value in scored), 6
        )

    return AlphaCombination(
        state="combined",
        selected_alpha_refs=tuple(refs),
        weights=normalized,
        combined_score=combined_score,
        regime=regime,
        weight_source=weight_source,
        reasons=tuple(reasons),
    )


def attach_combination_to_state(
    state: dict[str, Any],
    *,
    regime: str = "",
    weights: dict[str, float] | None = None,
    weight_source: str = "equal",
) -> dict[str, Any]:
    """Advisory: attach the combination of state's eligible signals.

    Fail-closed: no signals -> state unchanged; blocked combination ->
    ``state["alpha_combination"] = None`` (zero decision impact). NEVER
    produces or derives ``expected_edge_bps``.
    """
    signals = state.get("alpha_signals") or []
    if not signals:
        return state
    combination = combine_alpha_signals(
        signals=signals,
        regime=regime,
        weights=weights,
        weight_source=weight_source,
    )
    if combination.state != "combined":
        state["alpha_combination"] = None
        return state
    state["alpha_combination"] = combination.to_dict()
    return state


def attach_routed_combination_to_state(
    state: dict[str, Any],
    *,
    regime: str = "",
    explicit_weights: dict[str, float] | None = None,
    alpha_scores: dict[str, Any] | None = None,
    route_config: Any | None = None,
    alpha_ref_family: Any | None = None,
) -> dict[str, Any]:
    """Advisory attach with weight resolution (explicit > regime > equal).

    Invalid explicit weights -> ``state["alpha_combination"] = None``
    (fail-closed, no silent fallback). Unavailable regime routing -> equal
    default. Never produces ``expected_edge_bps``.
    """
    from sigforge.layer7_evolution.alpha.combination_weights import (
        resolve_combination_weights,
    )

    signals = state.get("alpha_signals") or []
    resolution = resolve_combination_weights(
        signals=signals,
        regime=regime,
        explicit_weights=explicit_weights,
        alpha_scores=alpha_scores,
        route_config=route_config,
        alpha_ref_family=alpha_ref_family,
    )
    if resolution.source == "invalid_explicit":
        if signals:
            state["alpha_combination"] = None
        return state
    source = resolution.source if resolution.source in ("explicit", "regime") else "equal"
    return attach_combination_to_state(
        state,
        regime=regime,
        weights=resolution.weights,
        weight_source=source,
    )
