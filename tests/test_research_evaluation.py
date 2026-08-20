from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.purged_cv import purged_train_end
from sigforge.layer7_evolution.alpha.canonical_cost import TradingCost
from sigforge.layer7_evolution.alpha.research_evaluation import (
    ResearchResult,
    run_research_evaluation,
)


def _bars(n: int = 300) -> list[OHLCVBar]:
    bars = []
    price = 100.0
    for i in range(n):
        price += 1.0 if i % 3 != 0 else -0.4
        bars.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price - 0.5,
                high=price + 1.0,
                low=price - 1.0,
                close=price,
                volume=100.0,
            )
        )
    return bars


def _cost() -> TradingCost:
    return TradingCost(
        fee_bps=Decimal("10"),
        spread_bps=Decimal("2"),
        slippage_bps=Decimal("4"),
        impact_bps=Decimal("1"),
        funding_bps=Decimal("0"),
        precision_bps=Decimal("1"),
    )


def test_purged_train_end_excludes_horizon_window() -> None:
    # With purge_gap=6, training must not include rows whose labels overlap test_i.
    end = purged_train_end(20, purge_gap=6, embargo_pct=0.0, total_rows=100)
    assert end == 14


def test_research_evaluation_returns_full_result() -> None:
    result = run_research_evaluation(
        symbol="BTC/USDT",
        bars=_bars(),
        horizon=6,
        cost=_cost(),
        model_version="v1",
        feature_version="v1",
        dataset_version="d1",
        cost_model_version="c1",
        direction="long",
    )
    assert result.symbol == "BTC/USDT"
    assert result.horizon == 6
    assert result.sample_count > 0
    assert result.cost_bps == Decimal("18")
    assert result.gross_edge_bps is not None
    assert result.net_edge_bps == result.gross_edge_bps - Decimal("18")
    assert result.ci_low_bps <= result.ci_high_bps
    assert result.has_sufficient_evidence(min_samples=1) is True


def test_research_net_edge_unknown_when_cost_incomplete() -> None:
    cost = TradingCost(
        fee_bps=Decimal("10"), spread_bps=None, slippage_bps=None,
        impact_bps=None, funding_bps=None, precision_bps=None,
    )
    result = run_research_evaluation(
        symbol="BTC/USDT", bars=_bars(), horizon=6, cost=cost,
        model_version="v1", feature_version="v1", dataset_version="d1",
        cost_model_version="c1", direction="long",
    )
    assert result.net_edge_bps is None
