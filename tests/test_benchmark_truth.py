"""HG11-3 arrival-BBO execution slippage contract tests (synthetic, in-memory)."""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.benchmark_truth import (
    BENCHMARK_DEFINITION_ARRIVAL_BBO,
    BENCHMARK_MAX_AGE_MS,
    BENCHMARK_SIDE_ASK,
    BENCHMARK_SIDE_BID,
    LEG_ENTRY,
    LEG_EXIT,
    REASON_ARRIVAL_TS_MISSING,
    REASON_BINDING_MISSING,
    REASON_CROSSED_QUOTE,
    REASON_DOUBLE_COUNTED,
    REASON_FILL_PRICE_INVALID,
    REASON_FUTURE_BENCHMARK,
    REASON_NON_POSITIVE_QUOTE,
    REASON_NOT_MARKET_DATA,
    REASON_OBSERVATION_MALFORMED,
    REASON_OBSERVATION_MISSING,
    REASON_OBSERVATION_REUSED,
    REASON_SIDE_INVALID,
    REASON_STALE_BENCHMARK,
    REASON_WRONG_DEFINITION,
    REASON_WRONG_SYMBOL,
    REASON_WRONG_VENUE,
    STATUS_ATTRIBUTED,
    STATUS_UNKNOWN,
    BenchmarkObservation,
    FillBenchmarkBinding,
    arrival_benchmark_side,
    benchmark_capture_status,
    detect_reused_observations,
    double_count_reasons,
    execution_slippage_bps,
    lifecycle_execution_slippage,
)

VENUE = "binance_usdm"
SYMBOL = "BTC/USDT"
ARRIVAL = "2026-09-19T00:00:00.000000Z"
OBSERVED = "2026-09-19T00:00:00.000000Z"


def _observation(
    *,
    bid: str = "100.0",
    ask: str = "100.2",
    observed: str = OBSERVED,
    symbol: str = SYMBOL,
    venue: str = VENUE,
    definition: str = BENCHMARK_DEFINITION_ARRIVAL_BBO,
    source_class: str = "MARKET_DATA",
    observation_id: str = "obs-1",
) -> BenchmarkObservation:
    return BenchmarkObservation(
        observation_id=observation_id,
        symbol=symbol,
        venue=venue,
        observed_at_utc=observed,
        bid=Decimal(bid),
        ask=Decimal(ask),
        benchmark_definition=definition,
        source="fixture-bbo",
        source_class=source_class,
    )


def _binding(
    *,
    side: str,
    leg_role: str,
    arrival: str = ARRIVAL,
    observation_id: str = "obs-1",
    fill_id: str = "fill-1",
    symbol: str = SYMBOL,
    venue: str = VENUE,
    definition: str = BENCHMARK_DEFINITION_ARRIVAL_BBO,
) -> FillBenchmarkBinding:
    return FillBenchmarkBinding(
        fill_id=fill_id,
        symbol=symbol,
        venue=venue,
        side=side,
        leg_role=leg_role,
        arrival_ts_utc=arrival,
        observation_id=observation_id,
        benchmark_definition=definition,
    )


# ---------------------------------------------------------------------------
# DIRECTIONAL SEMANTICS (approved formulas)
# ---------------------------------------------------------------------------


def test_directional_benchmark_side_table() -> None:
    assert arrival_benchmark_side(side="long", leg_role=LEG_ENTRY) == BENCHMARK_SIDE_ASK
    assert arrival_benchmark_side(side="long", leg_role=LEG_EXIT) == BENCHMARK_SIDE_BID
    assert arrival_benchmark_side(side="short", leg_role=LEG_ENTRY) == BENCHMARK_SIDE_BID
    assert arrival_benchmark_side(side="short", leg_role=LEG_EXIT) == BENCHMARK_SIDE_ASK
    assert arrival_benchmark_side(side="flat", leg_role=LEG_ENTRY) is None
    assert arrival_benchmark_side(side="long", leg_role="MIDDLE") is None


def test_long_entry_paying_above_the_ask_is_adverse() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY),
        observation=_observation(),
    )
    assert result.status == STATUS_ATTRIBUTED
    assert result.benchmark_side == BENCHMARK_SIDE_ASK
    assert result.benchmark_price == Decimal("100.2")
    assert result.slippage_bps == pytest.approx(Decimal("29.94011976047904191616766467"), rel=1e-9)
    assert result.slippage_bps > 0


def test_long_entry_below_the_ask_is_favorable() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.0"),
        binding=_binding(side="long", leg_role=LEG_ENTRY),
        observation=_observation(),
    )
    assert result.slippage_bps < 0


def test_long_exit_selling_below_the_bid_is_adverse() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_EXIT,
        fill_price=Decimal("99.5"),
        binding=_binding(side="long", leg_role=LEG_EXIT),
        observation=_observation(),
    )
    assert result.benchmark_side == BENCHMARK_SIDE_BID
    assert result.slippage_bps == Decimal("50")
    assert result.slippage_bps > 0


def test_short_entry_selling_below_the_bid_is_adverse() -> None:
    result = execution_slippage_bps(
        side="short",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("99.0"),
        binding=_binding(side="short", leg_role=LEG_ENTRY),
        observation=_observation(),
    )
    assert result.benchmark_side == BENCHMARK_SIDE_BID
    assert result.slippage_bps == Decimal("100")


def test_short_exit_buying_above_the_ask_is_adverse() -> None:
    result = execution_slippage_bps(
        side="short",
        leg_role=LEG_EXIT,
        fill_price=Decimal("100.7"),
        binding=_binding(side="short", leg_role=LEG_EXIT),
        observation=_observation(),
    )
    assert result.benchmark_side == BENCHMARK_SIDE_ASK
    assert result.slippage_bps == pytest.approx(Decimal("49.90019960079840319361277445"), rel=1e-9)


def test_sign_convention_is_never_absolute_value() -> None:
    favourable = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("99.8"),
        binding=_binding(side="long", leg_role=LEG_ENTRY),
        observation=_observation(),
    )
    adverse = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.7"),
        binding=_binding(side="long", leg_role=LEG_ENTRY),
        observation=_observation(),
    )
    assert favourable.slippage_bps is not None and adverse.slippage_bps is not None
    assert favourable.slippage_bps < 0 < adverse.slippage_bps
    assert abs(favourable.slippage_bps) != abs(adverse.slippage_bps)


# ---------------------------------------------------------------------------
# FAIL-CLOSED BENCHMARK VALIDATION
# ---------------------------------------------------------------------------


def test_missing_benchmark_is_unknown_never_zero() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY),
        observation=None,
    )
    assert result.status == STATUS_UNKNOWN
    assert result.slippage_bps is None
    assert REASON_OBSERVATION_MISSING in result.reasons


def test_missing_binding_is_unknown() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=None,
        observation=_observation(),
    )
    assert result.status == STATUS_UNKNOWN
    assert REASON_BINDING_MISSING in result.reasons


def test_future_benchmark_is_rejected() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY, arrival="2026-09-19T00:00:00.000000Z"),
        observation=_observation(observed="2026-09-19T00:00:01.000000Z"),
    )
    assert result.status == STATUS_UNKNOWN
    assert REASON_FUTURE_BENCHMARK in result.reasons


def test_stale_benchmark_is_rejected() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY, arrival="2026-09-19T00:00:05.000000Z"),
        observation=_observation(observed=OBSERVED),
    )
    assert result.status == STATUS_UNKNOWN
    assert REASON_STALE_BENCHMARK in result.reasons
    assert BENCHMARK_MAX_AGE_MS == 1000


def test_quote_at_the_staleness_boundary_is_accepted() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY, arrival="2026-09-19T00:00:01.000000Z"),
        observation=_observation(observed=OBSERVED),
    )
    assert result.status == STATUS_ATTRIBUTED


@pytest.mark.parametrize(
    "observation, expected",
    [
        (_observation(symbol="ETH/USDT"), REASON_WRONG_SYMBOL),
        (_observation(venue="gate_usdt"), REASON_WRONG_VENUE),
        (_observation(bid="100.5", ask="100.2"), REASON_CROSSED_QUOTE),
        (_observation(bid="0", ask="100.2"), REASON_NON_POSITIVE_QUOTE),
        (_observation(bid="-1", ask="100.2"), REASON_NON_POSITIVE_QUOTE),
        (_observation(ask="0"), REASON_NON_POSITIVE_QUOTE),
        (_observation(definition="TICKER_LAST"), REASON_WRONG_DEFINITION),
        (_observation(source_class="ACCOUNTING_TRUTH"), REASON_NOT_MARKET_DATA),
        (_observation(observed="not-a-time"), REASON_OBSERVATION_MALFORMED),
    ],
)
def test_invalid_observations_fail_closed(observation, expected) -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY),
        observation=observation,
    )
    assert result.status == STATUS_UNKNOWN
    assert result.slippage_bps is None
    assert any(reason == expected or reason.startswith(expected) for reason in result.reasons)


def test_invalid_binding_definition_and_arrival_are_rejected() -> None:
    wrong_definition = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY, definition="OHLCV_CLOSE"),
        observation=_observation(),
    )
    assert REASON_WRONG_DEFINITION in wrong_definition.reasons
    missing_arrival = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY, arrival=""),
        observation=_observation(),
    )
    assert REASON_ARRIVAL_TS_MISSING in missing_arrival.reasons


@pytest.mark.parametrize("bad", [None, Decimal("0"), Decimal("-1"), Decimal("NaN")])
def test_invalid_fill_price_fails_closed(bad) -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=bad,
        binding=_binding(side="long", leg_role=LEG_ENTRY),
        observation=_observation(),
    )
    assert result.status == STATUS_UNKNOWN
    assert REASON_FILL_PRICE_INVALID in result.reasons


def test_invalid_side_or_leg_is_rejected() -> None:
    result = execution_slippage_bps(
        side="long",
        leg_role="MIDDLE",
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role="MIDDLE"),
        observation=_observation(),
    )
    assert REASON_SIDE_INVALID in result.reasons


# ---------------------------------------------------------------------------
# LIFECYCLE AGGREGATION / DOUBLE COUNTING / REUSE
# ---------------------------------------------------------------------------


def test_lifecycle_slippage_requires_both_legs() -> None:
    entry = execution_slippage_bps(
        side="long",
        leg_role=LEG_ENTRY,
        fill_price=Decimal("100.5"),
        binding=_binding(side="long", leg_role=LEG_ENTRY),
        observation=_observation(),
    )
    exit_ = execution_slippage_bps(
        side="long",
        leg_role=LEG_EXIT,
        fill_price=Decimal("99.5"),
        binding=_binding(side="long", leg_role=LEG_EXIT, observation_id="obs-2"),
        observation=_observation(observation_id="obs-2"),
    )
    assert lifecycle_execution_slippage(entry, exit_) == entry.slippage_bps + exit_.slippage_bps
    unknown_exit = execution_slippage_bps(
        side="long",
        leg_role=LEG_EXIT,
        fill_price=Decimal("99.5"),
        binding=_binding(side="long", leg_role=LEG_EXIT),
        observation=None,
    )
    assert lifecycle_execution_slippage(entry, unknown_exit) is None
    assert lifecycle_execution_slippage(entry, None) is None
    assert lifecycle_execution_slippage(None, None) is None


def test_double_counting_with_spread_or_impact_is_flagged() -> None:
    assert double_count_reasons(["execution_slippage", "spread_assumption"]) != ()
    assert double_count_reasons(["execution_slippage", "market_impact_estimate"]) != ()
    assert double_count_reasons(["execution_slippage", "spread_market_data"]) != ()
    assert double_count_reasons(["execution_slippage", "execution_fee"]) == ()
    assert double_count_reasons(["spread_assumption", "market_impact_estimate"]) == ()
    reasons = double_count_reasons(["execution_slippage", "spread_assumption"])
    assert reasons[0].startswith(REASON_DOUBLE_COUNTED)


def test_benchmark_reuse_across_fills_is_detected() -> None:
    shared = (
        _binding(side="long", leg_role=LEG_ENTRY, fill_id="f1", observation_id="obs-x"),
        _binding(side="long", leg_role=LEG_EXIT, fill_id="f2", observation_id="obs-x"),
    )
    assert detect_reused_observations(shared) == (f"{REASON_OBSERVATION_REUSED}:obs-x",)
    distinct = (
        _binding(side="long", leg_role=LEG_ENTRY, fill_id="f1", observation_id="obs-1"),
        _binding(side="long", leg_role=LEG_EXIT, fill_id="f2", observation_id="obs-2"),
    )
    assert detect_reused_observations(distinct) == ()


def test_capture_status_reports_not_available() -> None:
    status = benchmark_capture_status()
    assert status["definition"] == BENCHMARK_DEFINITION_ARRIVAL_BBO
    assert status["observations_available"] is False
    assert status["contains"] == ["SPREAD", "MARKET_IMPACT"]
    assert {item["id"] for item in status["deferred"]} == {
        "ARRIVAL_BBO_COLLECTOR",
        "EXECUTION_PATH_ARRIVAL_CAPTURE",
    }


def test_module_imports_no_execution_or_collector_module() -> None:
    module = importlib.import_module("sigforge.application.benchmark_truth")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = (
        "layer5_execution",
        "secrets",
        "ccxt",
        "httpx",
        "requests",
        "evidence_package",
        "research_certification",
        "qualification",
        "layer7_evolution.ledger",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []
