"""Wave M Phase 4 - Shadow vs Combined read-only comparison.

Compares the SAME alpha inputs with and without an ``AlphaCombination``.
Mirrors the Wave K authority comparison pattern. Pure and read-only: never
mutates DecisionState / TradeIntent / AlphaGate / execution; never produces
``expected_edge_bps``; blocked / insufficient inputs never claim a combined
advantage.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from sigforge.layer7_evolution.alpha.combination import combine_alpha_signals


def _ref(signal: Any) -> str:
    if isinstance(signal, dict):
        return str(signal.get("alpha_ref", ""))
    return str(getattr(signal, "alpha_ref", ""))


def _combination_view(combination: Any) -> dict[str, Any] | None:
    if combination is None:
        return None
    if isinstance(combination, dict):
        return dict(combination)
    to_dict = getattr(combination, "to_dict", None)
    if callable(to_dict):
        return dict(to_dict())
    return {
        "state": str(getattr(combination, "state", "unknown")),
        "selected_alpha_refs": list(
            getattr(combination, "selected_alpha_refs", ())
        ),
        "weights": dict(getattr(combination, "weights", {})),
        "combined_score": getattr(combination, "combined_score", None),
        "regime": str(getattr(combination, "regime", "")),
    }


def _valid_weights(refs: list[str], weights: dict[str, float]) -> bool:
    if set(weights) != set(refs):
        return False
    for ref, weight in weights.items():
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            return False
        value = float(weight)
        if not math.isfinite(value) or value <= 0.0:
            return False
    return True


@dataclass(frozen=True)
class CombinationComparison:
    """Read-only baseline-vs-combined report (never an expected edge)."""

    available: bool
    baseline: dict[str, Any]
    combined: dict[str, Any]
    changed: bool
    score_before: float | None
    score_after: float | None
    score_delta: float | None
    refs_before: tuple[str, ...]
    refs_after: tuple[str, ...]
    refs_changed: bool
    weights_before: dict[str, float]
    weights_after: dict[str, float]
    weights_changed: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        # Deliberately no expected_edge_bps / edge fields.
        return {
            "available": self.available,
            "baseline": dict(self.baseline),
            "combined": dict(self.combined),
            "changed": self.changed,
            "score_before": self.score_before,
            "score_after": self.score_after,
            "score_delta": self.score_delta,
            "refs_before": list(self.refs_before),
            "refs_after": list(self.refs_after),
            "refs_changed": self.refs_changed,
            "weights_before": dict(self.weights_before),
            "weights_after": dict(self.weights_after),
            "weights_changed": self.weights_changed,
            "reasons": list(self.reasons),
        }


def compare_combination(
    *,
    signals: list[Any] | tuple[Any, ...],
    combination: Any | None = None,
    baseline_weights: dict[str, float] | None = None,
) -> CombinationComparison:
    """Pure baseline-vs-combined comparison for the same alpha inputs."""
    signals = list(signals or [])
    refs = tuple(_ref(s) for s in signals)
    if not signals or not refs or any(not r for r in refs):
        return CombinationComparison(
            available=False,
            baseline={},
            combined={},
            changed=False,
            score_before=None,
            score_after=None,
            score_delta=None,
            refs_before=(),
            refs_after=(),
            refs_changed=False,
            weights_before={},
            weights_after={},
            weights_changed=False,
            reasons=("no alpha inputs (fail-closed)",),
        )

    weights_before: dict[str, float] = {}
    score_before: float | None = None
    if baseline_weights is not None and baseline_weights:
        if not _valid_weights(list(refs), baseline_weights):
            return CombinationComparison(
                available=False,
                baseline={},
                combined={},
                changed=False,
                score_before=None,
                score_after=None,
                score_delta=None,
                refs_before=refs,
                refs_after=(),
                refs_changed=False,
                weights_before={},
                weights_after={},
                weights_changed=False,
                reasons=("invalid baseline weights (fail-closed)",),
            )
        total = sum(float(w) for w in baseline_weights.values())
        weights_before = {
            r: round(float(w) / total, 6)
            for r, w in baseline_weights.items()
        }
        baseline_combo = combine_alpha_signals(
            signals=signals,
            weights=weights_before,
        )
        score_before = baseline_combo.combined_score

    combo_view = _combination_view(combination)
    state = (combo_view or {}).get("state")
    if combo_view is None or state != "combined":
        return CombinationComparison(
            available=True,
            baseline={
                "state": "no_combination",
                "alpha_refs": list(refs),
                "weights": dict(weights_before),
                "combined_score": score_before,
            },
            combined=combo_view or {"state": "none"},
            changed=False,
            score_before=score_before,
            score_after=None,
            score_delta=None,
            refs_before=refs,
            refs_after=(),
            refs_changed=False,
            weights_before=dict(weights_before),
            weights_after={},
            weights_changed=False,
            reasons=("combination not active (no combined advantage)",),
        )

    refs_after = tuple(combo_view.get("selected_alpha_refs") or ())
    weights_after = {
        str(k): float(v)
        for k, v in (combo_view.get("weights") or {}).items()
    }
    score_after = combo_view.get("combined_score")
    score_delta = None
    if (
        isinstance(score_before, (int, float))
        and isinstance(score_after, (int, float))
        and not isinstance(score_before, bool)
        and not isinstance(score_after, bool)
    ):
        score_delta = round(float(score_after) - float(score_before), 6)
    refs_changed = set(refs) != set(refs_after)
    weights_changed = dict(weights_before) != dict(weights_after)
    return CombinationComparison(
        available=True,
        baseline={
            "state": "no_combination",
            "alpha_refs": list(refs),
            "weights": dict(weights_before),
            "combined_score": score_before,
        },
        combined=dict(combo_view),
        changed=True,
        score_before=score_before,
        score_after=score_after,
        score_delta=score_delta,
        refs_before=refs,
        refs_after=refs_after,
        refs_changed=refs_changed,
        weights_before=dict(weights_before),
        weights_after=weights_after,
        weights_changed=weights_changed,
    )
