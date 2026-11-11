"""Definitions of the research panel factors (read-only metadata; research only).

One row per factor of ``research_panels.FACTOR_IDS``: what it computes, from which inputs, over how many
days, and the rule for missing data. The text restates the docstrings of the modules that compute the
factors (``pit_price_panel``, ``index_panels``, ``research_panels``); those modules stay the source of the
numbers and are not imported for their logic here. A day ``ts`` (00:00 UTC) is always scored with data from
before ``ts`` only, and a missing input never becomes a zero.

The older 32-factor registry (``registry.py`` / ``catalog.py``) is a different, unused system.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from types import MappingProxyType
from typing import Any

_PRICE = "src/sigforge/layer2_factor/pit_price_panel.py"
_INDEX = "src/sigforge/layer2_factor/index_panels.py"
_RESEARCH = "src/sigforge/layer2_factor/research_panels.py"


@dataclass(frozen=True)
class ResearchFactorDefinition:
    factor_id: str
    family: str  # price | funding | derivative_metrics (weekly_discovery.FACTOR_FAMILY)
    formula: str
    inputs: tuple[str, ...]
    lookback_days: int  # the oldest day the value reads, counted back from ts
    min_data: str
    module: str


def _d(factor_id: str, family: str, formula: str, inputs: tuple[str, ...], lookback_days: int, min_data: str,
       module: str) -> ResearchFactorDefinition:
    return ResearchFactorDefinition(factor_id, family, formula, inputs, lookback_days, min_data, module)


_ALL_BARS = "every daily bar of the window exists; otherwise the symbol is skipped that day"
_RATIO = "at least 6 of the 7 days have a positive ratio"

_DEFINITIONS = (
    _d("ret_1d", "price", "close(t-1d) / close(t-2d) - 1", ("close",), 2, _ALL_BARS, _PRICE),
    _d("ret_7d", "price", "close(t-1d) / close(t-8d) - 1", ("close",), 8, _ALL_BARS, _PRICE),
    _d("ret_28d", "price", "close(t-1d) / close(t-29d) - 1", ("close",), 29, _ALL_BARS, _PRICE),
    _d("vol_28d", "price", "sample stdev of the 28 daily log returns ending at t-1d", ("close",), 29, _ALL_BARS,
       _PRICE),
    _d("size_qv90", "price", "ln( median daily quote volume over the 90 days before t )", ("quote_volume",), 90,
       "at least 95% of the 90 days have a positive quote volume", _INDEX),
    _d("amihud_28d", "price", "mean over the 28 days before t of |daily return| / quote volume",
       ("close", "quote_volume"), 29, "all 28 days have both bars and a quote volume", _INDEX),
    _d("funding_7d", "funding", "sum of the funding settlements in [t-7d, t)", ("funding_rate",), 7,
       "each of the 7 days has at least one settlement", _RESEARCH),
    _d("oi_chg_7d", "derivative_metrics", "ln( open interest value at the close of D-1 / at the close of D-8 )",
       ("open_interest_value",), 8, "both closes exist and are positive", _RESEARCH),
    _d("taker_ratio_7d", "derivative_metrics", "mean over D-7..D-1 of ln( taker buy / sell volume ratio )",
       ("taker_buy_sell_ratio",), 7, _RATIO, _RESEARCH),
    _d("long_short_7d", "derivative_metrics", "mean over D-7..D-1 of ln( account long / short ratio )",
       ("long_short_account_ratio",), 7, _RATIO, _RESEARCH),
    _d("toptrader_ls_7d", "derivative_metrics", "mean over D-7..D-1 of ln( top-trader position long / short ratio )",
       ("top_trader_position_ratio",), 7, _RATIO, _RESEARCH),
)

RESEARCH_FACTOR_DEFINITIONS: Mapping[str, ResearchFactorDefinition] = MappingProxyType(
    {d.factor_id: d for d in _DEFINITIONS})

# The forward return each panel pairs with a factor value (index_panels docstring).
FORWARD_RETURN: Mapping[str, str] = MappingProxyType({
    "1d": "the bar starting at t: close(t) / close(t-1d) - 1",
    "1w": "t = Mondays 00:00 UTC, held a week: close(t+6d) / close(t-1d) - 1, only when all seven bars exist",
})


def definition_row(factor_id: str) -> dict[str, Any] | None:
    """The definition as plain data (``inputs`` a list), or ``None`` for a factor the panels do not compute."""
    d = RESEARCH_FACTOR_DEFINITIONS.get(factor_id)
    if d is None:
        return None
    return {**asdict(d), "inputs": list(d.inputs)}
