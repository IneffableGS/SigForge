"""Research intents to sparse shared-account instructions, never executable orders."""
from __future__ import annotations

import math
from dataclasses import dataclass

from sigforge.layer2_factor.multiscale import FactorFrame

from .cross_sectional_momentum import MomentumTargets
from .intraday_structure_timing import TimingSignal
from .shared_events import OrderTerms


@dataclass(frozen=True)
class TargetInstruction:
    decision_ms: int
    symbol: str
    weight: float
    terms: OrderTerms

    @property
    def authorizes_orders(self) -> bool:
        return False


def daily_instructions(
    frame: FactorFrame, targets: MomentumTargets, *, horizon_hours: int,
) -> tuple[TargetInstruction, ...]:
    """Explicit exits survive unavailable new risk. No implicit fill on a blocked signal."""
    if (targets.as_of_ms != frame.as_of_ms or targets.data_sha256 != frame.data_sha256
            or horizon_hours not in targets.horizons_h):
        raise ValueError("MISMATCHED_TARGET_VINTAGE")
    out = []
    for s in targets.exits:
        # Ineligible or expired positions may still have a valid reduce-only valuation.
        out.append(TargetInstruction(frame.as_of_ms, s, 0.0, OrderTerms(frame.as_of_ms, 0)))
    if targets.status != "OK":
        return tuple(out)
    for s, w in sorted(targets.weights.items()):
        if not math.isfinite(w) or not 0 < abs(w) <= 0.25 or s in targets.exits:
            raise ValueError("INVALID_TARGET_WEIGHT")
        score = targets.scores[s] * (1 if w > 0 else -1)
        terms = OrderTerms(frame.as_of_ms, score, beta=frame.details[s].get("beta"),
                           requires_beta=targets.variant == "BN",
                           horizon_hours=horizon_hours, signal_id=f"{targets.model}:{s}:{frame.as_of_ms}")
        out.append(TargetInstruction(frame.as_of_ms, s, w, terms))
    return tuple(out)


def timing_instruction(
    signal: TimingSignal, *, fraction: float, rule_score: float, horizon_hours: int,
    trail_multiple: float | None = None,
) -> TargetInstruction:
    if (not signal.risk_valid or not 0 < fraction <= 0.25
            or signal.side not in (-1, 1) or horizon_hours not in (4, 12, 24)):
        raise ValueError("INVALID_TIMING_INTENT")
    if (signal.exit_mode == "ATR_TRAIL") != (trail_multiple is not None):
        raise ValueError("TRAIL_REQUIRES_EXPLICIT_MULTIPLE")
    return TargetInstruction(signal.decision_ms, signal.symbol, fraction * signal.side,
                             OrderTerms(signal.decision_ms, rule_score, signal.stop, signal.target,
                                        trail_multiple=trail_multiple,
                                        horizon_hours=horizon_hours, signal_id=signal.signal_id))
