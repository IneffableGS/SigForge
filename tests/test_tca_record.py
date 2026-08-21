"""G8: expected vs realized TCA closure with UNKNOWN handled explicitly."""

from __future__ import annotations

from decimal import Decimal

from sigforge.layer7_evolution.alpha.tca_record import (
    TcaRecord,
    UnknownSpreadProvider,
    build_tca_record,
)
from sigforge.layer7_evolution.alpha.trade_attribution import (
    TradeAttributionInputs,
    compute_trade_attribution,
)


def _record(spread_provider=None) -> TcaRecord:
    return build_tca_record(
        trade_id="t1",
        gross_alpha_bps=Decimal("50"),
        expected_fee_bps=Decimal("10"),
        expected_spread_bps=Decimal("4"),
        expected_slippage_bps=Decimal("4"),
        expected_impact_bps=Decimal("0"),
        expected_funding_bps=Decimal("1.5"),
        expected_precision_bps=Decimal("0.1"),
        realized_fee_bps=Decimal("10"),
        realized_slippage_bps=Decimal("3"),
        realized_funding_bps=Decimal("1.5"),
        spread_provider=spread_provider,
        symbol="BTC/USDT",
        ts_ms=1,
    )


class _FixedSpread:
    def __init__(self, bps: Decimal) -> None:
        self.bps = bps

    def spread_bps(self, *, symbol: str, ts_ms: int) -> Decimal | None:
        return self.bps


def test_spread_unknown_blocks_cost_complete_and_net_uses_known_components() -> None:
    rec = _record()
    assert rec.realized.spread.bps is None
    assert rec.realized.spread.source == "UNKNOWN"
    assert rec.cost_complete is False
    # net = gross - (fee 10 + slippage 3 + funding 1.5); spread UNKNOWN excluded
    assert rec.net_alpha_bps == Decimal("50") - Decimal("14.5")


def test_spread_provider_populates_realized_and_completes_cost() -> None:
    rec = _record(spread_provider=_FixedSpread(Decimal("2")))
    assert rec.realized.spread.bps == Decimal("2")
    assert rec.cost_complete is True
    assert rec.net_alpha_bps == Decimal("50") - Decimal("16.5")


def test_impact_assumption_is_explicit() -> None:
    rec = _record()
    assert rec.expected.impact.bps == Decimal("0")
    assert "small-notional" in (rec.expected.impact.assumption or "")


def test_realized_slippage_enters_attribution() -> None:
    out = compute_trade_attribution(
        TradeAttributionInputs(
            strategy_id="s1",
            candidate_id="c1",
            evidence_id="e1",
            model_version="v1",
            feature_version="f1",
            regime="trending",
            horizon=6,
            direction="long",
            entry_price=Decimal("100"),
            exit_price=Decimal("101"),
            quantity=Decimal("5"),
            entry_fee_usdt=Decimal("0.5"),
            exit_fee_usdt=Decimal("0.5"),
            funding_usdt=Decimal("0.1"),
            slippage_bps=Decimal("3"),
        )
    )
    # gross = 1 * 5 = 5; cost = fee 1 + funding 0.1 + slippage (3bps * 500 = 0.15)
    assert out.slippage_bps == Decimal("3")
    assert out.total_cost_usdt == Decimal("1.25")
    assert out.attribution["spread_bps"] is None
    assert out.cost_complete is False
