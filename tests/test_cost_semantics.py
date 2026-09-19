"""HG-11 cost semantics / lifecycle cost attribution tests.

Every fixture here is synthetic and in-memory. No production evidence,
artifact, ledger row or execution side effect is created.
"""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.cost_semantics import (
    AVAILABILITY_AVAILABLE,
    AVAILABILITY_MODEL_ONLY,
    AVAILABILITY_NOT_AVAILABLE,
    AUTHORITATIVE_SOURCE_CLASSES,
    COST_SEMANTICS_REGISTRY,
    HUMAN_GATE_ITEMS,
    PLANE_CERTIFICATION_GRADE,
    PLANE_ECONOMIC_SAMPLE,
    PLANE_RESEARCH,
    PLANE_TCA,
    PLANES,
    REASON_AGGREGATE_NOT_ALLOCATABLE,
    REASON_COMPONENT_UNREGISTERED,
    REASON_DOUBLE_COUNTED,
    REASON_NOT_AVAILABLE,
    REASON_NOT_LIFECYCLE_BOUND,
    REASON_PLANE_NOT_PERMITTED,
    REASON_REQUIRED_COMPONENT_MISSING,
    REASON_SOURCE_CLASS_NOT_AUTHORITATIVE,
    REASON_UNIT_MISMATCH,
    REASON_UNKNOWN_NOT_ZERO,
    REQUIRED_ECONOMIC_SAMPLE_COMPONENTS,
    SOURCE_ACCOUNTING_TRUTH,
    SOURCE_CLASSES,
    SOURCE_CONSERVATIVE_MODEL,
    SOURCE_DERIVED,
    SOURCE_EXECUTION_TRUTH,
    SOURCE_MARKET_DATA,
    CostComponentValue,
    certification_eligible_components,
    economic_sample_cost_requirements,
    lookup,
    measured_cost_availability,
    validate_cost_attribution,
)
from sigforge.layer7_evolution.alpha.canonical_cost import (
    LegExecution,
    realized_round_trip_cost,
)
from sigforge.layer7_evolution.alpha.evidence_pipeline import conservative_tca
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_CONSERVATIVE_TCA_BPS,
    PRODUCTION_MIN_EDGE_BPS,
)
from sigforge.layer7_evolution.research.validation import (
    base_round_trip_cost_bps,
    default_trading_cost_bps,
)

LIFECYCLE = "economic_sample_ref:synthetic-1"


# ---------------------------------------------------------------------------
# REGISTRY: the four audited numbers must match the code they cite
# ---------------------------------------------------------------------------


def test_registry_is_well_formed() -> None:
    names = [entry.name for entry in COST_SEMANTICS_REGISTRY]
    assert len(names) == len(set(names))
    for entry in COST_SEMANTICS_REGISTRY:
        assert entry.source_class in SOURCE_CLASSES
        assert entry.planes and all(plane in PLANES for plane in entry.planes)
        assert entry.definition.strip() and entry.producer_ref.strip()
        for sub in entry.sub_components:
            assert lookup(sub) is not None, sub


def test_18_1_bps_is_the_research_base_round_trip_cost() -> None:
    assert base_round_trip_cost_bps() == pytest.approx(18.1)
    entry = lookup("research_cost_18_1")
    assert entry is not None
    assert entry.source_class == SOURCE_CONSERVATIVE_MODEL
    assert entry.all_in is True
    # 2 x (5 fee + 2 spread + 2 slippage) + 0.1 precision
    assert 2 * (5 + 2 + 2) + 0.1 == pytest.approx(18.1)


def test_18_9_bps_is_base_plus_h6_funding_not_a_constant() -> None:
    assert default_trading_cost_bps(6) == pytest.approx(18.85)
    assert default_trading_cost_bps(12) == pytest.approx(19.6)
    assert default_trading_cost_bps(24) == pytest.approx(21.1)
    entry = lookup("research_cost_18_9")
    assert entry is not None
    assert "18.85" in entry.definition
    assert entry.all_in is True


def test_17_bps_is_the_production_conservative_tca() -> None:
    tca = conservative_tca(notional_usdt=5.28)
    assert tca["conservative_total_cost_bps"] == pytest.approx(
        PRODUCTION_CONSERVATIVE_TCA_BPS
    )
    assert tca["components"] == {
        "fee_bps": 10.0,
        "spread_bps": 1.5,
        "slippage_bps": 3.0,
        "funding_bps": 1.5,
        "impact_bps": 0.5,
        "precision_bps": 0.5,
    }
    entry = lookup("tca_production_conservative")
    assert entry is not None
    assert entry.source_class == SOURCE_CONSERVATIVE_MODEL
    assert entry.authority.startswith("conservative_estimate")


def test_22_bps_is_tca_plus_the_statistical_buffer_not_a_cost() -> None:
    assert PRODUCTION_MIN_EDGE_BPS == pytest.approx(22.0)
    assert PRODUCTION_MIN_EDGE_BPS - PRODUCTION_CONSERVATIVE_TCA_BPS == pytest.approx(5.0)
    entry = lookup("production_min_edge_22")
    assert entry is not None
    assert entry.source_class == SOURCE_DERIVED
    assert entry.certification_eligible is False
    assert "threshold" in entry.authority


def test_14_bps_is_the_rg05_research_contract() -> None:
    entry = lookup("research_cost_14")
    assert entry is not None
    assert entry.source_class == SOURCE_CONSERVATIVE_MODEL
    assert entry.availability == AVAILABILITY_MODEL_ONLY
    assert "rg05" in entry.producer_ref
    # the frozen fractional contract value is 0.0014 == 14 bps
    assert Decimal("0.0014") * Decimal("10000") == Decimal("14")


# ---------------------------------------------------------------------------
# SOURCE CLASSES / AUTHORITY
# ---------------------------------------------------------------------------


def test_measured_costs_are_execution_or_accounting_truth() -> None:
    eligible = {entry.name for entry in certification_eligible_components()}
    assert eligible == {
        "execution_fee",
        "realized_funding_cash_flow",
        "execution_slippage",
    }
    for entry in certification_eligible_components():
        assert entry.source_class in AUTHORITATIVE_SOURCE_CLASSES


def test_market_data_and_models_are_never_measured_costs() -> None:
    for name in ("funding_rate", "spread_market_data"):
        entry = lookup(name)
        assert entry is not None and entry.source_class == SOURCE_MARKET_DATA
        assert entry.certification_eligible is False
    for name in (
        "taker_fee_assumption",
        "spread_assumption",
        "market_impact_estimate",
        "tca_production_conservative",
        "research_cost_18_1",
        "research_cost_18_9",
        "research_cost_14",
    ):
        entry = lookup(name)
        assert entry is not None
        assert entry.source_class == SOURCE_CONSERVATIVE_MODEL
        assert entry.certification_eligible is False


def test_measured_cost_availability_shows_the_real_gap() -> None:
    availability = measured_cost_availability()
    assert availability["execution_fee"] == AVAILABILITY_AVAILABLE
    assert availability["realized_funding_cash_flow"] == AVAILABILITY_NOT_AVAILABLE
    assert availability["execution_slippage"] == AVAILABILITY_NOT_AVAILABLE


def test_no_maker_fee_representation_exists() -> None:
    entry = lookup("maker_fee_assumption")
    assert entry is not None
    assert entry.producer_ref == "(no code representation)"
    assert entry.availability == AVAILABILITY_MODEL_ONLY


# ---------------------------------------------------------------------------
# NULL vs ZERO
# ---------------------------------------------------------------------------


def test_null_cost_is_unknown_and_never_zero() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("execution_fee", None)],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_TCA,
    )
    assert verdict.ok is False
    assert REASON_UNKNOWN_NOT_ZERO in verdict.blockers


def test_explicit_zero_passes_the_null_check() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("execution_fee", Decimal("0"))],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_TCA,
    )
    assert REASON_UNKNOWN_NOT_ZERO not in verdict.blockers


def test_unknown_component_name_is_rejected() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("slippage_guess", Decimal("1"))],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_TCA,
    )
    assert REASON_COMPONENT_UNREGISTERED in verdict.blockers


def test_unit_mismatch_is_rejected() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("execution_fee", Decimal("1"), unit="bps")],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_TCA,
    )
    assert REASON_UNIT_MISMATCH in verdict.blockers


# ---------------------------------------------------------------------------
# PLANE / SOURCE-CLASS ENFORCEMENT
# ---------------------------------------------------------------------------


def test_conservative_cost_cannot_enter_the_economic_sample_plane() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("tca_production_conservative", Decimal("17"))],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_ECONOMIC_SAMPLE,
    )
    assert verdict.ok is False
    assert REASON_SOURCE_CLASS_NOT_AUTHORITATIVE in verdict.blockers
    assert REASON_NOT_AVAILABLE in verdict.blockers
    assert REASON_PLANE_NOT_PERMITTED in verdict.blockers


def test_conservative_cost_is_allowed_in_the_research_plane() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("tca_production_conservative", Decimal("17"))],
        lifecycle_ref="research-run-ref",
        plane=PLANE_RESEARCH,
    )
    assert verdict.ok is True


def test_market_data_funding_rate_cannot_be_an_economic_sample_cost() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("funding_rate", Decimal("0.75"))],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_ECONOMIC_SAMPLE,
    )
    assert verdict.ok is False
    assert REASON_SOURCE_CLASS_NOT_AUTHORITATIVE in verdict.blockers
    assert REASON_PLANE_NOT_PERMITTED in verdict.blockers


def test_account_level_aggregate_cannot_be_allocated_to_a_lifecycle() -> None:
    verdict = validate_cost_attribution(
        [
            CostComponentValue(
                "execution_fee",
                Decimal("1"),
                allocation="account_aggregate",
            )
        ],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_TCA,
    )
    assert verdict.ok is False
    assert REASON_AGGREGATE_NOT_ALLOCATABLE in verdict.blockers


def test_attribution_requires_a_lifecycle_binding() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("execution_fee", Decimal("1"))],
        plane=PLANE_TCA,
    )
    assert verdict.ok is False
    assert REASON_NOT_LIFECYCLE_BOUND in verdict.blockers


def test_unknown_plane_is_rejected() -> None:
    verdict = validate_cost_attribution([], lifecycle_ref=LIFECYCLE, plane="MAGIC")
    assert verdict.ok is False
    assert REASON_PLANE_NOT_PERMITTED in verdict.blockers


# ---------------------------------------------------------------------------
# DOUBLE COUNTING
# ---------------------------------------------------------------------------


def test_all_in_cost_plus_its_sub_components_is_double_counted() -> None:
    verdict = validate_cost_attribution(
        [
            CostComponentValue("tca_production_conservative", Decimal("17")),
            CostComponentValue("taker_fee_assumption", Decimal("10")),
        ],
        lifecycle_ref="research-run-ref",
        plane=PLANE_TCA,
    )
    assert verdict.ok is False
    assert REASON_DOUBLE_COUNTED in verdict.blockers
    assert any(
        item.startswith(REASON_DOUBLE_COUNTED + ":tca_production_conservative")
        for item in verdict.detail
    )


def test_research_base_cost_plus_assumed_spread_is_double_counted() -> None:
    verdict = validate_cost_attribution(
        [
            CostComponentValue("research_cost_18_1", Decimal("18.1")),
            CostComponentValue("spread_assumption", Decimal("4")),
        ],
        lifecycle_ref="research-run-ref",
        plane=PLANE_RESEARCH,
    )
    assert verdict.ok is False
    assert REASON_DOUBLE_COUNTED in verdict.blockers


def test_derived_components_are_not_treated_as_double_counting() -> None:
    """net_pnl is derived from the costs; combining them is not a double count."""
    verdict = validate_cost_attribution(
        [
            CostComponentValue("execution_fee", Decimal("0.2")),
            CostComponentValue("net_pnl", Decimal("9.65"), unit="USDT"),
        ],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_TCA,
    )
    assert REASON_DOUBLE_COUNTED not in verdict.blockers


# ---------------------------------------------------------------------------
# TCA ARITHMETIC + REALIZED COST FAIL-CLOSED
# ---------------------------------------------------------------------------


def test_realized_round_trip_cost_stays_unknown_without_a_benchmark() -> None:
    entry = LegExecution(
        fill_price=Decimal("100"),
        benchmark_price=None,
        fee_usdt=Decimal("0.05"),
        notional_usdt=Decimal("100"),
    )
    exit_ = LegExecution(
        fill_price=Decimal("105"),
        benchmark_price=None,
        fee_usdt=Decimal("0.05"),
        notional_usdt=Decimal("105"),
    )
    cost = realized_round_trip_cost(
        entry, exit_, funding_bps=Decimal("0"), precision_bps=Decimal("0")
    )
    assert cost.fee_bps is not None
    assert cost.slippage_bps is None
    assert cost.spread_bps is None
    assert cost.impact_bps is None
    assert cost.total_bps is None  # fail-closed: an UNKNOWN total is not a number


def test_execution_slippage_uses_the_supplied_benchmark() -> None:
    leg = LegExecution(
        fill_price=Decimal("100.5"),
        benchmark_price=Decimal("100"),
        fee_usdt=Decimal("0.05"),
        notional_usdt=Decimal("100"),
    )
    assert leg.slippage_bps() == Decimal("50")
    assert leg.fee_bps() == Decimal("5")


# ---------------------------------------------------------------------------
# PRODUCER COST REQUIREMENTS / RECONCILIATION
# ---------------------------------------------------------------------------


def test_economic_sample_cost_requirements_are_not_met() -> None:
    requirements = economic_sample_cost_requirements()
    assert requirements["available"] is False
    assert requirements["unavailable"] == [
        "execution_slippage",
        "realized_funding_cash_flow",
    ]
    for name in REQUIRED_ECONOMIC_SAMPLE_COMPONENTS:
        assert name in requirements["required"]


def test_a_fully_declared_lifecycle_attribution_still_fails_on_availability() -> None:
    verdict = validate_cost_attribution(
        [
            CostComponentValue("execution_fee", Decimal("0.10"), unit="USDT"),
            CostComponentValue("realized_funding_cash_flow", Decimal("0"), unit="USDT"),
            CostComponentValue("execution_slippage", Decimal("0")),
        ],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_CERTIFICATION_GRADE,
    )
    assert verdict.ok is False
    # fee is available; funding and slippage are NOT - the precise blocker set
    assert REASON_NOT_AVAILABLE in verdict.blockers
    assert {
        item for item in verdict.detail if item.startswith(REASON_NOT_AVAILABLE + ":")
    } == {
        f"{REASON_NOT_AVAILABLE}:realized_funding_cash_flow:{AVAILABILITY_NOT_AVAILABLE}",
        f"{REASON_NOT_AVAILABLE}:execution_slippage:{AVAILABILITY_NOT_AVAILABLE}",
    }
    assert REASON_REQUIRED_COMPONENT_MISSING not in verdict.blockers


def test_missing_required_measured_components_are_reported() -> None:
    verdict = validate_cost_attribution(
        [CostComponentValue("execution_fee", Decimal("0.10"), unit="USDT")],
        lifecycle_ref=LIFECYCLE,
        plane=PLANE_ECONOMIC_SAMPLE,
    )
    missing = {
        item
        for item in verdict.detail
        if item.startswith(REASON_REQUIRED_COMPONENT_MISSING + ":")
    }
    assert missing == {
        f"{REASON_REQUIRED_COMPONENT_MISSING}:realized_funding_cash_flow",
        f"{REASON_REQUIRED_COMPONENT_MISSING}:execution_slippage",
    }


def test_reconciliation_precondition_is_a_human_gate_item_not_a_decision() -> None:
    ids = {item["id"] for item in HUMAN_GATE_ITEMS}
    assert "RECONCILIATION_PRECONDITION" in ids
    by_id = {item["id"]: item for item in HUMAN_GATE_ITEMS}
    for item in HUMAN_GATE_ITEMS:
        assert item["question"] and item["current_evidence"]
        assert item["status"].startswith("DECIDED")
    # all four HG-11 semantic questions are now decided by the Human Gate
    assert set(by_id) == {
        "RECONCILIATION_PRECONDITION",
        "REALIZED_FUNDING_SOURCE",
        "PER_LIFECYCLE_SLIPPAGE_BENCHMARK",
        "CONSERVATIVE_COST_IN_CERTIFICATION",
    }
    assert "HG11-1 Option B" in by_id["RECONCILIATION_PRECONDITION"]["status"]
    assert "HG11-2 Option A" in by_id["REALIZED_FUNDING_SOURCE"]["status"]
    assert "HG11-3 Option C" in by_id["PER_LIFECYCLE_SLIPPAGE_BENCHMARK"]["status"]
    assert "HG11-4 Option A" in by_id["CONSERVATIVE_COST_IN_CERTIFICATION"]["status"]
    # the decision is NOT silently encoded as a cost requirement
    assert "reconciliation" not in " ".join(REQUIRED_ECONOMIC_SAMPLE_COMPONENTS)
    assert all(
        "reconciliation" not in entry.name for entry in COST_SEMANTICS_REGISTRY
    )


# ---------------------------------------------------------------------------
# BOUNDARY / NO SIDE EFFECT
# ---------------------------------------------------------------------------


def test_module_imports_no_store_or_authority_module() -> None:
    module = importlib.import_module("sigforge.application.cost_semantics")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = (
        "ledger",
        "evidence_package",
        "research_certification",
        "qualification",
        "measured_edge",
        "layer5_execution",
        "repository",
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []


def test_validating_has_no_side_effect(tmp_path, monkeypatch) -> None:
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    verdict = validate_cost_attribution(
        [CostComponentValue("tca_production_conservative", Decimal("17"))],
        lifecycle_ref="research-run-ref",
        plane=PLANE_RESEARCH,
    )
    assert verdict.ok is True
    assert list(workdir.rglob("*")) == []
