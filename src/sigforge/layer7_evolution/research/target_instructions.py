"""Research intents to sparse shared-account instructions, never executable orders."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from sigforge.layer2_factor.multiscale import FactorFrame

from .cross_sectional_momentum import MomentumTargets, requires_daily_seals
from .holding_contract import BASELINE_RULES, HORIZONS
from .intraday_momentum import IntradaySelection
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
    frame: FactorFrame, targets: MomentumTargets, *, horizon_hours: int, exit_rule: str = "RANK_BUFFER",
) -> tuple[TargetInstruction, ...]:
    """Explicit exits survive unavailable new risk. No implicit fill on a blocked signal."""
    if (targets.as_of_ms != frame.as_of_ms or targets.data_sha256 != frame.data_sha256
            or targets.vintage != frame.vintage
            or (targets.status == "OK" and requires_daily_seals(targets.model, targets.variant)
                and not frame.has_daily_seals)
            or horizon_hours not in targets.horizons_h or exit_rule not in BASELINE_RULES):
        raise ValueError("MISMATCHED_TARGET_VINTAGE")
    out = []
    for s in targets.exits:
        if exit_rule == "FIXED" and targets.reasons.get(s) in (
                "OUTSIDE_TARGET", "EXIT_BEFORE_REVERSAL", "ABSOLUTE_FILTER"):
            continue
        # Ineligible or expired positions may still have a valid reduce-only valuation.
        out.append(TargetInstruction(frame.as_of_ms, s, 0.0, OrderTerms(frame.as_of_ms, 0, book="CS")))
    if targets.status != "OK":
        return tuple(out)
    for s, w in sorted(targets.weights.items()):
        if not math.isfinite(w) or not 0 < abs(w) <= 0.25 or s in targets.exits:
            raise ValueError("INVALID_TARGET_WEIGHT")
        score = targets.scores[s] * (1 if w > 0 else -1)
        beta = frame.details[s].get("beta") if frame.has_daily_seals else None
        terms = OrderTerms(frame.as_of_ms, score, beta=beta,
                           requires_beta=targets.variant == "BN", book="CS", horizon_hours=horizon_hours,
                           exit_rule=exit_rule,
                           signal_id=f"{targets.model}:{s}:{frame.as_of_ms}:{frame.data_sha256}")
        out.append(TargetInstruction(frame.as_of_ms, s, w, terms))
    return tuple(out)


def intraday_instructions(
    selection: IntradaySelection, *, fraction: float, horizon_hours: int, exit_rule: str = "RANK_BUFFER",
) -> tuple[TargetInstruction, ...]:
    """Simple time-series and cross-sectional controls with equal target fractions.

    Pass every candidate to the shared allocator. A structure admission is
    only a filter and must wait for its own confirmed timing event.
    """
    if (selection.model not in ("TSMOM", "CSMOM") or not 0 < fraction <= .25
            or type(horizon_hours) is not int or horizon_hours not in HORIZONS["INTRA"]
            or exit_rule not in BASELINE_RULES):
        raise ValueError("INVALID_BASELINE_INTENT")
    t = selection.decision_ms
    out = []
    for s in selection.exits:
        if exit_rule == "FIXED" and selection.excluded.get(s) in (
                None, "OUTSIDE_OR_MISALIGNED", "EXIT_BEFORE_REVERSAL"):
            continue
        out.append(TargetInstruction(t, s, 0., OrderTerms(t, 0., book="INTRA")))
    for s, side in sorted(selection.sides.items()):
        if side not in (-1, 1) or s in selection.exits or s not in selection.scores:
            raise ValueError("CONFLICTING_INTRADAY_TARGET")
        terms = OrderTerms(t, side * selection.scores[s], book="INTRA", horizon_hours=horizon_hours,
                           exit_rule=exit_rule,
                           signal_id=f"{selection.model}:{s}:{t}:{selection.fingerprint}")
        out.append(TargetInstruction(t, s, fraction * side, terms))
    return tuple(out)


def timing_instruction(
    signal: TimingSignal, *, fraction: float, rule_score: float, horizon_hours: int,
    trail_multiple: float | None = None,
) -> TargetInstruction:
    if (signal.risk_valid is not True or not 0 < fraction <= 0.25
            or type(signal.side) is not int or signal.side not in (-1, 1)
            or signal.exit_mode not in ("FIXED_2R", "STRUCTURE", "ATR_TRAIL")
            or horizon_hours not in HORIZONS["INTRA"]):
        raise ValueError("INVALID_TIMING_INTENT")
    if (not re.fullmatch("[0-9a-f]{64}", signal.snapshot_sha256)
            or signal.signal_id != f"STRUCTURE:{signal.symbol}:{signal.decision_ms}:{signal.snapshot_sha256}"):
        raise ValueError("INVALID_TIMING_SNAPSHOT")
    if (signal.exit_mode == "ATR_TRAIL") != (trail_multiple is not None):
        raise ValueError("TRAIL_REQUIRES_EXPLICIT_MULTIPLE")
    return TargetInstruction(signal.decision_ms, signal.symbol, fraction * signal.side,
                             OrderTerms(signal.decision_ms, rule_score, signal.stop, signal.target,
                                        trail_multiple=trail_multiple, book="INTRA", exit_rule=signal.exit_mode,
                                        horizon_hours=horizon_hours, signal_id=signal.signal_id))
