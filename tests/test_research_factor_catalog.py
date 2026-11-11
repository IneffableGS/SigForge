"""Definitions of the research panel factors: one row per factor the panels compute."""
from __future__ import annotations

from sigforge.layer2_factor import research_panels
from sigforge.layer2_factor.research_factor_catalog import (
    FORWARD_RETURN,
    RESEARCH_FACTOR_DEFINITIONS,
    definition_row,
)
from sigforge.layer7_evolution.research.weekly_discovery import FACTOR_FAMILY


def test_every_panel_factor_has_a_definition_and_nothing_else():
    assert set(RESEARCH_FACTOR_DEFINITIONS) == set(research_panels.FACTOR_IDS)
    for factor_id, d in RESEARCH_FACTOR_DEFINITIONS.items():
        assert d.factor_id == factor_id
        assert d.family == FACTOR_FAMILY[factor_id]
        assert d.formula.strip() and d.min_data.strip() and d.inputs
        assert d.module.startswith("src/sigforge/layer2_factor/")


def test_lookbacks_follow_the_panel_modules():
    lookback = {f: d.lookback_days for f, d in RESEARCH_FACTOR_DEFINITIONS.items()}
    assert lookback == {
        "ret_1d": 2, "ret_7d": 8, "ret_28d": 29, "vol_28d": 29, "size_qv90": 90, "amihud_28d": 29,
        "funding_7d": 7, "oi_chg_7d": 8, "taker_ratio_7d": 7, "long_short_7d": 7, "toptrader_ls_7d": 7,
    }


def test_definition_row_is_plain_data_and_unknown_is_none():
    row = definition_row("vol_28d")
    assert row["factor_id"] == "vol_28d" and row["family"] == "price"
    assert row["inputs"] == ["close"] and isinstance(row["lookback_days"], int)
    assert definition_row("nope") is None


def test_forward_returns_are_defined_for_both_panels():
    assert set(FORWARD_RETURN) == {"1d", "1w"}
