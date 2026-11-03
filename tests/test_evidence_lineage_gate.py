"""M06 Path B evidence-lineage gate tests (Plan A semantics).

Uses the fully consistent economics `_world` chain (real sealed package,
binding, run/sequence/ledger, authority registry) to validate the corrected
`_require_evidence_lineage` behavior via
`require_active_canonical_authority_for_decision`:

- a real sealed package + authoritative binding passes;
- missing binding / non-canonical binding / candidate mismatch /
  package-fingerprint mismatch / missing identity fingerprint all fail
  closed with distinct, auditable reasons.

Evidence Identity <-> Candidate mismatch is enforced downstream by the
canonical producer (`produce_canonical_strategy_decision_from_evidence`)
and covered by its tests; the gate intentionally does not re-derive it.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.production_authority_gate import (
    ProductionAuthorityGateError,
    require_active_canonical_authority_for_decision,
)
from sigforge.application.production_strategy_registry import (
    ProductionStrategyRegistry,
)
from sigforge.contracts.economic_model import EconomicModel
from sigforge.contracts.economic_qualified import derive_economic_qualified
from sigforge.contracts.execution_feasible import ExecutionFeasible
from tests.test_strategy_decision_economics_consistency import _world


def _registry(tmp_path):
    return ProductionStrategyRegistry(tmp_path / "lineage-registry.json")


def _truth_set():
    model = EconomicModel(
        economic_model_id="tca-conservative-v1",
        economic_model_version="v1",
        venue="BINANCE",
        symbol="BTC/USDT",
        fee_bps=Decimal("5"),
        spread_bps=Decimal("2"),
        slippage_bps=Decimal("2"),
        impact_bps=Decimal("1"),
        funding_bps=Decimal("6.85"),
        precision_bps=Decimal("0.15"),
    )
    eq = derive_economic_qualified(
        model=model,
        gross_edge_bps=Decimal("50"),
        gross_ci_low_bps=Decimal("45"),
        gross_ci_high_bps=Decimal("55"),
        evidence_ref="ev-gate",
        hurdle_bps=Decimal("22"),
    )
    feas = ExecutionFeasible.derive(
        execution_feasibility_id="feas-gate",
        venue="BINANCE",
        symbol="BTC/USDT",
        scenario_id="base",
        validation_scope="scope-gate",
        evidence_refs=("ev-gate",),
        liquidity_state="PASS",
        venue_state="PASS",
        latency_state="PASS",
        market_condition_state="PASS",
        provenance="MODELED",
    )
    assert eq.verdict == "PASS" and feas.verdict == "PASS"
    return eq, feas


def _call(world, decision, registry, bound, cand=None):
    eq, feas = _truth_set()
    return require_active_canonical_authority_for_decision(
        candidate=cand or world['candidate'],
        decision=decision,
        strategy_definition=world['definition'],
        economic_qualified=eq,
        execution_feasible=feas,
        registry=registry,
        now=world['now'],
        bound_evidence_package=bound,
    )


def _bad_binding(world):
    from types import SimpleNamespace
    return SimpleNamespace(
        package=world['bound'].package,
        binding=SimpleNamespace(validation_trace_ids=()),
    )


def test_valid_binding_and_sealed_package_pass_lineage(tmp_path) -> None:
    world = _world(tmp_path)
    record = _call(world, world["certification"], world["registry"], world["bound"])
    assert record.authority_id
    assert record.candidate_id == world["candidate"].candidate_id


def test_missing_binding_fails_closed(tmp_path) -> None:
    world = _world(tmp_path)
    with pytest.raises(
        ProductionAuthorityGateError, match="AUTHORITY_EVIDENCE_BINDING_MISSING"
    ):
        _call(world, world["certification"], _registry(tmp_path), None)


def test_non_canonical_binding_fails_closed(tmp_path) -> None:
    world = _world(tmp_path)
    with pytest.raises(
        ProductionAuthorityGateError,
        match="AUTHORITY_EVIDENCE_BINDING_NON_CANONICAL",
    ):
        _call(world, world["certification"], _registry(tmp_path), _bad_binding(world))


def test_package_fingerprint_mismatch_fails_closed(tmp_path) -> None:
    world = _world(tmp_path)
    tampered = world["certification"].model_copy(
        update={"evidence_fingerprint": "a" * 64}
    )
    with pytest.raises(
        ProductionAuthorityGateError, match="AUTHORITY_EVIDENCE_PACKAGE_MISMATCH"
    ):
        _call(world, tampered, _registry(tmp_path), world["bound"])


def test_candidate_mismatch_fails_closed(tmp_path) -> None:
    world = _world(tmp_path)
    foreign = world["candidate"].model_copy(update={"candidate_id": "cand-foreign"})
    with pytest.raises(
        ProductionAuthorityGateError, match="AUTHORITY_EVIDENCE_CANDIDATE_MISMATCH"
    ):
        _call(world, world["certification"], _registry(tmp_path), world["bound"], cand=foreign)


def test_missing_identity_fingerprint_fails_closed(tmp_path) -> None:
    world = _world(tmp_path)
    no_fp = world["candidate"].model_copy(update={"evidence_identity_fingerprint": ""})
    with pytest.raises(
        ProductionAuthorityGateError, match="AUTHORITY_EVIDENCE_LINEAGE_MISSING"
    ):
        _call(world, world["certification"], _registry(tmp_path), world["bound"], cand=no_fp)
