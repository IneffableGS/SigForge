"""G8: canonical expected vs realized TCA record.

UNKNOWN is never zero. Spread is UNKNOWN (None) until real L1 data exists; it is
never derived from high-low proxies. Impact carries an explicit assumption
source. A certification-grade complete cost requires every realized component
to be known; when spread is UNKNOWN, ``cost_complete`` is False.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class TcaComponent:
    bps: Decimal | None
    source: str
    assumption: str | None = None

    @property
    def is_known(self) -> bool:
        return self.bps is not None


@dataclass(frozen=True)
class TcaExpected:
    fee: TcaComponent
    spread: TcaComponent
    slippage: TcaComponent
    impact: TcaComponent
    funding: TcaComponent
    precision: TcaComponent


@dataclass(frozen=True)
class TcaRealized:
    fee: TcaComponent
    slippage: TcaComponent
    funding: TcaComponent
    spread: TcaComponent


@dataclass(frozen=True)
class TcaRecord:
    trade_id: str
    expected: TcaExpected
    realized: TcaRealized
    gross_alpha_bps: Decimal
    net_alpha_bps: Decimal | None
    cost_complete: bool


class SpreadProvider(Protocol):
    """Future L1 integration point: returns real spread bps or None (UNKNOWN)."""

    def spread_bps(self, *, symbol: str, ts_ms: int) -> Decimal | None: ...


class UnknownSpreadProvider:
    """Default: no data layer data -> UNKNOWN (never 0, never proxy)."""

    def spread_bps(self, *, symbol: str, ts_ms: int) -> Decimal | None:
        return None


def _sum_known(*values: Decimal | None) -> Decimal | None:
    known = [v for v in values if v is not None]
    if not known:
        return None
    return sum(known, Decimal("0"))


def build_tca_record(
    *,
    trade_id: str,
    gross_alpha_bps: Decimal,
    expected_fee_bps: Decimal | None,
    expected_spread_bps: Decimal | None,
    expected_slippage_bps: Decimal | None,
    expected_impact_bps: Decimal | None,
    expected_funding_bps: Decimal | None,
    expected_precision_bps: Decimal | None,
    realized_fee_bps: Decimal | None,
    realized_slippage_bps: Decimal | None,
    realized_funding_bps: Decimal | None,
    spread_provider: SpreadProvider | None = None,
    symbol: str = "",
    ts_ms: int = 0,
) -> TcaRecord:
    """Build a record; realized spread comes from the provider (None = UNKNOWN)."""
    realized_spread_bps = (
        spread_provider.spread_bps(symbol=symbol, ts_ms=ts_ms)
        if spread_provider is not None
        else None
    )
    expected = TcaExpected(
        fee=TcaComponent(expected_fee_bps, "canonical_cost"),
        spread=TcaComponent(expected_spread_bps, "canonical_cost", "UNKNOWN until L1 data"),
        slippage=TcaComponent(expected_slippage_bps, "canonical_cost"),
        impact=TcaComponent(expected_impact_bps, "canonical_cost", "small-notional assumption"),
        funding=TcaComponent(expected_funding_bps, "canonical_cost"),
        precision=TcaComponent(expected_precision_bps, "canonical_cost"),
    )
    realized = TcaRealized(
        fee=TcaComponent(realized_fee_bps, "venue_fill"),
        slippage=TcaComponent(realized_slippage_bps, "venue_fill"),
        funding=TcaComponent(realized_funding_bps, "funding_ledger"),
        spread=TcaComponent(
            realized_spread_bps,
            "l1_provider" if realized_spread_bps is not None else "UNKNOWN",
            None if realized_spread_bps is not None else "no L1 history; never high-low proxy",
        ),
    )
    realized_total = _sum_known(
        realized.fee.bps,
        realized.slippage.bps,
        realized.funding.bps,
        realized.spread.bps,
    )
    net = gross_alpha_bps - realized_total if realized_total is not None else None
    cost_complete = all(
        c.is_known
        for c in (realized.fee, realized.slippage, realized.funding, realized.spread)
    )
    return TcaRecord(
        trade_id=trade_id,
        expected=expected,
        realized=realized,
        gross_alpha_bps=gross_alpha_bps,
        net_alpha_bps=net,
        cost_complete=cost_complete,
    )
