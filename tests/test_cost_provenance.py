"""HG11-4 cost provenance boundary tests (synthetic, in-memory)."""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

from sigforge.application.cost_provenance import (
    CERTIFICATION_ELIGIBLE_SOURCE_CLASSES,
    REQUIRED_MEASURED_COMPONENTS,
    REQUIRED_SOURCE_CLASS,
    REASON_COMPONENT_NOT_MEASURED,
    REASON_COMPONENT_UNKNOWN,
    REASON_DERIVED_CYCLE,
    REASON_DERIVED_INPUT_NOT_ELIGIBLE,
    REASON_DERIVED_INPUTS_MISSING,
    REASON_DOUBLE_COUNTED,
    REASON_PLANE_FORBIDDEN,
    REASON_REQUIRED_MEASURED_MISSING,
    REASON_SOURCE_CLASS_INVALID,
    CostComponentProvenance,
    certification_grade_cost_requirements,
    conservative_cost_semantics_report,
    evaluate_certification_cost_provenance,
    is_source_class_allowed,
    plane_permissions,
)
from sigforge.application.cost_semantics import (
    PLANE_CERTIFICATION_GRADE,
    PLANE_ECONOMIC_SAMPLE,
    PLANE_RESEARCH,
    PLANE_TCA,
    SOURCE_ACCOUNTING_TRUTH,
    SOURCE_CONSERVATIVE_MODEL,
    SOURCE_DERIVED,
    SOURCE_EXECUTION_TRUTH,
    SOURCE_MARKET_DATA,
)

LIFECYCLE = "economic_sample_ref:synthetic-cost-prov"


def _component(name: str, source_class: str, value: str | None = "1.0", **overrides):
    base = dict(
        name=name,
        source_class=source_class,
        value_usdt_or_bps=None if value is None else Decimal(value),
        unit="bps",
        lifecycle_ref=LIFECYCLE,
    )
    base.update(overrides)
    return CostComponentProvenance(**base)


def _measured_triplet() -> list[CostComponentProvenance]:
    return [
        _component("execution_fee", SOURCE_EXECUTION_TRUTH, unit="USDT"),
        _component("realized_funding_cash_flow", SOURCE_ACCOUNTING_TRUTH, unit="USDT"),
        _component("execution_slippage", SOURCE_EXECUTION_TRUTH),
    ]


# ---------------------------------------------------------------------------
# PLANE MATRIX
# ---------------------------------------------------------------------------


def test_plane_matrix_blocks_models_and_market_data_from_measured_planes() -> None:
    assert is_source_class_allowed(SOURCE_EXECUTION_TRUTH, PLANE_CERTIFICATION_GRADE)
    assert is_source_class_allowed(SOURCE_ACCOUNTING_TRUTH, PLANE_CERTIFICATION_GRADE)
    for source_class in (SOURCE_MARKET_DATA, SOURCE_CONSERVATIVE_MODEL, SOURCE_DERIVED):
        assert is_source_class_allowed(source_class, PLANE_RESEARCH) is True
        assert is_source_class_allowed(source_class, PLANE_TCA) is True
        assert is_source_class_allowed(source_class, PLANE_ECONOMIC_SAMPLE) is False
        assert is_source_class_allowed(source_class, PLANE_CERTIFICATION_GRADE) is False
    matrix = plane_permissions()
    assert set(matrix) == {
        SOURCE_EXECUTION_TRUTH,
        SOURCE_ACCOUNTING_TRUTH,
        SOURCE_MARKET_DATA,
        SOURCE_DERIVED,
        SOURCE_CONSERVATIVE_MODEL,
    }


def test_certification_eligible_classes_are_exactly_the_measured_ones() -> None:
    assert CERTIFICATION_ELIGIBLE_SOURCE_CLASSES == (
        SOURCE_EXECUTION_TRUTH,
        SOURCE_ACCOUNTING_TRUTH,
    )


# ---------------------------------------------------------------------------
# MEASURED PROVENANCE
# ---------------------------------------------------------------------------


def test_complete_measured_provenance_is_eligible() -> None:
    verdict = evaluate_certification_cost_provenance(_measured_triplet())
    assert verdict.ok is True
    assert verdict.blockers == ()
    assert verdict.eligible_components == (
        "execution_fee",
        "execution_slippage",
        "realized_funding_cash_flow",
    )


def test_required_measured_components_are_reported_by_name() -> None:
    verdict = evaluate_certification_cost_provenance(
        [_component("execution_fee", SOURCE_EXECUTION_TRUTH)]
    )
    assert verdict.ok is False
    missing = {
        item.split(":", 1)[1]
        for item in verdict.detail
        if item.startswith(REASON_REQUIRED_MEASURED_MISSING + ":")
    }
    assert missing == {"realized_funding_cash_flow", "execution_slippage"}
    assert REASON_REQUIRED_MEASURED_MISSING in verdict.blockers


def test_requirements_declare_the_expected_source_classes() -> None:
    requirements = certification_grade_cost_requirements()
    assert requirements["required"] == {
        "execution_fee": SOURCE_EXECUTION_TRUTH,
        "realized_funding_cash_flow": SOURCE_ACCOUNTING_TRUTH,
        "execution_slippage": SOURCE_EXECUTION_TRUTH,
    }
    assert REQUIRED_MEASURED_COMPONENTS == tuple(requirements["required"])
    assert REQUIRED_SOURCE_CLASS["realized_funding_cash_flow"] == SOURCE_ACCOUNTING_TRUTH


# ---------------------------------------------------------------------------
# CONSERVATIVE / MARKET DATA EXCLUSION (Option A)
# ---------------------------------------------------------------------------


def test_conservative_tca_can_never_be_a_measured_certification_cost() -> None:
    components = _measured_triplet()
    components.append(_component("tca_production_conservative", SOURCE_CONSERVATIVE_MODEL, "17"))
    verdict = evaluate_certification_cost_provenance(components)
    assert verdict.ok is False
    assert REASON_COMPONENT_NOT_MEASURED in verdict.blockers
    assert REASON_PLANE_FORBIDDEN in verdict.blockers
    assert "tca_production_conservative" not in verdict.eligible_components


def test_market_data_funding_rate_can_never_be_measured_funding() -> None:
    components = [
        component for component in _measured_triplet()
        if component.name != "realized_funding_cash_flow"
    ]
    components.append(_component("funding_rate", SOURCE_MARKET_DATA, "0.75"))
    verdict = evaluate_certification_cost_provenance(components)
    assert verdict.ok is False
    assert REASON_COMPONENT_NOT_MEASURED in verdict.blockers
    assert REASON_PLANE_FORBIDDEN in verdict.blockers


def test_conservative_costs_remain_allowed_in_research_and_tca() -> None:
    verdict = evaluate_certification_cost_provenance(
        [_component("tca_production_conservative", SOURCE_CONSERVATIVE_MODEL, "17")],
        plane=PLANE_TCA,
        require_measured_components=False,
    )
    assert verdict.ok is True
    research = evaluate_certification_cost_provenance(
        [_component("research_cost_18_1", SOURCE_CONSERVATIVE_MODEL, "18.1")],
        plane=PLANE_RESEARCH,
        require_measured_components=False,
    )
    assert research.ok is True


def test_conservative_semantics_report_matches_option_a() -> None:
    report = conservative_cost_semantics_report()
    assert report["option"] == "A"
    assert report["conservative_cost_is_measured_certification_cost"] is False
    assert report["threshold_is_a_cost"] is False
    for name in (
        "research_cost_14",
        "tca_production_conservative",
        "research_cost_18_1",
        "research_cost_18_9",
        "production_min_edge_22",
    ):
        entry = report["entries"][name]
        assert entry["registered"] is True
        assert entry["certification_eligible"] is False
        assert PLANE_CERTIFICATION_GRADE not in entry["planes"] or name == (
            "production_min_edge_22"
        )


# ---------------------------------------------------------------------------
# DERIVED ELIGIBILITY
# ---------------------------------------------------------------------------


def test_derived_from_measured_inputs_is_eligible_but_incomplete_alone() -> None:
    components = _measured_triplet()
    components.append(
        _component(
            "net_pnl",
            SOURCE_DERIVED,
            "9.65",
            unit="USDT",
            derived_from=(
                "execution_fee",
                "realized_funding_cash_flow",
                "execution_slippage",
            ),
        )
    )
    verdict = evaluate_certification_cost_provenance(components)
    assert verdict.ok is True


def test_derived_from_a_conservative_input_is_not_eligible() -> None:
    components = _measured_triplet()
    components.append(_component("tca_production_conservative", SOURCE_CONSERVATIVE_MODEL, "17"))
    components.append(
        _component(
            "net_edge_bps",
            SOURCE_DERIVED,
            "5.0",
            derived_from=("execution_fee", "tca_production_conservative"),
        )
    )
    verdict = evaluate_certification_cost_provenance(components)
    assert verdict.ok is False
    assert REASON_DERIVED_INPUT_NOT_ELIGIBLE in verdict.blockers


def test_derived_without_declared_inputs_is_not_eligible() -> None:
    components = _measured_triplet()
    components.append(_component("net_pnl", SOURCE_DERIVED, "9.65", unit="USDT"))
    verdict = evaluate_certification_cost_provenance(components)
    assert verdict.ok is False
    assert REASON_DERIVED_INPUTS_MISSING in verdict.blockers


def test_derived_reference_cycle_is_detected() -> None:
    components = _measured_triplet()
    components.append(_component("a", SOURCE_DERIVED, "1", derived_from=("b",)))
    components.append(_component("b", SOURCE_DERIVED, "1", derived_from=("a",)))
    verdict = evaluate_certification_cost_provenance(components)
    assert verdict.ok is False
    assert REASON_DERIVED_CYCLE in verdict.blockers


# ---------------------------------------------------------------------------
# UNKNOWN vs ZERO / DOUBLE COUNT / INVALID CLASS
# ---------------------------------------------------------------------------


def test_unknown_component_value_is_rejected_and_explicit_zero_is_allowed() -> None:
    unknown = _measured_triplet()
    unknown[0] = _component("execution_fee", SOURCE_EXECUTION_TRUTH, None, unit="USDT")
    verdict = evaluate_certification_cost_provenance(unknown)
    assert REASON_COMPONENT_UNKNOWN in verdict.blockers

    zero = _measured_triplet()
    zero[0] = _component("execution_fee", SOURCE_EXECUTION_TRUTH, "0", unit="USDT")
    assert evaluate_certification_cost_provenance(zero).ok is True


def test_unknown_source_class_is_rejected() -> None:
    components = _measured_triplet()
    components[0] = _component("execution_fee", "SOMETHING_ELSE")
    verdict = evaluate_certification_cost_provenance(components)
    assert REASON_SOURCE_CLASS_INVALID in verdict.blockers


def test_arrival_slippage_plus_spread_or_impact_is_double_counted() -> None:
    components = _measured_triplet()
    components.append(_component("spread_assumption", SOURCE_CONSERVATIVE_MODEL, "4"))
    verdict = evaluate_certification_cost_provenance(components)
    assert REASON_DOUBLE_COUNTED in verdict.blockers
    assert any(item.startswith("COST_DOUBLE_COUNTED") for item in verdict.detail)


def test_measured_costs_without_slippage_do_not_trigger_double_count() -> None:
    components = [
        _component("execution_fee", SOURCE_EXECUTION_TRUTH, unit="USDT"),
        _component("realized_funding_cash_flow", SOURCE_ACCOUNTING_TRUTH, unit="USDT"),
        _component("execution_slippage", SOURCE_EXECUTION_TRUTH),
        _component("execution_fee_ratio", SOURCE_DERIVED, "0.05",
                   derived_from=("execution_fee",)),
    ]
    verdict = evaluate_certification_cost_provenance(components)
    assert REASON_DOUBLE_COUNTED not in verdict.blockers


# ---------------------------------------------------------------------------
# BOUNDARY
# ---------------------------------------------------------------------------


def test_module_imports_no_authority_or_store_module() -> None:
    module = importlib.import_module("sigforge.application.cost_provenance")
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
    )
    assert sorted(n for n in imported if any(f in n for f in forbidden)) == []


def test_evaluating_provenance_has_no_side_effect(tmp_path, monkeypatch) -> None:
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    verdict = evaluate_certification_cost_provenance(_measured_triplet())
    assert verdict.ok is True
    assert list(workdir.rglob("*")) == []
