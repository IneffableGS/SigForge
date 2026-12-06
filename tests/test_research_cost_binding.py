"""Tests for additive ResearchCostBinding in application.cost_semantics."""

from __future__ import annotations

import pytest

from sigforge.application.cost_semantics import (
    COST_STATUS_ASSUMED,
    COST_STATUS_CALIBRATED,
    COST_STATUS_HYPOTHETICAL,
    COST_STATUS_NOT_MODELED,
    PLANE_RESEARCH,
    REASON_DOUBLE_COUNTED,
    SOURCE_CONSERVATIVE_MODEL,
    SOURCE_MARKET_DATA,
    ResearchCostBinding,
    ResearchCostItem,
    build_research_cost_binding,
)


def test_not_modeled_item_must_never_coerce_to_zero() -> None:
    with pytest.raises(ValueError, match="value_bps=None"):
        ResearchCostItem(component="slippage", status=COST_STATUS_NOT_MODELED, value_bps=0.0)


def test_unregistered_ref_and_double_counting_rejected() -> None:
    with pytest.raises(ValueError, match="unregistered"):
        ResearchCostItem(
            component="fee",
            status=COST_STATUS_ASSUMED,
            value_bps=5.0,
            registry_ref="nonexistent_cost_ref",
        )
    with pytest.raises(ValueError, match=REASON_DOUBLE_COUNTED):
        ResearchCostBinding(
            engine_id="custom/1",
            items=(
                ResearchCostItem(
                    component="all_in",
                    status=COST_STATUS_ASSUMED,
                    value_bps=17.0,
                    registry_ref="tca_production_conservative",
                    source_class=SOURCE_CONSERVATIVE_MODEL,
                ),
                ResearchCostItem(
                    component="fee",
                    status=COST_STATUS_ASSUMED,
                    value_bps=10.0,
                    registry_ref="taker_fee_assumption",
                    source_class=SOURCE_CONSERVATIVE_MODEL,
                ),
            ),
            plane=PLANE_RESEARCH,
        )


def test_build_research_cost_binding_for_all_exploratory_engines() -> None:
    weekly = build_research_cost_binding("weekly_backtest/1", {"cost_bps_per_side": 8.5})
    assert weekly.by_component()["fee"].status == COST_STATUS_CALIBRATED
    assert weekly.by_component()["fee"].value_bps == 8.5
    assert weekly.by_component()["funding"].status == COST_STATUS_CALIBRATED
    assert weekly.by_component()["funding"].source_class == SOURCE_MARKET_DATA
    assert "borrowing" in weekly.unmodeled_components()

    model_exp = build_research_cost_binding("model_experiment/1", {"book": {"cost_bps_per_side": 8.5}})
    assert model_exp.by_component()["fee"].value_bps == 8.5

    intraday_zero = build_research_cost_binding(
        "intraday_backtest/1",
        {"instrument": {"commission_bps": 0.0, "slippage_bps": 0.0, "funding_bps_per_8h": 0.0}},
    )
    for comp in ("fee", "slippage", "spread", "market_impact", "funding", "borrowing"):
        item = intraday_zero.by_component()[comp]
        assert item.status == COST_STATUS_NOT_MODELED
        assert item.value_bps is None

    intraday_assumed = build_research_cost_binding(
        "intraday_backtest/1",
        {"instrument": {"commission_bps": 4.0, "slippage_bps": 2.0, "funding_bps_per_8h": 1.0}},
    )
    assert intraday_assumed.by_component()["fee"].status == COST_STATUS_ASSUMED
    assert intraday_assumed.by_component()["fee"].value_bps == 4.0
    assert intraday_assumed.by_component()["slippage"].status == COST_STATUS_ASSUMED
    assert intraday_assumed.by_component()["funding"].status == COST_STATUS_ASSUMED

    factor = build_research_cost_binding("factor_portfolio_backtest/1", {"turnover_cost_bps": 5.0})
    assert factor.by_component()["fee"].status == COST_STATUS_HYPOTHETICAL
    assert factor.by_component()["funding"].status == COST_STATUS_NOT_MODELED

    deep_seq = build_research_cost_binding("deep_sequence_torch/1", {"cost_bps_per_side": 4.0})
    assert deep_seq.by_component()["fee"].status == COST_STATUS_ASSUMED
    assert deep_seq.by_component()["fee"].value_bps == 4.0
    assert deep_seq.by_component()["slippage"].value_bps is None

    with pytest.raises(ValueError, match="UNSUPPORTED_RESEARCH_COST_ENGINE"):
        build_research_cost_binding("unknown_engine/1")
