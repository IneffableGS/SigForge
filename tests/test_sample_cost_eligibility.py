"""HG11 sample cost eligibility integration tests (synthetic, in-memory)."""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

from sigforge.application.benchmark_truth import (
    LEG_ENTRY,
    LEG_EXIT,
    BenchmarkObservation,
    FillBenchmarkBinding,
    execution_slippage_bps,
)
from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    SampleBinding,
    build_sample_from_fills,
    parse_execution_fill,
)
from sigforge.application.funding_truth import (
    RealizedFundingEvent,
    RealizedFundingSource,
    attribute_lifecycle_funding,
)
from sigforge.application.sample_cost_eligibility import (
    RECONCILIATION_BOUNDARY,
    REASON_FEE_NON_FINITE,
    REASON_FEE_UNKNOWN,
    REASON_FUNDING_UNKNOWN,
    REASON_NET_BPS_INCONSISTENT,
    REASON_NET_BPS_UNAVAILABLE,
    REASON_SAMPLE_NOT_COMPLETE,
    REASON_SLIPPAGE_UNKNOWN,
    STATUS_ELIGIBLE,
    STATUS_NOT_ELIGIBLE,
    STATUS_UNKNOWN,
    evaluate_sample_cost_eligibility,
    expected_net_bps,
    slippage_bps_to_usdt,
)
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
)

VENUE = "binance_usdm"
SYMBOL = "BTC/USDT"
LOCK = "a" * 64
ENTRY_TS = "2026-09-19T00:00:00.000000Z"
EXIT_TS = "2026-09-19T06:00:00.000000Z"
FEE_PER_LEG = Decimal("0.10")
DECLARED_SLIPPAGE_USDT = Decimal("0.100050")  # exactly 5 bps at the entry notional
DECLARED_FUNDING_USDT = Decimal("0.05")


def _binding() -> SampleBinding:
    dataset = DatasetIdentity(
        dataset_ref="fixture",
        lock_sha256=LOCK,
        files=(DatasetFileEntry(path="fixture.csv", sha256="b" * 64, bytes=1),),
    )
    mapping = HypothesisIdentity.from_record(
        HypothesisMappingRecord(
            research_unit_ref="RG-HG11-FIXTURE",
            lock_sha256=LOCK,
            research_hypothesis_ref="H",
            production_hypothesis_id="H01",
            effective_version="v1",
        )
    )
    return SampleBinding(
        research_unit_ref="RG-HG11-FIXTURE",
        lock_sha256=LOCK,
        dataset_identity_fingerprint=dataset.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=mapping.mapping_fingerprint,
    )


def _fill(fill_id: str, *, side: str, ts: str, price: str, fee: Decimal | None = FEE_PER_LEG):
    return parse_execution_fill(
        {
            "fill_id": fill_id,
            "symbol": SYMBOL,
            "side": side,
            "amount": "2",
            "price": price,
            "filled_at": ts,
            "fee_usdt": None if fee is None else str(fee),
        }
    )


def _sample(*, slippage: Decimal | None = DECLARED_SLIPPAGE_USDT, funding: Decimal | None = DECLARED_FUNDING_USDT):
    entry = _fill("e1", side="buy", ts=ENTRY_TS, price="100.05")
    exit_ = _fill("x1", side="sell", ts=EXIT_TS, price="105")
    kwargs = {}
    if slippage is not None:
        kwargs["slippage"] = slippage
    if funding is not None:
        kwargs["funding"] = funding
    return build_sample_from_fills(
        entry_fills=(entry,),
        exit_fills=(exit_,),
        binding=_binding(),
        **kwargs,
    )


def _observation(observation_id: str, *, bid: str, ask: str, observed: str) -> BenchmarkObservation:
    return BenchmarkObservation(
        observation_id=observation_id,
        symbol=SYMBOL,
        venue=VENUE,
        observed_at_utc=observed,
        bid=Decimal(bid),
        ask=Decimal(ask),
        source="fixture-bbo",
    )


def _slippage(*, leg_role: str, fill_price: str, observation_id: str, bid: str, ask: str, observed: str):
    return execution_slippage_bps(
        side="long",
        leg_role=leg_role,
        fill_price=Decimal(fill_price),
        binding=FillBenchmarkBinding(
            fill_id="e1" if leg_role == LEG_ENTRY else "x1",
            symbol=SYMBOL,
            venue=VENUE,
            side="long",
            leg_role=leg_role,
            arrival_ts_utc=observed,
            observation_id=observation_id,
        ),
        observation=_observation(observation_id, bid=bid, ask=ask, observed=observed),
    )


def _entry_slippage():
    return _slippage(leg_role=LEG_ENTRY, fill_price="100.05", observation_id="obs-e",
                     bid="99.99", ask="100", observed=ENTRY_TS)


def _exit_slippage():
    return _slippage(leg_role=LEG_EXIT, fill_price="105", observation_id="obs-x",
                     bid="105", ask="105.02", observed=EXIT_TS)


def _funding():
    source = RealizedFundingSource(
        source_ref="venue-income",
        venue=VENUE,
        coverage_start_utc="2026-09-01T00:00:00.000000Z",
        coverage_end_utc="2026-10-01T00:00:00.000000Z",
    )
    return attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        source=source,
        events=(
            RealizedFundingEvent(
                event_id="inc-1",
                symbol=SYMBOL,
                venue=VENUE,
                amount_usdt=Decimal("-0.05"),
                occurred_at_utc="2026-09-19T00:00:01.000000Z",
                source_ref="venue-income",
            ),
        ),
    )


# ---------------------------------------------------------------------------
# HAPPY PATH
# ---------------------------------------------------------------------------


def test_complete_sample_with_measured_costs_is_eligible() -> None:
    sample = _sample()
    verdict = evaluate_sample_cost_eligibility(
        sample=sample,
        fee_usdt=Decimal("0.20"),
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    assert verdict.status == STATUS_ELIGIBLE
    assert verdict.blockers == ()
    assert verdict.net_bps_from_costs == verdict.net_bps_sample
    assert verdict.net_bps_from_costs == Decimal(sample.net_bps)


def test_eligibility_never_mutates_the_sample() -> None:
    sample = _sample()
    before = (sample.state, sample.economic_sample_id, sample.net_bps, sample.fee)
    evaluate_sample_cost_eligibility(
        sample=sample,
        fee_usdt=Decimal("0.20"),
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    after = (sample.state, sample.economic_sample_id, sample.net_bps, sample.fee)
    assert before == after
    assert sample.state == "COMPLETE"


def test_declared_slippage_matches_the_measured_arrival_bbo() -> None:
    entry = _entry_slippage()
    exit_ = _exit_slippage()
    assert entry.slippage_bps == Decimal("5")
    assert exit_.slippage_bps == Decimal("0")
    measured_usdt = slippage_bps_to_usdt(
        slippage_bps=entry.slippage_bps + exit_.slippage_bps,
        entry_notional=Decimal("200.10"),
    )
    assert measured_usdt == DECLARED_SLIPPAGE_USDT


# ---------------------------------------------------------------------------
# FAIL-CLOSED COSTS
# ---------------------------------------------------------------------------


def test_missing_fee_is_unknown_never_zero() -> None:
    verdict = evaluate_sample_cost_eligibility(
        sample=_sample(),
        fee_usdt=None,
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    assert verdict.status == STATUS_UNKNOWN
    assert REASON_FEE_UNKNOWN in verdict.blockers
    assert REASON_NET_BPS_UNAVAILABLE in verdict.blockers


def test_non_finite_fee_is_rejected() -> None:
    verdict = evaluate_sample_cost_eligibility(
        sample=_sample(),
        fee_usdt=Decimal("NaN"),
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    assert REASON_FEE_NON_FINITE in verdict.blockers


def test_unavailable_funding_source_is_unknown() -> None:
    unknown_funding = attribute_lifecycle_funding(
        symbol=SYMBOL,
        venue=VENUE,
        entry_ts_utc=ENTRY_TS,
        exit_ts_utc=EXIT_TS,
        source=None,
    )
    verdict = evaluate_sample_cost_eligibility(
        sample=_sample(),
        fee_usdt=Decimal("0.20"),
        funding=unknown_funding,
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    assert verdict.status == STATUS_UNKNOWN
    assert REASON_FUNDING_UNKNOWN in verdict.blockers


def test_missing_benchmark_on_one_leg_is_unknown() -> None:
    verdict = evaluate_sample_cost_eligibility(
        sample=_sample(),
        fee_usdt=Decimal("0.20"),
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=None,
    )
    assert verdict.status == STATUS_UNKNOWN
    assert REASON_SLIPPAGE_UNKNOWN in verdict.blockers
    assert verdict.net_bps_from_costs is None


def test_zero_fee_is_an_explicit_value_not_an_unknown() -> None:
    zero_fee_sample = build_sample_from_fills(
        entry_fills=(_fill("e1", side="buy", ts=ENTRY_TS, price="100.05", fee=Decimal("0")),),
        exit_fills=(_fill("x1", side="sell", ts=EXIT_TS, price="105", fee=Decimal("0")),),
        binding=_binding(),
        slippage=DECLARED_SLIPPAGE_USDT,
        funding=DECLARED_FUNDING_USDT,
    )
    assert zero_fee_sample.fee == Decimal("0")
    verdict = evaluate_sample_cost_eligibility(
        sample=zero_fee_sample,
        fee_usdt=Decimal("0"),
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    assert REASON_FEE_UNKNOWN not in verdict.blockers
    assert verdict.status == STATUS_ELIGIBLE


def test_costs_that_do_not_reproduce_net_bps_are_rejected() -> None:
    verdict = evaluate_sample_cost_eligibility(
        sample=_sample(),
        fee_usdt=Decimal("0.10"),  # half the true per-lifecycle fee
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    assert verdict.status == STATUS_NOT_ELIGIBLE
    assert REASON_NET_BPS_INCONSISTENT in verdict.blockers
    assert verdict.net_bps_from_costs != verdict.net_bps_sample


def test_non_complete_sample_can_never_be_cost_eligible() -> None:
    entry = _fill("e1", side="buy", ts=ENTRY_TS, price="100.05")
    open_sample = build_sample_from_fills(
        entry_fills=(entry,),
        exit_fills=(),
        binding=_binding(),
        slippage=DECLARED_SLIPPAGE_USDT,
        funding=DECLARED_FUNDING_USDT,
    )
    assert open_sample.state == "EXCLUDE"
    verdict = evaluate_sample_cost_eligibility(
        sample=open_sample,
        fee_usdt=Decimal("0.10"),
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    assert verdict.status != STATUS_ELIGIBLE
    assert REASON_SAMPLE_NOT_COMPLETE in verdict.blockers


def test_conservative_feedback_component_is_double_counted() -> None:
    verdict = evaluate_sample_cost_eligibility(
        sample=_sample(),
        fee_usdt=Decimal("0.20"),
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
        feedback_components=("spread_assumption",),
    )
    assert verdict.status == STATUS_NOT_ELIGIBLE
    assert any(
        reason.startswith("COST_DOUBLE_COUNTED") for reason in verdict.blockers
    )


# ---------------------------------------------------------------------------
# UNIT HELPERS
# ---------------------------------------------------------------------------


def test_slippage_bps_to_usdt_conversion() -> None:
    assert slippage_bps_to_usdt(slippage_bps=Decimal("5"), entry_notional=Decimal("200")) == Decimal("0.1")
    assert slippage_bps_to_usdt(slippage_bps=Decimal("0"), entry_notional=Decimal("200")) == Decimal("0")
    assert slippage_bps_to_usdt(slippage_bps=None, entry_notional=Decimal("200")) is None
    assert slippage_bps_to_usdt(slippage_bps=Decimal("5"), entry_notional=None) is None
    assert slippage_bps_to_usdt(slippage_bps=Decimal("5"), entry_notional=Decimal("0")) is None


def test_expected_net_bps_matches_the_frozen_formula() -> None:
    assert expected_net_bps(
        gross_pnl=Decimal("10"),
        fee_usdt=Decimal("0.20"),
        slippage_usdt=Decimal("0.10"),
        funding_cost_usdt=Decimal("0.05"),
        entry_notional=Decimal("200"),
    ) == Decimal("482.500000")
    assert expected_net_bps(
        gross_pnl=None,
        fee_usdt=Decimal("0.20"),
        slippage_usdt=Decimal("0.10"),
        funding_cost_usdt=Decimal("0.05"),
        entry_notional=Decimal("200"),
    ) is None
    assert expected_net_bps(
        gross_pnl=Decimal("10"),
        fee_usdt=Decimal("0"),
        slippage_usdt=Decimal("0"),
        funding_cost_usdt=Decimal("0"),
        entry_notional=Decimal("200"),
    ) == Decimal("500.000000")
    assert expected_net_bps(
        gross_pnl=Decimal("10"),
        fee_usdt=Decimal("0"),
        slippage_usdt=Decimal("0"),
        funding_cost_usdt=Decimal("0"),
        entry_notional=Decimal("0"),
    ) is None


# ---------------------------------------------------------------------------
# BOUNDARY
# ---------------------------------------------------------------------------


def test_module_imports_no_authority_or_execution_module() -> None:
    module = importlib.import_module("sigforge.application.sample_cost_eligibility")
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
        "evidence_package",
        "research_certification",
        "qualification",
        "measured_edge",
        "repository",
        "layer7_evolution.ledger",
        "certification_decision",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []


def test_evaluating_eligibility_has_no_side_effect(tmp_path, monkeypatch) -> None:
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    verdict = evaluate_sample_cost_eligibility(
        sample=_sample(),
        fee_usdt=Decimal("0.20"),
        funding=_funding(),
        slippage_entry=_entry_slippage(),
        slippage_exit=_exit_slippage(),
    )
    assert verdict.status == STATUS_ELIGIBLE
    assert list(workdir.rglob("*")) == []


# ---------------------------------------------------------------------------
# HG11-1 Option B BOUNDARY
# ---------------------------------------------------------------------------


def test_reconciliation_boundary_declares_option_b() -> None:
    assert RECONCILIATION_BOUNDARY["decision"].startswith("HG11-1 Option B")
    assert RECONCILIATION_BOUNDARY["plane"] == "TRADING_SAFETY"
    for key in (
        "economic_sample_state_input",
        "economic_sample_identity_input",
        "canonical_economic_binding_input",
        "certification_criterion",
        "lifecycle_level_reconciliation_available",
        "metadata_is_identity",
    ):
        assert RECONCILIATION_BOUNDARY[key] is False
    assert RECONCILIATION_BOUNDARY["metadata_may_record_status"] is True


def test_eligibility_verdict_has_no_reconciliation_input() -> None:
    import inspect

    signature = inspect.signature(evaluate_sample_cost_eligibility)
    assert "reconciliation" not in " ".join(signature.parameters).lower()
    assert not any(
        "recon" in name.lower() for name in signature.parameters
    )
