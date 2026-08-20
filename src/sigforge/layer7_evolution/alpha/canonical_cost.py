from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True)
class TradingCost:
    """Canonical round-trip trading cost in basis points (bps).

    A component of ``None`` means UNKNOWN, never zero. ``total_bps`` is None
    when any required component is unknown, so callers must fail closed rather
    than treating an unknown cost as free.
    """

    fee_bps: Decimal | None
    spread_bps: Decimal | None
    slippage_bps: Decimal | None
    impact_bps: Decimal | None
    funding_bps: Decimal | None
    precision_bps: Decimal | None

    @property
    def total_bps(self) -> Decimal | None:
        components = (
            self.fee_bps,
            self.spread_bps,
            self.slippage_bps,
            self.impact_bps,
            self.funding_bps,
            self.precision_bps,
        )
        if any(c is None for c in components):
            return None
        return sum(c for c in components)

    def is_complete(self) -> bool:
        return self.total_bps is not None


def net_edge_bps(
    gross_edge_bps: Decimal | None,
    cost: TradingCost,
) -> Decimal | None:
    """Net edge = gross edge - total round-trip cost (None when unknown)."""
    if gross_edge_bps is None or cost.total_bps is None:
        return None
    return gross_edge_bps - cost.total_bps


def funding_cost_bps(
    funding_rate: Decimal | None,
    holding_frac: Decimal,
    side: Literal["long", "short"],
) -> Decimal | None:
    """Signed funding cost for a holding period.

    Long pays funding (positive cost); short receives funding (negative cost).
    """
    if funding_rate is None:
        return None
    base = funding_rate * holding_frac * Decimal("10000")
    return base if side == "long" else -base


def _double(value: Decimal | None) -> Decimal | None:
    return None if value is None else value * Decimal("2")


def expected_round_trip_cost(
    *,
    one_leg_fee_bps: Decimal | None,
    one_leg_spread_bps: Decimal | None,
    one_leg_slippage_bps: Decimal | None,
    one_leg_impact_bps: Decimal | None,
    funding_bps: Decimal | None,
    precision_bps: Decimal | None,
) -> TradingCost:
    """Build a round-trip cost from ONE-LEG per-side components.

    fee/spread/slippage/impact are doubled (entry + exit); funding and precision
    are single-sided. This explicit one-leg -> round-trip contract prevents fee
    double counting.
    """
    return TradingCost(
        fee_bps=_double(one_leg_fee_bps),
        spread_bps=_double(one_leg_spread_bps),
        slippage_bps=_double(one_leg_slippage_bps),
        impact_bps=_double(one_leg_impact_bps),
        funding_bps=funding_bps,
        precision_bps=precision_bps,
    )


@dataclass(frozen=True)
class LegExecution:
    """One executed leg (entry or exit) for realized TCA reconciliation."""

    fill_price: Decimal
    benchmark_price: Decimal | None
    fee_usdt: Decimal | None
    notional_usdt: Decimal | None

    def slippage_bps(self) -> Decimal | None:
        if self.benchmark_price is None or self.benchmark_price <= 0:
            return None
        return abs(self.fill_price - self.benchmark_price) / self.benchmark_price * Decimal("10000")

    def fee_bps(self) -> Decimal | None:
        if self.fee_usdt is None or self.notional_usdt is None or self.notional_usdt <= 0:
            return None
        return self.fee_usdt / self.notional_usdt * Decimal("10000")


def _sum_or_none(*values: Decimal | None) -> Decimal | None:
    if any(v is None for v in values):
        return None
    return sum(v for v in values)


def realized_round_trip_cost(
    entry: LegExecution,
    exit_: LegExecution,
    *,
    funding_bps: Decimal | None,
    precision_bps: Decimal | None,
) -> TradingCost:
    """Realized round-trip cost from actual fills.

    Spread/impact cannot be derived from a fill price alone; they remain UNKNOWN
    unless a benchmark bid/ask is supplied. UNKNOWN is never coerced to zero.
    """
    return TradingCost(
        fee_bps=_sum_or_none(entry.fee_bps(), exit_.fee_bps()),
        spread_bps=None,
        slippage_bps=_sum_or_none(entry.slippage_bps(), exit_.slippage_bps()),
        impact_bps=None,
        funding_bps=funding_bps,
        precision_bps=precision_bps,
    )
