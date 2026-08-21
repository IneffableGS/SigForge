from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True)
class TradeAttributionInputs:
    strategy_id: str
    candidate_id: str | None
    evidence_id: str | None
    model_version: str | None
    feature_version: str | None
    regime: str | None
    horizon: int | None
    direction: Literal["long", "short"]
    entry_price: Decimal
    exit_price: Decimal
    quantity: Decimal
    entry_fee_usdt: Decimal | None = None
    exit_fee_usdt: Decimal | None = None
    funding_usdt: Decimal | None = None
    slippage_bps: Decimal | None = None
    spread_bps: Decimal | None = None
    expected_gross_edge_bps: Decimal | None = None
    is_operational: bool = False


@dataclass(frozen=True)
class TradeAttribution:
    gross_pnl_usdt: Decimal
    fee_usdt: Decimal | None
    funding_usdt: Decimal | None
    slippage_bps: Decimal | None
    spread_bps: Decimal | None
    total_cost_usdt: Decimal | None
    net_pnl_usdt: Decimal | None
    cost_complete: bool
    gross_alpha_bps: Decimal | None
    net_alpha_bps: Decimal | None
    is_strategy_alpha: bool
    attribution: dict


def compute_trade_attribution(t: TradeAttributionInputs) -> TradeAttribution:
    sign = Decimal("1") if t.direction == "long" else Decimal("-1")
    gross_pnl = (t.exit_price - t.entry_price) * t.quantity * sign
    notional = t.entry_price * t.quantity

    fee = None
    if t.entry_fee_usdt is not None and t.exit_fee_usdt is not None:
        fee = t.entry_fee_usdt + t.exit_fee_usdt

    slippage_usdt = None
    if t.slippage_bps is not None and notional > 0:
        slippage_usdt = t.slippage_bps / Decimal("10000") * notional

    # Fail-closed: total cost is only computable when every required cost
    # component (fee, funding, slippage) is KNOWN. An UNKNOWN component is
    # never silently treated as zero or dropped from the aggregate.
    if fee is not None and t.funding_usdt is not None and slippage_usdt is not None:
        total_cost = fee + t.funding_usdt + slippage_usdt
    else:
        total_cost = None
    cost_complete = (
        fee is not None
        and t.funding_usdt is not None
        and slippage_usdt is not None
        and t.spread_bps is not None
    )

    net_pnl = gross_pnl - total_cost if total_cost is not None else None
    gross_alpha_bps = gross_pnl / notional * Decimal("10000") if notional > 0 else None
    net_alpha_bps = net_pnl / notional * Decimal("10000") if (net_pnl is not None and notional > 0) else None

    return TradeAttribution(
        gross_pnl_usdt=gross_pnl,
        fee_usdt=fee,
        funding_usdt=t.funding_usdt,
        slippage_bps=t.slippage_bps,
        spread_bps=t.spread_bps,
        total_cost_usdt=total_cost,
        net_pnl_usdt=net_pnl,
        cost_complete=cost_complete,
        gross_alpha_bps=gross_alpha_bps,
        net_alpha_bps=net_alpha_bps,
        is_strategy_alpha=not t.is_operational,
        attribution={
            "strategy_id": t.strategy_id,
            "candidate_id": t.candidate_id,
            "evidence_id": t.evidence_id,
            "model_version": t.model_version,
            "feature_version": t.feature_version,
            "regime": t.regime,
            "horizon": t.horizon,
            "direction": t.direction,
            "slippage_bps": str(t.slippage_bps) if t.slippage_bps is not None else None,
            "spread_bps": str(t.spread_bps) if t.spread_bps is not None else None,
            "cost_complete": cost_complete,
            "expected_gross_edge_bps": str(t.expected_gross_edge_bps) if t.expected_gross_edge_bps is not None else None,
        },
    )
