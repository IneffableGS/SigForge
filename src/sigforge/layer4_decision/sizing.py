"""P0-D Step B: risk-based position sizing proposal (deep, deterministic).

Produces a bounded ``size_pct_equity`` proposal from risk budget / volatility /
certified measured edge. **PortfolioEngine remains the ONLY hard sizing truth**
(this module never touches OMS / risk / orders; the proposal is consumed as
``TradeIntent.entry.size_pct_equity`` and then validated by the frozen
RiskGuard/PortfolioEngine path).

Scale contract: ALL rate inputs are decimal fractions (2% = 0.02).
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SizingVerdict:
    size_pct_equity: float
    method: str
    risk_budget: dict[str, Any]
    sizing_rationale: dict[str, Any]
    recommendation_only: bool = True


def estimate_volatility_pct(bars, *, window: int = 20, default: float = 0.02) -> float:
    """20-bar realized volatility of closes as a decimal fraction (2% = 0.02)."""
    closes = [float(b.close) for b in (bars or []) if getattr(b, "close", None) is not None]
    closes = closes[-window:]
    if len(closes) < 3:
        return default
    mean = sum(closes) / len(closes)
    if mean <= 0:
        return default
    std = statistics.pstdev(closes)
    ratio = std / mean
    if not math.isfinite(ratio):
        return default
    return max(0.01, min(0.5, ratio))


def risk_based_size(
    *,
    risk_limits,
    volatility_pct: float,
    edge_bps: float | None = None,
    stop_loss_pct: float,
    confidence: float,
    min_size_pct: float = 0.01,
    leverage_cap: int = 1,
    max_size_pct: float | None = None,
    rationale_extra: dict[str, Any] | None = None,
) -> SizingVerdict:
    """Risk-budget sizing proposal (fractions: 2% = 0.02).

    ``rationale_extra`` is provenance only (e.g. where ``volatility_pct`` came
    from); it is merged into the rationale and never changes the size.
    """
    max_size = (
        float(max_size_pct)
        if max_size_pct is not None
        else float(getattr(risk_limits, "max_position_pct", 0.08))
    )
    risk_per_trade = float(getattr(risk_limits, "max_risk_per_trade_pct", 0.015))
    volatility = float(volatility_pct)
    stop = float(stop_loss_pct)
    vol_scale = max(volatility, stop, 0.01)
    base = risk_per_trade / vol_scale

    # Edge tilt applies ONLY to a certified positive measured edge; absent or
    # negative edge never boosts size (and never derives an edge).
    edge_tilt = 1.0
    if edge_bps is not None and float(edge_bps) > 0:
        edge_tilt = 1.0 + 2.0 * min(max(float(edge_bps) / 10000.0, 0.0), 0.1)

    size = base * edge_tilt * max(0.0, min(1.0, float(confidence)))
    size = max(min_size_pct, min(max_size, size))

    rationale = {
        "method": "risk_budget_v0",
        "risk_per_trade_pct": risk_per_trade,
        "volatility_pct": volatility,
        "stop_loss_pct": stop,
        "edge_bps": edge_bps,
        "edge_tilt": edge_tilt,
        "confidence": float(confidence),
        "hard_cap_pct": max_size,
        "size_pct_equity": round(size, 6),
        "leverage_cap": int(leverage_cap),
        **(rationale_extra or {}),
    }
    return SizingVerdict(
        size_pct_equity=round(size, 6),
        method="risk_budget_v0",
        risk_budget={
            "risk_per_trade_pct": risk_per_trade,
            "volatility_pct": volatility,
            "hard_cap_pct": max_size,
            "leverage_cap": int(leverage_cap),
        },
        sizing_rationale=rationale,
    )
