"""ECONOMIC EVALUATION BOUNDARY — focused tests (A-N + AST).

Contract objects below are test-only predicate inputs built via the frozen
contract constructors (same pattern as tests/test_hg13_contracts.py). They
are never presented as production execution truth. REAL ECONOMIC INPUT = ZERO
(zero fills exist anywhere in the repo), so only the boundary contract and
its rejection paths are verified here — no synthetic REAL_EXCHANGE_FILL is
ever claimed as real.
"""

from __future__ import annotations

import ast
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from sigforge.application import economic_evaluation_boundary as eeb
from sigforge.application.economic_evaluation_boundary import (
    BoundaryReason,
    EvaluationReferenceStatus,
    can_evaluation_reference_economic_sample,
    evaluate_economic_evaluation_boundary,
)
from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.execution_model_registry import ExecutionModelRef
from sigforge.contracts.lifecycle_identity import LifecycleIdentity

H1 = "a" * 64
H2 = "b" * 64
H4 = "d" * 64
UNIT = "RG-BOUNDARY-TEST-UNIT"


def _lifecycle(**kw):
    args = {
        "lifecycle_grouping_rule_ref": "position-lifecycle-v1",
        "symbol": "SOLUSDT",
        "side": "long",
        "entry_components": ("fill-a",),
        "exit_components": ("fill-b",),
    }
    args.update(kw)
    return LifecycleIdentity(**args)


def _event(role="ENTRY", provenance="REAL_EXCHANGE_FILL", price="100",
           qty="2", components=("fill-a",), model_ref=None):
    return EconomicExecutionEvent(
        event_role=role,
        provenance=provenance,
        event_ts="2026-01-01T00:00:00.000000Z",
        price_vwap=Decimal(price),
        qty=Decimal(qty),
        components=components,
        source_ref={"fill_id": components[0]} if components else {},
        execution_model_ref=model_ref,
    )


def _sample(provenance="REAL_EXCHANGE_FILL", state="COMPLETE",
            reason_code="", economics=True, exit_price="105",
            entry_price="100", model_ref=None, include_exit=True, **kw):
    entry = _event(role="ENTRY", provenance=provenance, price=entry_price,
                   model_ref=model_ref)
    exit_event = (_event(role="EXIT", provenance=provenance, price=exit_price,
                        components=("fill-b",), model_ref=model_ref)
                    if include_exit else None)
    eco = (
        dict(
            entry_notional=Decimal("200"),
            gross_pnl=Decimal("10"),
            fee=Decimal("0.2"),
            slippage=Decimal("0.1"),
            funding=Decimal("0.05"),
            net_pnl=Decimal("9.65"),
            net_bps=Decimal("482.5"),
        )
        if economics
        else {}
    )
    args = dict(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity_fingerprint=H2,
        hypothesis_identity_fingerprint=H4,
        economic_unit_version="hg09-economic-unit-v1",
        lifecycle_identity=_lifecycle(),
        entry_event=entry,
        exit_event=exit_event,
        state=state,
        reason_code=reason_code,
        provenance=provenance,
    )
    args.update(eco)
    args.update(kw)
    return EconomicSample(**args)


def _model_ref():
    return ExecutionModelRef(
        model_id="recon-v1", version="1",
        parameter_fingerprint=H1, implementation_fingerprint=H2,
    )


# A. valid economic sample (REAL_EXCHANGE_FILL COMPLETE) -> ALLOWED
def test_a_valid_real_fill_allowed():
    out = evaluate_economic_evaluation_boundary(_sample())
    assert out.status is EvaluationReferenceStatus.ALLOWED
    assert out.reason is BoundaryReason.ELIGIBLE_REAL_FILL
    assert len(out.economic_sample_id) == 64
    assert can_evaluation_reference_economic_sample(_sample()) is True


# B. invalid economic sample (non-COMPLETE) -> DENIED
def test_b_incomplete_state_denied():
    out = evaluate_economic_evaluation_boundary(
        _sample(state="FAIL", reason_code="MISSING_FEE", economics=False))
    assert out.status is EvaluationReferenceStatus.DENIED
    assert out.reason is BoundaryReason.INCOMPLETE_LIFECYCLE
    assert can_evaluation_reference_economic_sample(
        _sample(state="FAIL", reason_code="MISSING_FEE", economics=False)) is False


# C. missing provenance -> DENIED (contract rejects; predicate never sees it)
def test_c_missing_provenance_rejected_at_contract():
    with pytest.raises(ValidationError):
        EconomicExecutionEvent(
            event_role="ENTRY", event_ts="2026-01-01T00:00:00.000000Z",
            price_vwap=Decimal("100"), qty=Decimal("2"),
            components=("fill-a",), source_ref={"fill_id": "fill-a"},
        )


# D. synthetic provenance -> DENIED (non-EconomicSample inputs)
def test_d_synthetic_inputs_denied():
    for fake in (None, 482.5, "482.5", {"net_bps": "482.5"},
                 {"provenance": "REAL_EXCHANGE_FILL"}):
        out = evaluate_economic_evaluation_boundary(fake)
        assert out.status is EvaluationReferenceStatus.DENIED
        assert out.reason is BoundaryReason.NOT_AN_ECONOMIC_SAMPLE


# E. fabricated execution (bypassing validation) -> DENIED
def test_e_forged_mixed_provenance_denied():
    good = _sample()
    forged = EconomicSample.model_construct(
        _fields_set={"research_unit_ref"},
        research_unit_ref=good.research_unit_ref,
        lock_sha256=good.lock_sha256,
        dataset_identity_fingerprint=good.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=good.hypothesis_identity_fingerprint,
        economic_unit_version=good.economic_unit_version,
        lifecycle_identity=good.lifecycle_identity,
        entry_event=good.entry_event,
        exit_event=_event(role="EXIT", provenance="PAPER_SIMULATION",
                          components=("fill-b",)),
        state="COMPLETE",
        reason_code="",
        provenance="REAL_EXCHANGE_FILL",
        entry_notional=Decimal("200"),
        gross_pnl=Decimal("10"),
        fee=Decimal("0.2"),
        slippage=Decimal("0.1"),
        funding=Decimal("0.05"),
        net_pnl=Decimal("9.65"),
        net_bps=Decimal("482.5"),
    )
    out = evaluate_economic_evaluation_boundary(forged)
    assert out.status is EvaluationReferenceStatus.DENIED
    assert out.reason is BoundaryReason.MIXED_PROVENANCE


# F. research number masquerading as economic truth -> DENIED
def test_f_research_number_is_not_a_fact():
    research_net_edge_bps = 482.5  # numerically == sample net_bps below
    sample = _sample()  # contract object, net_bps Decimal("482.5")
    assert float(sample.net_bps) == research_net_edge_bps
    assert evaluate_economic_evaluation_boundary(
        research_net_edge_bps).reason is BoundaryReason.NOT_AN_ECONOMIC_SAMPLE
    assert evaluate_economic_evaluation_boundary(sample).status is (
        EvaluationReferenceStatus.ALLOWED)


class _FakeAlphaEvidence:
    net_edge_bps = 482.5
    evidence_type = "RESEARCH_OOS_EDGE"


class _FakeResearchResult:
    net_edge_bps = 482.5


def test_f_alpha_evidence_and_research_result_rejected():
    for fake in (_FakeAlphaEvidence(), _FakeResearchResult()):
        out = evaluate_economic_evaluation_boundary(fake)
        assert out.reason is BoundaryReason.NOT_AN_ECONOMIC_SAMPLE


# G. wrong provenance -> DENIED per frozen class semantics
def test_g_paper_and_historical_denied():
    paper = _sample(provenance="PAPER_SIMULATION")
    out = evaluate_economic_evaluation_boundary(paper)
    assert (out.status, out.reason) == (
        EvaluationReferenceStatus.DENIED, BoundaryReason.PAPER_IS_SIMULATION)
    hist = _sample(provenance="HISTORICAL_OOS_RECONSTRUCTED",
                   model_ref=_model_ref())
    out = evaluate_economic_evaluation_boundary(hist)
    assert (out.status, out.reason) == (
        EvaluationReferenceStatus.DENIED, BoundaryReason.HISTORICAL_IS_RECONSTRUCTION)


# H. missing fill truth (no exit) -> DENIED
def test_h_missing_exit_denied():
    sample = _sample(state="EXCLUDE", reason_code="NO_EXIT",
                     economics=False, include_exit=False)
    args = dict(sample.__dict__)
    args["exit_event"] = None
    no_exit = EconomicSample.model_construct(_fields_set=set(args), **args)
    out = evaluate_economic_evaluation_boundary(no_exit)
    assert out.status is EvaluationReferenceStatus.DENIED
    assert out.reason in (BoundaryReason.INCOMPLETE_LIFECYCLE,
                          BoundaryReason.MISSING_EXIT_EVENT)


# I. deterministic predicate
def test_i_deterministic():
    assert (evaluate_economic_evaluation_boundary(_sample())
            == evaluate_economic_evaluation_boundary(_sample()))


# J. no side effects (pure: repeated calls, frozen dataclass result)
def test_j_no_side_effects():
    sample = _sample()
    before = sample.model_dump_json()
    for _ in range(3):
        evaluate_economic_evaluation_boundary(sample)
    assert sample.model_dump_json() == before
    out = evaluate_economic_evaluation_boundary(sample)
    with pytest.raises(Exception):
        out.status = EvaluationReferenceStatus.DENIED  # frozen


# K/L/M. AST boundary: no ledger / evolution / certification contact
def _module_tree():
    src = Path(eeb.__file__).read_text(encoding="utf-8")
    return ast.parse(src)


def _imports(tree):
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def _calls(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute):
                names.add(func.attr)
            elif isinstance(func, ast.Name):
                names.add(func.id)
    return names


def test_k_no_ledger_write():
    mods = _imports(_module_tree())
    assert not {m for m in mods if "ledger" in m}
    calls = _calls(_module_tree())
    assert "append" not in calls
    assert "EvaluationLedger" not in calls


def test_l_no_evolution_import():
    mods = _imports(_module_tree())
    forbidden = {
        "sigforge.layer7_evolution.service",
        "sigforge.layer7_evolution.planner",
        "sigforge.layer7_evolution.optimizer",
        "sigforge.layer7_evolution.evolution_registry",
        "sigforge.layer7_evolution.evolution_update",
        "sigforge.layer7_evolution.controlled_pipeline",
        "sigforge.layer7_evolution.promotion",
        "sigforge.layer7_evolution.promotion.registry",
        "sigforge.layer7_evolution.evaluator",
        "sigforge.layer7_evolution.ledger",
    }
    assert not (mods & forbidden)


def test_m_no_certification_import():
    mods = _imports(_module_tree())
    assert not {m for m in mods if "certif" in m or "candidate" in m
                or "evidence_package" in m}
    calls = _calls(_module_tree())
    assert "evaluate_evidence_package" not in calls
    assert "form_candidate" not in calls


# N. AST: no execution / OMS / orders / config writes / production authority
def test_n_no_execution_contact():
    tree = _module_tree()
    mods = _imports(tree)
    joined = "\n".join(sorted(mods))
    for token in ("layer5_execution", "oms", "binance", "authority",
                  "production_strategy", "live_preflight"):
        assert token not in joined, token
    calls = _calls(tree)
    for token in ("submit", "place_order", "authorize", "adapt",
                  "set_active_production", "safe_dump", "write_text"):
        assert token not in calls, token
    src = Path(eeb.__file__).read_text(encoding="utf-8")
    assert "REAL_TRADING_ELIGIBLE" not in src
    assert "TradeIntent" not in src
