"""RG-05: Attempt Enumeration + Multiplicity Governance (K-RG5 series).

All fixtures are CONTROLLED FIXTURES - NOT PRODUCTION EVIDENCE.
Infrastructure implements HG-RG-05 governance: deterministic attempt
identity, append-only attempt ledger, strict fixed grid enumeration with
LOCK binding, closed-experiment revival protection, and evidence-based
multiplicity status (method remains OPEN - never invented here).
"""

from __future__ import annotations

import json

import pytest

from sigforge.application.attempt_enumeration import (
    DeclaredSearchSpace,
    enumerate_attempts,
)
from sigforge.application.attempt_ledger import (
    AttemptLedger,
    AttemptLedgerError,
)
from sigforge.application.multiplicity_governance import (
    evaluate_multiplicity,
    reconcile_attempts,
)
from sigforge.contracts.research_attempt import ResearchAttempt
from tests.certauth_helpers import hex64

# ---------------------------------------------------------------------------
# controlled fixture helpers (NOT PRODUCTION EVIDENCE)
# ---------------------------------------------------------------------------


def _cell(asset="SOL", family="C1", horizon=6, param="p1") -> dict:
    return {
        "family": family,
        "asset": asset,
        "label_horizon": horizon,
        "feature_set": {"momentum_20": "canonical-v1"},
        "parameterization": {"lookback": param},
        "transformation": "identity",
        "conditioning_or_regime": "none",
    }


def _space(**overrides) -> DeclaredSearchSpace:
    base = dict(
        research_unit_ref="unit-rg05",
        evaluation_contract_ref="contract-rg05",
        spec_sha256=hex64("spec"),
        admission_sha256=hex64("admission"),
        dataset_fingerprint=hex64("dataset"),
        families=("C1", "C2", "C4"),
        assets=("SOL", "BTC", "ETH"),
        label_horizons=(6, 12, 24),
        cells=tuple(_cell(asset=a, family=f) for f in ("C1", "C2", "C4") for a in ("SOL", "BTC", "ETH")),
    )
    base.update(overrides)
    return DeclaredSearchSpace(**base)


# ---------------------------------------------------------------------------
# Attempt identity (deterministic fingerprint / canonicalization)
# ---------------------------------------------------------------------------


def _attempt(space: DeclaredSearchSpace, cell: dict) -> ResearchAttempt:
    from sigforge.application.attempt_enumeration import build_attempt

    return build_attempt(space, cell)


def test_attempt_fingerprint_deterministic(tmp_path) -> None:
    space = _space()
    a1 = _attempt(space, _cell())
    a2 = _attempt(space, _cell())
    assert a1.attempt_id == a2.attempt_id
    assert len(a1.attempt_id) == 64


def test_attempt_identity_independent_of_key_order(tmp_path) -> None:
    space = _space()
    a1 = _attempt(space, _cell())
    raw = json.dumps(a1.model_dump(mode="json"), indent=4)
    restored = ResearchAttempt.model_validate(json.loads(raw))
    assert restored.attempt_id == a1.attempt_id


def test_parameter_change_changes_attempt_id(tmp_path) -> None:
    space = _space()
    a1 = _attempt(space, _cell(param="p1"))
    a2 = _attempt(space, _cell(param="p2"))
    assert a1.attempt_id != a2.attempt_id


def test_asset_change_changes_attempt_id(tmp_path) -> None:
    space = _space()
    assert _attempt(space, _cell(asset="SOL")).attempt_id != _attempt(
        space, _cell(asset="BTC")
    ).attempt_id


def test_horizon_change_changes_attempt_id(tmp_path) -> None:
    space = _space()
    assert _attempt(space, _cell(horizon=6)).attempt_id != _attempt(
        space, _cell(horizon=12)
    ).attempt_id


def test_dataset_change_changes_attempt_id(tmp_path) -> None:
    space = _space()
    a1 = _attempt(space, _cell())
    space2 = _space(dataset_fingerprint=hex64("other-dataset"))
    a2 = _attempt(space2, _cell())
    assert a1.attempt_id != a2.attempt_id


def test_status_is_not_part_of_attempt_identity(tmp_path) -> None:
    space = _space()
    a = _attempt(space, _cell())
    b = a.model_copy(update={"status": "PASSED"})
    assert a.attempt_id == b.attempt_id


# ---------------------------------------------------------------------------
# Attempt ledger (append-only / idempotent / conflict / failed preserved)
# ---------------------------------------------------------------------------


def test_ledger_append_and_read_back(tmp_path) -> None:
    space = _space()
    ledger = AttemptLedger([tmp_path])
    a = _attempt(space, _cell())
    ledger.write(a, tmp_path / "attempt_ledger.json")
    loaded = ledger.find_by_id(a.attempt_id)
    assert loaded.attempt_id == a.attempt_id


def test_ledger_idempotent_same_payload(tmp_path) -> None:
    space = _space()
    ledger = AttemptLedger([tmp_path])
    a = _attempt(space, _cell())
    target = tmp_path / "attempt_ledger.json"
    ledger.write(a, target)
    first = target.read_text(encoding="utf-8")
    ledger.write(a, target)
    assert target.read_text(encoding="utf-8") == first


def test_ledger_conflict_same_id_different_payload(tmp_path) -> None:
    space = _space()
    ledger = AttemptLedger([tmp_path])
    a = _attempt(space, _cell())
    target = tmp_path / "attempt_ledger.json"
    ledger.write(a, target)
    other = a.model_copy(update={"producer_identity": "other"})
    with pytest.raises(AttemptLedgerError):
        ledger.write(other, target)


def test_ledger_preserves_failed_attempts(tmp_path) -> None:
    space = _space()
    ledger = AttemptLedger([tmp_path])
    failed = _attempt(space, _cell()).model_copy(update={"status": "FAILED"})
    ledger.write(failed, tmp_path / "attempt_ledger.json")
    assert ledger.find_by_id(failed.attempt_id).status == "FAILED"


# ---------------------------------------------------------------------------
# Enumeration (strict fixed grid / LOCK binding / fail-closed)
# ---------------------------------------------------------------------------


def test_enumeration_deterministic(tmp_path) -> None:
    e1 = enumerate_attempts(_space())
    e2 = enumerate_attempts(_space())
    assert e1.enumeration_fingerprint == e2.enumeration_fingerprint
    assert e1.attempt_ids == e2.attempt_ids


def test_enumeration_cartesian_cells(tmp_path) -> None:
    result = enumerate_attempts(_space())
    assert result.attempt_count == 9  # 3 families x 3 assets
    assert len(set(result.attempt_ids)) == 9


def test_incomplete_search_space_blocked(tmp_path) -> None:
    """A family without cells = INCOMPLETE -> BLOCKED, never auto-filled."""
    space = _space(
        cells=tuple(
            _cell(asset=a, family="C1")
            for a in ("SOL", "BTC", "ETH")
        )
    )
    result = enumerate_attempts(space)
    assert result.status == "BLOCKED"
    assert result.search_space_status == "INCOMPLETE"
    assert any("C2" in m for m in result.missing_decisions)
    assert any("C4" in m for m in result.missing_decisions)
    # declared cells remain enumerated/auditable; BLOCKED blocks downstream use
    assert result.attempt_count == 3


def test_enumeration_rejects_duplicate_attempt_identity(tmp_path) -> None:
    space = _space(
        cells=(_cell(), _cell())  # identical cell twice
    )
    with pytest.raises(Exception, match="DUPLICATE"):
        enumerate_attempts(space)


def test_enumeration_binds_lock_identity(tmp_path) -> None:
    space = _space()
    result = enumerate_attempts(space)
    assert result.research_unit_ref == "unit-rg05"
    assert result.spec_sha256 == space.spec_sha256
    assert result.admission_sha256 == space.admission_sha256
    assert result.dataset_fingerprint == space.dataset_fingerprint


def test_post_lock_expansion_rejected(tmp_path) -> None:
    """An attempt outside the enumeration must fail closed."""
    space = _space()
    result = enumerate_attempts(space)
    ledger = AttemptLedger([tmp_path], enumeration=result)
    outsider = _attempt(space, _cell(asset="MATIC"))
    with pytest.raises(AttemptLedgerError):
        ledger.write(outsider, tmp_path / "attempt_ledger.json")


# ---------------------------------------------------------------------------
# Multiplicity governance (evidence-based, method OPEN)
# ---------------------------------------------------------------------------


def test_multiplicity_not_required_for_single_test() -> None:
    g = evaluate_multiplicity(tests_conducted=1, enumerated_attempt_count=1)
    assert g.status == "NOT_REQUIRED"
    assert g.correction_required is False


def test_multiplicity_zero_tests_not_required() -> None:
    g = evaluate_multiplicity(tests_conducted=0, enumerated_attempt_count=0)
    assert g.status == "NOT_REQUIRED"


def test_multiplicity_multiple_tests_require_correction() -> None:
    g = evaluate_multiplicity(tests_conducted=9, enumerated_attempt_count=9)
    assert g.correction_required is True


def test_multiplicity_missing_method_blocks() -> None:
    g = evaluate_multiplicity(tests_conducted=9, enumerated_attempt_count=9)
    assert g.status == "BLOCKED"
    assert g.correction_method is None


def test_multiplicity_declared_with_method() -> None:
    g = evaluate_multiplicity(
        tests_conducted=9,
        enumerated_attempt_count=9,
        correction_method="BONFERRONI_0.05/N",
    )
    assert g.status == "DECLARED"
    assert g.correction_required is True


# ---------------------------------------------------------------------------
# Reconciliation (executed vs declared / unregistered / duplicates)
# ---------------------------------------------------------------------------


def test_reconcile_executed_not_in_enumeration_fails(tmp_path) -> None:
    """Unregistered attempts in an (unbound/legacy) ledger fail reconciliation."""
    space = _space()
    enumeration = enumerate_attempts(space)
    ledger = AttemptLedger([tmp_path])
    outsider = _attempt(space, _cell(asset="MATIC")).model_copy(
        update={"status": "EXECUTED"}
    )
    ledger.entries.append(outsider)  # legacy/unbound ledger path
    verdict = reconcile_attempts(enumeration, ledger)
    assert verdict.ok is False
    assert any("UNREGISTERED_ATTEMPT" in r for r in verdict.reasons)


def test_bound_ledger_rejects_unregistered_attempt_at_write(tmp_path) -> None:
    """Primary fail-closed gate: bound ledger refuses unregistered attempts."""
    space = _space()
    enumeration = enumerate_attempts(space)
    ledger = AttemptLedger([tmp_path], enumeration=enumeration)
    outsider = _attempt(space, _cell(asset="MATIC"))
    with pytest.raises(AttemptLedgerError) as exc:
        ledger.write(outsider, tmp_path / "attempt_ledger.json")
    assert "UNREGISTERED_ATTEMPT" in str(exc.value)


def test_reconcile_executed_gt_declared_fails(tmp_path) -> None:
    """executed ledger rows exceeding the declared enumeration fail closed."""
    space = _space(cells=(_cell(),))  # declared = 1
    enumeration = enumerate_attempts(space)
    ledger = AttemptLedger([tmp_path])
    a1 = _attempt(space, _cell()).model_copy(update={"status": "EXECUTED"})
    a2 = _attempt(space, _cell(asset="BTC")).model_copy(update={"status": "EXECUTED"})
    ledger.entries.extend([a1, a2])  # unbound/legacy ledger path
    verdict = reconcile_attempts(enumeration, ledger)
    assert verdict.ok is False
    assert any("EXECUTED_GT_DECLARED" in r for r in verdict.reasons)


def test_reconcile_duplicate_attempt_identity_fails(tmp_path) -> None:
    space = _space(cells=(_cell(),))
    enumeration = enumerate_attempts(space)
    ledger = AttemptLedger([tmp_path], enumeration=enumeration)
    a = _attempt(space, _cell()).model_copy(update={"status": "EXECUTED"})
    # two ledger rows with the same attempt identity
    ledger.entries.append(a)
    ledger.entries.append(a)
    verdict = reconcile_attempts(enumeration, ledger)
    assert verdict.ok is False
    assert any("DUPLICATE" in r for r in verdict.reasons)


def test_reconcile_ok_for_declared_only(tmp_path) -> None:
    space = _space()
    enumeration = enumerate_attempts(space)
    ledger = AttemptLedger([tmp_path], enumeration=enumeration)
    for cell in space.cells:
        ledger.write(_attempt(space, cell), tmp_path / "attempt_ledger.json")
    verdict = reconcile_attempts(enumeration, ledger)
    assert verdict.ok is True


# ---------------------------------------------------------------------------
# Closed experiment revival protection
# ---------------------------------------------------------------------------


def test_closed_experiment_revival_rejected(tmp_path) -> None:
    from sigforge.application.attempt_enumeration import (
        check_closed_revival,
    )

    closed = {"family": "C1", "asset": "SOL", "horizon": 6, "params": "p1"}
    space = _space(cells=(_cell(asset="SOL", family="C1", param="p1"),))
    enumeration = enumerate_attempts(space)
    verdict = check_closed_revival(enumeration, closed_experiments=[closed])
    assert verdict.ok is False
    assert any("CLOSED_EXPERIMENT_REVIVAL" in r for r in verdict.reasons)


def test_new_construction_passes_revival_check(tmp_path) -> None:
    from sigforge.application.attempt_enumeration import (
        check_closed_revival,
    )

    closed = {"family": "C9", "asset": "MATIC", "horizon": 99, "params": "legacy"}
    space = _space()
    enumeration = enumerate_attempts(space)
    verdict = check_closed_revival(enumeration, closed_experiments=[closed])
    assert verdict.ok is True


# ---------------------------------------------------------------------------
# Qualification binding (RG-05 x QualificationResult)
# ---------------------------------------------------------------------------


def test_qualification_cannot_qualify_with_blocked_multiplicity(tmp_path) -> None:
    """BLOCKED multiplicity governance must force multiplicity criterion FAIL."""
    from sigforge.application.multiplicity_governance import (
        evaluate_multiplicity,
    )
    from sigforge.application.qualification_result_producer import (
        build_qualification_result as _build_qr,
    )

    governance = evaluate_multiplicity(
        tests_conducted=9, enumerated_attempt_count=9
    )
    assert governance.status == "BLOCKED"
    import hashlib as _hl

    def _write_artifact(name: str, content: str) -> tuple[str, str]:
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")
        return str(f), _hl.sha256(content.encode("utf-8")).hexdigest()

    refs = {
        name: _write_artifact(f"{name}.json", json.dumps({"criterion": name}))
        for name in ("oos", "robustness", "replication", "multiplicity")
    }
    kwargs = dict(
        research_unit_ref="unit-qr",
        research_unit_identity_sha256=hex64("identity"),
        research_unit_lock_sha256=hex64("lock"),
        hypothesis_ref="H-QR",
        evaluation_contract_ref="contract-qr",
        claim_verdict_fingerprint=hex64("claim"),
        claim_status="CLAIMED",
        criterion_artifacts=refs,
        multiplicity_governance=governance,
        producer_identity="test",
    )
    result = _build_qr(**kwargs)
    assert result is not None
    assert result.criterion_results["multiplicity"] == "FAIL"
    assert result.qualification_status != "QUALIFIED"


def test_qualification_multiplicity_verified_passes() -> None:
    from sigforge.application.multiplicity_governance import (
        evaluate_multiplicity,
    )
    from sigforge.application.qualification_result_producer import (
        build_qualification_result as _build_qr,
    )

    governance = evaluate_multiplicity(
        tests_conducted=9,
        enumerated_attempt_count=9,
        correction_method="HUMAN_DECLARED_METHOD",
        adjusted_statistics_ref="adjusted-stats-ref",
    )
    # COMPUTED (declared method + adjusted stats) is still NOT VERIFIED
    assert governance.status == "COMPUTED"
    tmp = None
    result = _build_qr(
        research_unit_ref="unit-qr",
        research_unit_identity_sha256=hex64("identity"),
        research_unit_lock_sha256=hex64("lock"),
        hypothesis_ref="H-QR",
        evaluation_contract_ref="contract-qr",
        claim_verdict_fingerprint=hex64("claim"),
        claim_status="CLAIMED",
        criterion_artifacts={
            "oos": ("ref", hex64("1")),
            "robustness": ("ref", hex64("2")),
            "replication": ("ref", hex64("3")),
            "multiplicity": ("ref", hex64("4")),
        },
        multiplicity_governance=governance,
        producer_identity="test",
    )
    assert result.criterion_results["multiplicity"] == "NOT_RUN"
    assert result.qualification_status != "QUALIFIED"