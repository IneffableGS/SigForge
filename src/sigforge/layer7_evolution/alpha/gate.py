from __future__ import annotations

from dataclasses import dataclass

from sigforge.core.config.settings import AlphaSettings
from sigforge.layer7_evolution.alpha.decay import AlphaDecayMonitor

DEFAULT_COST_BPS = 5.0


def _edge_from_prob(prob: float) -> float:
    raw = (prob - 0.5) * 200.0
    capped = max(-100.0, min(100.0, raw))
    return capped - DEFAULT_COST_BPS


def compute_expected_edge_bps(
    direction_prob: float | None,
    *,
    confidence: float | None = None,
) -> float:
    """Map direction_prob (or confidence fallback) to expected edge in bps."""
    edges: list[float] = []
    if direction_prob is not None:
        edges.append(_edge_from_prob(direction_prob))
    if confidence is not None:
        edges.append(_edge_from_prob(confidence))
    return max(edges) if edges else 0.0


@dataclass(frozen=True)
class AlphaGateResult:
    allowed: bool
    reason: str
    expected_edge_bps: float


class AlphaGate:
    def __init__(
        self,
        settings: AlphaSettings,
        *,
        decay_monitor: AlphaDecayMonitor | None = None,
    ) -> None:
        self._settings = settings
        self._decay_monitor = decay_monitor

    def allow(
        self,
        *,
        expected_edge_bps: float,
        regime: str,
        symbol: str,
        composite_factor_score: float | None = None,
        min_factor_score: float | None = None,
        expected_return: float | None = None,
        expected_drawdown: float | None = None,
    ) -> AlphaGateResult:
        if not self._settings.enabled:
            return AlphaGateResult(
                allowed=True,
                reason="",
                expected_edge_bps=expected_edge_bps,
            )

        if min_factor_score is not None and composite_factor_score is not None:
            if composite_factor_score < min_factor_score:
                return AlphaGateResult(
                    allowed=False,
                    reason=(
                        f"composite_factor_score {composite_factor_score:.3f} below "
                        f"min_factor_score {min_factor_score:.3f}"
                    ),
                    expected_edge_bps=expected_edge_bps,
                )

        if expected_edge_bps < self._settings.min_edge_bps:
            return AlphaGateResult(
                allowed=False,
                reason=(
                    f"expected_edge_bps {expected_edge_bps:.1f} below "
                    f"min_edge_bps {self._settings.min_edge_bps}"
                ),
                expected_edge_bps=expected_edge_bps,
            )

        if (
            self._settings.rr_gate_enabled
            and expected_return is not None
            and expected_drawdown is not None
            and expected_drawdown > 0
        ):
            rr_ratio = abs(expected_return) / expected_drawdown
            if rr_ratio < self._settings.min_rr_ratio:
                return AlphaGateResult(
                    allowed=False,
                    reason=(
                        f"rr_ratio {rr_ratio:.2f} below "
                        f"min_rr_ratio {self._settings.min_rr_ratio}"
                    ),
                    expected_edge_bps=expected_edge_bps,
                )

        if self._decay_monitor is not None:
            decay = self._decay_monitor.decay(regime, symbol)
            if decay < self._settings.decay_halt_threshold:
                return AlphaGateResult(
                    allowed=False,
                    reason=(
                        f"signal decay {decay:.3f} below "
                        f"decay_halt_threshold {self._settings.decay_halt_threshold}"
                    ),
                    expected_edge_bps=expected_edge_bps,
                )

        return AlphaGateResult(
            allowed=True,
            reason="",
            expected_edge_bps=expected_edge_bps,
        )
