"""P0-D Step B: deterministic Decision Fusion (deep, explainable).

Combines forecast / certified alpha measured edge / regime / risk / P0-C
candidate evidence into LONG/SHORT/FLAT with a serialized ``direction_reason``
that feeds P0-E ``DecisionProvenance.direction_reason``.

Hard rules (never overridden):
  - risk veto / event_shock veto -> FLAT;
  - alpha_edge_bps is accepted ONLY as a certified Alpha Authority measured
    edge; without an authority edge the value must be None and nothing is
    derived from forecast / ranking / historical estimates;
  - alpha direction requires an explicit bias; edge alone never sets direction.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from sigforge.contracts.intent import EntrySpec, IntentType, TradeIntent

DIRECTION_THRESHOLD = 0.12
HIGH_VOL_CONFIDENCE_CAP = 0.6
ALPHA_EDGE_CLAMP_BPS = 50.0
DEFAULT_WEIGHTS = {"forecast": 1.0, "alpha": 0.5, "candidate": 0.2}


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


@dataclass(frozen=True)
class FusionSignal:
    source: str
    direction: Literal["long", "short", "neutral"]
    strength: float
    weight: float
    detail: str = ""


@dataclass(frozen=True)
class FusionVerdict:
    action: Literal["open_long", "open_short", "hold"]
    direction: Literal["long", "short", "neutral"]
    confidence: float
    direction_reason: str
    signals: tuple[FusionSignal, ...] = ()
    recommendation_only: bool = True


def fuse_decision(
    *,
    forecast=None,
    alpha_edge_bps: float | None = None,
    alpha_bias: str | None = None,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
    risk_approved: bool = True,
    candidate_rank: int | None = None,
    weights: dict[str, float] | None = None,
    event_shock: dict | None = None,
) -> FusionVerdict:
    """Fuse evidence into a deterministic direction verdict (never trades)."""
    if not risk_approved:
        return FusionVerdict(
            action="hold",
            direction="neutral",
            confidence=0.0,
            direction_reason="risk veto",
        )
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        w.update({k: float(v) for k, v in weights.items()})

    signals: list[FusionSignal] = []
    score = 0.0
    total_weight = 0.0

    if forecast is not None:
        prob = getattr(forecast, "direction_prob", None)
        confidence = float(getattr(forecast, "confidence", 0.0) or 0.0)
        if prob is not None:
            strength = (float(prob) - 0.5) * 2.0 * confidence
            direction = (
                "long" if strength > 0 else ("short" if strength < 0 else "neutral")
            )
            signals.append(
                FusionSignal(
                    source="forecast",
                    direction=direction,
                    strength=round(strength, 4),
                    weight=w["forecast"],
                    detail=f"prob={float(prob):.3f} conf={confidence:.3f}",
                )
            )
            score += w["forecast"] * strength
            total_weight += w["forecast"]

    # Certified measured edge only: alpha_edge_bps comes from the Alpha
    # Authority; without it the value is None and nothing is derived.
    if alpha_edge_bps is not None and alpha_bias in ("long", "short"):
        sign = 1.0 if alpha_bias == "long" else -1.0
        strength = sign * _clamp(float(alpha_edge_bps) / ALPHA_EDGE_CLAMP_BPS, -1.0, 1.0)
        signals.append(
            FusionSignal(
                source="alpha",
                direction=alpha_bias,
                strength=round(strength, 4),
                weight=w["alpha"],
                detail=f"edge_bps={alpha_edge_bps}",
            )
        )
        score += w["alpha"] * strength
        total_weight += w["alpha"]

    candidate_boost = 0.0
    if candidate_rank is not None and int(candidate_rank) >= 1:
        candidate_boost = _clamp(1.0 / int(candidate_rank), 0.0, 1.0)
        signals.append(
            FusionSignal(
                source="candidate",
                direction="neutral",
                strength=round(candidate_boost, 4),
                weight=w["candidate"],
                detail=f"rank={candidate_rank}",
            )
        )

    if total_weight <= 0:
        return FusionVerdict(
            action="hold",
            direction="neutral",
            confidence=0.0,
            direction_reason="no directional evidence",
            signals=tuple(signals),
        )

    normalized = score / total_weight
    if normalized > DIRECTION_THRESHOLD:
        action: Literal["open_long", "open_short", "hold"] = "open_long"
        direction: Literal["long", "short", "neutral"] = "long"
    elif normalized < -DIRECTION_THRESHOLD:
        action, direction = "open_short", "short"
    else:
        action, direction = "hold", "neutral"

    confidence = min(1.0, abs(normalized) * 2.0 + candidate_boost * 0.2)
    if event_shock and action in ("open_long", "open_short"):
        if event_shock.get("block_all_opens"):
            return FusionVerdict(
                action="hold",
                direction="neutral",
                confidence=0.0,
                direction_reason="event_shock block_all",
                signals=tuple(signals),
            )
        action_dir = "long" if action == "open_long" else "short"
        if action_dir in set(event_shock.get("blocked_directions") or []):
            return FusionVerdict(
                action="hold",
                direction="neutral",
                confidence=0.0,
                direction_reason=f"event_shock veto {action_dir}",
                signals=tuple(signals),
            )
    if event_shock and event_shock.get("confidence_cap") is not None:
        confidence = min(confidence, float(event_shock["confidence_cap"]))
    if regime == "high_volatility":
        confidence = min(confidence, HIGH_VOL_CONFIDENCE_CAP)

    reason = (
        "; ".join(
            f"{s.source}:{s.direction}:{s.strength}(w={s.weight})"
            for s in signals
        )
        or "no signals"
    )
    return FusionVerdict(
        action=action,
        direction=direction,
        confidence=round(confidence, 4),
        direction_reason=reason,
        signals=tuple(signals),
    )


def apply_fusion_to_intent(
    intent: TradeIntent,
    verdict: FusionVerdict,
    sizing,
) -> TradeIntent | None:
    """Map a fusion verdict + sizing proposal onto a TradeIntent copy.

    Returns None when the verdict is FLAT (no trade). Only direction, size and
    confidence are overridden; SL/TP/leverage/thesis are preserved.
    """
    if verdict.action == "hold":
        return None
    intent_type = (
        IntentType.OPEN_LONG
        if verdict.action == "open_long"
        else IntentType.OPEN_SHORT
    )
    entry = intent.entry
    if entry is None:
        entry = EntrySpec(type="market")
    return intent.model_copy(
        update={
            "intent_type": intent_type,
            "confidence": float(verdict.confidence),
            "entry": EntrySpec(
                type=entry.type,
                price=entry.price,
                size_pct_equity=Decimal(str(sizing.size_pct_equity)),
            ),
        }
    )
